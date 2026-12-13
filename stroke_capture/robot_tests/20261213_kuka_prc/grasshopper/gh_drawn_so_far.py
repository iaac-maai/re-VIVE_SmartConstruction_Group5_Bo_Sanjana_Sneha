"""
gh_drawn_so_far.py - Python 3 Script component: the part of the drawing done at time y.

Inputs:  x  the CSV path (same Panel as gh_csv_reader.py)
         y  the player's a (0..1)
Output:  a  pen-down strokes drawn so far, on the board (z = 0) -> Custom Preview
Time per move = distance / speed from the CSV, so the line grows in step with the robot
(PRC adds acceleration, so it can lead or lag a little).
"""
import csv
import Rhino.Geometry as rg

path = x  # noqa: F821
t = y if y is not None else 1  # noqa: F821
origin = rg.Plane(rg.Point3d(500, -150, 0), rg.Vector3d.ZAxis)  # same as gh_csv_reader.py

rows = []
with open(path) as f:
    for r in csv.DictReader(f):
        p3 = origin.PointAt(float(r["x"]), float(r["y"]), float(r["z"]))
        p0 = origin.PointAt(float(r["x"]), float(r["y"]), 0)
        rows.append((p3, p0, r["kind"], r["stroke"], max(float(r["speed_mm_s"]), 1.0)))

tt, cum = [0.0], 0.0
for i in range(1, len(rows)):
    cum += rows[i - 1][0].DistanceTo(rows[i][0]) / rows[i][4]
    tt.append(cum)
now = t * cum

a, pts, cur = [], [], None
for i, (p3, p0, kind, stroke, s) in enumerate(rows):
    if kind != "draw" or stroke != cur:
        if len(pts) > 1:
            a.append(rg.PolylineCurve(pts))
        pts, cur = [], (stroke if kind == "draw" else None)
    if kind != "draw":
        continue
    if tt[i] <= now:
        pts.append(p0)
    else:
        if pts and tt[i] > tt[i - 1]:
            f_ = (now - tt[i - 1]) / (tt[i] - tt[i - 1])
            pts.append(pts[-1] + (p0 - pts[-1]) * f_)
        break
if len(pts) > 1:
    a.append(rg.PolylineCurve(pts))
