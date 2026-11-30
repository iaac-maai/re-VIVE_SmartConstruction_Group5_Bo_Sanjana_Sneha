"""Check a recording: plot strokes on the board + depth over time.

    python view.py sessions/20261130_154047            # session folder
    python view.py sessions/20261130_154047 --no-open  # just write the PNG

Writes <session>/strokes.png:
  left  = board top view: each stroke in its own colour, entry o / exit x,
          board outline from the calibration
  right = tip depth over time (raw.jsonl) with the d_on/d_off thresholds;
          shaded spans are detected strokes
"""
import argparse
import json
import math
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from board import Board  # noqa: E402
from process import read_raw  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("session")
    ap.add_argument("--no-open", action="store_true")
    a = ap.parse_args()
    sj = json.load(open(os.path.join(a.session, "strokes.json")))
    strokes, det = sj["strokes"], sj["detection"]

    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(15, 6.5), gridspec_kw={"width_ratios": [1, 1.4]})
    bd = (sj.get("session") or {}).get("board") or {}
    if bd.get("touched_points"):
        b = Board(bd["origin"], bd["xaxis"], bd["yaxis"], bd["normal"])
        c = [b.to_local(p)[:2] for p in bd["touched_points"]]
        cx, cy = sum(p[0] for p in c) / len(c), sum(p[1] for p in c) / len(c)
        c.sort(key=lambda p: math.atan2(p[1] - cy, p[0] - cx))  # any touch order -> outline
        ax.fill([p[0] for p in c], [p[1] for p in c], color="0.92", zorder=0, label="board (touched pts)")
    cmap = plt.get_cmap("tab10")
    for s in strokes:
        col = cmap(s["id"] % 10)
        xs = [p["p"][0] for p in s["samples"]]
        ys = [p["p"][1] for p in s["samples"]]
        ax.plot(xs, ys, color=col, lw=1.5)
        ax.plot(*s["entry"]["p"][:2], "o", color=col)
        ax.plot(*s["exit"]["p"][:2], "x", color=col)
        ax.annotate(str(s["id"]), s["entry"]["p"][:2], textcoords="offset points", xytext=(4, 4), fontsize=9)
    ax.set_aspect("equal")
    ax.set_xlabel("board x (mm)")
    ax.set_ylabel("board y (mm)")
    ax.set_title(f"{len(strokes)} strokes  (o entry, x exit)")
    ax.grid(alpha=0.3)

    raw = os.path.join(a.session, "raw.jsonl")
    if os.path.exists(raw):
        header, samples = read_raw(raw)
        bd = header["board"]
        b = Board(bd["origin"], bd["xaxis"], bd["yaxis"], bd["normal"])
        v = [s for s in samples if s.get("valid", True)]
        ax2.plot([s["t"] for s in v], [b.to_local(s["p"])[2] for s in v], color="0.3", lw=0.8)
    for s in strokes:
        ax2.axvspan(s["entry"]["t"], s["exit"]["t"], color=cmap(s["id"] % 10), alpha=0.25)
    ax2.axhline(det["d_on"], color="g", ls="--", lw=1, label=f"d_on {det['d_on']} mm (start)")
    ax2.axhline(det["d_off"], color="r", ls="--", lw=1, label=f"d_off {det['d_off']} mm (end)")
    ax2.axhline(0, color="k", lw=0.6)
    ax2.set_xlabel("time (s)")
    ax2.set_ylabel("tip depth above board (mm)")
    ax2.set_title("depth over time (shaded = detected strokes)")
    ax2.legend(loc="upper right")
    ax2.grid(alpha=0.3)
    fig.tight_layout()
    out = os.path.join(a.session, "strokes.png")
    fig.savefig(out, dpi=110)
    print("wrote", out)
    for s in strokes:
        st = s["stats"]
        print(f"  #{s['id']}: {st['length_mm']} mm, {st['duration_s']} s, "
              f"min depth {st['min_depth_mm']} mm, {st['n_samples']} samples")
    if not a.no_open and sys.platform == "win32":
        os.startfile(out)


if __name__ == "__main__":
    main()
