#!/usr/bin/env python3
"""
sim_experiment.py - step 4 of the AI plan: do SIMULATED strokes help the manner model?

Simulated strokes (pipeline/simulate.py: textbook rules of hand movement) cost nothing,
but they are not a real hand. So we only accept them if they measurably help on REAL
drawings the model never saw. Three ways of training, same model and same budget:

    real        real strokes only (what we do now)
    mixed       real + simulated strokes shuffled together
    pretrain    first learn from simulated strokes, then fine-tune on real strokes

Test: 5-fold cross-validation by session; the test strokes are ALWAYS real and from
sessions not used for training. Baseline: the "profile" rule (average manner at each
position along a stroke). Skill = 1 - error_model / error_profile (> 0 = beats the rule).

    python ai/sim_experiment.py --data data          -> ai/results/sim_experiment.json (+ .png)
"""
import argparse
import json
import os
import sys
import time

import numpy as np
import torch
import torch.nn as nn

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "pipeline"))
import common as c          # noqa: E402
import simulate as SIM      # noqa: E402
import train as T           # noqa: E402

TG = ["depth", "speed", "tilt"]


def fit(strokes, epochs, seed, model=None, ym=None, ys=None, lr=3e-3):
    """Bo's train.py training loop (length-bucketed batches, <=256-point windows), but able to
    start from an existing model (fine-tuning) and keep the target scaling it was given."""
    torch.manual_seed(seed); rng = np.random.default_rng(seed)
    if ym is None:
        allY = np.concatenate([s["pts"][:, T.TI] for s in strokes]); ym, ys = allY.mean(0), allY.std(0) + 1e-6
    model = model or T.MannerLSTM(48)
    opt = torch.optim.Adam(model.parameters(), lr=lr, weight_decay=1e-4)
    feats = [c.shape_features(s["pts"]) for s in strokes]; lens = np.array([len(s["pts"]) for s in strokes])
    for _ in range(epochs):
        model.train()
        order = np.argsort(np.minimum(lens, T.MAX_TRAIN_PTS) + rng.uniform(0, 8, len(lens)))
        batches = [order[b:b + 16] for b in range(0, len(order), 16)]
        for bi in rng.permutation(len(batches)):
            X, Y, M, L, _ = T.batchify([T.crop(strokes[i], feats[i], rng) for i in batches[bi]], ym, ys)
            opt.zero_grad()
            loss = (((model(X, L) - Y) ** 2).mean(-1) * M).sum() / M.sum()
            loss.backward(); nn.utils.clip_grad_norm_(model.parameters(), 1.0); opt.step()
    return model, ym, ys


def folds_by_session(strokes, k):
    sizes = {}
    for s in strokes:
        sizes[s["session"]] = sizes.get(s["session"], 0) + 1
    F = [[] for _ in range(k)]; load = [0] * k
    for sid, n in sorted(sizes.items(), key=lambda t: -t[1]):        # balanced, largest first
        j = int(np.argmin(load)); F[j].append(sid); load[j] += n
    return F


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data")
    ap.add_argument("--folds", type=int, default=5)
    ap.add_argument("--epochs", type=int, default=30, help="epochs on real strokes (all conditions)")
    ap.add_argument("--sim-epochs", type=int, default=15, help="pre-training epochs on simulated strokes")
    ap.add_argument("--sim-people", type=int, default=8)
    ap.add_argument("--sim-strokes", type=int, default=80)
    a = ap.parse_args()
    t0 = time.time()
    real = c.load_recorded(a.data)
    sim = SIM.simulate(a.sim_people, a.sim_strokes, seed=0)
    print(f"{len(real)} real strokes, {len(sim)} simulated strokes ({a.sim_people} synthetic people)")
    res = {k: [] for k in ("profile", "real", "mixed", "pretrain")}
    for fi, test_s in enumerate(folds_by_session(real, a.folds)):
        test = [s for s in real if s["session"] in test_s]; train = [s for s in real if s["session"] not in test_s]
        prof = T.fit_profile(train)
        res["profile"].append(T.score([T.predict_profile(prof, s) for s in test], test))
        m, ym, ys = fit(train, a.epochs, 0)
        res["real"].append(T.score(T.predict(m, ym, ys, test), test))
        m, ym, ys = fit(train + sim, a.epochs, 0)
        res["mixed"].append(T.score(T.predict(m, ym, ys, test), test))
        allY = np.concatenate([s["pts"][:, T.TI] for s in train]); ym, ys = allY.mean(0), allY.std(0) + 1e-6
        m, _, _ = fit(sim, a.sim_epochs, 0, ym=ym, ys=ys)                     # pre-train (real scaling)
        m, _, _ = fit(train, a.epochs, 0, model=m, ym=ym, ys=ys, lr=1.5e-3)   # fine-tune on real
        res["pretrain"].append(T.score(T.predict(m, ym, ys, test), test))
        print(f"fold {fi + 1}/{a.folds}  test {len(test)} strokes  speed MAE: profile {res['profile'][-1]['speed']:.0f}"
              f" | real {res['real'][-1]['speed']:.0f} | mixed {res['mixed'][-1]['speed']:.0f}"
              f" | pretrain {res['pretrain'][-1]['speed']:.0f}   ({(time.time() - t0) / 60:.0f} min)")
    summ = {}
    for k in ("real", "mixed", "pretrain"):
        sk = {t: [1 - r[t] / p[t] for r, p in zip(res[k], res["profile"])] for t in TG}
        summ[k] = {"mae": {t: float(np.mean([r[t] for r in res[k]])) for t in TG},
                   "skill": {t: float(np.mean(v)) for t, v in sk.items()},
                   "skill_folds": {t: [round(x, 4) for x in v] for t, v in sk.items()}}
        summ[k]["score"] = float(np.mean([summ[k]["skill"][t] for t in TG]))
    summ["profile"] = {"mae": {t: float(np.mean([r[t] for r in res["profile"]])) for t in TG}}
    print("\nError on unseen REAL sessions (MAE) and skill vs the profile rule")
    print(f"{'':10s}" + "".join(f"{t:>16s}" for t in TG) + f"{'score':>10s}")
    print(f"{'profile':10s}" + "".join(f"{summ['profile']['mae'][t]:16.2f}" for t in TG))
    for k in ("real", "mixed", "pretrain"):
        print(f"{k:10s}" + "".join(f"{summ[k]['mae'][t]:9.2f} ({100 * summ[k]['skill'][t]:+4.0f}%)" for t in TG)
              + f"{100 * summ[k]['score']:+9.1f}%")
    out = os.path.join(HERE, "results"); os.makedirs(out, exist_ok=True)
    json.dump({"config": vars(a), "n_real": len(real), "n_sim": len(sim), "summary": summ,
               "minutes": round((time.time() - t0) / 60, 1)}, open(os.path.join(out, "sim_experiment.json"), "w"), indent=1)
    print("wrote", os.path.join(out, "sim_experiment.json"))


if __name__ == "__main__":
    main()
