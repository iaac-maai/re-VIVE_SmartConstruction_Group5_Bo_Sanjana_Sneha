#!/usr/bin/env python3
"""
external_differsketching.py - DifferSketching sketches -> re:VIVE pipeline strokes (common.py format).

DifferSketching (Xiao, Su, Liao, Lian, Song, Fu, "DifferSketching: How Differently Do People Sketch
3D Objects?", SIGGRAPH Asia 2022, https://chufengxiao.github.io/DifferSketching/) has freehand
sketches of 3D objects drawn on a pen tablet by novices (N) and professionals (P). The dataset is NOT
in git: download it (about 900 MB) and unzip it into data/external/differsketching/ (git-ignored).

One sketch = JSON {"strokes": [{"id", "draw_type", "path": [[x, y], ...] (px on the canvas),
"pressure": [...] (0..1, one per point), "use_pressure", "s_time", "e_time" (ms)}, ...]}.
We read <category>/original_json/ (the strokes as drawn; reg_json/global_json are moved onto the
3D model and so are not the movement the hand made). 3,620 sketches, 9 categories.
draw_type 0 = final ink, 1 = construction (guide) lines (checked by rendering: light guide lines
under the ink). Both are real hand movement, so both are kept for the manner model; the order
model uses ink only (a photo of a finished drawing shows ink, and our recordings have no guides).
use_pressure is a display setting of the drawing app (pressure -> brush width): pen pressure is
recorded and varies in every sketch whatever the flag says (checked on 362 sketches), so it is ignored.

How each pipeline column is made (and how honest it is)
    x, y   pixels * MM_PER_PX, y flipped so that +y is UP like the board. MM_PER_PX is chosen so
           the median DifferSketching stroke is as long as the median recorded Vive stroke
           (RECORDED_MEDIAN_LEN_MM); a canvas pixel has no physical size we know.
    t      the tablet reports points at a steady rate (checked: 125-135 Hz on one sketch,
           260-270 Hz on another), but only each stroke's start and end time is stored, so
           point times are spread evenly between s_time and e_time.
    speed  from path and time: central difference over ~25 ms (pixels are coarse), in mm/s
           with the same MM_PER_PX. Real timing, but a tablet hand (wrist on the table, small
           movements), not a hand drawing on an upright board.
    depth  PROXY, NOT MEASURED TIP HEIGHT. Pen pressure normalised per sketch:
               depth = DEPTH_REF_MM - DEPTH_SPREAD_MM * (p - median_sketch(p)) / robust_sd_sketch(p)
           harder pressing -> more negative "depth", like pressing the Vive pen into the board.
           Per sketch because tablets and people use the pressure range very differently.
           DEPTH_REF_MM / DEPTH_SPREAD_MM are the median and robust spread of recorded depth
           (1,075 Vive strokes, 3 Dec 2026). If a sketch's pressure is constant (no
           information) depth is MISSING (NaN).
    tilt, ax, ay   MISSING (NaN): the tablet data has no pen pose. train.py masks NaN targets
           out of the loss, so the model learns nothing about tilt from this data.

    python pipeline/external_differsketching.py data/external/differsketching/DifferSketching_Dataset
        -> prints counts and the pixel scale; builds the cache used by pretrain_differsketching.py
"""
import glob
import json
import math
import os
import pickle
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as c  # noqa: E402

RECORDED_MEDIAN_LEN_MM = 135.0      # median length of the 1,075 recorded Vive strokes (3 Dec 2026)
DEPTH_REF_MM = -1.0                 # median recorded depth (mm)
DEPTH_SPREAD_MM = 1.5               # robust spread of recorded depth: IQR / 1.349 (mm)
SPEED_WINDOW_S = 0.025


def _f(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _is_ink(s):
    return int(_f(s.get("draw_type", 0))) == 0


def read_sketch(path):
    d = json.load(open(path))
    strokes = [s for s in (d.get("strokes") or []) if len(s.get("path") or []) >= 2]
    strokes.sort(key=lambda s: (_f(s.get("s_time")), _f(s.get("id"))))      # drawing order
    return strokes


def raw_length_px(s):
    p = np.asarray(s["path"], float)
    return float(np.linalg.norm(np.diff(p, axis=0), axis=1).sum())


def sketch_files(root):
    """All sketch JSONs. Prefers the ORIGINAL (as drawn) version over the registered one
    (reg_json: moved onto the 3D model's projection, so not the movement the hand made)."""
    files = sorted(glob.glob(os.path.join(root, "**", "*.json"), recursive=True))
    files = [f for f in files if not os.path.basename(f).startswith(".")]
    orig = [f for f in files if "original" in f.lower().replace("\\", "/")]
    if orig:
        return orig
    return [f for f in files if "/reg_json/" not in f.replace("\\", "/")] or files


def person_of(path):
    """N/P + participant number from the file name, e.g. P004_0_0_GCN_Armor_cat.json -> P004."""
    b = os.path.basename(path)
    return b.split("_")[0] if b[:1] in "NP" else None


def convert_sketch(path, mm_per_px, sketch_id=None):
    """One DifferSketching sketch -> list of pipeline strokes (common.py dicts), in drawing order."""
    raw = read_sketch(path)
    sid = sketch_id or "ds_" + os.path.splitext(os.path.basename(path))[0]
    # per-sketch pressure normalisation (depth proxy)
    pr = np.concatenate([np.asarray(s.get("pressure") or [np.nan], float) for s in raw]) if raw else np.array([])
    pr = pr[np.isfinite(pr)]
    med = float(np.median(pr)) if len(pr) else np.nan
    sd = float(np.subtract(*np.percentile(pr, [75, 25])) / 1.349) if len(pr) else 0.0
    if not (sd > 1e-3):
        med, sd = np.nan, np.nan
    out = []
    for k, s in enumerate(raw):
        xy = np.asarray(s["path"], float)[:, :2] * mm_per_px
        xy[:, 1] = -xy[:, 1]                                    # canvas y points down, board y up
        n = len(xy)
        t0, t1 = _f(s.get("s_time")) / 1000.0, _f(s.get("e_time")) / 1000.0
        ts = s.get("timeslot")
        if isinstance(ts, list) and len(ts) == n:               # per-point times, if a version has them
            t = (np.asarray(ts, float) - _f(ts[0])) / 1000.0
        else:
            t = np.linspace(0.0, max(t1 - t0, 0.0), n)
        if t[-1] < c.MIN_DUR_S:
            continue
        p = np.asarray(s.get("pressure") or [], float)
        if len(p) != n:
            p = np.interp(np.linspace(0, 1, n), np.linspace(0, 1, max(len(p), 1)), p if len(p) else [np.nan])
        depth = DEPTH_REF_MM - DEPTH_SPREAD_MM * np.clip((p - med) / sd, -4, 4)    # NaN when no pressure
        hz = (n - 1) / t[-1]
        w = max(1, int(round(SPEED_WINDOW_S * hz)))
        i0, i1 = np.maximum(np.arange(n) - w, 0), np.minimum(np.arange(n) + w, n - 1)
        speed = np.linalg.norm(xy[i1] - xy[i0], axis=1) / np.maximum(t[i1] - t[i0], 1e-6)
        keep = np.concatenate([[True], np.linalg.norm(np.diff(xy, axis=0), axis=1) > 1e-9])  # repeated points
        xy, depth, speed, t = xy[keep], depth[keep], speed[keep], t[keep]
        if len(xy) < 2:
            continue
        r = c.resample(xy, [depth, speed, t])
        if r is None:
            continue
        nan = np.full(len(r), np.nan)
        pts = np.stack([r[:, 0], r[:, 1], r[:, 2], r[:, 3], nan, nan, nan, r[:, 4] - r[0, 4]], 1).astype(np.float32)
        if c.path_length(pts) < c.MIN_LEN_MM:
            continue
        out.append({"id": f"{sid}_{k:03d}", "session": sid, "person": person_of(path), "synthetic": False,
                    "source": "differsketching", "construction": not _is_ink(s), "order": k, "pts": pts})
    return out


def scale_mm_per_px(files, sample=400, seed=0):
    """mm per canvas pixel so the median stroke length matches the recordings."""
    rng = np.random.default_rng(seed)
    pick = files if len(files) <= sample else [files[i] for i in rng.choice(len(files), sample, replace=False)]
    L = [raw_length_px(s) for f in pick for s in read_sketch(f)]
    L = [x for x in L if x > 0]
    return RECORDED_MEDIAN_LEN_MM / float(np.median(L))


def load(root, mm_per_px=None, max_sketches=None, seed=0):
    files = sketch_files(root)
    if not files:
        raise SystemExit(f"no DifferSketching JSON files under {root}")
    if max_sketches and len(files) > max_sketches:
        rng = np.random.default_rng(seed)
        files = sorted(files[i] for i in rng.choice(len(files), max_sketches, replace=False))
    mm = mm_per_px or scale_mm_per_px(files)
    strokes, n_sk, n_bad = [], 0, 0
    for f in files:
        try:
            ss = convert_sketch(f, mm)
        except (ValueError, KeyError, json.JSONDecodeError):
            n_bad += 1
            continue
        if ss:
            n_sk += 1
            strokes += ss
    info = {"root": os.path.abspath(root), "n_files": len(files), "n_sketches": n_sk, "n_unreadable": n_bad,
            "n_strokes": len(strokes), "mm_per_px": mm,
            "depth_available_strokes": int(sum(np.isfinite(s["pts"][:, 2]).all() for s in strokes)),
            "people": len({s["person"] for s in strokes if s["person"]}),
            "construction_strokes": int(sum(bool(s.get("construction")) for s in strokes))}
    return strokes, info


def build_cache(root, path, **kw):
    strokes, info = load(root, **kw)
    with open(path, "wb") as f:
        pickle.dump({"info": info, "strokes": strokes}, f)
    json.dump(info, open(path + ".info.json", "w"), indent=1)
    return strokes, info


def load_cached(path):
    with open(path, "rb") as f:
        return pickle.load(f)["strokes"]


def cache_info(path):
    return json.load(open(path + ".info.json"))


def drawings(strokes, min_strokes=4, ink_only=True):
    """{sketch id: [strokes in drawing order]} for the order model (final ink only by default)."""
    by = {}
    for s in strokes:
        if ink_only and s.get("construction"):
            continue
        by.setdefault(s["session"], []).append(s)
    return {k: sorted(v, key=lambda s: s["order"]) for k, v in sorted(by.items()) if len(v) >= min_strokes}


def describe(strokes):
    P = np.concatenate([s["pts"] for s in strokes])
    L = np.array([c.path_length(s["pts"]) for s in strokes])
    q = lambda v: np.nanpercentile(v, [5, 25, 50, 75, 95]).round(2).tolist()
    return {"length_mm": q(L), "duration_s": q([s["pts"][-1, c.C["t"]] for s in strokes]),
            "speed_mm_s": q(P[:, c.C["speed"]]), "depth_proxy_mm": q(P[:, c.C["depth"]]),
            "tilt_missing": bool(np.isnan(P[:, c.C["tilt"]]).all())}


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--cache", default=os.path.join("data", "external", "differsketching", "cache",
                                                    "differsketching_strokes.pkl"))
    ap.add_argument("--max-sketches", type=int, default=None)
    a = ap.parse_args()
    os.makedirs(os.path.dirname(a.cache), exist_ok=True)
    st, inf = build_cache(a.root, a.cache, max_sketches=a.max_sketches)
    print(json.dumps(inf, indent=1))
    print(json.dumps(describe(st), indent=1))
    rec = c.load_recorded("data") if os.path.exists(os.path.join("data", "sessions.csv")) else []
    if rec:
        print("recordings for comparison:", json.dumps(describe(rec)))
    print("cache:", a.cache, "(" + str(math.ceil(os.path.getsize(a.cache) / 1e6)) + " MB)")
