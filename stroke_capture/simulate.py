"""Generate a fake session (no Vive needed) to test the pipeline.

    python simulate.py --out sim        # writes sim/raw.jsonl + sim/board.json
    python process.py sim/raw.jsonl

Board: 400 x 300 mm, tilted and placed somewhere in SteamVR space.
Strokes: a straight line, an arc, a wavy line; tip noise 0.4 mm; one 40 ms
tracking dropout in the middle of stroke 2; one 1 mm accidental tap (noise).
"""
import argparse
import json
import math
import os
import random

import numpy as np

from board import Board

HZ = 90.0


def make_board_frame():
    o = np.array([250.0, 900.0, -1400.0])          # mm in SteamVR space
    a = math.radians(70)                            # board tilted 70 deg (easel-like)
    x = np.array([1.0, 0.0, 0.0])
    y = np.array([0.0, math.sin(a), math.cos(a)])
    n = np.cross(x, y)
    return o, x, y, n


def stroke_paths():
    line = lambda u: (50 + 200 * u, 50, 0)
    arc = lambda u: (200 + 80 * math.cos(math.pi * u), 150 + 80 * math.sin(math.pi * u), 0)
    wave = lambda u: (60 + 280 * u, 250 + 15 * math.sin(6 * math.pi * u), -1.0 * math.sin(math.pi * u))
    return [(line, 0.8), (arc, 1.2), (wave, 1.5)]


def generate(out):
    rnd = random.Random(1)
    o, x, y, n = make_board_frame()
    world = lambda u, v, w: (o + u * x + v * y + w * n)
    noise = lambda: rnd.gauss(0, 0.4)
    rows, t = [], 0.0
    truth = []

    def emit(u, v, w, valid=True):
        nonlocal t
        p = world(u + noise(), v + noise(), w + noise())
        rows.append({"t": round(t, 4), "p": [round(c, 3) for c in p], "q": [1, 0, 0, 0],
                     "valid": valid, "btn": {"trigger": False}})
        t += 1 / HZ

    def hover(p0, p1, secs, h0, h1):
        k = max(2, int(secs * HZ))
        for i in range(k):
            f = i / (k - 1)
            emit(p0[0] + (p1[0] - p0[0]) * f, p0[1] + (p1[1] - p0[1]) * f, h0 + (h1 - h0) * f)

    pos = (0.0, 0.0)
    for si, (path, dur) in enumerate(stroke_paths()):
        start = path(0)
        hover(pos, start[:2], 0.6, 40, 15)          # approach in the air
        hover(start[:2], start[:2], 0.15, 15, 0)     # descend to the board
        truth.append({"entry": list(start[:2]), "exit": list(path(1)[:2])})
        k = int(dur * HZ)
        for i in range(k + 1):
            u = i / k
            px, py, pz = path(u)
            dropout = si == 1 and 0.45 < u < 0.45 + 0.04 / dur
            emit(px, py, pz, valid=not dropout)
        end = path(1)
        hover(end[:2], end[:2], 0.15, 0, 20)         # lift off
        pos = end[:2]
    hover(pos, (300, 120), 0.4, 20, 20)              # move in the air...
    hover((300, 120), (300, 120), 0.15, 20, 0.0)     # ...accidental 1 mm tap: should be rejected
    hover((300, 120), (300.5, 120), 0.05, 0.0, 0.0)
    hover((300.5, 120), (300.5, 120), 0.3, 0.0, 30)

    # corners touched during calibration (+ jitter), and a point above the board
    corners = [world(0, 0, 0), world(400, 0, 0), world(400, 300, 0), world(0, 300, 0)]
    corners = [c + np.array([noise(), noise(), noise()]) * 0.5 for c in corners]
    board = Board.from_points(corners, world(200, 150, 50))
    os.makedirs(out, exist_ok=True)
    board.save(os.path.join(out, "board.json"))
    header = {"type": "header", "schema": "revive-raw/1", "start_iso": "simulated",
              "device": -1, "serial": "SIM", "tip_offset_mm": [0, 0, 0], "units": "mm",
              "frame": "steamvr_standing", "hz_target": HZ, "layer": "EXISTING",
              "label": "simulated", "board": board.to_dict()}
    with open(os.path.join(out, "raw.jsonl"), "w") as f:
        f.write(json.dumps(header) + "\n")
        for r in rows:
            f.write(json.dumps(r) + "\n")
    with open(os.path.join(out, "truth.json"), "w") as f:
        json.dump(truth, f, indent=1)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="sim")
    print("wrote", generate(ap.parse_args().out))
