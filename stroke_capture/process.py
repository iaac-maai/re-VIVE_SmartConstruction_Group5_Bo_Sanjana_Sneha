"""Offline: raw.jsonl -> strokes.json (re-run with different thresholds).

    python process.py sessions/20261130_160000/raw.jsonl
    python process.py raw.jsonl --board board.json --d-on 3 --d-off 8
    python process.py raw.jsonl --relevel     # board drifted during the session (relevel.py)
By default the board stored in the raw header is used.
"""
import argparse
import gzip
import json
import os

import numpy as np

from board import Board
from relevel import apply as apply_relevel, relevel_dz
from strokes import Params, detect_strokes, to_export


def add_detection_args(ap):
    d = Params()
    ap.add_argument("--d-on", type=float, default=d.d_on, help="contact threshold (mm)")
    ap.add_argument("--d-off", type=float, default=d.d_off, help="lift-off threshold (mm)")
    ap.add_argument("--max-gap", type=float, default=d.max_gap, help="max tracking gap (s)")
    ap.add_argument("--min-length", type=float, default=d.min_length, help="mm")
    ap.add_argument("--min-duration", type=float, default=d.min_duration, help="s")
    ap.add_argument("--button", default=d.button, help="only draw while held, e.g. trigger")
    ap.add_argument("--simplify", type=float, default=d.simplify_tol, help="RDP tolerance (mm)")
    ap.add_argument("--board-margin", type=float, default=d.board_margin,
                    help="ignore touches further than this outside the board corners (mm, -1 = off)")


def params_from_args(a):
    if a.d_off <= a.d_on:
        raise SystemExit("--d-off must be larger than --d-on")
    return Params(a.d_on, a.d_off, a.max_gap, a.min_length, a.min_duration, a.button, a.simplify,
                  a.board_margin)


def read_raw(path):
    header, samples = None, []
    opener = gzip.open if str(path).endswith(".gz") else open
    with opener(path, "rt") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue  # half-written last line (file still being recorded)
            if r.get("type") == "header":
                header = r
            else:
                samples.append(r)
    return header, samples


def write_strokes(folder, strokes, header, params, rejected):
    meta = {k: header.get(k) for k in ("start_iso", "start_unix", "device", "serial",
                                        "tip_offset_mm", "layer", "label")}
    meta["board"] = header.get("board")
    meta["rejected_short_strokes"] = rejected
    out = os.path.join(folder, "strokes.json")
    export = to_export(strokes, meta, params)
    with open(out, "w") as f:
        json.dump(export, f, indent=1)
    write_tensor(export, os.path.join(folder, "strokes.pt"))
    return out


def write_tensor(export, path):
    """Also save strokes.pt (same as app.py's 'PyTorch tensor' download) if torch is installed."""
    try:
        import torch
    except ImportError:
        return None
    t = torch.tensor(export["data"], dtype=torch.float32).reshape(-1, len(export["columns"]))
    torch.save(t, path)
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("raw")
    ap.add_argument("--board", default=None, help="override board.json")
    ap.add_argument("--layer", default=None)
    ap.add_argument("--flip-normal", action="store_true",
                    help="board 'up' side was wrong (tip depth hugely negative in the air): flip it")
    ap.add_argument("--relevel", action="store_true",
                    help="board drifted during the session (tip reads far below it while drawing): "
                         "follow the real board surface over time (see relevel.py)")
    add_detection_args(ap)
    a = ap.parse_args()
    header, samples = read_raw(a.raw)
    board = Board.load(a.board) if a.board else Board.from_dict(header["board"])
    if a.flip_normal:
        board = board.flipped()
    header["board"] = board.to_dict()
    local = [dict(s, p=board.to_local(s["p"])) for s in samples]
    if a.relevel:
        rl = relevel_dz(local, board.extent)
        header["board"]["relevel"] = rl
        local = apply_relevel(local, rl)
        if rl["dz"]:
            tl = np.degrees(np.arctan(np.hypot(*rl["tilt"])))
            print(f"relevel: board shifted {min(rl['dz']):+.1f} .. {max(rl['dz']):+.1f} mm, tilted {tl:.1f} deg")
    params = params_from_args(a)
    strokes, rejected = detect_strokes(local, params, a.layer or header.get("layer", "EXISTING"),
                                       board.extent)
    out = write_strokes(os.path.dirname(os.path.abspath(a.raw)), strokes, header, params, rejected)
    print(f"{len(samples)} samples -> {len(strokes)} strokes ({rejected} rejected) -> {out}")
    for s in strokes:
        print(f"  #{s['id']}: {s['stats']['length_mm']} mm, {s['stats']['duration_s']} s, "
              f"entry {s['entry']['p'][:2]} exit {s['exit']['p'][:2]}")


if __name__ == "__main__":
    main()
