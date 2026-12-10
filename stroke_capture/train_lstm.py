#!/usr/bin/env python3
"""
train_lstm.py - re:VIVE model v1: "path -> manner".

What it learns
    From the SHAPE of a stroke (what you can see in a photo of a drawing), predict
    HOW it was drawn, point by point: depth (pressure), speed and pen tilt.
    A bidirectional LSTM reads the stroke's 64 points in order, the way you would
    follow the line with your eye, and outputs the manner at every point.

Why this first
    It is the core of the research question, works with a few hundred strokes,
    and has a clear non-AI baseline to beat: "every stroke is drawn the average way"
    (mean depth/speed/tilt profile of the training strokes).

Input data (already in the repo, written by stroke_capture):
    data/sessions.csv                  which sessions are ok / tip-calibrated
    data/sessions/<id>/strokes.json.gz strokes with samples {t, p:[x,y,depth], q, v}
                                       and session.board + session.tip_offset_mm

Tensor built here (one row per stroke, 64 points each):
    X  (N, 64, 2)  input   = step along the path [dx, dy] in mm  (the drawing)
    Y  (N, 64, 5)  target  = [depth_mm, speed_mm_s, tilt_deg, tilt_dir_cos, tilt_dir_sin]
    tilt_deg     = angle of the pen from vertical (0 = upright)
    tilt_dir_*   = which way the pen leans, relative to the stroke's direction of travel
                   (so the same lean reads the same whichever way the stroke goes)

Split
    By SESSION, never by stroke: strokes from one session look alike, so mixing them
    would flatter the model. With few sessions the last ok session is the test set.

Output (matches the site's Training section, see stroke_capture/README.md):
    data/training/runs/<run_id>/run.json   name, date, model, dataset, notes, metrics
    data/training/runs/<run_id>/model.pt   trained weights + normalisation
    data/training/runs/<run_id>/dataset.npz the X/Y tensors used

Usage (from stroke_capture/):
    pip install torch numpy
    python train_lstm.py                       # train, evaluate, write run
    python train_lstm.py --test-session 20261201_143451 --epochs 400
"""
import argparse
import csv
import datetime as dt
import gzip
import json
import math
import os

import numpy as np
import torch
import torch.nn as nn

HERE = os.path.dirname(os.path.abspath(__file__))
N_PTS = 64
TARGETS = ["depth_mm", "speed_mm_s", "tilt_deg", "tilt_dir_cos", "tilt_dir_sin"]
MIN_LEN_MM, MIN_DUR_S = 15.0, 0.2          # same quality rule as stroke_db ("short")


# ---------------------------------------------------------------- data ----
def quat_to_mat(q):
    w, x, y, z = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
                     [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                     [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])


def pen_axis_board(q, tip, bx, by, bn):
    """Unit vector from tip to tracker (= pen axis), in board coordinates."""
    R = quat_to_mat(q)
    tl = np.linalg.norm(tip)
    a = -R @ tip / tl if tl > 1 else R[:, 2]
    return np.array([a @ bx, a @ by, a @ bn])


def resample_stroke(samples, tip, board):
    """Arc-length resample to N_PTS. Returns X (N_PTS,2) and Y (N_PTS,5) or None."""
    bx, by, bn = (np.asarray(board[k], float) for k in ("xaxis", "yaxis", "normal"))
    P = np.array([s["p"] for s in samples], float)             # x, y, depth (board mm)
    v = np.array([s.get("v", 0.0) for s in samples], float)
    A = np.array([pen_axis_board(s["q"], tip, bx, by, bn) if s.get("q") else [0, 0, 1]
                  for s in samples], float)
    seg = np.linalg.norm(np.diff(P[:, :2], axis=0), axis=1)
    d = np.concatenate([[0], np.cumsum(seg)])
    if d[-1] < MIN_LEN_MM:
        return None
    u = np.linspace(0, d[-1], N_PTS)
    interp = lambda col: np.interp(u, d, col)
    x, y, depth, speed = interp(P[:, 0]), interp(P[:, 1]), interp(P[:, 2]), interp(v)
    ax, ay, az = interp(A[:, 0]), interp(A[:, 1]), interp(A[:, 2])
    tilt = np.degrees(np.arccos(np.clip(az / np.sqrt(ax**2 + ay**2 + az**2), -1, 1)))
    dx, dy = np.diff(x, prepend=x[0]), np.diff(y, prepend=y[0])
    # travel direction per point (smoothed), to express the lean relative to it
    hx, hy = np.gradient(x), np.gradient(y)
    hn = np.hypot(hx, hy) + 1e-9
    lx, ly = ax, ay
    ln = np.hypot(lx, ly) + 1e-9
    cos_rel = (lx * hx + ly * hy) / (ln * hn)
    sin_rel = (hx * ly - hy * lx) / (ln * hn)
    X = np.stack([dx, dy], 1)
    Y = np.stack([depth, speed, tilt, cos_rel, sin_rel], 1)
    return X.astype(np.float32), Y.astype(np.float32)


def build_dataset(data_dir):
    ok_sessions = []
    with open(os.path.join(data_dir, "sessions.csv")) as f:
        for r in csv.DictReader(f):
            if r["status"] == "ok" and r.get("tip_calibrated", "1") == "1" and r.get("source", "human") != "robot":
                ok_sessions.append(r["session_id"])
    X, Y, ids, sess = [], [], [], []
    for sid in sorted(ok_sessions):
        path = os.path.join(data_dir, "sessions", sid, "strokes.json.gz")
        if not os.path.exists(path):
            continue
        sj = json.load(gzip.open(path, "rt"))
        meta = sj.get("session") or {}
        tip = np.asarray(meta.get("tip_offset_mm") or [0, 0, 0], float)
        board = meta["board"]
        for s in sj["strokes"]:
            if s["stats"]["duration_s"] < MIN_DUR_S or len(s["samples"]) < 4:
                continue
            out = resample_stroke(s["samples"], tip, board)
            if out is None:
                continue
            X.append(out[0]); Y.append(out[1])
            ids.append(f"{sid}_{s['id']:03d}"); sess.append(sid)
    return np.stack(X), np.stack(Y), np.array(ids), np.array(sess)


# --------------------------------------------------------------- model ----
class PathToManner(nn.Module):
    def __init__(self, n_in=2, n_out=len(TARGETS), hidden=64, layers=2, dropout=0.2):
        super().__init__()
        self.lstm = nn.LSTM(n_in, hidden, layers, batch_first=True, bidirectional=True,
                            dropout=dropout if layers > 1 else 0)
        self.head = nn.Sequential(nn.Linear(2 * hidden, hidden), nn.ReLU(), nn.Linear(hidden, n_out))

    def forward(self, x):            # x: (batch, 64, 2)
        h, _ = self.lstm(x)          # (batch, 64, 2*hidden)
        return self.head(h)          # (batch, 64, 5)


def rotate_batch(x, rng):
    """Augmentation: rotate each stroke on the board. The targets do not change
    (tilt direction is stored relative to the travel direction)."""
    th = torch.tensor(rng.uniform(0, 2 * math.pi, size=x.shape[0]), dtype=x.dtype)
    c, s = torch.cos(th)[:, None], torch.sin(th)[:, None]
    return torch.stack([c * x[..., 0] - s * x[..., 1], s * x[..., 0] + c * x[..., 1]], -1)


def mae_per_target(pred, true):
    return {t: float(np.abs(pred[..., i] - true[..., i]).mean()) for i, t in enumerate(TARGETS)}


# ---------------------------------------------------------------- main ----
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=os.path.join(HERE, "data"))
    ap.add_argument("--test-session", default=None, help="session id held out (default: last ok session)")
    ap.add_argument("--epochs", type=int, default=300)
    ap.add_argument("--hidden", type=int, default=64)
    ap.add_argument("--lr", type=float, default=3e-3)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--name", default="path_to_manner_lstm")
    a = ap.parse_args()
    torch.manual_seed(a.seed); rng = np.random.default_rng(a.seed)

    X, Y, ids, sess = build_dataset(a.data)
    sessions = sorted(set(sess))
    test_s = a.test_session or sessions[-1]
    te = sess == test_s
    tr = ~te
    if tr.sum() == 0 or te.sum() == 0:
        raise SystemExit("Need at least two ok sessions (one to train, one to test).")
    print(f"Dataset: {len(X)} strokes from {len(sessions)} sessions -> train {tr.sum()}, test {te.sum()} ({test_s})")

    # normalise with TRAIN statistics only
    xs = X[tr].reshape(-1, 2).std(0) + 1e-6
    ym, ys = Y[tr].reshape(-1, Y.shape[2]).mean(0), Y[tr].reshape(-1, Y.shape[2]).std(0) + 1e-6
    Xt = torch.tensor(X / xs); Yt = torch.tensor((Y - ym) / ys)

    model = PathToManner(hidden=a.hidden)
    opt = torch.optim.Adam(model.parameters(), lr=a.lr, weight_decay=1e-4)
    loss_fn = nn.MSELoss()
    hist = {"epoch": [], "train_loss": [], "val_loss": []}
    tri, tei = np.where(tr)[0], np.where(te)[0]
    for ep in range(1, a.epochs + 1):
        model.train()
        perm = rng.permutation(tri)
        for b in range(0, len(perm), 16):
            idx = perm[b:b + 16]
            xb = rotate_batch(Xt[idx], rng)
            opt.zero_grad(); loss = loss_fn(model(xb), Yt[idx]); loss.backward(); opt.step()
        if ep % 10 == 0 or ep == 1:
            model.eval()
            with torch.no_grad():
                trl = float(loss_fn(model(Xt[tri]), Yt[tri])); val = float(loss_fn(model(Xt[tei]), Yt[tei]))
            hist["epoch"].append(ep); hist["train_loss"].append(round(trl, 4)); hist["val_loss"].append(round(val, 4))
            if ep % 50 == 0:
                print(f"epoch {ep:4d}  train {trl:.3f}  test {val:.3f}")

    model.eval()
    with torch.no_grad():
        pred = model(Xt[tei]).numpy() * ys + ym
    true = Y[te]
    # non-AI baseline: the average manner profile of the training strokes (per point)
    base = np.broadcast_to(Y[tr].mean(0), true.shape)
    m_model, m_base = mae_per_target(pred, true), mae_per_target(base, true)
    print("\nMean absolute error on the held-out session (lower is better)")
    print(f"{'target':14s} {'baseline':>10s} {'LSTM':>10s}")
    for t in TARGETS:
        print(f"{t:14s} {m_base[t]:10.2f} {m_model[t]:10.2f}")

    run_id = dt.datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + a.name
    out = os.path.join(a.data, "training", "runs", run_id)
    os.makedirs(out, exist_ok=True)
    np.savez_compressed(os.path.join(out, "dataset.npz"), X=X, Y=Y, stroke_id=ids, session=sess,
                        targets=np.array(TARGETS))
    torch.save({"state_dict": model.state_dict(), "x_std": xs, "y_mean": ym, "y_std": ys,
                "targets": TARGETS, "hidden": a.hidden, "n_pts": N_PTS}, os.path.join(out, "model.pt"))
    run = {"name": a.name, "date": dt.date.today().isoformat(),
           "model": f"BiLSTM 2x{a.hidden}, path [dx,dy] -> {TARGETS}",
           "dataset": f"{len(X)} strokes, {len(sessions)} sessions; test session {test_s} ({int(te.sum())} strokes)",
           "notes": "Model v1 'path -> manner'. Baseline = mean manner profile of the training strokes.",
           "metrics": {**hist, "test_mae_model": m_model, "test_mae_baseline": m_base}}
    json.dump(run, open(os.path.join(out, "run.json"), "w"), indent=1)
    print(f"\nWrote {out}")


if __name__ == "__main__":
    main()
