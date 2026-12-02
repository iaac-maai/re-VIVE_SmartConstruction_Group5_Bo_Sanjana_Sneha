#!/usr/bin/env python3
"""
export_robot.py - strokes (with manner) -> files for Grasshopper / the robot, and for the site.

1) <name>_robot.csv  one row per robot target, in drawing order, pen-up moves included:
     stroke, i, kind, x, y, z, nx, ny, nz, speed_mm_s, t_s
   x, y        target on the board (mm, board frame from calibrate_board.py)
   z           tip height (mm): drawing rows use the recorded/predicted depth, kept between
               -max-press (a stiff pen holder is never driven far into the board) and
               -min-press (the tip always touches: recordings read up to +2 mm while drawing
               because of calibration error, so the model can predict "drawing" above z = 0);
               travel rows hover at --hover
   nx, ny, nz  TOOL DIRECTION as a unit vector pointing from the pen top DOWN to the tip
               (= minus the pen axis). Build each robot plane in Grasshopper with this as Z.
   kind        draw | travel
   speed_mm_s  target speed for that segment (travel uses --travel-speed)

2) <name>_recon.json in the site's Training format (strokes with [x, y, depth, t]) so the
   reconstruction shows on the re:VIVE site next to the input photo.

    python export_robot.py drawing1_B_model.json --name drawing1_B --image sheet.jpg
"""
import argparse
import csv
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as c  # noqa: E402


def robot_rows(strokes, hover=20.0, max_press=3.0, travel_speed=150.0, min_press=0.5):
    rows = []
    strokes = sorted(strokes, key=lambda s: s.get("order", 0))
    prev = None
    for k, s in enumerate(strokes):
        p = s["pts"]
        ax, ay = p[:, c.C["ax"]], p[:, c.C["ay"]]
        az = np.sqrt(np.clip(1 - ax ** 2 - ay ** 2, 0, 1))
        start = p[0]
        if prev is not None:                    # lift, travel, lower
            for x, y in [prev[:2], start[:2]]:
                rows.append([k, -1, "travel", x, y, hover, 0, 0, -1, travel_speed, None])
        else:
            rows.append([k, -1, "travel", start[0], start[1], hover, 0, 0, -1, travel_speed, None])
        for i in range(len(p)):
            z = min(max(float(p[i, c.C["depth"]]), -max_press), -min_press)
            rows.append([k, i, "draw", p[i, 0], p[i, 1], z, -ax[i], -ay[i], -az[i],
                         float(p[i, c.C["speed"]]), float(p[i, c.C["t"]])])
        prev = p[-1]
    if prev is not None:
        rows.append([len(strokes), -1, "travel", prev[0], prev[1], hover, 0, 0, -1, travel_speed, None])
    return rows


def write_csv(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["stroke", "i", "kind", "x", "y", "z", "nx", "ny", "nz", "speed_mm_s", "t_s"])
        for r in rows:
            w.writerow([r[0], r[1], r[2]] + [("" if v is None else round(float(v), 4)) for v in r[3:]])


def write_recon(path, strokes, title, image=None, extent=None, metrics=None):
    allxy = np.concatenate([s["pts"][:, :2] for s in strokes])
    ext = extent or [float(allxy[:, 0].min()), float(allxy[:, 0].max()),
                     float(allxy[:, 1].min()), float(allxy[:, 1].max())]
    rec = {"title": title, "image": image, "robot_photo": None, "extent": ext,
           "strokes": [{"points": [[round(float(q[0]), 2), round(float(q[1]), 2),
                                    round(float(q[c.C["depth"]]), 2), round(float(q[c.C["t"]]), 3)]
                                   for q in s["pts"]]} for s in strokes],
           "metrics": metrics or {}}
    json.dump(rec, open(path, "w"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("strokes")
    ap.add_argument("--name", default="drawing")
    ap.add_argument("--image", default=None)
    ap.add_argument("--hover", type=float, default=20.0)
    ap.add_argument("--max-press", type=float, default=3.0)
    ap.add_argument("--travel-speed", type=float, default=150.0)
    ap.add_argument("--min-press", type=float, default=0.5,
                    help="every drawing target is at least this far into the board (mm)")
    a = ap.parse_args()
    if not 0 <= a.min_press <= a.max_press:
        raise SystemExit("need 0 <= --min-press <= --max-press")
    S, meta = c.load_strokes(a.strokes)
    rows = robot_rows(S, a.hover, a.max_press, a.travel_speed, a.min_press)
    write_csv(f"{a.name}_robot.csv", rows)
    write_recon(f"{a.name}_recon.json", S, a.name, a.image, meta.get("extent"))
    print(f"Wrote {a.name}_robot.csv ({len(rows)} targets) and {a.name}_recon.json")


if __name__ == "__main__":
    main()
