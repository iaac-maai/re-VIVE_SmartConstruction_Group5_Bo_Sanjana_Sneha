#!/usr/bin/env python3
"""
robot_brush.py - the MRAC robot brush grid (rb03) as a REAL photo benchmark.

The robot data is the reverse of our recordings: for every mark we know what the machine did
(path, order, direction, how long since the brush was dipped) and we have a photo of the
result. This script uses it to test the photo side of re:VIVE on real paint:

  1. truth      read the 192 stroke paths, start points and order from the 1:1 vector drawing
                data/robot_brush/drawings/rb03_grid16x12_logic.pdf
                (columns 01-16 right to left, rows 01-12 bottom to top; the robot dips at PT. 0,
                paints one column from row 01 up to row 12, dips again: 16 dips)
  2. register   fit the photo to the drawing (scale, rotation, shift) on the ink itself
  3. trace      run pipeline/photo_to_strokes.py on the registered photo
  4. score      tracing  : how many true strokes are found, in how many pieces
                order    : Kendall tau of the traced order vs the robot's order
                direction: does the stroke start at the right end?
                           top-left rule | learned order model | "heavier end first" (paint cue)
  5. paint      ink per stroke vs strokes since the last dip; heavy start vs light end

THE ROBOT IS NOT A HAND. Nothing here goes into manner training: the truth file is tagged
source=robot, use_for_manner_training=false, and lives outside data/sessions.

    python ai/robot_brush.py            (from stroke_capture/)  -> data/robot_brush/results/

Needs: numpy, scipy, scikit-image, pillow, matplotlib, pymupdf (reads the PDF). About 2.5 minutes.
"""
import json
import os
import re
import sys

import numpy as np
from scipy import ndimage, optimize
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__))
SC = os.path.abspath(os.path.join(HERE, ".."))
RB = os.path.join(SC, "data", "robot_brush")
OUT = os.path.join(RB, "results")
sys.path.insert(0, os.path.join(SC, "pipeline"))
sys.path.insert(0, HERE)

PT_MM = 25.4 / 72.0          # the logic drawing is at scale 1:1 (PDF points -> mm)
PX_MM = 4.0                  # resolution of the registered photo (pixels per mm)
NEAR_MM = 5.0                # a traced point "is on" a true stroke within this distance


# ------------------------------------------------------------------ 1. truth ----
def read_truth(pdf=os.path.join(RB, "drawings", "rb03_grid16x12_logic.pdf")):
    import pymupdf
    page = pymupdf.open(pdf)[0]
    H = page.rect.height

    def mm(x, y):
        return np.array([x * PT_MM, (H - y) * PT_MM])

    def bez(it, n=16):
        P = np.array([[q.x, q.y] for q in it[1:5]])
        t = np.linspace(0, 1, n)[:, None]
        B = (1 - t) ** 3 * P[0] + 3 * (1 - t) ** 2 * t * P[1] + 3 * (1 - t) * t ** 2 * P[2] + t ** 3 * P[3]
        return np.array([mm(*b) for b in B])

    D = page.get_drawings()
    paths = [d for d in D if d["type"] == "s" and round(d.get("width") or 0, 2) == 5.0 and d["items"][0][0] == "c"]
    circles = [d for d in D if d["type"] == "s" and round(d.get("width") or 0, 2) == 0.75
               and len(d["items"]) == 4 and d["color"] and max(d["color"]) < 0.05]
    cen = np.array([mm((d["rect"].x0 + d["rect"].x1) / 2, (d["rect"].y0 + d["rect"].y1) / 2) for d in circles])
    words = page.get_text("words")
    labels = []
    for i, w in enumerate(words[:-1]):
        if re.fullmatch(r"\d\d\.", w[4]) and re.fullmatch(r"\d\d", words[i + 1][4]):
            labels.append((int(w[4][:2]), int(words[i + 1][4]), mm((w[0] + words[i + 1][2]) / 2, (w[1] + w[3]) / 2)))
    lab_tree = cKDTree(np.array([l[2] for l in labels]))
    circ_tree = cKDTree(cen)
    strokes = []
    for d in paths:
        xy = np.vstack([bez(it) for it in d["items"]])
        xy = xy[np.r_[True, np.linalg.norm(np.diff(xy, axis=0), axis=1) > 1e-6]]
        d0, _ = circ_tree.query(xy[0])
        d1, _ = circ_tree.query(xy[-1])
        if d1 < d0:                                       # the circle marks where the brush lands
            xy = xy[::-1]
        _, ci = circ_tree.query(xy[0])
        _, li = lab_tree.query(cen[ci])
        col, row, _ = labels[li]
        strokes.append({"id": f"{col:02d}.{row:02d}", "col": col, "row": row,
                        "order": (col - 1) * 12 + (row - 1), "since_dip": row - 1,
                        "xy": xy.round(2).tolist()})
    strokes.sort(key=lambda s: s["order"])
    assert len(strokes) == 192 and len({s["id"] for s in strokes}) == 192, "expected 192 labelled strokes"
    return {"source": "robot", "use_for_manner_training": False,
            "what": "rb03 16x12 grid, ABB IRB140 + brush (MRAC 'Stroke: Anatomy of the Machine', Oct 2025)",
            "units": "mm, drawing frame (1:1), y up",
            "order": "robot order: column 01..16 (right to left), in each column row 01..12 (bottom to top); "
                     "dip at PT. 0 before every column",
            "strokes": strokes}


# --------------------------------------------------------------- 2. register ----
def load_gray(path):
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    return np.asarray(Image.open(path).convert("L"), np.float32) / 255.0


def register(gray, truth_xy, down=8):
    """Similarity transform (scale s, angle a, shift) taking drawing mm -> photo pixels.

    Fitted by maximising the paint (blurred darkness) under the true centre lines. The grid
    repeats every 37 mm, so a fit on "is there ink nearby" can lock on one cell off; with
    paint as the score, a one-row shift moves every stroke onto a drier neighbour and drops
    the heaviest row (the first after each dip), so the true position scores clearly best."""
    small = gray[::down, ::down]
    dark = ndimage.gaussian_filter(1.0 - small, 2.0)
    P = np.vstack([resample(t, 30) for t in truth_xy])
    ys, xs = np.nonzero(small < 0.5)
    ink_w = xs.max() - xs.min()
    s0 = ink_w / np.ptp(P[:, 0])

    def to_px(p, x):
        s, a, tx, ty = x
        c_, s_ = np.cos(a), np.sin(a)
        return s * (c_ * p[:, 0] - s_ * p[:, 1]) + tx, -s * (s_ * p[:, 0] + c_ * p[:, 1]) + ty

    def cost(x):
        u, v = to_px(P, x)
        return -ndimage.map_coordinates(dark, [v, u], order=1, cval=0.0).mean()

    best = None
    for s in s0 * np.linspace(0.9, 1.1, 9):
        cell = 37.0 * s                                    # one grid cell, in small-image pixels
        tx0 = xs.min() - s * P[:, 0].min()
        ty0 = ys.max() + s * P[:, 1].min()
        for dx in np.arange(-1.5, 1.51, 0.1) * cell:
            for dy in np.arange(-1.5, 1.51, 0.1) * cell:
                x = (s, 0.0, tx0 + dx, ty0 + dy)
                c = cost(x)
                if best is None or c < best[0]:
                    best = (c, x)
    res = optimize.minimize(cost, best[1], method="Nelder-Mead",
                            options={"xatol": 1e-4, "fatol": 1e-6, "maxiter": 4000})
    s, a, tx, ty = res.x
    return {"scale_px_per_mm": float(s * down), "angle_deg": float(np.degrees(a)),
            "tx_px": float(tx * down), "ty_px": float(ty * down), "mean_paint_on_paths": float(-res.fun)}


def warp_to_mm(gray, reg, extent):
    """Resample the photo onto the drawing's mm grid (PX_MM pixels per mm, y up)."""
    x0, x1, y0, y1 = extent
    W, H = int((x1 - x0) * PX_MM), int((y1 - y0) * PX_MM)
    xx, yy = np.meshgrid(x0 + (np.arange(W) + 0.5) / PX_MM, y1 - (np.arange(H) + 0.5) / PX_MM)
    s, a = reg["scale_px_per_mm"], np.radians(reg["angle_deg"])
    u = s * (np.cos(a) * xx - np.sin(a) * yy) + reg["tx_px"]
    v = -s * (np.sin(a) * xx + np.cos(a) * yy) + reg["ty_px"]
    return ndimage.map_coordinates(gray, [v, u], order=1, cval=1.0).astype(np.float32)


# ------------------------------------------------------------------ 4. score ----
def sample(img, extent, xy, r_mm=2.0):
    """Mean ink darkness (1 - grey) in a disc of r_mm around each point."""
    x0, x1, y0, y1 = extent
    r = int(round(r_mm * PX_MM))
    out = []
    for x, y in xy:
        c, rr = int((x - x0) * PX_MM), int((y1 - y) * PX_MM)
        patch = img[max(rr - r, 0):rr + r + 1, max(c - r, 0):c + r + 1]
        out.append(1.0 - float(patch.mean()) if patch.size else 0.0)
    return np.array(out)


def resample(xy, n=40):
    xy = np.asarray(xy, float)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(xy, axis=0), axis=1))]
    t = np.linspace(0, s[-1], n)
    return np.stack([np.interp(t, s, xy[:, 0]), np.interp(t, s, xy[:, 1])], 1)


def mark_width(img, extent, t, band_mm=9.0, ink_level=0.5):
    """Painted width of one mark: ink area within band_mm of the true path / path length."""
    x0, x1, y0, y1 = extent
    lo, hi = t.min(0) - band_mm, t.max(0) + band_mm
    c0, c1 = int((lo[0] - x0) * PX_MM), int((hi[0] - x0) * PX_MM)
    r0, r1 = int((y1 - hi[1]) * PX_MM), int((y1 - lo[1]) * PX_MM)
    patch = img[max(r0, 0):r1, max(c0, 0):c1]
    rr, cc = np.mgrid[max(r0, 0):max(r0, 0) + patch.shape[0], max(c0, 0):max(c0, 0) + patch.shape[1]]
    xy = np.stack([x0 + (cc + 0.5) / PX_MM, y1 - (rr + 0.5) / PX_MM], -1).reshape(-1, 2)
    near = cKDTree(t).query(xy)[0].reshape(patch.shape) < band_mm
    area = ((patch < ink_level) & near).sum() / PX_MM ** 2
    return float(area / max(np.linalg.norm(np.diff(t, axis=0), axis=1).sum(), 1.0))


def heavier_end_first(dark):
    """Paint cue: the brush lands loaded and lifts off drier -> start at the darker end."""
    k = max(2, len(dark) // 4)
    return dark[:k].mean() >= dark[-k:].mean()


def score(truth, traced, img, extent):
    T = [resample(s["xy"]) for s in truth["strokes"]]
    tid = np.concatenate([[i] * len(t) for i, t in enumerate(T)])
    tree = cKDTree(np.vstack(T))
    # assign each traced piece to the true stroke most of its points lie on
    owner, on_frac = [], []
    for s in traced:
        d, j = tree.query(s["pts"][:, :2])
        near = d < NEAR_MM
        on_frac.append(near.mean())
        owner.append(int(np.bincount(tid[j[near]]).argmax()) if near.mean() >= 0.5 else -1)
    pieces = [[k for k, o in enumerate(owner) if o == i] for i in range(len(T))]
    P = np.vstack([s["pts"][:, :2] for s in traced]) if traced else np.zeros((0, 2))
    ptree = cKDTree(P)
    covered = np.array([(ptree.query(t)[0] < NEAR_MM).mean() for t in T])
    found = covered >= 0.7
    precision = float(np.mean(np.concatenate([[f] * len(s["pts"]) for f, s in zip(np.array(on_frac) >= 0.5, traced)])))

    # best piece per true stroke = longest piece on it
    def length(p):
        return float(np.linalg.norm(np.diff(p, axis=0), axis=1).sum())
    best = {i: max(ps, key=lambda k: length(traced[k]["pts"][:, :2])) for i, ps in enumerate(pieces) if ps}

    def direction_right(k, i):
        p, t = traced[k]["pts"][:, :2], T[i]
        start_ok = np.linalg.norm(p[0] - t[0]) + np.linalg.norm(p[-1] - t[-1])
        start_bad = np.linalg.norm(p[0] - t[-1]) + np.linalg.norm(p[-1] - t[0])
        return start_ok < start_bad
    return {"T": T, "found": found, "covered": covered, "pieces": pieces, "best": best,
            "precision": precision, "direction_right": direction_right}


def kendall(true_order):
    o = np.asarray(true_order)
    n = len(o)
    conc = sum(int(np.sum(o[k + 1:] > o[k])) for k in range(n))
    return 2.0 * conc / (n * (n - 1) / 2) - 1.0


# ------------------------------------------------------------------- main ----
def main():
    import photo_to_strokes as P2S
    import order_model as OM
    os.makedirs(OUT, exist_ok=True)

    truth = read_truth()
    os.makedirs(os.path.join(RB, "ground_truth"), exist_ok=True)
    json.dump(truth, open(os.path.join(RB, "ground_truth", "rb03_truth.json"), "w"), indent=1)
    print(f"truth: {len(truth['strokes'])} strokes -> ground_truth/rb03_truth.json")

    gray = load_gray(os.path.join(RB, "photos", "rb03_grid16x12_A2.png"))
    reg = register(gray, [np.array(s["xy"]) for s in truth["strokes"]])
    print("registration:", {k: round(v, 3) for k, v in reg.items()})
    allxy = np.vstack([s["xy"] for s in truth["strokes"]])
    extent = [float(allxy[:, 0].min() - 15), float(allxy[:, 0].max() + 15),
              float(allxy[:, 1].min() - 15), float(allxy[:, 1].max() + 15)]
    img = warp_to_mm(gray, reg, extent)
    del gray

    traced, _, _ = P2S.photo_to_strokes(img, extent, join=True)
    print(f"traced: {len(traced)} pieces")
    learned = OM.apply(traced, OM.OrderModel.load(os.path.join(SC, "ai", "models", "order_model.json")))
    sc = score(truth, traced, img, extent)
    T, best = sc["T"], sc["best"]
    true_order = [s["order"] for s in truth["strokes"]]

    # order + direction of the best piece per found stroke, for each method
    found_ids = [i for i in range(len(T)) if sc["found"][i] and i in best]
    rule_pos = {id(traced[k]): traced[k]["order"] for k in range(len(traced))}
    key = lambda s: tuple(np.round(s["pts"][:3, :2].ravel(), 3))        # noqa: E731
    learned_by_geom = {}
    for s in learned:
        learned_by_geom[tuple(sorted([key(s), key({"pts": s["pts"][::-1]})]))] = s
    methods = {}
    # top-left rule (what photo_to_strokes does on its own)
    seq = sorted(found_ids, key=lambda i: rule_pos[id(traced[best[i]])])
    methods["Rule: top-left, upper end first"] = {
        "tau": kendall([true_order[i] for i in seq]),
        "dir": float(np.mean([sc["direction_right"](best[i], i) for i in found_ids]))}
    # learned order model (trained on our Vive recordings)
    lp, ld = {}, []
    for i in found_ids:
        s0 = traced[best[i]]
        s = learned_by_geom[tuple(sorted([key(s0), key({"pts": s0["pts"][::-1]})]))]
        lp[i] = s["order"]
        p, t = s["pts"][:, :2], T[i]
        ld.append(np.linalg.norm(p[0] - t[0]) + np.linalg.norm(p[-1] - t[-1])
                  < np.linalg.norm(p[0] - t[-1]) + np.linalg.norm(p[-1] - t[0]))
    seq = sorted(found_ids, key=lambda i: lp[i])
    methods["Learned order model (our recordings)"] = {"tau": kendall([true_order[i] for i in seq]),
                                                      "dir": float(np.mean(ld))}
    # paint cue on the traced piece: start at the darker end
    pd = []
    for i in found_ids:
        p = traced[best[i]]["pts"][:, :2]
        rev = not heavier_end_first(sample(img, extent, resample(p)))
        q = p[::-1] if rev else p
        t = T[i]
        pd.append(np.linalg.norm(q[0] - t[0]) + np.linalg.norm(q[-1] - t[-1])
                  < np.linalg.norm(q[0] - t[-1]) + np.linalg.norm(q[-1] - t[0]))
    methods["Paint cue: darker end first (traced)"] = {"tau": None, "dir": float(np.mean(pd))}

    # paint cue on the TRUE path (isolates the cue from tracing errors)
    dark = [sample(img, extent, t) for t in T]
    true_dir = [heavier_end_first(d) for d in dark]
    methods["Paint cue: darker end first (true path)"] = {"tau": None, "dir": float(np.mean(true_dir))}

    ink = np.array([d.mean() for d in dark])
    since = np.array([s["since_dip"] for s in truth["strokes"]])
    cols = np.array([s["col"] for s in truth["strokes"]])
    by_row = [float(ink[since == r].mean()) for r in range(12)]
    visible = ink > 0.08
    dir_by_row = [float(np.mean(np.array(true_dir)[(since == r) & visible])) if ((since == r) & visible).any()
                  else None for r in range(12)]
    width = np.array([mark_width(img, extent, t) for t in T])
    width_by_row = [float(np.median(width[(since == r) & visible])) if ((since == r) & visible).any() else None
                    for r in range(12)]
    # order from paint alone, inside one dip: the heavier the mark, the earlier it was painted
    taus = []
    for c in range(1, 17):
        m = (cols == c) & visible
        if m.sum() >= 3:
            idx = np.nonzero(m)[0]
            seq = idx[np.argsort(-ink[idx])]
            taus.append(kendall([true_order[i] for i in seq]))
    methods["Paint cue: heavier mark first (within one dip)"] = {"tau": float(np.mean(taus)), "dir": None,
                                                                 "columns": len(taus)}

    res = {"source": "robot", "photo": "photos/rb03_grid16x12_A2.png", "registration": reg,
           "n_true": len(T), "n_pieces": len(traced),
           "found": int(sc["found"].sum()), "found_fraction": float(sc["found"].mean()),
           "visible_in_photo": int(visible.sum()),
           "found_of_visible": float(sc["found"][visible].mean()),
           "pieces_per_found_stroke": float(np.mean([len(sc["pieces"][i]) for i in found_ids])),
           "traced_on_truth": sc["precision"],
           "methods": methods,
           "ink_by_strokes_since_dip": by_row, "paint_cue_right_by_strokes_since_dip": dir_by_row,
           "mark_width_mm_by_strokes_since_dip": width_by_row,
           "per_stroke": [{"id": s["id"], "since_dip": s["since_dip"], "ink": round(float(ink[i]), 3),
                           "width_mm": round(float(width[i]), 2), "visible": bool(visible[i]),
                           "covered": round(float(sc["covered"][i]), 2), "pieces": len(sc["pieces"][i]),
                           "paint_cue_right": bool(true_dir[i])} for i, s in enumerate(truth["strokes"])]}
    json.dump(res, open(os.path.join(OUT, "rb03_benchmark.json"), "w"), indent=1)
    np.savez_compressed(os.path.join(OUT, "rb03_registered.npz"), img=(img * 255).astype(np.uint8),
                        extent=np.array(extent))
    json.dump({"strokes": [{"pts": s["pts"][:, :2].round(2).tolist(), "order": s["order"]} for s in traced]},
              open(os.path.join(OUT, "rb03_traced.json"), "w"))

    print(f"found {res['found']}/192 true strokes ({res['found_of_visible']:.0%} of the {res['visible_in_photo']} "
          f"visible in the photo), {res['pieces_per_found_stroke']:.2f} pieces each; "
          f"{res['traced_on_truth']:.0%} of traced ink lies on a true stroke")
    for k, v in methods.items():
        tau = "" if v["tau"] is None else f"order tau {v['tau']:+.2f}   "
        dr = "" if v["dir"] is None else f"direction right {v['dir']:.0%}"
        print(f"  {k:48s} {tau}{dr}")
    print("ink by strokes since dip:", [round(x, 2) for x in by_row])
    print("mark width (mm):", [None if x is None else round(x, 1) for x in width_by_row])
    figures(truth, traced, img, extent, res)


# ---------------------------------------------------------------- figures ----
def figures(truth, traced, img, extent, res):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    sys.path.insert(0, os.path.join(SC, "..", "Docs", "readme"))
    import make_media as M                                  # same colours and style as the README
    docs = os.path.join(SC, "..", "Docs", "readme")

    # 1. the benchmark: photo, true paths, what the tracer found
    fig, ax = plt.subplots(figsize=(11, 7.4))
    ax.imshow(img, cmap="gray", extent=extent, vmin=0, vmax=1, alpha=0.55)
    for s in truth["strokes"]:
        p = np.array(s["xy"])
        ax.plot(p[:, 0], p[:, 1], color=M.BLUE, lw=1.1)
        ax.plot(*p[0], "o", color=M.BLUE, ms=2.8)
    for s in traced:
        p = s["pts"][:, :2]
        ax.plot(p[:, 0], p[:, 1], color=M.ORANGE, lw=0.6)
    ax.set_xlim(extent[0], extent[1]); ax.set_ylim(extent[2], extent[3]); ax.set_aspect("equal")
    ax.set_xticks([]); ax.set_yticks([]); ax.grid(False)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.set_title(f"Robot brush grid: {res['n_true']} true paths (blue, dot = brush lands) and "
                 f"{res['n_pieces']} traced pieces (orange) on the photo", loc="left", fontsize=10.5)
    fig.tight_layout()
    fig.savefig(os.path.join(docs, "robot_brush_benchmark.png"), dpi=110)
    fig.savefig(os.path.join(OUT, "rb03_benchmark.png"), dpi=110)
    plt.close(fig)

    # 2. paint: ink and mark width vs strokes since the dip; direction accuracy per method
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.5), gridspec_kw={"width_ratios": [1, 1, 1.35]})
    x = np.arange(1, 13)
    per = res["per_stroke"]
    for ax, key, lab in [(axes[0], "ink", "paint on the mark (0 = white, 1 = black)"),
                         (axes[1], "width_mm", "painted width (mm)")]:
        for r in range(12):
            v = [p[key] for p in per if p["since_dip"] == r and (key == "ink" or p["visible"])]
            ax.plot(np.full(len(v), r + 1) + np.random.default_rng(r).uniform(-0.18, 0.18, len(v)), v, "o",
                    ms=2.6, color=M.GREY, alpha=0.7)
        m = res["ink_by_strokes_since_dip"] if key == "ink" else res["mark_width_mm_by_strokes_since_dip"]
        ok = [i for i, v in enumerate(m) if v is not None]
        ax.plot(x[ok], [m[i] for i in ok], color=M.BLUE, lw=2)
        ax.set_xticks(x)
        ax.set_xlabel("stroke number after dipping the brush")
        ax.set_title(lab, loc="left", fontsize=10)
    meth = [(k, v["dir"]) for k, v in res["methods"].items() if v["dir"] is not None]
    colors = [M.GREY, M.BLUE, "#2e9d5b", "#2e9d5b"]
    y = np.arange(len(meth))[::-1]
    axes[2].barh(y, [m[1] * 100 for m in meth], color=colors[:len(meth)], height=0.62,
                 edgecolor=M.SURFACE, linewidth=2)
    for yi, m in zip(y, meth):
        axes[2].text(m[1] * 100 + 1.5, yi, f"{m[1] * 100:.0f}%", va="center", fontsize=9)
    axes[2].axvline(50, color=M.INK2, lw=1, ls=(0, (3, 3)))
    axes[2].set_yticks(y, [m[0].replace(" (", "\n(") for m in meth], fontsize=8.5)
    axes[2].set_xlim(0, 105)
    axes[2].set_xlabel("strokes started from the right end (%)")
    axes[2].set_title("Which end did the brush start from?", loc="left", fontsize=10)
    axes[2].grid(axis="y", visible=False)
    fig.suptitle("The brush runs dry: paint and width fall with every stroke after a dip, and the heavy end "
                 "shows where it landed", x=0.01, ha="left", fontweight="bold", fontsize=11)
    fig.tight_layout(rect=(0, 0, 1, 0.92))
    fig.savefig(os.path.join(docs, "robot_brush_paint.png"), dpi=150)
    fig.savefig(os.path.join(OUT, "rb03_paint.png"), dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    main()
