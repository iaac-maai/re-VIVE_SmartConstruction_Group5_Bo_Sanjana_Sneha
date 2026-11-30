"""Record pen-tip samples to JSON Lines and detect strokes live.

    python record.py --board board.json
    python record.py --board board.json --layer INFERRED --button trigger

Writes to sessions/<timestamp>/:
  raw.jsonl     one header line, then one sample per line (SteamVR frame, mm)
  strokes.json  detected strokes in board coordinates (written on Ctrl+C)
The raw file is the source of truth: re-run process.py on it with different
thresholds at any time.
"""
import argparse
import json
import os
import time
from datetime import datetime

from board import Board
from process import add_detection_args, params_from_args, write_strokes
from strokes import StrokeDetector
from vive import ViveSource, resolve_tip


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", default="board.json")
    ap.add_argument("--out-dir", default="sessions")
    ap.add_argument("--hz", type=float, default=90.0)
    ap.add_argument("--device", type=int, default=None)
    ap.add_argument("--tip", type=float, nargs=3, default=None,
                    help="tip offset in tracker frame (mm); default: read tip.json")
    ap.add_argument("--layer", default="EXISTING", choices=["EXISTING", "INFERRED", "PROPOSED"])
    ap.add_argument("--label", default="", help="free text task label, e.g. 'cornice profile'")
    ap.add_argument("--seconds", type=float, default=0, help="stop after N seconds (0 = until Ctrl+C)")
    add_detection_args(ap)
    a = ap.parse_args()

    board = Board.load(a.board)
    params = params_from_args(a)
    a.tip = resolve_tip(a.tip)
    src = ViveSource(a.device, a.tip)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    folder = os.path.join(a.out_dir, stamp)
    os.makedirs(folder, exist_ok=True)
    raw_path = os.path.join(folder, "raw.jsonl")

    header = {"type": "header", "schema": "revive-raw/1", "start_unix": time.time(),
              "start_iso": datetime.now().isoformat(timespec="seconds"),
              "device": src.device, "serial": src.serial, "tip_offset_mm": a.tip,
              "units": "mm", "frame": "steamvr_standing", "hz_target": a.hz,
              "layer": a.layer, "label": a.label, "board": board.to_dict()}
    det = StrokeDetector(params, a.layer, board.extent)
    strokes = []
    period = 1.0 / a.hz
    t0 = time.perf_counter()
    nxt = t0
    n = 0
    last_print = 0.0
    print(f"Recording device {src.device} -> {raw_path}  (Ctrl+C to stop)")
    try:
        with open(raw_path, "w") as f:
            f.write(json.dumps(header) + "\n")
            while True:
                s = src.read()
                t = time.perf_counter() - t0
                s["t"] = round(t, 4)
                f.write(json.dumps({"t": s["t"], "p": s["p"], "q": s["q"],
                                    "valid": s["valid"], "btn": s["btn"]}) + "\n")
                n += 1
                local = dict(s, p=board.to_local(s["p"]))
                st = det.feed(local)
                if st:
                    strokes.append(st)
                    print(f"\n  stroke {st['id']}: {st['stats']['length_mm']} mm, "
                          f"{st['stats']['duration_s']} s, min depth {st['stats']['min_depth_mm']} mm")
                if a.seconds and t >= a.seconds:
                    break
                if t - last_print > 0.1:
                    last_print = t
                    f.flush()  # keep raw data on disk even if the process is killed
                    state = "DRAWING" if det.in_stroke else "air    "
                    d = local["p"][2] if s["valid"] else float("nan")
                    print(f"\r  depth {d:7.1f} mm | {state} | strokes {len(strokes)} | "
                          f"{n / max(t, 1e-6):5.1f} Hz", end="", flush=True)
                nxt += period
                time.sleep(max(0.0, nxt - time.perf_counter()))
    except KeyboardInterrupt:
        pass
    finally:
        src.close()
    st = det.flush()
    if st:
        strokes.append(st)
    out = write_strokes(folder, strokes, header, params, det.rejected)
    print(f"\nSaved {n} samples, {len(strokes)} strokes ({det.rejected} rejected as noise) -> {out}")


if __name__ == "__main__":
    main()
