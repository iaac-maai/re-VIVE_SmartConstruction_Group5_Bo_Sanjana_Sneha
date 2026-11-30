"""Calibrate the drawing board: touch its corners with the pen tip.

    python calibrate_board.py --out board.json

1. Touch corner 1 (becomes the origin, e.g. bottom-left) and press Enter.
2. Touch corner 2 (defines +x, e.g. bottom-right) and press Enter.
3. Touch more corners/points (at least 1 more; 4+ total is better), Enter each.
4. Type d + Enter when done.
5. Hold the pen ~5 cm OFF the board on the drawing side and press Enter
   (this decides which side is "out" so depth is positive in the air).
Each touch is averaged over 0.5 s, so hold the pen still.
"""
import argparse

from board import Board
from vive import ViveSource, resolve_tip


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="board.json")
    ap.add_argument("--device", type=int, default=None)
    ap.add_argument("--tip", type=float, nargs=3, default=None,
                    help="tip offset in tracker frame (mm); default: read tip.json")
    a = ap.parse_args()

    a.tip = resolve_tip(a.tip)
    src = ViveSource(a.device, a.tip)
    print(f"Using device {src.device} ({src.serial})")
    pts, trk = [], []
    labels = ["origin corner (bottom-left)", "+X corner (bottom-right)"]
    try:
        while True:
            label = labels[len(pts)] if len(pts) < len(labels) else f"point {len(pts) + 1}"
            hint = " (or d = done)" if len(pts) >= 3 else ""
            cmd = input(f"Touch {label} and press Enter{hint}: ").strip().lower()
            if cmd == "d" and len(pts) >= 3:
                break
            p, n, o = src.average()
            pts.append(p)
            trk.append(o)
            print(f"   recorded {[round(v, 1) for v in p]} mm ({n} samples)")
        input("Hold the pen ~5 cm OFF the board, on the drawing side, then Enter: ")
        above, _, _ = src.average()
    finally:
        src.close()

    b = Board.from_points(pts, above, trk)
    b.save(a.out)
    print(f"Saved {a.out}: plane fit RMS {b.rms_mm:.2f} mm, size {b.size_mm} mm")
    print("Per-point distance from the fitted plane (mm):",
          [round(b.to_local(p)[2], 2) for p in pts])
    if b.rms_mm > 2.0:
        print("WARNING: RMS > 2 mm. Check the board is flat and the pen was still; redo.")


if __name__ == "__main__":
    main()
