"""
gh_csv_reader.py - Python 3 Script component in Grasshopper (Rhino 8).
Reads the robot CSV exported by the re:VIVE app and builds the toolpath for PRC (KUKA).

Inputs:  path   (str)   full path to the app's *_robot.csv          [Panel]
         origin (Plane) where the drawing sits in the robot cell     [optional, default below]
         flip   (bool)  flip the tool direction                     [optional]
Outputs: draw   pen-down strokes (polylines)       travel  pen-up moves (lines)
         pts    every robot target                  info    summary text
         planes target planes -> PRC LIN Motion: Plane
         vel    speed per target in m/s -> PRC LIN Motion: Speed

Tested 13 Dec 2026: Rhino 8 + PRC (Parametric Robot Control), KUKA Agilus KR6-10 R1100-2.
"""
import csv
import Rhino.Geometry as rg

origin = globals().get("origin")
flip = globals().get("flip", False)
if origin is None:  # drawing sits 500 mm in front of the robot base
    origin = rg.Plane(rg.Point3d(500, -150, 0), rg.Vector3d.ZAxis)

# True: same tool direction for every target, tilted 15 deg (avoids wrist flips / singularities)
# False: use the pen tilt predicted by the app (nx, ny, nz in the CSV)
FIXED_TILT = True

draw, travel, pts, planes, vel = [], [], [], [], []
prev, prev_kind, stroke, cur = None, None, [], None

with open(path) as f:  # noqa: F821  (Grasshopper input)
    for r in csv.DictReader(f):
        p = origin.PointAt(float(r["x"]), float(r["y"]), float(r["z"]))
        pts.append(p)
        if FIXED_TILT:
            n = rg.Vector3d(0.26, 0, -0.97)
        else:
            n = rg.Vector3d(float(r["nx"]), float(r["ny"]), float(r["nz"]))
        z = origin.XAxis * n.X + origin.YAxis * n.Y + origin.ZAxis * n.Z
        z.Unitize()
        if flip:
            z = -z
        x = origin.XAxis - z * (origin.XAxis * z)
        x.Unitize()
        planes.append(rg.Plane(p, x, rg.Vector3d.CrossProduct(z, x)))
        vel.append(float(r["speed_mm_s"]) / 1000.0)  # PRC: CP speeds in m/s
        if r["kind"] == "draw":
            if prev_kind != "draw" or r["stroke"] != cur:
                if len(stroke) > 1:
                    draw.append(rg.PolylineCurve(stroke))
                stroke = [p]
            else:
                stroke.append(p)
            cur = r["stroke"]
        if prev is not None and (r["kind"] != "draw" or prev_kind != "draw"):
            travel.append(rg.LineCurve(prev, p))
        prev, prev_kind = p, r["kind"]
if len(stroke) > 1:
    draw.append(rg.PolylineCurve(stroke))

info = "%d targets, %d strokes" % (len(planes), len(draw))
