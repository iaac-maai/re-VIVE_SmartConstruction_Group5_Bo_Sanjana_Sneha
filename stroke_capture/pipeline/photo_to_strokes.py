#!/usr/bin/env python3
"""
photo_to_strokes.py - step "take a picture, turn it into data".

Photo (or scan) of a drawing  ->  separate strokes as point lists in mm.

How (classical image processing, no AI yet):
  1. ink mask        dark pixels = ink (Otsu threshold), small specks removed
  2. skeleton        every line thinned to 1 pixel wide (its centre line)
  3. trace           follow the skeleton from end to end; at a crossing, continue in the
                     straightest direction, so crossing strokes stay separate
  4. order + direction  a photo does not show which stroke came first or which way the
                     pen went: we GUESS (top-left first, each stroke starts at its upper/left
                     end). Later the model can learn this; for now it is a known limitation.
  5. width           the ink width along each stroke (from the distance transform), kept
                     for the next model version: on real photos width carries pressure.

Scale: give one of
  --extent x0 x1 y0 y1   board coordinates (mm) of the image's left, right, bottom, top edges
  --mm-per-px s          uniform scale, origin bottom-left
  --corners "u1,v1 u2,v2 u3,v3 u4,v4" --size W H
                         pixel positions of the sheet corners (bottom-left, bottom-right,
                         top-right, top-left) in a phone photo + sheet size in mm; the
                         photo is rectified first (perspective removed)

    python photo_to_strokes.py sheet.jpg --corners "112,1830 2410,1795 2380,95 140,120" --size 420 297 --out photo_strokes.json
"""
import argparse
import math

import numpy as np
from skimage import filters, io, morphology, transform
from scipy import ndimage

import common as c

NB = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


def load_gray(path):
    img = io.imread(path)
    if img.ndim == 3:
        img = img[..., :3].mean(-1)
    return img.astype(float) / (255.0 if img.max() > 1 else 1.0)


def rectify(gray, corners_px, size_mm, px_per_mm=4.0):
    W, H = size_mm
    dst = np.array([[0, H * px_per_mm], [W * px_per_mm, H * px_per_mm], [W * px_per_mm, 0], [0, 0]])
    src = np.array(corners_px, float)            # (col, row) = (u, v)
    tf = transform.ProjectiveTransform()
    tf.estimate(dst, src)
    out = transform.warp(gray, tf, output_shape=(int(H * px_per_mm), int(W * px_per_mm)), cval=1.0)
    return out, [0.0, float(W), 0.0, float(H)]


def ink_mask(gray, min_area_px=30):
    th = filters.threshold_otsu(gray)
    m = gray < th
    m = morphology.remove_small_objects(m, max_size=min_area_px)
    return morphology.closing(m, morphology.disk(1)).astype(bool)


def trace_skeleton(skel):
    """Skeleton pixels -> list of pixel paths (row, col)."""
    sk = skel.copy()
    H, W = sk.shape

    def nbrs(r, c_):
        return [(r + dr, c_ + dc) for dr, dc in NB if 0 <= r + dr < H and 0 <= c_ + dc < W and sk[r + dr, c_ + dc]]

    deg = ndimage.convolve(sk.astype(int), np.ones((3, 3), int), mode="constant") - 1
    deg[~sk] = 0
    visited = np.zeros_like(sk, bool)
    paths = []

    def walk(start, first):
        path = [start, first]
        visited[start] = visited[first] = True
        while True:
            r, c_ = path[-1]
            cand = [p for p in nbrs(r, c_) if not visited[p]]
            if not cand:
                break
            if len(cand) > 1:                    # crossing: go straightest
                d0 = np.subtract(path[-1], path[max(0, len(path) - 6)])
                ang = lambda p: abs(math.atan2(*(np.subtract(p, path[-1]))) - math.atan2(*d0)) if d0.any() else 0
                cand.sort(key=lambda p: min(ang(p), 2 * math.pi - ang(p)))
            nxt = cand[0]
            visited[nxt] = True
            path.append(nxt)
        return path

    ends = list(zip(*np.where((deg == 1) & sk)))
    for e in ends:
        if visited[e]:
            continue
        for n in nbrs(*e):
            if not visited[n]:
                paths.append(walk(e, n))
                break
    # closed loops (no end points left)
    for p in zip(*np.where(sk & ~visited)):
        if visited[p]:
            continue
        nb = [n for n in nbrs(*p) if not visited[n]]
        if nb:
            paths.append(walk(p, nb[0]))
    return paths


def photo_to_strokes(gray, extent, min_len_mm=10.0):
    x0, x1, y0, y1 = extent
    H, W = gray.shape
    sx, sy = (x1 - x0) / W, (y1 - y0) / H
    mask = ink_mask(gray)
    skel = morphology.skeletonize(mask)
    dist = ndimage.distance_transform_edt(mask)
    strokes = []
    for k, path in enumerate(trace_skeleton(skel)):
        rc = np.array(path, float)
        xy = np.stack([x0 + (rc[:, 1] + 0.5) * sx, y1 - (rc[:, 0] + 0.5) * sy], 1)
        width = 2 * dist[rc[:, 0].astype(int), rc[:, 1].astype(int)] * (sx + sy) / 2
        # smooth pixel staircase before resampling
        if len(xy) > 7:
            kern = np.ones(5) / 5
            xy = np.stack([np.convolve(np.pad(xy[:, i], 2, mode="edge"), kern, "valid") for i in range(2)], 1)
        r = c.resample(xy, [width])
        if r is None or c.path_length(np.c_[r[:, :2], np.zeros((len(r), 6))]) < min_len_mm:
            continue
        xy_r, w_r = r[:, :2], r[:, 2]
        # direction guess: start at the upper end, or the left end if nearly level
        a, b = xy_r[0], xy_r[-1]
        if (b[1] > a[1] + 5) or (abs(b[1] - a[1]) <= 5 and b[0] < a[0]):
            xy_r, w_r = xy_r[::-1], w_r[::-1]
        pts = np.zeros((len(xy_r), len(c.COLS)), np.float32)
        pts[:, :2] = xy_r
        strokes.append({"id": f"photo_{k:03d}", "session": "photo", "person": None, "synthetic": False,
                        "from_photo": True, "width_mm": w_r.round(2).tolist(), "pts": pts})
    # order guess: top to bottom, then left to right (by start point, 20 mm rows)
    strokes.sort(key=lambda s: (-round(float(s["pts"][0, 1]) / 20), float(s["pts"][0, 0])))
    for i, s in enumerate(strokes):
        s["order"] = i
    return strokes, mask, skel


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("--extent", type=float, nargs=4, default=None)
    ap.add_argument("--mm-per-px", type=float, default=None)
    ap.add_argument("--corners", default=None)
    ap.add_argument("--size", type=float, nargs=2, default=None)
    ap.add_argument("--out", default="photo_strokes.json")
    a = ap.parse_args()
    gray = load_gray(a.image)
    if a.corners:
        corners = [tuple(map(float, p.split(","))) for p in a.corners.split()]
        gray, extent = rectify(gray, corners, a.size)
    elif a.extent:
        extent = a.extent
    else:
        s = a.mm_per_px or 0.25
        extent = [0.0, gray.shape[1] * s, 0.0, gray.shape[0] * s]
    strokes, _, _ = photo_to_strokes(gray, extent)
    c.save_strokes(a.out, strokes, {"source_image": a.image, "extent": extent,
                                    "note": "order and direction are guesses; manner not yet filled"})
    print(f"Found {len(strokes)} strokes -> {a.out}")


if __name__ == "__main__":
    main()
