"""Repair a session whose board drifted (SteamVR tracking shifted after the board was calibrated).

Symptom: while drawing, the tip reads far below the board (e.g. -20 mm), so hovering counts as
drawing and depths are wrong.  The raw recording is fine; only the board height is off.

Idea: when the pen draws it glides sideways over the board with little vertical motion.  In a
sliding window we take those gliding samples and find the lowest dense height cluster: that is
where the board surface really was at that moment.  The board is then shifted along its normal
to follow that surface over time, and strokes are detected again.

    python process.py data/sessions/<id>/raw.jsonl.gz --relevel     (then: python stroke_db.py add data/sessions/<id>)
    python relevel.py data/sessions/<id>/raw.jsonl.gz               (just print the surface profile)

A constant board tilt is fitted as well (tracking can rotate slightly, not only shift).
The profile is stored in strokes.json -> session.board.relevel = {t, dz, tilt} so the website applies
the same correction to the pen motion.
"""
import sys

import numpy as np

TARGET_MM = -1.0       # where gliding contact should sit after the repair (just under d_on)


def surface_profile(local, extent=None, window_s=10.0, step_s=2.0, margin_mm=15.0):
    """local: samples with t and p = board-local [x, y, z].  Returns (t, surface_z) lists."""
    smp = [s for s in local if s.get("valid", True)]
    if len(smp) < 50:
        return [], []
    T = np.array([s["t"] for s in smp])
    L = np.array([s["p"] for s in smp], float)
    k = 5
    v = np.zeros_like(L)
    dt = np.maximum(T[k:] - T[:-k], 1e-3)
    v[k // 2:k // 2 + len(dt)] = (L[k:] - L[:-k]) / dt[:, None]
    vxy, vz = np.hypot(v[:, 0], v[:, 1]), np.abs(v[:, 2])
    ok = (vxy > 20) & (vz < 0.25 * vxy) & (vz < 25)
    if extent:
        m = margin_mm
        ok &= (L[:, 0] > extent[0] - m) & (L[:, 0] < extent[1] + m) & (L[:, 1] > extent[2] - m) & (L[:, 1] < extent[3] + m)
    ts = np.arange(T[0], T[-1] + step_s, step_s)
    surf = np.full(len(ts), np.nan)
    for i, t in enumerate(ts):
        z = L[ok & (np.abs(T - t) <= window_s / 2), 2]
        if len(z) < 30:
            continue
        edges = np.arange(np.floor(z.min()), np.ceil(z.max()) + 2, 1.0)
        h = np.convolve(np.histogram(z, bins=edges)[0], [1, 2, 1], "same")
        c = edges[int(np.argmax(h >= 0.3 * h.max()))] + 0.5     # lowest dense cluster
        surf[i] = np.median(z[np.abs(z - c) <= 3])
    good = ~np.isnan(surf)
    if not good.any():
        return [], []
    surf = np.interp(ts, ts[good], surf[good])
    surf = np.array([np.median(surf[max(0, i - 1):i + 2]) for i in range(len(surf))])   # despike
    return [round(float(t), 2) for t in ts], [round(float(z), 2) for z in surf]


def _gliding_near_surface(local, t, s, extent, band=5.0):
    pts = []
    smp = [x for x in local if x.get("valid", True)]
    for i in range(5, len(smp) - 5):
        a, b, c = smp[i - 5], smp[i], smp[i + 5]
        dt = max(c["t"] - a["t"], 1e-3)
        vxy = np.hypot(c["p"][0] - a["p"][0], c["p"][1] - a["p"][1]) / dt
        vz = abs(c["p"][2] - a["p"][2]) / dt
        if vxy > 20 and vz < 0.25 * vxy and vz < 25 and abs(b["p"][2] - np.interp(b["t"], t, s)) < band:
            pts.append((b["p"][0], b["p"][1], b["p"][2] - np.interp(b["t"], t, s)))
    return np.array(pts)


def relevel_dz(local, extent=None, max_tilt_deg=10.0):
    """How the board moved: a constant tilt (dz/dx, dz/dy) plus a height that changes over time.
    corrected z = z - (tilt_x*x + tilt_y*y) - dz(t)."""
    tilt = [0.0, 0.0]
    for _ in range(2):                       # height profile <-> tilt, alternate twice
        cur = apply(local, {"t": [0.0], "dz": [0.0], "tilt": tilt})
        t, s = surface_profile(cur, extent)
        if not t:
            break
        P = _gliding_near_surface(cur, t, s, extent)
        if len(P) < 200:
            break
        A = np.c_[P[:, 0], P[:, 1], np.ones(len(P))]
        for _ in range(3):                   # robust plane fit (drop worst residuals)
            c, *_ = np.linalg.lstsq(A, P[:, 2], rcond=None)
            r = np.abs(P[:, 2] - A @ c)
            keep = r <= max(1.0, np.percentile(r, 80))
            A, P = A[keep], P[keep]
        if np.degrees(np.arctan(np.hypot(c[0], c[1]))) > max_tilt_deg:
            break
        tilt = [tilt[0] + float(c[0]), tilt[1] + float(c[1])]
    cur = apply(local, {"t": [0.0], "dz": [0.0], "tilt": tilt})
    t, s = surface_profile(cur, extent)
    return {"t": t, "dz": [round(z - TARGET_MM, 2) for z in s], "tilt": [round(v, 5) for v in tilt],
            "method": "gliding-contact surface (10 s window) + constant tilt", "target_mm": TARGET_MM}


def apply(local, relevel):
    if not relevel or not relevel.get("t"):
        return local
    t, dz = relevel["t"], relevel["dz"]
    tx, ty = relevel.get("tilt") or (0.0, 0.0)
    return [dict(s, p=[s["p"][0], s["p"][1],
                       s["p"][2] - tx * s["p"][0] - ty * s["p"][1] - float(np.interp(s["t"], t, dz))])
            for s in local]


if __name__ == "__main__":
    sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
    from board import Board
    from process import read_raw
    header, samples = read_raw(sys.argv[1])
    b = Board.from_dict(header["board"])
    t, s = surface_profile([dict(x, p=b.to_local(x["p"])) for x in samples], b.extent)
    print("t(s)  board surface (mm, should be ~0)")
    for a, z in zip(t[::3], s[::3]):
        print(f"{a:6.0f} {z:7.1f}")
