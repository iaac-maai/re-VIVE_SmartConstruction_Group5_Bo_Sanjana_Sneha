#!/usr/bin/env python3
"""
robot_brush_depth.py - how painted width depends on brush depth and speed (MRAC robot brush, rb01).

The rb01 test (photo data/robot_brush/photos/rb01_s_strokes_3x4.png) is 12 S strokes, 3 x 4. Its robot
targets were rebuilt from the Grasshopper definition (the definition saved as cad/rb03_grid16x12.gh
holds this layout; the Robots plug-in parts were skipped, the native parts computed in Rhino 8) and
saved as data/robot_brush/export/rb01_s_strokes_targets.csv:

    stroke, i, kind, x, y, z, nx, ny, nz, speed_mm_s     (z = 0 is the paper, brush depth = -z)

Depth was ramped along every stroke (about 4.5 mm deeper at the end) and offset per row (rows 1.6 mm
apart), and speed was varied along the stroke (20-100 mm/s, the Variable speeds group).

This script:
  1. registers the photo onto the targets (similarity transform, maximising paint under the paths,
     trying the 8 axis flips / quarter turns)
  2. measures the painted width across the path at every target
  3. fits width ~ depth + speed + position along the stroke (paint running out), and writes
     results/rb01_width.json and Docs/readme/robot_brush_depth.png

    python ai/robot_brush_depth.py            (from stroke_capture/)

Needs: numpy, scipy, pillow, matplotlib. Robot data: source=robot, never used for manner training.
"""
import csv
import json
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage, optimize

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RB = os.path.join(ROOT, "data", "robot_brush")
CSV = os.path.join(RB, "export", "rb01_s_strokes_targets.csv")
DUMP = os.path.join(RB, "export", "rb03_grid16x12_dump.json")
PHOTO = os.path.join(RB, "photos", "rb01_s_strokes_3x4.png")
OUT = os.path.join(RB, "results", "rb01_width.json")
FIG = os.path.join(ROOT, "..", "Docs", "readme", "robot_brush_depth.png")

SEG = 10              # mm of path per measurement
PLANES = "43b08bd4"   # stroke 1 / "makes robot more confrotable" / Rotate Plane: the final stroke targets
SPEEDS = "Variable speeds"


def from_dump():
    """Rebuild the target CSV from the Grasshopper dump (export/*_dump.json, written by dump_gh.py)."""
    d = json.load(open(DUMP))["objects"]
    pl = next(o for o in d if o["guid"].startswith(PLANES))["outputs"][0]["data"]
    rm = next(o for o in d if o["name"] == "Remap Numbers" and SPEEDS in o["groups"])
    sp = rm["outputs"][0]["data"]
    # speeds are given at Divide Curve points (a different count from the planes): take the nearest
    up = next(i for i in rm["inputs"] if i["nick"] == "V")["sources"][0]["guid"]
    byid = {o["guid"]: o for o in d}

    def find_points(g, depth=0):
        o = byid[g]
        if o["name"] == "Divide Curve":
            return [[np.array(x, float) for x in b["items"]] for b in o["outputs"][0]["data"]]
        for i in o.get("inputs", []):
            for s in i["sources"]:
                if s and depth < 6:
                    r = find_points(s["guid"], depth + 1)
                    if r:
                        return r
        return None

    pts = find_points(up)
    rows = []
    for k, b in enumerate(pl):
        P = np.array([it["o"] for it in b["items"]])
        Z = np.array([it["z"] for it in b["items"]])
        sxy = np.array(pts[k])[:, :2]
        sv = np.array(sp[k]["items"], float)
        for i, (p, z) in enumerate(zip(P, Z)):
            j = int(np.argmin(np.linalg.norm(sxy - p[:2], axis=1)))
            rows.append([k, i, "draw", *np.round(p, 3), *np.round(-z, 4), round(float(sv[j]), 2)])
    os.makedirs(os.path.dirname(CSV), exist_ok=True)
    with open(CSV, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["stroke", "i", "kind", "x", "y", "z", "nx", "ny", "nz", "speed_mm_s"])
        w.writerows(rows)
    print(f"wrote {CSV} ({len(rows)} targets, {len(pl)} strokes)")


def read_targets():
    if not os.path.exists(CSV):
        from_dump()
    S = {}
    for r in csv.DictReader(open(CSV)):
        S.setdefault(int(r["stroke"]), []).append([float(r[k]) for k in ("x", "y", "z", "speed_mm_s")])
    return [np.array(S[k]) for k in sorted(S)]


def dense(P, step=1.0):
    """Polyline through the targets, resampled every `step` mm, with depth/speed interpolated."""
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P[:, :2], axis=0), axis=1))]
    s = np.arange(0, d[-1], step)
    return np.column_stack([np.interp(s, d, P[:, j]) for j in range(P.shape[1])] + [s / d[-1]])


ORIENT = [np.array(m) for m in ([[1, 0], [0, 1]], [[0, -1], [1, 0]], [[-1, 0], [0, -1]], [[0, 1], [-1, 0]],
                                 [[-1, 0], [0, 1]], [[0, 1], [1, 0]], [[1, 0], [0, -1]], [[0, -1], [-1, 0]])]


def register(ink, xy, s0=10.3, down=8):
    """photo px = s * R(th) @ M @ xy + t ; maximise blurred ink under the paths."""
    small = ndimage.gaussian_filter(ink[::down, ::down].astype(float), 2.0)
    H, W = small.shape
    c = xy.mean(0)

    def val(p, M):
        s, th, tx, ty = p
        R = np.array([[np.cos(th), -np.sin(th)], [np.sin(th), np.cos(th)]])
        q = (s * (R @ M @ (xy - c).T)).T / down + [tx, ty]
        v = ndimage.map_coordinates(small, [q[:, 1], q[:, 0]], order=1, cval=0)
        return -v.mean()

    best = None
    for M in ORIENT:
        for s in s0 * np.linspace(0.85, 1.15, 7):
            for tx in np.linspace(W * 0.35, W * 0.65, 13):
                for ty in np.linspace(H * 0.35, H * 0.65, 11):
                    v = val((s, 0, tx, ty), M)
                    if best is None or v < best[0]:
                        best = (v, (s, 0, tx, ty), M)
    r = optimize.minimize(val, best[1], args=(best[2],), method="Nelder-Mead",
                          options={"xatol": 1e-3, "fatol": 1e-5, "maxiter": 2000})
    s, th, tx, ty = r.x
    M = best[2]
    R = np.array([[np.cos(th), -np.sin(th)], [np.sin(th), np.cos(th)]])
    A = s * R @ M
    t = np.array([tx, ty]) * down - A @ c
    return A, t, -r.fun


def width_at(g, ink, A, t, D, px_mm, step=1.0, reach=22.0):
    """Painted width (mm) and paint coverage at each dense path sample.

    Every ink pixel within `reach` mm of a path is given to its nearest path sample (over all strokes,
    so neighbouring marks and S-bends are split fairly); width = ink area / path step. Coverage = the
    mean darkness of the ink pixels (dry, streaky paint is lighter than a loaded brush).
    """
    from scipy.spatial import cKDTree
    q = (A @ D[:, :2].T).T + t
    tree = cKDTree(q)
    yy, xx = np.nonzero(ink)
    dist, idx = tree.query(np.column_stack([xx, yy]), distance_upper_bound=reach * px_mm)
    ok = np.isfinite(dist)
    idx, yy, xx = idx[ok], yy[ok], xx[ok]
    area = np.bincount(idx, minlength=len(D)) / px_mm ** 2
    dark = np.bincount(idx, weights=1 - g[yy, xx], minlength=len(D))
    width = area / step
    cover = np.where(area > 0, dark / np.maximum(area * px_mm ** 2, 1), 0)
    return width, cover


def main():
    S = read_targets()
    D = [dense(P) for P in S]
    for k, d in enumerate(D):
        d_ = np.column_stack([d, np.full(len(d), k)])
        D[k] = d_
    allD = np.vstack(D)
    g = np.asarray(Image.open(PHOTO).convert("L"), float) / 255
    ink = g < 0.55
    ink = ndimage.binary_opening(ink, iterations=1)
    A, t, fit_ = register(ink, allD[:, :2])
    px_mm = float(np.sqrt(abs(np.linalg.det(A))))
    print(f"registered: {px_mm:.2f} px/mm, ink under paths {fit_:.2f}")
    # cols: x y z speed position stroke | width coverage
    W, C = width_at(g, ink, A, t, allD, px_mm)
    data = np.column_stack([allD, W, C])
    # 10 mm segments (single 1 mm samples are too noisy); drop the landing / lifting ends
    seg = []
    for k in range(len(S)):
        d = data[data[:, 5] == k]
        L = len(d)
        for j0 in range(int(0.05 * L), int(0.95 * L) - SEG + 1, SEG):
            q = d[j0:j0 + SEG]
            area = q[:, 6].sum()
            seg.append([k, -q[:, 2].mean(), q[:, 3].mean(), q[:, 4].mean(), area / SEG,
                        (q[:, 6] * q[:, 7]).sum() / max(area, 1e-9)])
    seg = np.array(seg)          # stroke, depth, speed, position, width, coverage
    k_, depth, speed, frac, width, cover = seg.T

    def fit(y):
        Am = np.column_stack([np.ones_like(depth), depth, speed, frac])
        c, *_ = np.linalg.lstsq(Am, y, rcond=None)
        r2 = 1 - ((y - Am @ c) ** 2).sum() / ((y - y.mean()) ** 2).sum()
        # effect of the range actually used: depth over 1 mm, speed over 10 mm/s
        return {"b0": round(float(c[0]), 3), "per_mm_depth": round(float(c[1]), 3),
                "per_10mm_s_speed": round(float(c[2] * 10), 3), "start_to_end": round(float(c[3]), 3),
                "r2": round(float(r2), 3)}

    corr = {n: {"depth": round(float(np.corrcoef(depth, y)[0, 1]), 3),
                "speed": round(float(np.corrcoef(speed, y)[0, 1]), 3),
                "position": round(float(np.corrcoef(frac, y)[0, 1]), 3)} for n, y in (("width", width), ("coverage", cover))}
    per = [{"stroke": int(k), "row": int(k) % 4, "col": int(k) // 4,
            "depth_mm": round(float(depth[k_ == k].mean()), 2), "speed_mm_s": round(float(speed[k_ == k].mean()), 1),
            "width_mm": round(float(width[k_ == k].mean()), 2), "coverage": round(float(cover[k_ == k].mean()), 3)}
           for k in range(len(S))]
    res = {"source": "robot", "use_for_manner_training": False, "photo": os.path.relpath(PHOTO, ROOT),
           "targets": os.path.relpath(CSV, ROOT),
           "registration": {"px_per_mm": round(px_mm, 3), "ink_under_paths": round(fit_, 3)},
           "unit": f"{SEG} mm path segments, stroke ends (5%) left out",
           "model": "y = b0 + a*depth_mm + b*speed_mm_s + c*position(0 start .. 1 end)",
           "width_mm": fit(width), "coverage": fit(cover), "corr": corr,
           "depth_range_mm": [round(float(depth.min()), 2), round(float(depth.max()), 2)],
           "speed_range_mm_s": [round(float(speed.min()), 1), round(float(speed.max()), 1)],
           "per_stroke": per, "n_segments": int(len(seg))}
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(res, open(OUT, "w"), indent=1)
    print(json.dumps({k: res[k] for k in ("width_mm", "coverage", "corr")}, indent=1))
    for r in per:
        print(r)
    figure(g, A, t, D, seg, res)


def figure(g, A, t, D, seg, res):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    sys.path.insert(0, os.path.join(ROOT, "..", "Docs", "readme"))
    try:
        import make_media as M
        BLUE, ORANGE, INK2 = M.BLUE, M.ORANGE, M.INK2
    except Exception:
        BLUE, ORANGE, INK2 = "#2a78d6", "#eb6834", "#55534e"
    k_, depth, speed, frac, width, cover = seg.T
    fig, ax = plt.subplots(1, 3, figsize=(15, 4.6), gridspec_kw={"width_ratios": [1.25, 1, 1]})
    ax[0].imshow(g, cmap="gray", vmin=0, vmax=1)
    for d in D:
        q = (A @ d[:, :2].T).T + t
        sc = ax[0].scatter(q[::3, 0], q[::3, 1], c=-d[::3, 2], cmap="viridis", s=2, vmin=0, vmax=11)
    fig.colorbar(sc, ax=ax[0], fraction=0.03, pad=0.01, label="brush depth (mm)")
    ax[0].set_title("Robot path registered on the rb01 photo", fontsize=10)
    ax[0].axis("off")
    for a_, y, lab, col in ((ax[1], width, "painted width (mm)", BLUE), (ax[2], cover, "paint coverage (darkness 0-1)", ORANGE)):
        s_ = a_.scatter(depth, y, c=speed, cmap="Greys", vmin=0, vmax=110, s=22, edgecolors=col, linewidths=0.8)
        b = np.arange(np.floor(depth.min()), np.ceil(depth.max()), 1.0)
        m = [np.median(y[(depth >= v) & (depth < v + 1)]) if ((depth >= v) & (depth < v + 1)).sum() >= 4 else np.nan for v in b]
        a_.plot(b + 0.5, m, "-", color=col, lw=2, label="median per 1 mm of depth")
        a_.set_xlabel("brush depth below the paper (mm)")
        a_.set_ylabel(lab)
        a_.legend(frameon=False, fontsize=8, loc="upper right")
        for sp in ("top", "right"):
            a_.spines[sp].set_visible(False)
    fig.colorbar(s_, ax=ax[2], fraction=0.04, pad=0.01, label="speed (mm/s)")
    w, c = res["width_mm"], res["coverage"]
    ax[1].set_title(f"Width: {w['per_mm_depth']:+.2f} mm per mm depth, {w['per_10mm_s_speed']:+.2f} per 10 mm/s (R² {w['r2']:.2f})", fontsize=9)
    ax[2].set_title(f"Coverage: {c['per_mm_depth']:+.3f} per mm depth, {c['per_10mm_s_speed']:+.3f} per 10 mm/s (R² {c['r2']:.2f})", fontsize=9)
    fig.suptitle("Robot brush (rb01): what the mark does when the brush goes deeper or faster", fontsize=11, color=INK2)
    fig.tight_layout()
    os.makedirs(os.path.dirname(FIG), exist_ok=True)
    fig.savefig(FIG, dpi=110)
    fig.savefig(os.path.join(RB, "results", "rb01_width.png"), dpi=110)
    print("wrote", os.path.normpath(FIG))


if __name__ == "__main__":
    main()
