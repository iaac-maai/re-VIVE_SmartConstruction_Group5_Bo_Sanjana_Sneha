# Robot brush data (MRAC, ABB IRB140)

Robot brush strokes made by the IAAC robotics department, shared with re:VIVE on 10 Dec 2026.
For every mark we know what the robot did (path, brush depth, speed, brush angle, order),
and we have a photo of the result.

**Not human motion.** Do not use this data to train the manner model. Use it to:

1. test photo → strokes on real ink (the true paths and order are known)
2. learn how mark width relates to brush depth and speed (pressure from a photo)
3. label stroke direction (the brush starts loaded and ends dry)
4. set a brush tool profile for the robot export (15–20 mm depth instead of the pen's 0.5–3 mm)

## What we did with it (rb03 grid)

[`ai/robot_brush.py`](../../ai/robot_brush.py) (run from `stroke_capture/`):

1. **Ground truth** from the 1:1 vector drawing `drawings/rb03_grid16x12_logic.pdf`: 192 paths in mm,
   where the brush lands (the circle), id `col.row`, robot order (column 01→16, right to left;
   row 01→12, bottom to top; dip at PT. 0 before every column) →
   [`ground_truth/rb03_truth.json`](ground_truth/rb03_truth.json), tagged `source: robot`,
   `use_for_manner_training: false`.
2. **Registration**: the photo is fitted onto the drawing (scale 10.2 px/mm, 0.7° rotation) by
   maximising the paint under the true paths. A one-column shift scores clearly worse; a one-row shift
   scores almost as well, but it would make the first stroke after every dip blank, so it is rejected.
3. **Benchmark** of photo → strokes, order and direction →
   [`results/rb03_benchmark.json`](results/rb03_benchmark.json) (per-stroke paint, width, coverage) and
   the graphs `results/rb03_benchmark.png`, `results/rb03_paint.png`.

| | |
|---|---|
| Visible in the photo | 111 of 192 (outer columns 01 and 16 unpainted; last strokes of each dip dry) |
| Traced | 80% of visible strokes found, ~3 pieces each |
| Order, Kendall tau | top-left rule −0.18 · learned order model −0.25 · paint (heavier first, within a dip) **+0.93** |
| Direction right | rule 47% · learned model 53% · darker end first on traced pieces 67% · on true paths **90%** |
| Painted width | ~15 mm on the 1st stroke after a dip → ~1 mm on the 9th |

The brush tool profile in `pipeline/export_robot.py --tool brush` (15–20 mm depth, re-dip every 6
strokes) comes from these numbers.

## Width vs brush depth and speed (rb01)

[`ai/robot_brush_depth.py`](../../ai/robot_brush_depth.py) (run from `stroke_capture/`):

1. **Targets from Grasshopper.** [`dump_gh.py`](dump_gh.py), run in Rhino 8, opens each definition
   with its `.3dm` and writes everything it computes to `export/<code>_dump.json` (not committed;
   about 3–6 MB each). The Robots plug-in is not needed: its parts are skipped, and the native parts
   that build the planes and speeds still compute. The definition saved as `cad/rb03_grid16x12.gh`
   actually holds the **rb01** layout: 3 × 4 S strokes that match `photos/rb01_s_strokes_3x4.png`.
   Its 228 targets, with depth and speed, are in
   [`export/rb01_s_strokes_targets.csv`](export/rb01_s_strokes_targets.csv).
   - Depth 1–10 mm: ramped about 4.5 mm deeper along each stroke, rows 1.6 mm apart.
   - Speed 20–100 mm/s: the "Variable speeds" group, changing along each stroke.
2. **Fit.** The photo is fitted onto the paths (10.4 px/mm; 88% of the path lies on paint). The
   paint is split between the nearest path samples, and width and coverage are measured per 10 mm
   segment (116 segments). Then `y = b0 + a·depth + b·speed + c·position` is fitted →
   [`results/rb01_width.json`](results/rb01_width.json), `results/rb01_width.png`.

| | per mm deeper | per 10 mm/s faster | R² |
|---|---|---|---|
| Painted width (mm) | −0.66 | −0.68 | 0.06 |
| Coverage (darkness 0–1) | −0.009 | +0.001 | 0.14 |

Over these ranges, depth and speed hardly change the mark. The brush lays a 20–25 mm mark once it
touches, and strokes with the same depths (same row, different column) differ as much as different
rows. Paint load, which falls after each dip (rb03), is the lever for thick or thin lines. Pushing
the brush deeper is not.

`cad/rb01_test.gh` computes only two wave groups (7 strokes each), and `cad/rb02_formal.gh` computes
no targets without the Robots plug-in, so the rb03 grid's own depths and speeds are not known.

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
| rb01 | `cad/rb01_test.gh`, `cad/rb01_test.3dm` (layout in `cad/rb03_grid16x12.gh`) | – | `photos/rb01_s_strokes_3x4.png` | `export/rb01_s_strokes_targets.csv` |
| rb02 | `cad/rb02_formal.gh`, `cad/rb02_formal.3dm` | – | `photos/rb02_waves_depletion_6.png` | – |
| rb03 | `cad/rb03_grid16x12.gh`, `cad/rb03_grid16x12.3dm` | `drawings/rb03_grid16x12_logic.pdf` (strokes 01.01–16.12) | `photos/rb03_grid16x12_A2.png` | – (truth: `ground_truth/rb03_truth.json`) |

`.3dm` files are stored with Git LFS.

## Export format

`export/*.csv` has the same columns as re:VIVE's robot file. It is written by `ai/robot_brush_depth.py`
from the `dump_gh.py` dump, or in Grasshopper by `export_robot_targets.py` (a Python 3 Script component):

`stroke, i, kind, x, y, z, nx, ny, nz, speed_mm_s`

- one row per robot target, in robot order; `stroke` = stroke number from 0
- x, y, z in mm in the Rhino model; z = 0 is the paper, so brush depth is −z
- speed_mm_s = the variable speed at the nearest point the definition divides the curve into
- nx, ny, nz = tool direction
- stroke targets only, no dipping targets
