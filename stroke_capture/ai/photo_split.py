#!/usr/bin/env python3
"""
photo_split.py - train and test the order model on the strokes a PHOTO gives, not on whole recorded strokes.

Why: order_model.py learned from whole recorded strokes, but in the pipeline it receives the
pieces that photo_to_strokes.py traces from a photo. Tracing splits lines wherever they touch
or cross, so a curl's "start where it bends most" can sit at the wrong end of a piece. On one
unseen drawing the direction fell to 7 of 18 right (the rule: 11).

Fix 1 (same input in training as in use): every recorded drawing is rendered to an image and
traced exactly like a photo. Each traced piece is matched back to the recorded pen path under
it, which tells us WHEN the pen drew it (its true place in the order) and WHICH WAY (its true
direction). The order model is then trained on those pieces.

Fix 2 (fewer, longer pieces): photo_to_strokes.py --join joins pieces that meet end to end and
run on smoothly, as one pen stroke would.

Test: leave one drawing out, scored on the PIECES of the held-out drawing, for every combination:
    tracing    split (as before)  |  joined
    order by   rule | nearest | model trained on whole strokes | model trained on pieces

    python ai/photo_split.py --data data      -> ai/results/photo_split_eval.json
                                                ai/models/order_model_photo.json (trained on joined pieces)
"""
import argparse
import json
import os
import sys

import numpy as np
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "pipeline"))
sys.path.insert(0, HERE)
import common as c               # noqa: E402
import photo_to_strokes as P     # noqa: E402
import order_model as OM         # noqa: E402

MATCH_MM = 3.0


def split_drawing(recorded, join):
    """Recorded strokes of one drawing (true order) -> traced pieces as OM.Stroke, sorted into
    the TRUE order and turned to the TRUE direction. Also returns how many pieces were dropped."""
    img, extent = c.render(recorded)
    found, _, _ = P.photo_to_strokes(img.astype(float) / 255, extent, join=join)
    # every recorded point gets a "pen time": stroke number + fraction along the stroke
    xy = np.concatenate([s["pts"][:, :2] for s in recorded])
    tm = np.concatenate([k + np.linspace(0, 1, len(s["pts"]), endpoint=False) for k, s in enumerate(recorded)])
    tree = cKDTree(xy)
    pieces, dropped = [], 0
    for f in found:
        p = f["pts"][:, :2]
        d, idx = tree.query(p)
        ok = d < MATCH_MM
        if ok.mean() < 0.6 or ok.sum() < 3:
            dropped += 1
            continue
        t = tm[idx[ok]]
        pos = np.arange(len(p))[ok]
        forward = np.corrcoef(pos, t)[0, 1] >= 0 if t.std() > 0 else True
        q = p if forward else p[::-1]
        pieces.append((float(t.min()), OM.Stroke(q)))
    pieces.sort(key=lambda kv: kv[0])
    return [s for _, s in pieces], dropped


def evaluate(strokes, model=None, how=None):
    if how == "rule":
        pred, nxt = OM.rule_order(strokes), OM.rule_next_right(strokes)
    elif how == "nearest":
        pred, nxt = OM.nearest_order(strokes), OM.nearest_next_right(strokes)
    else:
        pred, nxt = model.decode(strokes), model.next_right(strokes)
    return {**OM.evaluate(pred, len(strokes)), "next_right": nxt}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data")
    ap.add_argument("--out", default=os.path.join(HERE, "results", "photo_split_eval.json"))
    a = ap.parse_args()
    by = {}
    for s in c.load_recorded(a.data):
        by.setdefault(s["session"], []).append(s)
    rec = {sid: sorted(ss, key=lambda s: s["order"]) for sid, ss in sorted(by.items()) if len(ss) >= 4}
    whole = {sid: [OM.Stroke(s["pts"][:, :2]) for s in ss] for sid, ss in rec.items()}
    split, info = {"split": {}, "joined": {}}, {}
    for sid, ss in rec.items():
        for mode in ("split", "joined"):
            split[mode][sid], drop = split_drawing(ss, join=(mode == "joined"))
            info.setdefault(sid, {"recorded": len(ss)})[mode] = len(split[mode][sid])
            info[sid][mode + "_unmatched"] = drop
        print(f"{sid}: {len(ss)} recorded strokes -> {info[sid]['split']} pieces traced, {info[sid]['joined']} after joining")
    n_rec = sum(v["recorded"] for v in info.values())
    print(f"\ntotal: {n_rec} recorded strokes -> {sum(v['split'] for v in info.values())} pieces, "
          f"{sum(v['joined'] for v in info.values())} after joining\n")

    conds = ["rule", "nearest", "model_whole", "model_pieces"]
    res = {mode: {k: [] for k in conds} for mode in split}
    weights = {mode: [] for mode in split}
    for sid in rec:
        m_whole = OM.OrderModel(); m_whole.fit([v for k, v in whole.items() if k != sid])
        for mode, D in split.items():
            S = D[sid]
            if len(S) < 2:
                continue
            m_p = OM.OrderModel(); m_p.fit([v for k, v in D.items() if k != sid and len(v) >= 2])
            res[mode]["rule"].append(evaluate(S, how="rule"))
            res[mode]["nearest"].append(evaluate(S, how="nearest"))
            res[mode]["model_whole"].append(evaluate(S, m_whole))
            res[mode]["model_pieces"].append(evaluate(S, m_p))
            weights[mode].append(len(S))
        print(f"  held out {sid}: " + " | ".join(
            f"{mode} dir rule {100 * res[mode]['rule'][-1]['direction_right']:.0f}% "
            f"whole {100 * res[mode]['model_whole'][-1]['direction_right']:.0f}% "
            f"pieces {100 * res[mode]['model_pieces'][-1]['direction_right']:.0f}%" for mode in split))
    summ = {mode: {k: {q: float(np.average([r[q] for r in res[mode][k]], weights=weights[mode]))
                       for q in ("direction_right", "next_right", "order_tau")} for k in conds} for mode in split}
    print("\nscored on the traced pieces of unseen drawings (weighted by pieces)")
    print(f"{'':8s} {'order by':14s} {'direction':>10s} {'next':>8s} {'tau':>7s}")
    for mode in split:
        for k in conds:
            r = summ[mode][k]
            print(f"{mode:8s} {k:14s} {100 * r['direction_right']:9.1f}% {100 * r['next_right']:7.1f}% {r['order_tau']:+7.2f}")
    final = OM.OrderModel(); final.fit([v for v in split["joined"].values() if len(v) >= 2])
    os.makedirs(os.path.join(HERE, "models"), exist_ok=True)
    final.save(os.path.join(HERE, "models", "order_model_photo.json"),
               {"trained_on": f"joined photo pieces of {len(rec)} recorded drawings", "eval": summ["joined"]})
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    json.dump({"pieces": info, "summary": summ, "weights": dict(zip(OM.FEATURES, final.w.round(3).tolist()))},
              open(a.out, "w"), indent=1)
    print("\nwrote", a.out, "and ai/models/order_model_photo.json")


if __name__ == "__main__":
    main()
