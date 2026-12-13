"""
gh_read_strokes.py - paste into a Python 3 Script component in Grasshopper (Rhino 8).

Reads <name>_robot.csv from export_robot.py and builds what the robot plug-in needs.

Inputs (set these on the component; type hints in brackets):
    path        [str]    full path to the _robot.csv file
    origin      [Plane]  the board plane in Rhino (from the board calibration); default World XY
    show_travel [bool]   also output pen-up moves
Outputs:
    planes      robot target planes, in drawing order (Z axis = tool direction, down into the board)
    speeds      target speed per plane (mm/s), feed into the robot plug-in's speed input
    kinds       "draw" or "travel" per plane
    curves      one polyline per drawn stroke (for preview)
    widths      per stroke, a list of preview radii from pressure (deeper = thicker)

For the version tested in Rhino 8 + Grasshopper with PRC on a KUKA Agilus (13 Dec 2026), see
stroke_capture/robot_tests/20261213_kuka_prc/grasshopper/gh_csv_reader.py: same CSV columns, plus PRC speeds in m/s
and a fixed tool tilt option (a tool pointing straight down is a KUKA wrist singularity).
Check the first plane's Z points down into the board before sending anything to the robot.
"""
import csv

import Rhino.Geometry as rg

if origin is None:  # noqa: F821  (Grasshopper input)
    origin = rg.Plane.WorldXY
if show_travel is None:  # noqa: F821
    show_travel = True

planes, speeds, kinds, curves, widths = [], [], [], [], []
stroke_pts, stroke_w, current = [], [], None

with open(path) as f:  # noqa: F821
    for r in csv.DictReader(f):
        kind = r["kind"]
        if kind == "travel" and not show_travel:
            continue
        x, y, z = float(r["x"]), float(r["y"]), float(r["z"])
        n = rg.Vector3d(float(r["nx"]), float(r["ny"]), float(r["nz"]))
        pt = origin.PointAt(x, y, z)
        zdir = origin.XAxis * n.X + origin.YAxis * n.Y + origin.ZAxis * n.Z
        zdir.Unitize()
        pl = rg.Plane(pt, zdir)
        planes.append(pl)
        speeds.append(float(r["speed_mm_s"]))
        kinds.append(kind)
        if kind == "draw":
            if r["stroke"] != current and stroke_pts:
                curves.append(rg.PolylineCurve(stroke_pts)); widths.append(stroke_w)
                stroke_pts, stroke_w = [], []
            current = r["stroke"]
            stroke_pts.append(origin.PointAt(x, y, 0))
            stroke_w.append(0.5 + max(0.0, -z) * 0.3)
if stroke_pts:
    curves.append(rg.PolylineCurve(stroke_pts)); widths.append(stroke_w)
