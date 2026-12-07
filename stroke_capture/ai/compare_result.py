#!/usr/bin/env python3
"""
compare_result.py - step 5 of the AI plan: close the loop.  Did the robot redraw it?

Compares the photo of the ORIGINAL drawing with a photo of what the ROBOT drew, on the same
mm grid, and scores the whole pipeline (photo step + order model + manner model + robot),
not just one model:

    chamfer_mm      average distance between the two drawings' lines (both ways), mm. 0 = identical
    coverage        share of the original's ink that the robot reproduced (within --tol mm)
    precision       share of the robot's ink that belongs to the original (within --tol mm)
    width_ratio     robot line width / original line width (pressure shows up as width)
    ssim            structural similarity of the two images (1 = identical), after a slight blur

Each photo is either already a flat scan (give --extent) or a phone photo rectified from the
sheet's 4 corner crosses (--corners "u,v u,v u,v u,v" bottom-left, bottom-right, top-right,
top-left, in pixels; --size W H in mm).  With --recon, the scores and the robot photo are
written into a reconstruction JSON so the re:VIVE site shows them next to the input.

    python ai/compare_result.py original.png robot.jpg --extent 0 190 0 190 \
        --result-corners "102,1880 2290,1850 2270,120 120,140" --size 180 180 --recon <run>/recon/house.json
"""
import argparse
import json
import os
import shutil
import sys

import numpy as np
from scipy import ndimage
from skimage import filters, metrics, transform

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "pipeline"))
import photo_to_strokes as P  # noqa: E402

PX = 4.0          # px per mm of the comparison grid


def to_grid(path, extent=None, corners=None, size=None, grid=None):
    """Photo -> ink mask on a PX px/mm grid covering `grid` = [x0, x1, y0, y1] mm."""
    gray = P.load_gray(path)
    if corners:
        gray, extent = P.rectify(gray, corners, size, PX)
    if extent is None:
        raise SystemExit(f"{path}: give --extent or --corners/--size")
    x0, x1, y0, y1 = grid or extent
    H, W = int(round((y1 - y0) * PX)), int(round((x1 - x0) * PX))
    ex0, ex1, ey0, ey1 = extent
    rows = (ey1 - (y1 - (np.arange(H) + 0.5) / PX)) / (ey1 - ey0) * gray.shape[0] - 0.5     # grid -> photo pixels
    cols = ((x0 + (np.arange(W) + 0.5) / PX) - ex0) / (ex1 - ex0) * gray.shape[1] - 0.5
    rr, cc = np.meshgrid(rows, cols, indexing="ij")
    g = ndimage.map_coordinates(gray, [rr, cc], order=1, cval=1.0)
    return P.ink_mask(g), g


def compare(m_in, m_out, tol_mm=1.5):
    if not m_in.any() or not m_out.any():
        raise SystemExit("no ink found in one of the images")
    d_to_in = ndimage.distance_transform_edt(~m_in) / PX          # mm from every pixel to the original's ink
    d_to_out = ndimage.distance_transform_edt(~m_out) / PX
    a, b = d_to_in[m_out], d_to_out[m_in]
    sk_in = P.morphology.skeletonize(m_in); sk_out = P.morphology.skeletonize(m_out)
    width = lambda m, sk: m.sum() / max(sk.sum(), 1) / PX          # ink area / centre-line length = mean width (mm)
    blur = lambda m: filters.gaussian(m.astype(float), sigma=PX * 0.75)
    return {"chamfer_mm": round(float((a.mean() + b.mean()) / 2), 2),
            "coverage": round(float((b <= tol_mm).mean()), 3),
            "precision": round(float((a <= tol_mm).mean()), 3),
            "width_ratio": round(float(width(m_out, sk_out) / max(width(m_in, sk_in), 1e-6)), 2),
            "ssim": round(float(metrics.structural_similarity(blur(m_in), blur(m_out), data_range=1.0)), 3)}


def overlay(path, m_in, m_out):
    from PIL import Image
    img = np.full(m_in.shape + (3,), 255, np.uint8)
    img[m_in & ~m_out] = (10, 108, 255)        # original only (missed): blue
    img[m_out & ~m_in] = (208, 52, 79)         # robot only (extra): red
    img[m_in & m_out] = (40, 40, 40)           # both: dark
    Image.fromarray(img).save(path)


def corners_arg(s):
    return [tuple(map(float, p.split(","))) for p in s.split()] if s else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("original"); ap.add_argument("result")
    ap.add_argument("--extent", type=float, nargs=4, default=None, help="mm extent of the original (flat scan)")
    ap.add_argument("--corners", default=None, help="corner crosses of the original photo")
    ap.add_argument("--result-extent", type=float, nargs=4, default=None)
    ap.add_argument("--result-corners", default=None, help="corner crosses of the robot photo")
    ap.add_argument("--size", type=float, nargs=2, default=None, help="mm between the corner crosses")
    ap.add_argument("--tol", type=float, default=1.5)
    ap.add_argument("--recon", default=None, help="reconstruction JSON to update (site)")
    ap.add_argument("--out", default=None, help="overlay PNG (default <result>_compare.png)")
    a = ap.parse_args()
    m_in, _ = to_grid(a.original, a.extent, corners_arg(a.corners), a.size)
    grid = a.extent or [0.0, a.size[0], 0.0, a.size[1]]
    m_out, _ = to_grid(a.result, a.result_extent, corners_arg(a.result_corners), a.size, grid)
    r = compare(m_in, m_out, a.tol)
    out = a.out or os.path.splitext(a.result)[0] + "_compare.png"
    overlay(out, m_in, m_out)
    print(json.dumps(r, indent=1)); print("overlay (blue = missed, red = extra):", out)
    if a.recon:
        rec = json.load(open(a.recon))
        dst = os.path.join(os.path.dirname(a.recon), os.path.basename(a.result))
        if os.path.abspath(dst) != os.path.abspath(a.result):
            shutil.copy2(a.result, dst)
        rec["robot_photo"] = os.path.basename(a.result)
        rec["metrics"] = {**(rec.get("metrics") or {}), **{f"robot {k}": v for k, v in r.items()}}
        json.dump(rec, open(a.recon, "w"))
        print("updated", a.recon)


if __name__ == "__main__":
    main()
