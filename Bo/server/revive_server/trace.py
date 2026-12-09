"""
Photo -> pen strokes, tuned for detail. Bo's own version of the team's photo_to_strokes.

The team's tracer (repo_tmp/stroke_capture/pipeline/photo_to_strokes.py) is reused for its
skeleton walker and its stroke format; it is not changed. What this module does differently,
and why (measured on a real upload, IMG 2880):

  ink      colour-aware darkness (the darkest channel), with the paper's own brightness
           flattened out, then a hysteresis threshold. Blue or coloured ink and uneven light
           stay ink; a single global Otsu on grey loses faint or coloured line parts.
  detail   traced at 6 px/mm instead of 4, so close parallel lines (hatching, scribbles)
           stay apart instead of merging into one blob.
  spurs    the little side branches that skeletonising a thick line makes are removed.
  crossing every line is split where another line touches it; the pieces are joined again
           when they continue smoothly, like the team's join_pieces, but fast enough for
           thousands of pieces.
  short    pieces down to 1.5 mm are kept. The team's default drops everything under 10 mm,
           which removed 844 of 1064 pieces on IMG 2880: petals, hatching, the vase's
           scribbles, the candle details.
"""

from __future__ import annotations

import math

import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree
from skimage import filters, morphology

TRACER = "detail-2"  # stored with each project; a project made by an older tracer can be re-analysed
PX_PER_MM = 6.0
MAX_PIXELS = 12_000_000  # big custom sheets trace at a lower resolution so a request stays quick
MIN_LEN_MM = 1.5
JOIN_GAP_MM = 1.5
JOIN_TURN_DEG = 40.0


def trace_px_per_mm(width_mm: float, height_mm: float) -> float:
    return min(PX_PER_MM, math.sqrt(MAX_PIXELS / (width_mm * height_mm)))


def ink_darkness(rgb: np.ndarray, px_per_mm: float) -> np.ndarray:
    """RGB in [0, 1] -> ink darkness in [0, 1] (0 = paper), with uneven lighting removed."""
    v = rgb.min(axis=2) if rgb.ndim == 3 else rgb
    # paper brightness: close away anything narrower than ~25 mm on a coarse grid, then blur
    k = max(1, round(px_per_mm))
    H, W = v.shape
    small = v[: H - H % k or H, : W - W % k or W]
    if k > 1 and small.shape[0] >= k and small.shape[1] >= k:
        small = small.reshape(small.shape[0] // k, k, small.shape[1] // k, k).mean(axis=(1, 3))
    size = max(3, round(25 * px_per_mm / k))
    bg = ndimage.grey_closing(small, size=(size, size), mode="nearest")
    bg = ndimage.gaussian_filter(bg, sigma=size / 4, mode="nearest")
    bg = ndimage.zoom(bg, (H / bg.shape[0], W / bg.shape[1]), order=1, mode="nearest")[:H, :W]
    if bg.shape != v.shape:  # zoom rounding
        bg = np.pad(bg, ((0, H - bg.shape[0]), (0, W - bg.shape[1])), mode="edge")
    return np.clip(1.0 - v / np.maximum(bg, 0.05), 0.0, 1.0)


def ink_mask(dark: np.ndarray, px_per_mm: float) -> np.ndarray:
    if dark.max() < 0.12:  # blank paper
        return np.zeros(dark.shape, bool)
    hi = max(0.18, float(filters.threshold_otsu(dark)))
    m = filters.apply_hysteresis_threshold(dark, hi * 0.5, hi)  # faint parts of a line stay if they touch dark ones
    dust = max(4, int(0.4 * px_per_mm**2))  # ~0.4 mm²
    m = morphology.remove_small_objects(m, max_size=dust, connectivity=2)
    m = morphology.remove_small_holes(m, max_size=max(2, int(0.25 * px_per_mm**2)))  # pin holes in thick ink
    return m


def _pieces(mask, P, px_per_mm):
    """Skeleton -> pixel paths (row, col) via the team's walker, without spurs."""
    skel = morphology.skeletonize(mask)
    paths = [np.asarray(p) for p in P.trace_skeleton(skel)]
    paths = [p for p in paths if len(p) >= 2]
    dist = ndimage.distance_transform_edt(mask)
    owner = np.full(mask.shape, -1, int)
    for i, p in enumerate(paths):
        owner[p[:, 0], p[:, 1]] = i

    def attached(i, rc):
        r, c_ = rc
        nb = owner[max(0, r - 1) : r + 2, max(0, c_ - 1) : c_ + 2]
        return bool(((nb >= 0) & (nb != i)).any())

    keep = []
    for i, p in enumerate(paths):
        length = np.linalg.norm(np.diff(p, axis=0), axis=1).sum() / px_per_mm
        a, b = attached(i, tuple(p[0])), attached(i, tuple(p[-1]))
        width = 2 * float(dist[p[:, 0], p[:, 1]].max()) / px_per_mm
        if a != b and length < max(0.8, 1.2 * width):  # a spur: hangs off a line, free at the other end
            continue
        keep.append(p)
    return keep, dist


def _join(pieces, P, gap_mm=JOIN_GAP_MM, turn_deg=JOIN_TURN_DEG):
    """Join pieces whose ends meet and continue smoothly. pieces: list of (xy (n,2), width (n,))."""
    n = len(pieces)
    if n < 2:
        return pieces
    pos = np.array([pieces[i][0][-1 if e else 0] for i in range(n) for e in (0, 1)])
    out = np.array([P._out_dir(pieces[i][0], bool(e), look_mm=3.0) for i in range(n) for e in (0, 1)])
    cos_max = math.cos(math.radians(turn_deg))
    cand = []
    for a, b in cKDTree(pos).query_pairs(gap_mm):
        if a // 2 == b // 2:
            continue
        turn = -float(out[a] @ out[b])
        d = pos[b] - pos[a]
        g = float(np.hypot(*d))
        if g > 0.5:
            turn = min(turn, float(d @ out[a]) / g, float(-d @ out[b]) / g)  # the gap itself runs that way
        if turn >= cos_max:
            cand.append((g / gap_mm + (1 - turn), a, b))
    cand.sort()
    link = {}
    root = list(range(n))

    def find(x):
        while root[x] != x:
            root[x] = root[root[x]]
            x = root[x]
        return x

    for _, a, b in cand:
        if a in link or b in link:
            continue
        ra, rb = find(a // 2), find(b // 2)
        if ra == rb:  # would close a ring of pieces: leave it open
            continue
        link[a], link[b] = b, a
        root[ra] = rb

    done = [False] * n
    joined = []

    def chain(start_piece, start_end):
        """Walk from a piece entered at start_end (0 = its start) along the links."""
        xs, ws = [], []
        i, e = start_piece, start_end
        while True:
            done[i] = True
            xy, w = pieces[i]
            if e == 1:
                xy, w = xy[::-1], w[::-1]
            xs.append(xy)
            ws.append(w)
            exit_end = 2 * i + (1 - e)
            nxt = link.get(exit_end)
            if nxt is None or done[nxt // 2]:
                break
            i, e = nxt // 2, nxt % 2
        return np.concatenate(xs), np.concatenate(ws)

    for i in range(n):  # chains start at a piece end that has no link
        if done[i]:
            continue
        if 2 * i not in link:
            joined.append(chain(i, 0))
        elif 2 * i + 1 not in link:
            joined.append(chain(i, 1))
    for i in range(n):  # anything left is part of a chain started elsewhere; should not happen (no rings)
        if not done[i]:
            joined.append(chain(i, 0))
    return joined


def photo_to_strokes(rgb: np.ndarray, width_mm: float, height_mm: float, P, min_len_mm: float = MIN_LEN_MM):
    """
    rgb: the sheet, (H, W, 3) or (H, W) in [0, 1], covering width_mm x height_mm.
    P: the team's photo_to_strokes module (its walker, helpers and `common`).
    Returns the team's stroke dicts (same keys, ids, direction and order rules) and the ink mask.
    """
    c = P.c
    H, W = rgb.shape[:2]
    ppm = W / width_mm
    sx, sy = width_mm / W, height_mm / H
    mask = ink_mask(ink_darkness(rgb, ppm), ppm)
    paths, dist = _pieces(mask, P, ppm)
    pieces = []
    for rc in paths:
        rc = rc.astype(float)
        xy = np.stack([(rc[:, 1] + 0.5) * sx, height_mm - (rc[:, 0] + 0.5) * sy], 1)
        width = 2 * dist[rc[:, 0].astype(int), rc[:, 1].astype(int)] * (sx + sy) / 2
        if len(xy) > 7:  # smooth the pixel staircase, ends kept in place
            kern = np.ones(5) / 5
            xy = np.stack([np.convolve(np.pad(xy[:, i], 2, mode="edge"), kern, "valid") for i in range(2)], 1)
        pieces.append((xy, width))
    pieces = _join(pieces, P)

    strokes = []
    for k, (xy, width) in enumerate(pieces):
        r = c.resample(xy, [width])
        if r is None or c.path_length(r) < min_len_mm:
            continue
        xy_r, w_r = r[:, :2], r[:, 2]
        a, b = xy_r[0], xy_r[-1]  # direction: start at the upper end, or the left end if nearly level (team rule)
        if (b[1] > a[1] + 5) or (abs(b[1] - a[1]) <= 5 and b[0] < a[0]):
            xy_r, w_r = xy_r[::-1], w_r[::-1]
        pts = np.zeros((len(xy_r), len(c.COLS)), np.float32)
        pts[:, :2] = xy_r
        strokes.append(
            {
                "id": f"photo_{k:03d}",
                "session": "photo",
                "person": None,
                "synthetic": False,
                "from_photo": True,
                "width_mm": w_r.round(2).tolist(),
                "pts": pts,
            }
        )
    strokes.sort(key=lambda s: (-round(float(s["pts"][0, 1]) / 20), float(s["pts"][0, 0])))  # team's order rule
    for i, s in enumerate(strokes):
        s["order"] = i
    return strokes, mask
