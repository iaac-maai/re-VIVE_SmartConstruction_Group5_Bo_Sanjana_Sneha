# re:VIVE pipeline — photo of a drawing → how it was drawn → robot redraws it

We simulate reverse engineering. We record many strokes with the Vive pen (how the hand
moves: pressure, speed, tilt). An AI model learns from them. Then a **photo of a drawing**
is enough: the pipeline finds the strokes, the model fills in how each was drawn, and the
robot redraws it.

```
 RECORD (Sneha's stroke_capture)            AI                            ROBOT
 ┌───────────────────────────┐   ┌─────────────────────────────┐   ┌──────────────────────┐
 │ Vive pen → strokes with   │   │ train.py  learns:            │   │ export_robot.py      │
 │ x, y, depth, speed, tilt  │──►│  shape → depth, speed, tilt  │   │  CSV of robot targets│
 └───────────────────────────┘   └──────────────┬──────────────┘   │ gh_read_strokes.py   │
 ┌───────────────────────────┐                  │                  │  planes + speeds in  │
 │ PHOTO of a drawing        │   photo_to_strokes.py → predict.py ─►│  Grasshopper → robot │
 └───────────────────────────┘   (shape)          (manner)          └──────────────────────┘
```

## Files

| File | What it does | Run on |
|---|---|---|
| `common.py` | Shared stroke format (one point every 2 mm: x, y, depth, speed, tilt, lean, time), loading the recorded sessions, rendering strokes to an image | — |
| `simulate.py` | Synthetic hand-drawn strokes (Quick, Draw!-like shapes; slower in curves, presses harder when slow, a habitual lean per "person"). **For testing only, never as evidence** | any |
| `train.py` | Trains the manner model (bidirectional LSTM) and tests it fairly: leave one person/session out, several seeds, two non-AI baselines | laptop (faster with more cores) |
| `photo_to_strokes.py` | Photo/scan → separate strokes in mm (ink mask → skeleton → trace). Can rectify a phone photo from the 4 sheet corners | any |
| `predict.py` | Fills in the manner: **A** path only (no AI) and **B** model | any |
| `export_robot.py` | Robot targets CSV (draw + pen-up travel, tool direction, speed) and a reconstruction JSON for the site | any |
| `gh_read_strokes.py` | Grasshopper Python component: CSV → planes, speeds, preview curves | Rhino 8 |
| `run_demo.py` | The whole chain on one recorded drawing the model never saw, with A/B/C comparison | any |

## Setup (once)
Put this folder as `stroke_capture/pipeline/` in the repo. From `stroke_capture/`:
```
pip install torch numpy scipy scikit-image pillow matplotlib
```

## Daily use
```
cd stroke_capture
python pipeline/train.py --data data                          # train + fair test on real strokes
python pipeline/run_demo.py --data data --session <id>         # full chain on one unseen drawing
```
With a real photo of a sheet:
```
python pipeline/photo_to_strokes.py sheet.jpg --corners "u1,v1 u2,v2 u3,v3 u4,v4" --size 420 297 --out sheet_strokes.json
python pipeline/predict.py sheet_strokes.json --model data/training/runs/<run>/model.pt --out-prefix sheet
python pipeline/export_robot.py sheet_B_model.json --name sheet_B --image sheet.jpg
```
(corners in pixels: bottom-left, bottom-right, top-right, top-left of the sheet; size in mm.)

Pipeline test with simulated strokes only (no recordings needed):
```
python pipeline/simulate.py --people 6 --strokes 80 --out sim.json
python pipeline/train.py --sim sim.json --sim-only
```

## The test (what we report on 17 December)
For each drawing the model has never seen, three versions:

| | How it is drawn | Role |
|---|---|---|
| **A** path only | follows the line, pen upright, constant speed and pressure | no-AI baseline |
| **B** model | depth, speed, tilt predicted from the shape | our method |
| **C** replay | the recorded movement | best possible |

Measured: error in depth (mm), speed (mm/s), tilt (deg) against the recording. B must beat A
and the **power-law baseline** (a known rule: hands slow down in tight curves, v = k·R^(1/3)).

## Known limitations (be honest about these)
- **Drawing direction and order are guessed** from a photo (start at the top/left). In our
  recordings this is right about 6 times out of 10. `run_demo.py` reports results with the
  guessed and with the true direction, so we can show how much this costs.
- **Overlapping strokes** can be split into pieces by the photo step.
- **The model needs data.** With 31 strokes it does not beat the baselines yet. Target: 300+
  strokes from several people, then retest.
- **Simulated strokes** test the software; they cannot show that the model learned a real hand.
- `gh_read_strokes.py` is written against the CSV format but not yet tested inside
  Grasshopper: check the first plane points down into the board before running the robot.
- Robot pressing: depth is clamped (`--max-press`, default 3 mm); use a spring-loaded pen holder.
