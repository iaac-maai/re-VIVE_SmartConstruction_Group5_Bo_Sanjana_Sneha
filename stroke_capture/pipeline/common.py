"""
common.py - shared stroke format for the re:VIVE pipeline.

One stroke = a dict
    {"id": str, "session": str, "person": str|None, "synthetic": bool,
     "pts": np.ndarray (L, 8)}   columns COLS below, one row every STEP_MM along the line

Everything downstream (training, prediction, robot export) uses this format, so
recorded strokes, simulated strokes and strokes found in a photo are interchangeable.

    x, y      position on the board (mm)
    depth     tip height above the board (mm); negative = pressing into it
    speed     tip speed (mm/s)
    tilt      angle of the pen from vertical (deg)
    ax, ay    horizontal part of the pen axis (unit vector tip -> tracker, board frame);
              (ax, ay) say which way the pen leans and how much
    t         time since the stroke started (s)
"""
import csv
import gzip
import json
import math
import os

import numpy as np

COLS = ["x", "y", "depth", "speed", "tilt", "ax", "ay", "t"]
C = {c: i for i, c in enumerate(COLS)}
STEP_MM = 2.0
MIN_LEN_MM, MIN_DUR_S = 15.0, 0.2


# ------------------------------------------------------------ geometry ----
def quat_to_mat(q):
    w, x, y, z = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
                     [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                     [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])


def pen_axis_board(q, tip, bx, by, bn):
    """Unit pen axis (tip -> tracker) in board coordinates, same formula as the site viewer."""
    R = quat_to_mat(q)
    tl = float(np.linalg.norm(tip))
    a = -R @ tip / tl if tl > 1 else R[:, 2]
    v = np.array([a @ bx, a @ by, a @ bn])
    return v / (np.linalg.norm(v) + 1e-12)


def resample(xy, cols, step=STEP_MM):
    """Resample a polyline and its per-point columns every `step` mm along the line."""
    xy = np.asarray(xy, float)
    seg = np.linalg.norm(np.diff(xy, axis=0), axis=1)
    d = np.concatenate([[0.0], np.cumsum(seg)])
    if d[-1] <= 0:
        return None
    n = max(2, int(round(d[-1] / step)) + 1)
    u = np.linspace(0, d[-1], n)
    out = [np.interp(u, d, xy[:, 0]), np.interp(u, d, xy[:, 1])]
    out += [np.interp(u, d, np.asarray(c, float)) for c in cols]
    return np.stack(out, 1)


def make_stroke_pts(xy, depth, speed, axis, t, step=STEP_MM):
    """Build the (L, 8) array from raw per-sample arrays."""
    axis = np.asarray(axis, float)
    r = resample(xy, [depth, speed, axis[:, 0], axis[:, 1], axis[:, 2], t], step)
    if r is None:
        return None
    x, y, dep, spd, ax, ay, az, tt = r.T
    n = np.sqrt(ax ** 2 + ay ** 2 + az ** 2) + 1e-12
    ax, ay, az = ax / n, ay / n, az / n
    tilt = np.degrees(np.arccos(np.clip(az, -1, 1)))
    return np.stack([x, y, dep, spd, tilt, ax, ay, tt - tt[0]], 1).astype(np.float32)


# ------------------------------------------------------------- loading ----
def load_recorded(data_dir, people=None):
    """All ok strokes from ok, tip-calibrated sessions in stroke_capture/data.
    people: optional {session_id: name} (or a 'drawer' column in sessions.csv)."""
    people = dict(people or {})
    sessions = []
    with open(os.path.join(data_dir, "sessions.csv")) as f:
        for r in csv.DictReader(f):
            if r["status"] == "ok" and r.get("tip_calibrated", "1") == "1" and r.get("source", "human") != "robot":
                sessions.append(r["session_id"])
                if r.get("drawer"):
                    people.setdefault(r["session_id"], r["drawer"])
    strokes = []
    for sid in sorted(sessions):
        p = os.path.join(data_dir, "sessions", sid, "strokes.json.gz")
        if not os.path.exists(p):
            continue
        sj = json.load(gzip.open(p, "rt"))
        meta = sj.get("session") or {}
        tip = np.asarray(meta.get("tip_offset_mm") or [0, 0, 0], float)
        b = meta["board"]
        bx, by, bn = (np.asarray(b[k], float) for k in ("xaxis", "yaxis", "normal"))
        for s in sj["strokes"]:
            smp = s["samples"]
            if len(smp) < 4 or s["stats"]["duration_s"] < MIN_DUR_S or s.get("ended_by_tracking_gap"):
                continue
            xy = [q["p"][:2] for q in smp]
            axis = [pen_axis_board(q["q"], tip, bx, by, bn) if q.get("q") else [0, 0, 1] for q in smp]
            pts = make_stroke_pts(xy, [q["p"][2] for q in smp], [q.get("v", 0.0) for q in smp],
                                  axis, [q["t"] for q in smp])
            if pts is None or path_length(pts) < MIN_LEN_MM:
                continue
            strokes.append({"id": f"{sid}_{s['id']:03d}", "session": sid, "person": people.get(sid),
                            "synthetic": False, "order": s["id"], "pts": pts})
    return strokes


def path_length(pts):
    return float(np.linalg.norm(np.diff(pts[:, :2], axis=0), axis=1).sum())


def save_strokes(path, strokes, meta=None):
    out = {"schema": "revive-pipeline/1", "cols": COLS, "step_mm": STEP_MM, "meta": meta or {},
           "strokes": [{k: (v.round(3).tolist() if isinstance(v, np.ndarray) else v) for k, v in s.items()}
                       for s in strokes]}
    with open(path, "w") as f:
        json.dump(out, f)


def load_strokes(path):
    d = json.load(open(path))
    for s in d["strokes"]:
        s["pts"] = np.asarray(s["pts"], np.float32)
    return d["strokes"], d.get("meta", {})


# ---------------------------------------------------- shape features ------
def shape_features(pts):
    """What a photo shows, per point: direction, turning, position along the stroke, length.
    No time, speed, depth or tilt: those are what the model must recover."""
    xy = pts[:, :2].astype(float)
    d = np.gradient(xy, axis=0)
    ang = np.arctan2(d[:, 1], d[:, 0])
    turn = np.angle(np.exp(1j * np.diff(ang, prepend=ang[0])))      # rad per step, wrapped
    s = np.linspace(0, 1, len(xy))
    L = path_length(pts)
    return np.stack([np.cos(ang), np.sin(ang), turn / 0.5, s, np.full(len(xy), math.log(L / 100.0))], 1
                    ).astype(np.float32)


def curvature_radius(pts, smooth=2):
    """Radius of curvature (mm) per point, from turning per arc length."""
    f = shape_features(pts)
    turn = np.abs(f[:, 2] * 0.5)
    if smooth:
        k = np.ones(2 * smooth + 1) / (2 * smooth + 1)
        turn = np.convolve(turn, k, mode="same")
    return STEP_MM / np.maximum(turn, 1e-3)


# ------------------------------------------------------------ rendering ---
def render(strokes, extent=None, px_per_mm=4.0, width_from_depth=True, base_width_mm=1.2, margin_mm=10):
    """Draw strokes as dark ink on white (a stand-in for a photo/scan of the sheet).
    Line width grows when the pen presses (depth < 0). Returns (uint8 image, extent)."""
    from PIL import Image, ImageDraw
    allxy = np.concatenate([s["pts"][:, :2] for s in strokes])
    if extent is None:
        x0, y0 = allxy.min(0) - margin_mm
        x1, y1 = allxy.max(0) + margin_mm
        extent = [float(x0), float(x1), float(y0), float(y1)]
    x0, x1, y0, y1 = extent
    W, H = int((x1 - x0) * px_per_mm), int((y1 - y0) * px_per_mm)
    img = Image.new("L", (W, H), 255)
    dr = ImageDraw.Draw(img)
    to_px = lambda x, y: ((x - x0) * px_per_mm, (y1 - y) * px_per_mm)   # y up on the board
    for s in strokes:
        p = s["pts"]
        for i in range(len(p) - 1):
            w = base_width_mm + (max(0.0, -float(p[i, C["depth"]])) * 0.6 if width_from_depth else 0)
            dr.line([to_px(*p[i, :2]), to_px(*p[i + 1, :2])], fill=0, width=max(1, int(round(w * px_per_mm))))
    return np.array(img), extent
