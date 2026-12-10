# Robot brush data (MRAC, ABB IRB140)

Robot brush strokes made by the IAAC robotics department, shared with re:VIVE on 10 Dec 2026.
For every mark we know what the robot did (path, brush depth, speed, brush angle, order),
and we have a photo of the result.

**Not human motion.** Do not use this data to train the manner model. Use it to:

1. test photo → strokes on real ink (the true paths and order are known)
2. learn how mark width relates to brush depth and speed (pressure from a photo)
3. label stroke direction (the brush starts loaded and ends dry)
4. set a brush tool profile for the robot export (15–20 mm depth instead of the pen's 0.5–3 mm)

## Source and credit

- Project: "Stroke: Anatomy of the Machine", MRAC Studio, Term 1, IAAC, Oct 2025
- Tutors: Edouard Cabay, Pit Siebenaler
- Grasshopper definition author: kunal (IAAC "Three axis pen drawing" template)
- Licence: Creative Commons BY-NC-SA 4.0 (IAAC template)
- Robot: ABB IRB140 with a brush; Robots plug-in 1.9 for Grasshopper (Vicente Soler)
- TODO: add the full names of the students who made it

## Files

| Code | Grasshopper + Rhino | Drawing | Photo | Export |
| --- | --- | --- | --- | --- |
| rb00 | – | `drawings/rb00_crit01_stroke_iterations.pdf` (10 iterations, attempted logic) | – | – |
| rb01 | `cad/rb01_test.gh`, `cad/rb01_test.3dm` | – | `photos/rb01_s_strokes_3x4.png` | `export/rb01_test_targets.csv` |
| rb02 | `cad/rb02_formal.gh`, `cad/rb02_formal.3dm` | – | `photos/rb02_waves_depletion_6.png` | `export/rb02_formal_targets.csv` |
| rb03 | `cad/rb03_grid16x12.gh`, `cad/rb03_grid16x12.3dm` | `drawings/rb03_grid16x12_logic.pdf` (strokes 01.01–16.12) | `photos/rb03_grid16x12_A2.png` | `export/rb03_grid16x12_targets.csv` |

`.3dm` files are stored with Git LFS.

## Export format

`export/*.csv` comes from `export_robot_targets.py` (a Python 3 Script component in Grasshopper).
It has the same columns as re:VIVE's robot file:

`stroke, i, kind, x, y, z, nx, ny, nz, speed_mm_s`

- one row per robot target, in robot order; `stroke` = stroke number from 0
- x, y, z in mm in the Rhino model; z = 0 is the paper, so brush depth is −z
- nx, ny, nz = tool direction
- stroke targets only, no dipping targets
