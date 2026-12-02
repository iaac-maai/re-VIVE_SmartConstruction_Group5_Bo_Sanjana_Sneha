#!/usr/bin/env python3
"""
predict.py - fill in HOW each stroke was drawn, for strokes that only have a shape
(from photo_to_strokes.py, or any strokes JSON).

Writes three versions, one per robot condition of the test:
    A  path only   pen upright, constant speed and pressure          (no AI, baseline)
    B  model       depth, speed, tilt, lean predicted by the LSTM     (our method)
  (C is the recorded stroke itself, replayed: no prediction needed)

    python predict.py photo_strokes.json --model data/training/runs/<run>/model.pt --out-prefix drawing1
    -> drawing1_A_path_only.json, drawing1_B_model.json
"""
import argparse
import math
import os
import sys

import numpy as np
import torch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as c  # noqa: E402
import train as T   # noqa: E402

PATH_ONLY = {"depth": -1.0, "speed": 120.0, "tilt": 0.0}    # condition A settings (mm, mm/s, deg)


def load_model(path):
    ck = torch.load(path, map_location="cpu", weights_only=False)
    m = T.MannerLSTM(ck["hidden"])
    m.load_state_dict(ck["state_dict"])
    return m, np.asarray(ck["y_mean"]), np.asarray(ck["y_std"])


def fill_time(pts):
    seg = np.linalg.norm(np.diff(pts[:, :2], axis=0), axis=1)
    v = np.maximum(pts[:, c.C["speed"]], 5.0)
    pts[:, c.C["t"]] = np.concatenate([[0], np.cumsum(seg / ((v[1:] + v[:-1]) / 2))])
    return pts


def apply_model(strokes, model, ym, ys):
    out = []
    preds = T.predict(model, ym, ys, strokes)
    for s, p in zip(strokes, preds):
        pts = s["pts"].copy()
        depth, speed, _tilt, ax, ay = p.T
        h = np.sqrt(ax ** 2 + ay ** 2)
        scale = np.where(h > 0.95, 0.95 / np.maximum(h, 1e-9), 1.0)          # keep a valid unit axis
        ax, ay = ax * scale, ay * scale
        pts[:, c.C["depth"]] = depth
        pts[:, c.C["speed"]] = np.maximum(speed, 5.0)
        pts[:, c.C["ax"]], pts[:, c.C["ay"]] = ax, ay
        pts[:, c.C["tilt"]] = np.degrees(np.arcsin(np.clip(np.sqrt(ax ** 2 + ay ** 2), 0, 1)))
        out.append({**s, "pts": fill_time(pts), "condition": "B_model"})
    return out


def apply_path_only(strokes):
    out = []
    for s in strokes:
        pts = s["pts"].copy()
        pts[:, c.C["depth"]] = PATH_ONLY["depth"]
        pts[:, c.C["speed"]] = PATH_ONLY["speed"]
        pts[:, c.C["tilt"]] = PATH_ONLY["tilt"]
        pts[:, c.C["ax"]] = pts[:, c.C["ay"]] = 0.0
        out.append({**s, "pts": fill_time(pts), "condition": "A_path_only"})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("strokes")
    ap.add_argument("--model", required=True)
    ap.add_argument("--out-prefix", default="drawing")
    a = ap.parse_args()
    S, meta = c.load_strokes(a.strokes)
    m, ym, ys = load_model(a.model)
    c.save_strokes(f"{a.out_prefix}_A_path_only.json", apply_path_only(S), {**meta, "condition": "A path only"})
    c.save_strokes(f"{a.out_prefix}_B_model.json", apply_model(S, m, ym, ys), {**meta, "condition": "B model"})
    print(f"Wrote {a.out_prefix}_A_path_only.json and {a.out_prefix}_B_model.json ({len(S)} strokes)")


if __name__ == "__main__":
    main()
