#!/usr/bin/env python3
"""
train.py - re:VIVE manner model, version 2: "shape of a stroke -> how it was drawn".

A bidirectional LSTM reads a stroke point by point (one point every 2 mm, so strokes
keep their real length) and predicts at every point:
    depth (pressure, mm), speed (mm/s), tilt (deg), lean (ax, ay)
Its input is ONLY what a photo shows: direction, turning, position along the stroke and
stroke length. Never time, speed, depth or tilt.

Fair test (what changed from version 1)
  * No random rotation: the board does not move relative to the person drawing, so the
    direction of a stroke is real information.
  * Leave-one-out by person (or by session when people are not labelled): the model is
    always tested on someone/something it never saw.
  * Several seeds, reported as mean +/- spread.
  * Two non-AI baselines the model must beat:
      profile   : the average manner at each position along a stroke (start, middle, end)
      power law : speed from curvature, v = k * R^(1/3) (two-thirds power law of hand
                  movement, Lacquaniti, Terzuolo & Viviani 1983); other targets as profile
  * Lean direction scored as an angle (deg), only where the pen is clearly tilted (> 5 deg).

Simulated strokes (simulate.py) can be ADDED TO TRAINING with --sim; they are never used
for testing. Results with only simulated data say nothing about a real hand.

Output: data/training/runs/<run_id>/ (format read by the re:VIVE site)
    run.json   metrics per fold, summary, training curve of the final model
    model.pt   final model trained on all real strokes (+ sim if given), used by predict.py
    eval.png   one held-out stroke: truth vs model vs baselines

Usage (from stroke_capture/, with this folder next to it or on the path):
    python train.py --data data                      # real strokes only
    python train.py --data data --sim sim_strokes.json
    python train.py --sim sim_strokes.json --sim-only  # pipeline test without real data
"""
import argparse
import datetime as dt
import json
import math
import os
import sys

import numpy as np
import torch
import torch.nn as nn
from torch.nn.utils.rnn import pack_padded_sequence, pad_packed_sequence

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as c  # noqa: E402

TARGETS = ["depth", "speed", "tilt", "ax", "ay"]
TI = [c.C[t] for t in TARGETS]
N_FEAT = 5


# ---------------------------------------------------------------- model ----
class MannerLSTM(nn.Module):
    def __init__(self, hidden=48, layers=2, dropout=0.2):
        super().__init__()
        self.lstm = nn.LSTM(N_FEAT, hidden, layers, batch_first=True, bidirectional=True,
                            dropout=dropout if layers > 1 else 0)
        self.head = nn.Sequential(nn.Linear(2 * hidden, hidden), nn.ReLU(), nn.Linear(hidden, len(TARGETS)))

    def forward(self, x, lengths):
        packed = pack_padded_sequence(x, lengths.cpu(), batch_first=True, enforce_sorted=False)
        h, _ = self.lstm(packed)
        h, _ = pad_packed_sequence(h, batch_first=True, total_length=x.shape[1])
        return self.head(h)


def batchify(strokes, ym=None, ys=None):
    """X features, Y targets, M point mask (B, T), L lengths, W target mask (B, T, n_targets).
    A target stored as NaN is MISSING (e.g. tilt in DifferSketching, which has no pen pose):
    W = 0 there and Y is set to 0, so it adds nothing to the loss."""
    L = [len(s["pts"]) for s in strokes]
    T = max(L)
    X = np.zeros((len(strokes), T, N_FEAT), np.float32)
    Y = np.zeros((len(strokes), T, len(TARGETS)), np.float32)
    M = np.zeros((len(strokes), T), np.float32)
    W = np.zeros((len(strokes), T, len(TARGETS)), np.float32)
    for i, s in enumerate(strokes):
        n = L[i]
        X[i, :n] = s["feat"] if "feat" in s else c.shape_features(s["pts"])
        y = s["pts"][:, TI]
        ok = np.isfinite(y)
        y = np.where(ok, (y - ym) / ys if ym is not None else y, 0.0)
        Y[i, :n] = y
        M[i, :n] = 1
        W[i, :n] = ok
    return torch.tensor(X), torch.tensor(Y), torch.tensor(M), torch.tensor(L), torch.tensor(W)


def target_norm(strokes):
    """Mean and spread of each target over the points where it is present (NaN = missing)."""
    allY = np.concatenate([s["pts"][:, TI] for s in strokes]).astype(float)
    ym, ys = np.zeros(len(TARGETS)), np.ones(len(TARGETS))
    for j in range(len(TARGETS)):
        v = allY[np.isfinite(allY[:, j]), j]
        if len(v):
            ym[j], ys[j] = v.mean(), v.std() + 1e-6
    return ym.astype(np.float32), ys.astype(np.float32)


MAX_TRAIN_PTS = 256        # 512 mm at 2 mm per point: plenty of context for one point's manner
torch.set_num_threads(min(4, torch.get_num_threads()))   # more threads fight Parallels/other apps


def crop(s, feat, rng):
    """Training window of at most MAX_TRAIN_PTS points.  Features come from the whole stroke
    (they hold position along the stroke and its total length), then are cut with the points."""
    n = len(s["pts"])
    if n <= MAX_TRAIN_PTS:
        return dict(s, feat=feat)
    a = int(rng.integers(0, n - MAX_TRAIN_PTS + 1))
    return dict(s, pts=s["pts"][a:a + MAX_TRAIN_PTS], feat=feat[a:a + MAX_TRAIN_PTS])


def train_model(train_strokes, epochs, hidden, lr, seed, log_every=0, init=None):
    """init: optional state_dict to start from (pre-training, e.g. on DifferSketching).
    Targets are standardised with THIS training set's statistics, so a pre-trained model
    is re-scaled to the recordings when it is fine-tuned."""
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    ym, ys = target_norm(train_strokes)
    model = MannerLSTM(hidden)
    if init is not None:
        model.load_state_dict(init)
    opt = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=1e-4)
    curve = {"epoch": [], "train_loss": []}
    feats = [c.shape_features(s["pts"]) for s in train_strokes]
    lens = np.array([len(s["pts"]) for s in train_strokes])
    for ep in range(1, epochs + 1):
        model.train()
        # Speed: batch strokes of similar length together (the LSTM steps through every padded
        # point, so one long stroke made the whole batch slow) and shuffle the batches.
        order = np.argsort(np.minimum(lens, MAX_TRAIN_PTS) + rng.uniform(0, 8, len(lens)))
        batches = [order[b:b + 16] for b in range(0, len(order), 16)]
        tot = 0.0
        for bi in rng.permutation(len(batches)):
            batch = [crop(train_strokes[i], feats[i], rng) for i in batches[bi]]
            X, Y, M, L, W = batchify(batch, ym, ys)
            opt.zero_grad()
            W = W * M[..., None]               # same as the old masked mean when nothing is missing
            loss = (((model(X, L) - Y) ** 2) * W).sum() / W.sum().clamp(min=1.0)
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            opt.step()
            tot += float(loss.detach()) * len(batch)
        if log_every and (ep % log_every == 0 or ep == 1):
            curve["epoch"].append(ep)
            curve["train_loss"].append(round(tot / len(train_strokes), 4))
    return model, ym, ys, curve


def predict(model, ym, ys, strokes):
    model.eval()
    out = []
    with torch.no_grad():
        for b in range(0, len(strokes), 32):
            batch = strokes[b:b + 32]
            X, _, _, L, _ = batchify(batch)
            P = model(X, L).numpy() * ys + ym
            out += [P[i, :L[i]] for i in range(len(batch))]
    return out


# ------------------------------------------------------------ baselines ----
def fit_profile(strokes, bins=20):
    acc = np.zeros((bins, len(TARGETS))); cnt = np.zeros(bins)
    for s in strokes:
        b = np.minimum((np.linspace(0, 1, len(s["pts"])) * bins).astype(int), bins - 1)
        np.add.at(acc, b, s["pts"][:, TI]); np.add.at(cnt, b, 1)
    return acc / np.maximum(cnt, 1)[:, None]


def predict_profile(prof, s):
    bins = len(prof)
    b = np.minimum((np.linspace(0, 1, len(s["pts"])) * bins).astype(int), bins - 1)
    return prof[b].copy()


def fit_powerlaw(strokes):
    v = np.concatenate([s["pts"][:, c.C["speed"]] for s in strokes])
    r = np.concatenate([np.clip(c.curvature_radius(s["pts"]), 2, 2000) ** (1 / 3) for s in strokes])
    return float(np.median(v / r))


def predict_powerlaw(k, prof, s):
    p = predict_profile(prof, s)
    p[:, TARGETS.index("speed")] = k * np.clip(c.curvature_radius(s["pts"]), 2, 2000) ** (1 / 3)
    return p


# --------------------------------------------------------------- metrics ----
def score(preds, strokes):
    P = np.concatenate(preds); Y = np.concatenate([s["pts"][:, TI] for s in strokes])
    m = {t: float(np.abs(P[:, i] - Y[:, i]).mean()) for i, t in enumerate(TARGETS[:3])}
    tilted = Y[:, 2] > 5
    if tilted.any():
        a_t = np.arctan2(Y[tilted, 4], Y[tilted, 3]); a_p = np.arctan2(P[tilted, 4], P[tilted, 3])
        m["lean_dir_deg"] = float(np.degrees(np.abs(np.angle(np.exp(1j * (a_p - a_t))))).mean())
    else:
        m["lean_dir_deg"] = float("nan")
    return m


def group_of(s):
    return s.get("person") or s["session"]


# ------------------------------------------------------------------ plot ----
def plot_stroke(path, s, curves):
    try:
        import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    except ImportError:
        return
    pos = np.linspace(0, c.path_length(s["pts"]), len(s["pts"]))
    fig, axs = plt.subplots(1, 4, figsize=(15, 3.2))
    axs[0].plot(s["pts"][:, 0], s["pts"][:, 1], "k"); axs[0].set_aspect("equal"); axs[0].set_title(s["id"])
    for j, (t, unit) in enumerate([("depth", "mm"), ("speed", "mm/s"), ("tilt", "deg")]):
        ax = axs[j + 1]
        ax.plot(pos, s["pts"][:, c.C[t]], "k", lw=2, label="recorded")
        for name, p, st in curves:
            ax.plot(pos, p[:, TARGETS.index(t)], st, label=name)
        ax.set_title(f"{t} ({unit})"); ax.set_xlabel("mm along stroke")
    axs[1].legend(fontsize=7)
    fig.tight_layout(); fig.savefig(path, dpi=110); plt.close(fig)


# ------------------------------------------------------------------ main ----
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data", help="stroke_capture/data")
    ap.add_argument("--sim", default=None, help="simulated strokes JSON, added to training only")
    ap.add_argument("--sim-only", action="store_true", help="pipeline test: evaluate on simulated people")
    ap.add_argument("--epochs", type=int, default=120)
    ap.add_argument("--hidden", type=int, default=48)
    ap.add_argument("--lr", type=float, default=3e-3)
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--name", default="manner_lstm_v2")
    ap.add_argument("--out", default=None, help="run folder (default data/training/runs/<id>)")
    a = ap.parse_args()

    sim = c.load_strokes(a.sim)[0] if a.sim else []
    real = [] if a.sim_only else c.load_recorded(a.data)
    evalset = sim if a.sim_only else real
    extra = [] if a.sim_only else sim
    groups = sorted({group_of(s) for s in evalset})
    if len(groups) < 2:
        raise SystemExit("Need strokes from at least 2 sessions/people to test fairly.")
    kind = "simulated people (PIPELINE TEST ONLY)" if a.sim_only else "real sessions/people"
    print(f"{len(evalset)} strokes from {len(groups)} {kind}; +{len(extra)} simulated strokes in training")

    folds = []
    for g in groups:
        test = [s for s in evalset if group_of(s) == g]
        train = [s for s in evalset if group_of(s) != g] + extra
        prof = fit_profile(train); k = fit_powerlaw(train)
        res = {"held_out": g, "n_test": len(test), "n_train": len(train),
               "profile": score([predict_profile(prof, s) for s in test], test),
               "power_law": score([predict_powerlaw(k, prof, s) for s in test], test), "lstm": []}
        for seed in range(a.seeds):
            m, ym, ys, _ = train_model(train, a.epochs, a.hidden, a.lr, seed)
            res["lstm"].append(score(predict(m, ym, ys, test), test))
        folds.append(res)
        l = res["lstm"]
        print(f"  held out {g:22s} n={len(test):3d}  speed MAE: profile {res['profile']['speed']:.0f}"
              f" | power law {res['power_law']['speed']:.0f} | LSTM {np.mean([x['speed'] for x in l]):.0f} mm/s")

    def agg(key):
        vals = [f[key] for f in folds] if key != "lstm" else [x for f in folds for x in f["lstm"]]
        return {m: (float(np.nanmean([v[m] for v in vals])), float(np.nanstd([v[m] for v in vals])))
                for m in ["depth", "speed", "tilt", "lean_dir_deg"]}
    summary = {k: agg(k) for k in ["profile", "power_law", "lstm"]}
    units = {"depth": "mm", "speed": "mm/s", "tilt": "deg", "lean_dir_deg": "deg"}
    print("\nMean absolute error on held-out people/sessions (lower = better; LSTM = mean +/- spread)")
    print(f"{'':14s}{'profile':>12s}{'power law':>12s}{'LSTM':>18s}")
    for m in units:
        print(f"{m + ' (' + units[m] + ')':14s}{summary['profile'][m][0]:12.2f}{summary['power_law'][m][0]:12.2f}"
              f"{summary['lstm'][m][0]:12.2f} +/- {summary['lstm'][m][1]:.2f}")

    # final model on everything, for predict.py
    allt = evalset + extra
    model, ym, ys, curve = train_model(allt, a.epochs, a.hidden, a.lr, 0, log_every=10)
    run_id = dt.datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + a.name
    out = a.out or os.path.join(a.data, "training", "runs", run_id)
    os.makedirs(out, exist_ok=True)
    torch.save({"state_dict": model.state_dict(), "y_mean": ym, "y_std": ys, "hidden": a.hidden,
                "targets": TARGETS, "step_mm": c.STEP_MM, "powerlaw_k": fit_powerlaw(allt),
                "profile": fit_profile(allt).tolist()}, os.path.join(out, "model.pt"))
    # figure: first stroke of the first fold, model trained without it
    g0 = groups[0]
    test0 = [s for s in evalset if group_of(s) == g0]; train0 = [s for s in allt if group_of(s) != g0]
    m0, ym0, ys0, _ = train_model(train0, a.epochs, a.hidden, a.lr, 0)
    s0 = max(test0, key=lambda s: len(s["pts"]))
    prof0, k0 = fit_profile(train0), fit_powerlaw(train0)
    plot_stroke(os.path.join(out, "eval.png"), s0,
                [("LSTM", predict(m0, ym0, ys0, [s0])[0], "C3-"), ("profile", predict_profile(prof0, s0), "C0--"),
                 ("power law", predict_powerlaw(k0, prof0, s0), "C2:")])
    run = {"name": a.name, "date": dt.date.today().isoformat(),
           "model": f"BiLSTM 2x{a.hidden}; input shape only (direction, turning, position, length); "
                    f"targets {TARGETS}; one point every {c.STEP_MM} mm",
           "dataset": f"{len(evalset)} {'simulated' if a.sim_only else 'recorded'} strokes, {len(groups)} groups;"
                      f" +{len(extra)} simulated in training",
           "notes": ("PIPELINE TEST on simulated strokes, not evidence. " if a.sim_only else "") +
                    "Leave-one-person/session-out, baselines: position profile and two-thirds power law.",
           "metrics": {**curve, "summary": summary, "folds": folds}}
    json.dump(run, open(os.path.join(out, "run.json"), "w"), indent=1)
    print(f"\nWrote {out}")


if __name__ == "__main__":
    main()
