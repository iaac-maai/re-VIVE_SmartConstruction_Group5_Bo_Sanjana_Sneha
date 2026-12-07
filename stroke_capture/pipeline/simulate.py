#!/usr/bin/env python3
"""
simulate.py - synthetic "hand-drawn" strokes in the same format as recorded ones.

USE FOR: testing the whole pipeline, and optionally pre-training before fine-tuning on
real strokes. NEVER as evidence: a model trained only on these learns our simulator,
not a human hand. Every simulated stroke is flagged "synthetic": true.

How a synthetic hand moves (simple, textbook rules, each a deliberate assumption):
  shape   lines, arcs, S-curves, spirals, curls, loops, zigzags (Quick, Draw!-like doodle parts)
  speed   two-thirds power law: the hand slows down in tight curves, speeds up on straights
          (v = k * R^(1/3)), times a bell-shaped start/stop envelope
  depth   the pen presses harder where it moves slowly, and lifts in and out at the ends
  tilt    each synthetic "person" has a habitual lean (angle + direction) with small wobble
Each synthetic person has their own k, pressure and lean, so person-level splits work.

    python simulate.py --people 6 --strokes 80 --out sim_strokes.json
"""
import argparse
import math

import numpy as np

import common as c


def shape(kind, rng, n=400):
    t = np.linspace(0, 1, n)
    if kind == "line":
        P = np.stack([t, 0.02 * np.sin(2 * math.pi * t * rng.uniform(0.5, 1.5))], 1)
    elif kind == "arc":
        a = rng.uniform(0.5, 1.6) * math.pi
        P = np.stack([np.cos(a * t), np.sin(a * t)], 1)
    elif kind == "s_curve":
        P = np.stack([t, 0.25 * np.sin(2 * math.pi * t)], 1)
    elif kind == "spiral":
        turns = rng.uniform(1.2, 2.5)
        r = 0.15 + 0.85 * t
        P = np.stack([r * np.cos(2 * math.pi * turns * t), r * np.sin(2 * math.pi * turns * t)], 1)
    elif kind == "curl":                       # cornice-like: long sweep ending in a small curl
        th = 2.2 * math.pi * t ** 1.8
        r = 1.0 - 0.8 * t ** 1.5
        P = np.stack([t * 1.5 + r * 0.3 * np.cos(th), r * 0.3 * np.sin(th)], 1)
    elif kind == "loop":
        P = np.stack([t + 0.25 * np.sin(2 * math.pi * t), 0.3 * (1 - np.cos(2 * math.pi * t))], 1)
    else:                                      # zigzag, smoothed
        k = int(rng.integers(3, 6))
        P = np.stack([t, 0.12 * np.sin(2 * math.pi * k * t) ** 3], 1)
    if rng.random() < 0.5:
        P = P[::-1]
    return P


def person_params(i, rng):
    return {"name": f"sim_person_{i + 1}",
            "k": rng.uniform(25, 60),              # power-law gain: overall speed
            "press": rng.uniform(1.0, 5.0),        # mm into the board at slow speed
            "lean_deg": rng.uniform(4, 16),        # habitual tilt
            "lean_dir": rng.uniform(0, 2 * math.pi),
            "wobble": rng.uniform(0.5, 2.5)}       # tilt noise (deg)


def synth_stroke(person, kind, rng, sid):
    P = shape(kind, rng)
    size = rng.uniform(30, 260)
    ang = rng.uniform(0, 2 * math.pi)
    Rm = np.array([[math.cos(ang), -math.sin(ang)], [math.sin(ang), math.cos(ang)]])
    xy = (P - P.mean(0)) @ Rm.T * size / (np.ptp(P, 0).max() + 1e-9) + rng.uniform(-120, 120, 2)
    xy = c.resample(xy, [], step=0.5)[:, :2]
    L = len(xy)
    stub = {"pts": np.c_[xy, np.zeros((L, 6))]}
    R = np.clip(c.curvature_radius(stub["pts"], smooth=4), 2, 2000)
    env = np.sin(np.linspace(0.08, 0.92, L) * math.pi) ** 0.6           # start/stop
    v = person["k"] * R ** (1 / 3) * env * rng.uniform(0.85, 1.15)
    v = np.convolve(v, np.ones(9) / 9, mode="same") + rng.normal(0, 3, L)
    v = np.clip(v, 5, None)
    vn = v / v.max()
    lift = np.minimum(1, np.minimum(np.linspace(0, 6, L), np.linspace(6, 0, L)))   # in/out
    depth = -person["press"] * (1.1 - vn) * lift + 1.5 * (1 - lift) + rng.normal(0, 0.15, L)
    tilt = np.radians(person["lean_deg"] + person["wobble"] * np.sin(np.linspace(0, rng.uniform(1, 4), L))
                      + rng.normal(0, 0.3, L))
    d = person["lean_dir"] + rng.normal(0, 0.15)
    axis = np.stack([np.sin(tilt) * math.cos(d), np.sin(tilt) * math.sin(d), np.cos(tilt)], 1)
    seg = np.linalg.norm(np.diff(xy, axis=0), axis=1)
    t = np.concatenate([[0], np.cumsum(seg / ((v[1:] + v[:-1]) / 2))])
    pts = c.make_stroke_pts(xy, depth, v, axis, t)
    return {"id": sid, "session": f"sim_{person['name']}", "person": person["name"], "synthetic": True,
            "kind": kind, "pts": pts}


def simulate(n_people=6, n_strokes=80, seed=0):
    rng = np.random.default_rng(seed)
    kinds = ["line", "arc", "s_curve", "spiral", "curl", "loop", "zigzag"]
    out = []
    for i in range(n_people):
        p = person_params(i, rng)
        for j in range(n_strokes):
            out.append(synth_stroke(p, kinds[j % len(kinds)], rng, f"sim_{i + 1}_{j:03d}"))
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--people", type=int, default=6)
    ap.add_argument("--strokes", type=int, default=80, help="per person")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default="sim_strokes.json")
    a = ap.parse_args()
    S = simulate(a.people, a.strokes, a.seed)
    c.save_strokes(a.out, S, {"synthetic": True, "note": "simulated hand, for pipeline tests only"})
    print(f"Wrote {len(S)} synthetic strokes ({a.people} people) to {a.out}")
