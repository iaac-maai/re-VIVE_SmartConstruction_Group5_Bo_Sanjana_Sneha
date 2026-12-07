#!/usr/bin/env python3
"""
order_model.py - step 2 of the AI plan: learn the ORDER and DIRECTION of strokes.

A photo shows the lines but not which one was drawn first, nor which end the pen started
from. The photo step (pipeline/photo_to_strokes.py) used a fixed rule: "top-left first,
each stroke starts at its upper/left end" (right ~6 times in 10). Our recordings contain
the TRUE order and direction of every stroke, so this decision can be learned.

The model ("next-stroke policy")
  The pen is somewhere. Every stroke not drawn yet is a candidate, in both directions.
  Each candidate gets a score from features a photo also shows:
     jump      how far the pen must travel to its start (log mm), and which way (up/down, left/right)
     contact   is it next to the stroke just drawn? (fills and hatching continue side by side)
     course    which way the stroke runs (up/down, left/right), does it start at its
               centre or outside (spirals), where does it bend
     place     how high / how far left it starts on the sheet
     size      its length
  score = w . features ; P(candidate) = softmax(scores). The weights w are learned from the
  recorded drawing order (maximum likelihood, the same as a 1-layer neural net / conditional
  logit). Decoding: start with the pen above the top-left of the drawing, repeatedly take the
  most likely candidate, move the pen to its end.

Fair test: leave one session out (the model never saw that drawing), against two rules:
     rule        Bo's rule: rows top to bottom, then left to right; start at the upper/left end
     nearest     always draw the closest remaining stroke next, from its nearest end
Metrics: direction right (%), next stroke right (% of steps, given the true previous stroke),
order agreement (Kendall tau, 1 = identical order).

    python ai/order_model.py --data data            -> ai/models/order_model.json + ai/results/order_eval.json
Used by the pipeline:   python pipeline/photo_to_strokes.py ... --order-model ai/models/order_model.json
"""
import argparse
import json
import math
import os
import sys

import numpy as np
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "pipeline"))
import common as c  # noqa: E402

FEATURES = ["jump_log", "jump_up", "jump_right", "touches_prev", "gap_prev_log",
            "runs_up", "runs_right", "starts_inside", "bend_at_start", "start_height", "start_left", "length_log"]


# --------------------------------------------------------------- geometry ----
class Stroke:
    """Geometry of one stroke as a photo would give it: a polyline in mm (no time)."""
    def __init__(self, xy):
        self.xy = np.asarray(xy, float)[:, :2]
        seg = np.linalg.norm(np.diff(self.xy, axis=0), axis=1)
        self.L = float(max(seg.sum(), 1.0))
        self.tree = cKDTree(self.xy)
        self.cen = self.xy.mean(0)
        k = max(2, len(self.xy) // 6)
        self.bend = (self._turn(self.xy[:k + 1]), self._turn(self.xy[-k - 1:]))   # bending near each end

    @staticmethod
    def _turn(p):
        d = np.diff(p, axis=0)
        a = np.arctan2(d[:, 1], d[:, 0])
        return float(np.abs(np.angle(np.exp(1j * np.diff(a)))).sum()) if len(a) > 1 else 0.0

    def ends(self, rev):
        return (self.xy[-1], self.xy[0]) if rev else (self.xy[0], self.xy[-1])


def features(st, rev, pen, prev, box):
    """Feature vector for drawing stroke `st` next (reversed if rev) with the pen at `pen`,
    after stroke `prev` (None at the start). box = (x0, x1, y0, y1) of the whole drawing."""
    a, b = st.ends(rev)
    S = max(box[1] - box[0], box[3] - box[2], 1.0)
    j = a - pen
    if prev is not None:
        gap = float(prev.tree.query(st.xy, k=1)[0].min())        # closest approach to the previous stroke
    else:
        gap = S
    ba, bb = (st.bend[1], st.bend[0]) if rev else st.bend
    return np.array([
        math.log1p(np.hypot(*j) / 5.0),
        j[1] / S, j[0] / S,
        1.0 if gap < 6.0 else 0.0,
        math.log1p(gap / 5.0),
        (b[1] - a[1]) / st.L, (b[0] - a[0]) / st.L,
        (np.hypot(*(b - st.cen)) - np.hypot(*(a - st.cen))) / st.L,
        (ba - bb) / math.pi,
        (box[3] - a[1]) / S, (a[0] - box[0]) / S,
        math.log(st.L / 100.0),
    ])


def box_of(strokes):
    allxy = np.concatenate([s.xy for s in strokes])
    return (allxy[:, 0].min(), allxy[:, 0].max(), allxy[:, 1].min(), allxy[:, 1].max())


def start_pen(box):
    return np.array([box[0], box[3] + 20.0])          # above the top-left corner of the drawing


def candidates(strokes, left, pen, prev, box):
    cand = [(i, r) for i in left for r in (False, True)]
    X = np.stack([features(strokes[i], r, pen, prev, box) for i, r in cand])
    return cand, X


def steps_of(drawings):
    """Training steps (candidate features, index of the true next stroke) for teacher forcing."""
    steps = []
    for strokes in drawings:
        box = box_of(strokes); pen = start_pen(box); prev = None
        left = list(range(len(strokes)))
        for i in range(len(strokes)):
            cand, X = candidates(strokes, left, pen, prev, box)
            steps.append((X, cand.index((i, False))))
            left.remove(i); prev = strokes[i]; pen = strokes[i].xy[-1]
    return steps


# ------------------------------------------------------------------- model ----
class OrderModel:
    def __init__(self, w=None, mu=None, sd=None):
        self.w = np.zeros(len(FEATURES)) if w is None else np.asarray(w, float)
        self.mu = np.zeros(len(FEATURES)) if mu is None else np.asarray(mu, float)
        self.sd = np.ones(len(FEATURES)) if sd is None else np.asarray(sd, float)

    def scores(self, X):
        return ((X - self.mu) / self.sd) @ self.w

    def fit(self, drawings, l2=1e-2, iters=400, lr=0.3, steps=None, weights=None):
        """drawings: list of [Stroke in TRUE order, with TRUE direction]. Teacher forcing:
        at every step the true next stroke (not reversed) must beat all other candidates.
        steps: precomputed steps_of(...) (optional, to reuse them across folds);
        weights: one weight per step (default 1), e.g. to balance two data sources."""
        steps = list(steps) if steps is not None else steps_of(drawings)
        wt = np.ones(len(steps)) if weights is None else np.asarray(weights, float)
        allX = np.concatenate([X for X, _ in steps])
        self.mu, self.sd = allX.mean(0), allX.std(0) + 1e-6
        # all candidates of all steps in one array; softmax per step via segment sums (same maths
        # as looping over the steps, much faster with thousands of steps)
        Z = (allX - self.mu) / self.sd
        cnt = np.array([len(X) for X, _ in steps]); start = np.concatenate([[0], np.cumsum(cnt)[:-1]])
        yi = start + np.array([y for _, y in steps])
        qrow = np.repeat(wt, cnt)
        Zy = (wt[:, None] * Z[yi]).sum(0)
        w = np.zeros(len(FEATURES))
        for it in range(iters):                                  # full-batch gradient ascent on log-likelihood
            s = Z @ w
            s = s - np.repeat(np.maximum.reduceat(s, start), cnt)
            e = np.exp(s); p = e / np.repeat(np.add.reduceat(e, start), cnt)
            g = -l2 * w + Zy - (qrow * p) @ Z
            w += lr * g / wt.sum()
        s = Z @ w; s = s - np.repeat(np.maximum.reduceat(s, start), cnt)
        e = np.exp(s); p = e / np.repeat(np.add.reduceat(e, start), cnt)
        ll = float((wt * np.log(p[yi] + 1e-12)).sum())
        self.w = w
        return ll / wt.sum()

    def decode(self, strokes):
        """Strokes without order/direction -> list of (index, reversed) in predicted order."""
        box = box_of(strokes); pen = start_pen(box); prev = None
        left = list(range(len(strokes))); out = []
        while left:
            cand, X = candidates(strokes, left, pen, prev, box)
            i, r = cand[int(np.argmax(self.scores(X)))]
            out.append((i, r)); left.remove(i); prev = strokes[i]; pen = strokes[i].ends(r)[1]
        return out

    def next_right(self, strokes):
        """Teacher-forced: given the true history, how often is the true next stroke ranked first?"""
        box = box_of(strokes); pen = start_pen(box); prev = None
        left = list(range(len(strokes))); hit = 0
        for i in range(len(strokes)):
            cand, X = candidates(strokes, left, pen, prev, box)
            hit += cand[int(np.argmax(self.scores(X)))][0] == i
            left.remove(i); prev = strokes[i]; pen = strokes[i].xy[-1]
        return hit / len(strokes)

    def save(self, path, info):
        json.dump({"features": FEATURES, "w": self.w.round(5).tolist(), "mu": self.mu.round(5).tolist(),
                   "sd": self.sd.round(5).tolist(), **info}, open(path, "w"), indent=1)

    @classmethod
    def load(cls, path):
        d = json.load(open(path))
        assert d["features"] == FEATURES, "order model was saved with other features"
        return cls(d["w"], d["mu"], d["sd"])


# --------------------------------------------------------------- baselines ----
def rule_order(strokes):
    """Bo's photo_to_strokes rule: start at the upper (or left) end; rows of 20 mm top to bottom, then left to right."""
    out = []
    for i, s in enumerate(strokes):
        a, b = s.xy[0], s.xy[-1]
        rev = bool((b[1] > a[1] + 5) or (abs(b[1] - a[1]) <= 5 and b[0] < a[0]))
        out.append((i, rev))
    return sorted(out, key=lambda ir: (-round(float(strokes[ir[0]].ends(ir[1])[0][1]) / 20), float(strokes[ir[0]].ends(ir[1])[0][0])))


def nearest_order(strokes):
    box = box_of(strokes); pen = start_pen(box); left = list(range(len(strokes))); out = []
    while left:
        best = min(((np.hypot(*(strokes[i].ends(r)[0] - pen)), i, r) for i in left for r in (False, True)))
        _, i, r = best; out.append((i, r)); left.remove(i); pen = strokes[i].ends(r)[1]
    return out


def kendall_tau(order):
    """order: true indices in predicted sequence. 1 = same order, 0 = unrelated, -1 = reversed."""
    o = np.asarray(order); n = len(o)
    if n < 2:
        return 1.0
    conc = sum(int(np.sum(o[k + 1:] > o[k])) for k in range(n))
    return 2.0 * conc / (n * (n - 1) / 2) - 1.0


def evaluate(pred, n):
    return {"direction_right": float(np.mean([not r for _, r in pred])),
            "order_tau": kendall_tau([i for i, _ in pred])}


def nearest_next_right(strokes):
    box = box_of(strokes); pen = start_pen(box); left = list(range(len(strokes))); hit = 0
    for i in range(len(strokes)):
        j = min(((np.hypot(*(strokes[k].ends(r)[0] - pen)), k) for k in left for r in (False, True)))[1]
        hit += j == i; left.remove(i); pen = strokes[i].xy[-1]
    return hit / len(strokes)


def rule_next_right(strokes):
    order = [i for i, _ in rule_order(strokes)]
    pos = {i: k for k, i in enumerate(order)}
    left = set(range(len(strokes))); hit = 0
    for i in range(len(strokes)):                    # the rule's next = first remaining stroke in its order
        nxt = min(left, key=lambda k: pos[k]); hit += nxt == i; left.discard(i)
    return hit / len(strokes)


# ------------------------------------------------------------ in the pipeline ----
def apply(strokes, model):
    """Pipeline strokes (dicts with "pts", e.g. from photo_to_strokes) -> new list in the
    model's order, each stroke flipped to the model's direction, "order" renumbered."""
    if not strokes:
        return strokes
    seq = model.decode([Stroke(s["pts"][:, :2]) for s in strokes])
    out = []
    for k, (i, rev) in enumerate(seq):
        s = dict(strokes[i])
        if rev:
            s["pts"] = s["pts"][::-1].copy()
            if "width_mm" in s:
                s["width_mm"] = list(s["width_mm"])[::-1]
        s["order"] = k
        out.append(s)
    return out


def fit_on(recorded):
    """OrderModel trained on recorded strokes (c.load_recorded output), grouped by session."""
    m = OrderModel(); m.fit(list(group(recorded).values())); return m


# --------------------------------------------------------------------- data ----
def group(recorded, min_strokes=4):
    by = {}
    for s in recorded:
        by.setdefault(s["session"], []).append(s)
    return {sid: [Stroke(s["pts"][:, :2]) for s in sorted(ss, key=lambda s: s["order"])]
            for sid, ss in sorted(by.items()) if len(ss) >= min_strokes}


def load_drawings(data_dir, min_strokes=4):
    by = {}
    for s in c.load_recorded(data_dir):
        by.setdefault(s["session"], []).append(s)
    out = {}
    for sid, ss in sorted(by.items()):
        ss = sorted(ss, key=lambda s: s["order"])
        if len(ss) >= min_strokes:
            out[sid] = [Stroke(s["pts"][:, :2]) for s in ss]
    return out


def ds_drawings(path, n_sketches, seed=0, min_strokes=4):
    """DifferSketching sketches (true drawing order and direction) as order-model drawings.
    path: the loader's cache (.pkl) or the unzipped dataset folder."""
    import external_differsketching as X
    strokes = X.load_cached(path) if path.endswith(".pkl") else X.load(path)[0]
    by = X.drawings(strokes, min_strokes)
    keys = sorted(by)
    if n_sketches and len(keys) > n_sketches:
        keys = sorted(np.random.default_rng(seed).choice(keys, n_sketches, replace=False).tolist())
    return {k: [Stroke(s["pts"][:, :2]) for s in by[k]] for k in keys}


def compare_differsketching(D, DS, out_json):
    """Leave one recorded drawing out; train on recordings only / DifferSketching only / both;
    always test on the held-out RECORDED drawing with the usual metrics."""
    print(f"DifferSketching: {sum(len(v) for v in DS.values())} strokes in {len(DS)} sketches")
    ds_steps = steps_of(list(DS.values()))
    rec_steps = {k: steps_of([v]) for k, v in D.items()}
    ds_model = OrderModel(); ds_model.fit(None, steps=ds_steps)
    conds = ("rule", "nearest", "recordings", "differsketching", "both", "both_balanced")
    rows = []
    for sid, S in D.items():
        rs = [st for k, v in rec_steps.items() if k != sid for st in v]
        m_rec = OrderModel(); m_rec.fit(None, steps=rs)
        m_both = OrderModel(); m_both.fit(None, steps=ds_steps + rs)
        m_bal = OrderModel()                       # recorded steps and DifferSketching steps weigh the same in total
        m_bal.fit(None, steps=ds_steps + rs,
                  weights=[1.0] * len(ds_steps) + [len(ds_steps) / max(len(rs), 1)] * len(rs))
        r = {"session": sid, "n": len(S),
             "rule": {**evaluate(rule_order(S), len(S)), "next_right": rule_next_right(S)},
             "nearest": {**evaluate(nearest_order(S), len(S)), "next_right": nearest_next_right(S)}}
        for name, m in (("recordings", m_rec), ("differsketching", ds_model), ("both", m_both), ("both_balanced", m_bal)):
            r[name] = {**evaluate(m.decode(S), len(S)), "next_right": m.next_right(S)}
        rows.append(r)
        print(f"{sid:22s} {len(S):4d} | direction right " + " ".join(f"{k[:6]} {100 * r[k]['direction_right']:3.0f}%" for k in conds))
    Q = ("direction_right", "next_right", "order_tau")
    summ = {k: {q: float(np.average([r[k][q] for r in rows], weights=[r["n"] for r in rows])) for q in Q} for k in conds}
    paired = {k: {q: {"drawings_better": int(sum(r[k][q] > r["recordings"][q] + 1e-9 for r in rows)),
                      "drawings_worse": int(sum(r[k][q] < r["recordings"][q] - 1e-9 for r in rows))} for q in Q}
              for k in ("differsketching", "both", "both_balanced")}
    print("\nweighted by strokes      direction right   next stroke right   order agreement (tau)")
    for k in conds:
        print(f"  {k:16s}       {100 * summ[k]['direction_right']:5.1f}%           {100 * summ[k]['next_right']:5.1f}%            {summ[k]['order_tau']:+.2f}")
    res = {"summary": summ, "paired_vs_recordings": paired, "per_drawing": rows,
           "n_recorded_drawings": len(D), "n_recorded_strokes": sum(len(v) for v in D.values()),
           "n_ds_sketches": len(DS), "n_ds_strokes": sum(len(v) for v in DS.values()),
           "weights_differsketching_only": dict(zip(FEATURES, ds_model.w.round(3).tolist())),
           "weights_recordings_only": dict(zip(FEATURES, fit_steps_all(rec_steps).w.round(3).tolist()))}
    json.dump(res, open(out_json, "w"), indent=1)
    print("wrote", out_json)
    return res, ds_model


def fit_steps_all(rec_steps):
    m = OrderModel(); m.fit(None, steps=[st for v in rec_steps.values() for st in v]); return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data")
    ap.add_argument("--out", default=os.path.join(HERE, "models", "order_model.json"))
    ap.add_argument("--differsketching", default=None,
                    help="DifferSketching cache (.pkl from pipeline/external_differsketching.py) or dataset folder: "
                         "run ONLY the comparison recordings vs DifferSketching vs both (default model untouched)")
    ap.add_argument("--ds-sketches", type=int, default=400, help="random DifferSketching sketches to train on")
    a = ap.parse_args()
    if a.differsketching:
        D = load_drawings(a.data)
        DS = ds_drawings(a.differsketching, a.ds_sketches)
        res_dir = os.path.join(HERE, "results"); os.makedirs(res_dir, exist_ok=True)
        _, dsm = compare_differsketching(D, DS, os.path.join(res_dir, "order_eval_differsketching.json"))
        dsm.save(os.path.join(HERE, "models", "order_model_differsketching.json"),
                 {"trained_on": f"DifferSketching only: {len(DS)} sketches (not recordings)"})
        return
    D = load_drawings(a.data)
    print(f"{sum(len(v) for v in D.values())} strokes in {len(D)} recorded drawings (true order and direction known)\n")
    rows = []
    print(f"{'held-out drawing':22s} {'n':>4s} | direction right: rule nearest MODEL | next right: rule nearest MODEL | order tau: rule nearest MODEL")
    for sid in D:
        m = OrderModel(); m.fit([v for k, v in D.items() if k != sid])
        S = D[sid]
        r = {"session": sid, "n": len(S),
             "rule": {**evaluate(rule_order(S), len(S)), "next_right": rule_next_right(S)},
             "nearest": {**evaluate(nearest_order(S), len(S)), "next_right": nearest_next_right(S)},
             "model": {**evaluate(m.decode(S), len(S)), "next_right": m.next_right(S)}}
        rows.append(r)
        f = lambda k, q: f"{100 * r[k][q]:5.0f}%" if q != "order_tau" else f"{r[k][q]:6.2f}"
        print(f"{sid:22s} {len(S):4d} | {f('rule','direction_right')} {f('nearest','direction_right')} {f('model','direction_right')}"
              f" | {f('rule','next_right')} {f('nearest','next_right')} {f('model','next_right')}"
              f" | {f('rule','order_tau')} {f('nearest','order_tau')} {f('model','order_tau')}")
    summ = {k: {q: float(np.average([r[k][q] for r in rows], weights=[r["n"] for r in rows]))
                for q in ("direction_right", "next_right", "order_tau")} for k in ("rule", "nearest", "model")}
    print("\nweighted by strokes      direction right   next stroke right   order agreement (tau)")
    for k in ("rule", "nearest", "model"):
        print(f"  {k:8s}               {100 * summ[k]['direction_right']:5.1f}%           {100 * summ[k]['next_right']:5.1f}%            {summ[k]['order_tau']:+.2f}")
    final = OrderModel(); final.fit(list(D.values()))
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    info = {"trained_on": f"{sum(len(v) for v in D.values())} strokes, {len(D)} drawings", "eval": summ}
    final.save(a.out, info)
    res_dir = os.path.join(HERE, "results"); os.makedirs(res_dir, exist_ok=True)
    json.dump({"summary": summ, "per_drawing": rows, "weights": dict(zip(FEATURES, final.w.round(3).tolist()))},
              open(os.path.join(res_dir, "order_eval.json"), "w"), indent=1)
    print("\nlearned weights (standardised features; + = makes a candidate more likely):")
    for n_, w in sorted(zip(FEATURES, final.w), key=lambda t: -abs(t[1])):
        print(f"  {n_:15s} {w:+.2f}")
    print("\nwrote", a.out)


if __name__ == "__main__":
    main()
