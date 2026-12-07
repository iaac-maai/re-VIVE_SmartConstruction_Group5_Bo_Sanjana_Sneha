#!/usr/bin/env python3
"""experiment.py - train AND validate the "path -> manner" model so runs can be compared.

Uses the dataset and model from train_lstm.py (team model v1) and adds a fair test:

  Cross-validation by session.  The sessions are split into K groups ("folds").  Each fold
  is held out once: the model trains on the other sessions and is scored on the held-out
  ones, which it has never seen.  Every stroke is therefore tested exactly once, by a model
  that did not train on its session.  (Splitting by stroke would cheat: strokes from one
  session look alike.)

  Early stopping.  Inside the training sessions one session is kept aside for validation;
  training stops when it stops improving, and the best epoch is kept (no overfitting).

  Score.  Against the non-AI baseline "every stroke is drawn the average way":
      skill = 1 - error_model / error_baseline      (per target, averaged)
      > 0   the model beats the baseline   (+20% = 20% smaller error)
      = 0   no better than the average
      < 0   worse than the average
  The headline score is the mean skill over depth, speed and tilt.

Each run is saved to data/training/runs/<run_id>/ (run.json, model.pt) and shows up on the
site's Training page with a leaderboard, the per-fold results and predicted-vs-real examples.

Usage (from stroke_capture/):
    python experiment.py                                 # defaults, ~5 min on a laptop
    python experiment.py --name bigger --hidden 128 --notes "wider LSTM"
    python experiment.py --folds 3 --max-epochs 60       # quick check
    python experiment.py --name lstm_v2 --features shape # v2 inputs: + curvature, position, length
    python experiment.py --name lstm_v3 --depth session  # v3: depth relative to each session
Change one thing at a time and compare the score on the site.
"""
import argparse
import datetime as dt
import json
import os
import time

import numpy as np
import torch
import torch.nn as nn

from train_lstm import TARGETS, PathToManner, build_dataset, mae_per_target, rotate_batch

HERE = os.path.dirname(os.path.abspath(__file__))
HEADLINE = ["depth_mm", "speed_mm_s", "tilt_deg"]
FEATURES = {
    "path": ["dx", "dy"],                                              # model v1: just the steps
    "shape": ["dx", "dy", "turn", "pos", "log_len"],                   # v2: + what an eye sees
}


def add_features(X, kind):
    """Input channels. All extras are visible in a photo and do not change when the stroke
    is rotated, so the rotation augmentation stays valid.
      turn     signed turning angle at each point (curvature: tight curl vs straight line)
      pos      position along the stroke, 0 at the start, 1 at the end
      log_len  log of the stroke's total length (small flick vs long sweep), same for all points"""
    if kind == "path":
        return X
    n, k, _ = X.shape
    ang = np.arctan2(X[..., 1], X[..., 0])
    turn = np.zeros((n, k), np.float32)
    turn[:, 2:] = (np.diff(ang[:, 1:], axis=1) + np.pi) % (2 * np.pi) - np.pi   # skip the 0 first step
    turn = np.clip(turn, -1.5, 1.5)
    pos = np.broadcast_to(np.linspace(0, 1, k, dtype=np.float32), (n, k))
    length = np.linalg.norm(X, axis=2).sum(1, keepdims=True)
    log_len = np.broadcast_to(np.log(length + 1.0).astype(np.float32), (n, k))
    return np.concatenate([X, turn[..., None], pos[..., None], log_len[..., None]], 2).astype(np.float32)


def rotate_xy(x, rng):
    """rotate_batch from train_lstm on the dx, dy channels; extra channels are unchanged."""
    return torch.cat([rotate_batch(x[..., :2], rng), x[..., 2:]], -1) if x.shape[-1] > 2 else rotate_batch(x, rng)


def make_folds(sess, k):
    """Group sessions into k folds with similar stroke counts (largest first)."""
    names, counts = np.unique(sess, return_counts=True)
    folds, sizes = [[] for _ in range(k)], [0] * k
    for i in np.argsort(-counts):
        j = int(np.argmin(sizes))
        folds[j].append(names[i]); sizes[j] += counts[i]
    return [sorted(f) for f in folds if f]


def train_one(X, Y, tr, va, a, rng, log=None):
    """Train on rows tr, early-stop on rows va. Returns (model, x_std, y_mean, y_std, history)."""
    c = X.shape[2]
    xs = X[tr].reshape(-1, c).std(0) + 1e-6
    xm = X[tr].reshape(-1, c).mean(0); xm[:2] = 0          # steps keep their sign, extras are centred
    ym, ys = Y[tr].reshape(-1, Y.shape[2]).mean(0), Y[tr].reshape(-1, Y.shape[2]).std(0) + 1e-6
    Xt, Yt = torch.tensor((X - xm) / xs), torch.tensor((Y - ym) / ys)
    model = PathToManner(n_in=c, hidden=a.hidden, layers=a.layers, dropout=a.dropout)
    opt = torch.optim.Adam(model.parameters(), lr=a.lr, weight_decay=a.weight_decay)
    loss_fn = nn.MSELoss()
    best, best_state, best_ep, hist = float("inf"), None, 0, {"epoch": [], "train_loss": [], "val_loss": []}
    for ep in range(1, a.max_epochs + 1):
        model.train()
        perm = rng.permutation(tr)
        for b in range(0, len(perm), a.batch):
            idx = perm[b:b + a.batch]
            xb = rotate_xy(Xt[idx], rng) if a.augment else Xt[idx]
            opt.zero_grad(); loss = loss_fn(model(xb), Yt[idx]); loss.backward(); opt.step()
        if ep % a.eval_every == 0 or ep == 1:
            model.eval()
            with torch.no_grad():
                trl, val = float(loss_fn(model(Xt[tr]), Yt[tr])), float(loss_fn(model(Xt[va]), Yt[va]))
            hist["epoch"].append(ep); hist["train_loss"].append(round(trl, 4)); hist["val_loss"].append(round(val, 4))
            if val < best:
                best, best_ep = val, ep
                best_state = {k: v.clone() for k, v in model.state_dict().items()}
            elif ep - best_ep >= a.patience:
                break
    model.load_state_dict(best_state)
    model.eval()
    if log:
        log(f"best epoch {best_ep} (stopped at {hist['epoch'][-1]}), val loss {best:.3f}")
    return model, (xm, xs), ym, ys, hist, best_ep


def predict(model, X, xs, ym, ys, rows):
    xm, xsd = xs
    with torch.no_grad():
        return model(torch.tensor((X[rows] - xm) / xsd)).numpy() * ys + ym


def skill(m, b):
    return {t: round(1 - m[t] / b[t], 4) if b[t] > 0 else 0.0 for t in m}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", default=os.path.join(HERE, "data"))
    ap.add_argument("--name", default="lstm_cv", help="short run name shown on the site")
    ap.add_argument("--notes", default="", help="what you changed in this run")
    ap.add_argument("--folds", type=int, default=5)
    ap.add_argument("--features", default="path", choices=sorted(FEATURES),
                    help="input channels: path = v1 (dx, dy); shape = + curvature, position, length")
    ap.add_argument("--depth", default="absolute", choices=["absolute", "session"],
                    help="session = depth relative to that session's median contact depth (removes the "
                         "board-calibration offset, keeps where the hand presses harder or lighter)")
    ap.add_argument("--hidden", type=int, default=64)
    ap.add_argument("--layers", type=int, default=2)
    ap.add_argument("--dropout", type=float, default=0.2)
    ap.add_argument("--lr", type=float, default=3e-3)
    ap.add_argument("--weight-decay", type=float, default=1e-4)
    ap.add_argument("--batch", type=int, default=64)
    ap.add_argument("--max-epochs", type=int, default=200)
    ap.add_argument("--patience", type=int, default=40, help="stop after this many epochs without improvement")
    ap.add_argument("--eval-every", type=int, default=5)
    ap.add_argument("--no-augment", dest="augment", action="store_false", help="turn off random rotation")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    torch.manual_seed(a.seed); rng = np.random.default_rng(a.seed)
    torch.set_num_threads(max(1, os.cpu_count() or 1))
    t0 = time.time()

    X, Y, ids, sess = build_dataset(a.data)
    P = X                                                   # raw steps, for the example drawings
    if a.depth == "session":
        Y = Y.copy()
        for sid in set(sess):
            Y[sess == sid, :, 0] -= np.median(Y[sess == sid, :, 0])
    X = add_features(X, a.features)
    sessions = sorted(set(sess))
    folds = make_folds(sess, min(a.folds, len(sessions)))
    if len(folds) < 2:
        raise SystemExit("Need at least two ok sessions.")
    print(f"Dataset: {len(X)} strokes from {len(sessions)} sessions, {len(folds)} folds")

    pred_all, base_all, fold_res = np.zeros_like(Y), np.zeros_like(Y), []
    for k, test_s in enumerate(folds):
        te = np.isin(sess, test_s)
        train_s = [s for s in sessions if s not in test_s]
        val_s = train_s[int(rng.integers(len(train_s)))] if len(train_s) > 1 else None
        va = np.where(sess == val_s)[0] if val_s else np.where(~te)[0]
        tr = np.where(~te & (sess != val_s))[0] if val_s else np.where(~te)[0]
        print(f"\nfold {k + 1}/{len(folds)}: test {', '.join(test_s)} ({te.sum()} strokes), "
              f"validation {val_s}, train {len(tr)}")
        model, xs, ym, ys, _, best_ep = train_one(X, Y, tr, va, a, rng, log=lambda s: print("  " + s))
        tei = np.where(te)[0]
        pred_all[tei] = predict(model, X, xs, ym, ys, tei)
        base_all[tei] = Y[np.where(~te)[0]].mean(0)          # baseline from this fold's training data
        mm, mb = mae_per_target(pred_all[tei], Y[tei]), mae_per_target(base_all[tei], Y[tei])
        sk = skill(mm, mb)
        fold_res.append({"test_sessions": test_s, "strokes": int(te.sum()), "best_epoch": best_ep,
                         "mae_model": mm, "mae_baseline": mb, "skill": sk})
        print("  skill " + "  ".join(f"{t} {sk[t]:+.0%}" for t in HEADLINE))

    m_model, m_base = mae_per_target(pred_all, Y), mae_per_target(base_all, Y)
    sk = skill(m_model, m_base)
    score = float(np.mean([sk[t] for t in HEADLINE]))
    spread = {t: round(float(np.std([f["skill"][t] for f in fold_res])), 4) for t in TARGETS}
    print("\nCross-validated error on unseen sessions (lower is better)")
    print(f"{'target':14s} {'baseline':>10s} {'model':>10s} {'skill':>8s}")
    for t in TARGETS:
        print(f"{t:14s} {m_base[t]:10.2f} {m_model[t]:10.2f} {sk[t]:+8.0%}")
    print(f"\nSCORE (mean skill on depth, speed, tilt): {score:+.1%}   (>0 = beats the baseline)")

    # final model on all sessions (one kept for early stopping) -> model.pt + loss curve
    val_s = sessions[int(rng.integers(len(sessions)))]
    va, tr = np.where(sess == val_s)[0], np.where(sess != val_s)[0]
    print(f"\nfinal model: train {len(tr)}, validation {val_s}")
    model, xs, ym, ys, hist, best_ep = train_one(X, Y, tr, va, a, rng, log=lambda s: print("  " + s))

    # a few held-out examples for the site: real vs predicted vs baseline along the stroke
    examples, picked = [], set()
    order = rng.permutation(len(X))
    for i in order:
        if sess[i] in picked or len(examples) >= 6:
            continue
        picked.add(sess[i])
        path = np.cumsum(P[i], 0)
        ex = {"stroke_id": str(ids[i]), "session": str(sess[i]), "path": np.round(path, 1).tolist()}
        for j, t in enumerate(HEADLINE):
            ex[t] = {"real": np.round(Y[i, :, j], 2).tolist(), "model": np.round(pred_all[i, :, j], 2).tolist(),
                     "baseline": np.round(base_all[i, :, j], 2).tolist()}
        examples.append(ex)

    run_id = dt.datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + a.name
    out = os.path.join(a.data, "training", "runs", run_id)
    os.makedirs(out, exist_ok=True)
    torch.save({"state_dict": model.state_dict(), "x_mean": xs[0], "x_std": xs[1], "features": FEATURES[a.features],
                "y_mean": ym, "y_std": ys, "targets": TARGETS,
                "hidden": a.hidden, "layers": a.layers, "n_pts": X.shape[1]}, os.path.join(out, "model.pt"))
    cfg = {k: v for k, v in vars(a).items() if k != "data"}
    run = {"name": a.name, "date": dt.date.today().isoformat(),
           "model": f"BiLSTM {a.layers}x{a.hidden}, [{', '.join(FEATURES[a.features])}] -> manner"
                    + (" (depth relative to session)" if a.depth == "session" else ""),
           "dataset": f"{len(X)} strokes, {len(sessions)} sessions",
           "notes": a.notes or "cross-validated by session, early stopping",
           "validation": f"{len(folds)}-fold cross-validation by session",
           "score": round(score, 4), "config": cfg, "minutes": round((time.time() - t0) / 60, 1),
           "metrics": {**hist, "test_mae_model": m_model, "test_mae_baseline": m_base,
                       "skill": sk, "skill_spread": spread, "folds": fold_res},
           "examples": examples}
    json.dump(run, open(os.path.join(out, "run.json"), "w"), indent=1)
    print(f"\nWrote {out}  ({run['minutes']} min)")


if __name__ == "__main__":
    main()
