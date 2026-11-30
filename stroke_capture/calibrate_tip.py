"""Pivot calibration: find where the pen tip is relative to the tracker.

    python calibrate_tip.py            # writes tip.json

Put the pen tip in a small dent (or hold it on one spot of the table) so the
tip CANNOT slide. Press Enter, then for ~15 s rock and twist the pen around
that point: forwards/backwards, left/right, circles, +-30 deg or more.
The tip stays still while the tracker moves on a sphere around it, so we solve

    p_i + R_i * d = c    for all samples i

(d = tip offset in the tracker frame, c = fixed pivot point) by least squares.
RMS below ~1 mm is good. Re-run calibrate_board.py afterwards: the board must
be calibrated with the same tip.
"""
import argparse
import json
import time

import numpy as np

from vive import ViveSource, quat_to_mat


def solve_pivot(P, Rs):
    """P: (N,3) tracker origins mm, Rs: (N,3,3). Returns d, c, rms, residuals."""
    N = len(P)
    A = np.zeros((3 * N, 6))
    b = np.zeros(3 * N)
    for i in range(N):
        A[3 * i:3 * i + 3, :3] = Rs[i]
        A[3 * i:3 * i + 3, 3:] = -np.eye(3)
        b[3 * i:3 * i + 3] = -P[i]
    x, *_ = np.linalg.lstsq(A, b, rcond=None)
    d, c = x[:3], x[3:]
    res = np.linalg.norm(P + np.einsum("nij,j->ni", Rs, d) - c, axis=1)
    return d, c, float(np.sqrt(np.mean(res ** 2))), res


def rotation_spread_deg(Rs):
    """Largest angle between any sample's tracker z-axis and the mean axis."""
    z = Rs[:, :, 2]
    m = z.mean(axis=0)
    m /= np.linalg.norm(m)
    return float(np.degrees(np.arccos(np.clip(z @ m, -1, 1))).max())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="tip.json")
    ap.add_argument("--seconds", type=float, default=15)
    ap.add_argument("--device", type=int, default=None)
    a = ap.parse_args()

    src = ViveSource(a.device, (0, 0, 0))   # raw tracker origin
    print(f"Using device {src.device} ({src.serial})")
    input("Put the pen tip in a dent / fixed spot, then press Enter and start rocking the pen...")
    P, Rs = [], []
    t0 = time.perf_counter()
    try:
        while time.perf_counter() - t0 < a.seconds:
            s = src.read()
            if s["valid"]:
                P.append(s["p"])
                Rs.append(quat_to_mat(s["q"]))
            left = a.seconds - (time.perf_counter() - t0)
            print(f"\r  rocking... {left:4.1f} s left, {len(P)} samples", end="", flush=True)
            time.sleep(1 / 90)
    finally:
        src.close()
    print()
    P, Rs = np.array(P), np.array(Rs)
    spread = rotation_spread_deg(Rs)
    if spread < 20:
        raise SystemExit(f"Only {spread:.0f} deg of rotation: rock the pen more (30+ deg) and retry.")
    d, c, rms, res = solve_pivot(P, Rs)
    # drop outliers (tip slipped) and refit once
    keep = res < max(3 * np.median(res), 2.0)
    d, c, rms, _ = solve_pivot(P[keep], Rs[keep])
    out = {"schema": "revive-tip/1", "units": "mm", "frame": "tracker",
           "tip_offset_mm": [round(float(v), 3) for v in d],
           "tip_distance_mm": round(float(np.linalg.norm(d)), 2),
           "rms_mm": round(rms, 3), "rotation_spread_deg": round(spread, 1),
           "samples_used": int(keep.sum()), "samples_total": len(P),
           "serial": src.serial}
    json.dump(out, open(a.out, "w"), indent=2)
    print(f"Tip offset {out['tip_offset_mm']} mm (|d| = {out['tip_distance_mm']} mm), "
          f"RMS {rms:.2f} mm, spread {spread:.0f} deg -> {a.out}")
    if rms > 1.5:
        print("WARNING: RMS > 1.5 mm. The tip probably slid; use a dent and retry.")
    print("Now re-run calibrate_board.py (it will use tip.json automatically).")


if __name__ == "__main__":
    main()
