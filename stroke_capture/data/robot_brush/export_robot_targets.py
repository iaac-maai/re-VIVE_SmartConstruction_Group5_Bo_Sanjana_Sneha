"""export_robot_targets.py - paste into a Python 3 Script component in Grasshopper (Rhino 8).

Writes the robot brush targets to a CSV with re:VIVE's robot-file columns.

Inputs (right-click each input to set it):
    planes  [Plane, Tree Access]  the STROKE targets' planes, one branch per stroke, in robot order
                                  (not the dipping targets)
    speeds  [float, Tree Access]  speed in mm/s, same tree as planes (or one value per branch)
    path    [str]                 full path of the CSV to write
    run     [bool]                Boolean Toggle: set to True to write the file
Output:
    a       what was written
"""
import csv

a = 'set run to True to write the file'
if run:  # noqa: F821  (Grasshopper input)
    rows = []
    for b, br in enumerate(planes.Branches):  # noqa: F821
        sp = list(speeds.Branch(b)) if speeds and speeds.BranchCount > b else []  # noqa: F821
        for i, p in enumerate(br):
            s = sp[i] if i < len(sp) else (sp[0] if sp else '')
            z = p.ZAxis
            rows.append([b, i, 'draw', round(p.OriginX, 3), round(p.OriginY, 3), round(p.OriginZ, 3),
                         round(z.X, 4), round(z.Y, 4), round(z.Z, 4), s])
    with open(path, 'w', newline='') as f:  # noqa: F821
        w = csv.writer(f)
        w.writerow(['stroke', 'i', 'kind', 'x', 'y', 'z', 'nx', 'ny', 'nz', 'speed_mm_s'])
        w.writerows(rows)
    a = '%d targets, %d strokes -> %s' % (len(rows), planes.BranchCount, path)  # noqa: F821
