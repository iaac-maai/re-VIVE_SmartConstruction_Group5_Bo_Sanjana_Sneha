# re:VIVE — teaching a robot to draw like a restorer's hand

**Smart Construction · IAAC MAAI · Group 5: Bo, Sanjana, Sneha**

Restoring a historic facade means redrawing ornaments, cornices and hatching the way a skilled hand
would: not only *where* the lines go, but *how* they are drawn. re:VIVE records that "how" with a
tracked pen, learns it with AI, and hands it to a robot.

We record a person drawing with an HTC Vive tracker mounted on a pen: where the tip goes, how hard
it presses, how fast it moves and how it tilts. AI models learn the **manner** of each stroke and the
**order** strokes are drawn in. After that, a **photo of a drawing** is enough: the pipeline finds
the strokes, predicts how each one was drawn, and writes targets a robot can redraw.

<p align="center">
  <img src="Docs/readme/cubes_recorded.gif" width="45%" alt="A real Vive pen recording being replayed">
  &nbsp;
  <img src="Docs/readme/cubes_from_photo.gif" width="45%" alt="A notebook sketch re-drawn by the pipeline">
</p>
<p align="center"><sub><b>Left:</b> a real recording with the Vive pen (session <code>cubes 01 sanj</code>), measured pen height below.
<b>Right:</b> a phone photo of a different notebook sketch, turned into strokes and re-drawn with the <i>predicted</i>
pressure and order. Thicker line = pressing harder; orange ring = pen on the paper, grey = pen up.</sub></p>

| | |
|---|---|
| **Live site** | https://iaac-maai.github.io/re-VIVE_SmartConstruction_Group5_Bo_Sanjana_Sneha/ — every stroke and session replayed in 3D, training results, AI steps |
| **Training data** | **1,837 usable strokes** · 31 sessions · 350 m of drawn line · 212,000 pen samples (as of 2026-12-07) |
| **Models** | Manner model (bidirectional LSTM) · drawing-order model (learned policy) · photo → strokes tracer |
| **Output** | Robot target CSV → Grasshopper |

---

## Contents
1. [The project](#1-the-project)
2. [How it works](#2-how-it-works)
3. [Hardware and setup](#3-hardware-and-setup)
4. [Recording with the Vive pen](#4-recording-with-the-vive-pen)
5. [The training data](#5-the-training-data)
6. [Training the manner model](#6-training-the-manner-model)
7. [Learning the drawing order](#7-learning-the-drawing-order)
8. [Extra data: the DifferSketching experiment](#8-extra-data-the-differsketching-experiment)
9. [From a photo to a robot drawing](#9-from-a-photo-to-a-robot-drawing)
10. [The website](#10-the-website)
11. [Other parts of the project](#11-other-parts-of-the-project)
12. [Command cheat sheet](#12-command-cheat-sheet)
13. [Honest limits and next steps](#13-honest-limits-and-next-steps)
14. [Repository map and branches](#14-repository-map-and-branches)
15. [Team and references](#15-team-and-references)

---

## 1. The project

Facade restoration is still largely manual. Damaged ornament is documented in photos and redrawn by
hand, and the quality depends on the drawer's skill: the pressure in a cornice curl, the rhythm of
hatching, which line comes first. A robot can repeat geometry, but on its own it draws every line the
same way.

re:VIVE treats this as **learning from demonstration**:

| Step | What happens | Learned or designed |
|---|---|---|
| Perceive | Find facade elements in a photo; trace the strokes of a drawing | Segmentation: learned (in progress) · tracing: designed |
| Decide | Which stroke next, and from which end | **Learned** from recordings (order model) |
| Generate | Pressure, speed and tilt along every stroke | **Learned** from recordings (manner model) |
| Act | Robot redraws it | Robot targets exported to Grasshopper |
| Check | Compare the robot's result with the original | Designed metric ([`ai/compare_result.py`](stroke_capture/ai/compare_result.py)) |

The restoration scenario is explained in
[`Docs/reVIVE_restoration_scenario_explained.pdf`](Docs/reVIVE_restoration_scenario_explained.pdf), and
the reasoning about what is AI here (and what isn't) is in [`stroke_capture/ai/README.md`](stroke_capture/ai/README.md).

## 2. How it works

```
 RECORD                         LEARN                                  USE
 ┌──────────────────────┐       ┌──────────────────────────────┐       ┌───────────────────────────────┐
 │ Vive tracker on a pen│       │ manner model (BiLSTM):       │       │ photo of a drawing            │
 │ → tip x, y, height,  │──────►│  stroke shape → pressure,    │       │  → strokes (photo_to_strokes) │
 │   speed, tilt, ~90 Hz│       │  speed, tilt along the stroke│──────►│  → order + direction (learned)│
 │ strokes found        │       │ order model:                 │       │  → manner (learned)           │
 │ automatically        │──────►│  which stroke next, which end│──────►│  → robot CSV → Grasshopper    │
 └──────────────────────┘       └──────────────────────────────┘       └───────────────────────────────┘
```

**One rule for every learned part:** it has to beat a simple non-AI rule on drawings it has **never
seen**, and when it doesn't, we report it as worse.

## 3. Hardware and setup

| | |
|---|---|
| Tracking | HTC Vive tracker on a pen, SteamVR base stations, Windows PC with SteamVR running |
| Drawing surface | Any flat board, calibrated by touching its corners with the pen |
| Robot side | Rhino + Grasshopper reads the exported CSV ([`gh_read_strokes.py`](stroke_capture/pipeline/gh_read_strokes.py)) |
| Software | Python 3.10+; `openvr`, `numpy`, `matplotlib` for recording; `torch` for training |

```bash
cd stroke_capture
python -m venv venv
venv\Scripts\activate            # Windows (source venv/bin/activate on macOS/Linux)
pip install -r requirements.txt  # recording + viewer
pip install torch                # training and the photo pipeline
```

OpenVR is opened in background mode, so recording runs next to the `tracker_udp.py` → Grasshopper
stream from the `HRC-HTCVIVE-PORTABLE` package. Training, the photo pipeline and the website don't
need the Vive and run on any machine.

## 4. Recording with the Vive pen

1. **Calibrate the tip** (`python calibrate_tip.py`, once per tracker mount): put the tip in a dent and
   rock the pen for 15 s. The tracker only sees its puck; this finds the tip in the puck's frame
   (aim for RMS < 1 mm).
2. **Calibrate the board** (`python calibrate_board.py --out board.json`, once per board placement):
   touch 3–4 corners. This fits the drawing plane.
3. **Record** (`python record.py --board board.json --label "cornice curl 01" --layer EXISTING`): the
   tracker is streamed at ~90 Hz. Strokes are split **automatically** from the tip's height above the
   board: contact below 2 mm, lift-off above 5 mm. No button press per stroke.
4. **Check** (`python view.py sessions/<id>`) and **add to the database**
   (`python stroke_db.py add --all`). On Windows, `save_and_push.bat` does the database update, the
   viewer and the git push in one step.

Each session keeps the raw motion, the detected strokes and the pen plane at every sample, so
Grasshopper can rebuild the pen on the board. Full instructions: [`stroke_capture/README.md`](stroke_capture/README.md).

## 5. The training data

<img src="Docs/readme/training_data_gallery.png" width="100%" alt="16 recorded sessions drawn as line drawings, line width by pen pressure">

| | |
|---|---|
| Usable strokes | **1,837** (plus 78 short taps and 64 strokes from excluded sessions) |
| Sessions | 40 recorded, **31 with usable strokes**; 4 excluded (bad calibration, tracking jump, false starts) |
| Recording time | 91 minutes |
| Drawn line | 350 m |
| Pen samples | 212,000 in usable strokes (~90 per second) |
| Drawers | Several people; some sessions are labelled by drawer (Bo, Sanjana, Emma, Karthik) |
| Motifs | Circles, fills, lines, cornice curls, hatching, waves, triangles, squares, flowers, leaves, stars, cubes, spirals, free drawing |

### How it grew

<img src="Docs/readme/dataset_growth.png" width="80%" alt="Cumulative usable strokes per recording session">

The most recent models were trained on about 1,075 strokes; the dataset has grown by 70% since.
Retraining on all of it is the next step.

### What is in it

<img src="Docs/readme/strokes_per_motif.png" width="70%" alt="Usable strokes per motif">

Printable [drawing sheets](stroke_capture/ai/sheets/drawing_sheets.pdf) (house, cornices, windows,
balustrades, rosettes, hatching) set what to record next, so the data moves from test shapes toward
facade elements.

### What a stroke looks like

<img src="Docs/readme/stroke_stats.png" width="100%" alt="Distributions of stroke length, duration, mean speed and pen tilt">

A typical stroke is 13.5 cm long, takes about one second and moves at 13.5 cm/s, with the pen tilted
about 20° from vertical. The spread is wide: short hatching flicks of a few centimetres sit next to
long lines and curls of 30–40 cm.

### Data format

Everything lives in [`stroke_capture/data/`](stroke_capture/data/) and is committed to git:

| File | Content |
|---|---|
| `sessions/<id>/raw.jsonl.gz` | Every tracker sample: time, position, rotation, validity (SteamVR frame, mm) |
| `sessions/<id>/strokes.json.gz` | Detected strokes in board coordinates, with depth per sample |
| `sessions/<id>/planes.csv` | Pen plane (position + orientation) at every sample, for Grasshopper |
| `strokes.db` | SQLite database of all sessions and strokes |
| `sessions.csv` | One row per session: label, duration, stroke counts, board fit, tip calibration, status |
| `strokes.csv` | One row per stroke: length, duration, speed, depth, straightness, direction, tilt, entry/exit |
| `dataset/strokes_64.{npz,pt,json}` | Training tensor `(1837, 64, 5)`: each stroke resampled to 64 points of `dx, dy, depth, speed, t` |
| `training/runs/<run>/` | Every training run: `run.json` (settings, metrics, loss curves) and `model.pt` |

<details>
<summary><b>Every recording session</b> (click to open)</summary>

| Session | Label | Motif | Strokes (usable) | Length (m) | Duration | Board fit | Status |
|---|---|---|---|---|---|---|---|
| `20261130_154047` | first test | tests | 8 (0) | 0.0 | 774 s | 0.13 mm | excluded — recorded before tip calibration |
| `20261130_155547` | test 2 | tests | 9 (9) | 1.9 | 43 s | 0.39 mm | ok |
| `20261130_160824` | test 3 | tests | 11 (8) | 1.5 | 38 s | 0.39 mm | ok |
| `20261201_142958` | cornice curl 01 | cornice curls | 0 (0) | 0.0 | 13 s | 0.39 mm | excluded — false start, no strokes |
| `20261201_143451` | cornice curl 01 | cornice curls | 14 (14) | 2.5 | 46 s | 3.41 mm | ok |
| `20261201_151025` | cornice curl 02 | cornice curls | 11 (11) | 1.6 | 31 s | 3.41 mm | ok |
| `20261201_151123` | cornice curl 03 | cornice curls | 12 (11) | 2.0 | 32 s | 3.41 mm | ok |
| `20261201_151423` | cornice curl 04 | cornice curls | 4 (0) | 0.0 | 62 s | 3.41 mm | excluded — false start, re-recorded as 20261201_151529 |
| `20261201_151529` | cornice curl 04 | cornice curls | 14 (14) | 2.0 | 30 s | 3.41 mm | ok |
| `20261201_151634` | circle 01 | circles | 29 (26) | 2.5 | 92 s | 3.41 mm | ok |
| `20261201_151854` | small circle 02 | circles | 71 (71) | 9.3 | 139 s | 3.41 mm | ok |
| `20261201_152150` | medium circle 01 | circles | 101 (101) | 22.5 | 180 s | 3.41 mm | ok |
| `20261201_152525` | large circle 01 | circles | 98 (95) | 33.1 | 180 s | 3.41 mm | ok |
| `20261201_153002` | long lines 01 | lines | 100 (100) | 19.2 | 186 s | 3.41 mm | ok |
| `20261201_153346` | short lines 01 | lines | 126 (122) | 6.3 | 174 s | 3.41 mm | ok |
| `20261201_153726` | small squares 01 | squares | 109 (102) | 11.5 | 173 s | 3.41 mm | ok |
| `20261201_154822` | small fill 01 | fills | 37 (33) | 18.1 | 197 s | 3.10 mm | ok |
| `20261201_160158` | small fill 02 | fills | 0 (0) | 0.0 | 25 s | 3.10 mm | ok |
| `20261201_160323` | small fill 02 | fills | 128 (117) | 33.1 | 261 s | 0.29 mm | ok |
| `20261202_133400` | fill 01 | fills | 83 (75) | 18.3 | 177 s | 4.30 mm | ok |
| `20261202_133753` | triangle 01 | triangles | 52 (0) | 0.0 | 88 s | 4.30 mm | excluded — tracking jumped ~20 cm at 50 s (pen read 25 cm under and off the board); first 50 s already 20-50 mm below board |
| `20261203_095059` | triangles 01 | triangles | 106 (105) | 5.2 | 149 s | 0.48 mm | ok |
| `20261203_112315` | stars 01 bo | stars | 101 (98) | 16.8 | 414 s | 0.12 mm | ok |
| `20261203_113824` | waves 01 bo | waves | 111 (110) | 15.8 | 294 s | 0.12 mm | ok |
| `20261203_115729` | cubes 01 sanj | cubes | 103 (93) | 4.9 | 166 s | 0.28 mm | ok |
| `20261203_120307` | spirals 01 sanj | spirals | 42 (40) | 9.8 | 129 s | 0.28 mm | ok |
| `20261203_120833` | cross hatch 01 sanj | hatching | 0 (0) | 0.0 | 11 s | 0.28 mm | ok |
| `20261203_121150` | cross hatch 01 sanj | hatching | 63 (60) | 8.9 | 89 s | 0.15 mm | ok |
| `20261203_121643` | leaf 01 | leaves | 102 (100) | 15.5 | 167 s | 0.15 mm | ok |
| `20261203_122008` | flowers 01 | flowers | 102 (101) | 26.2 | 204 s | 0.15 mm | ok |
| `20261203_122412` | emma 01 | free drawing | 2 (2) | 0.2 | 18 s | 0.15 mm | ok |
| `20261203_122656` | emma 01 | free drawing | 17 (10) | 1.7 | 110 s | 1.18 mm | ok |
| `20261203_123605` | karthik 01 | free drawing | 21 (20) | 2.3 | 81 s | 0.17 mm | ok |
| `20261203_123921` | karthik 02 | free drawing | 20 (19) | 1.4 | 46 s | 0.17 mm | ok |
| `20261203_124211` | circles 01 | circles | 0 (0) | 0.0 | 32 s | 0.17 mm | ok |
| `20261203_124505` | circles 01 | circles | 13 (13) | 1.3 | 71 s | 0.31 mm | ok |
| `20261207_114138` | test 01 | tests | 0 (0) | 0.0 | 1 s | 0.31 mm | ok |
| `20261207_114644` | curls | cornice curls | 86 (84) | 15.5 | 324 s | 1.26 mm | ok |
| `20261207_122009` | hatch | hatching | 0 (0) | 0.0 | 28 s | 1.26 mm | ok |
| `20261207_122115` | hatch | hatching | 73 (73) | 38.6 | 212 s | 0.29 mm | ok |

The table is generated by [`Docs/readme/make_media.py`](Docs/readme/make_media.py). "Board fit" is
how flat the calibrated board was (lower is better); sessions above ~1 mm have noisier pen height.
</details>

## 6. Training the manner model

**Task:** from the shape of a stroke only (what a photo shows), predict along the stroke:
pen **height above the board** (a stand-in for pressure), **speed** and **tilt**.

| | |
|---|---|
| Input | The stroke resampled to 64 points, as steps `dx, dy` (v2 also tried curvature, position and length) |
| Output per point | Depth (mm), speed (mm/s), tilt (°), tilt direction (cos, sin) |
| Model | Bidirectional LSTM, 2 layers × 64 units, dropout 0.2 ([`experiment.py`](stroke_capture/experiment.py), [`train_lstm.py`](stroke_capture/train_lstm.py), [`pipeline/train.py`](stroke_capture/pipeline/train.py)) |
| Training | Adam, learning rate 0.003, weight decay 1e-4, batch 64, up to 200 epochs, early stopping after 40 epochs without improvement, random-rotation augmentation |
| Time | About 8 minutes per 5-fold run |
| Baseline | Draw every stroke "the average way": the mean of the training strokes' depth, speed and tilt |

**How it is tested:** cross-validation **by session**. A whole session is held out and scored by a
model that never trained on it. Strokes of one session look alike, so a random split would flatter
the model. "Skill" is how much lower the error is than the baseline's: +10% means 10% less error,
below 0 means worse than the baseline.

### Results by version

<img src="Docs/readme/model_versions.png" width="90%" alt="Skill of model versions v1 to v4 per target">

| Version | Change | Strokes | Depth error (model / baseline) | Speed error | Tilt error | Overall |
|---|---|---|---|---|---|---|
| v1 | path → manner | 834 | 1.64 / 1.58 mm | **85.7** / 93.0 mm/s | 12.2 / 11.2° | −1.5% |
| v2 | + curvature, position, length | 834 | 1.89 / 1.58 mm | 97.2 / 93.0 mm/s | 11.6 / 11.2° | −9.2% |
| v3 | depth relative to each session | 834 | 1.25 / 1.15 mm | **82.5** / 93.0 mm/s | 12.0 / 11.2° | −1.3% |
| v4 | v3 + more sessions | 909 | 1.48 / 1.26 mm | **79.7** / 94.0 mm/s | 11.8 / 10.9° | −3.7% |

Errors are mean absolute errors on held-out sessions. Bold = better than the baseline.

### Training curves

<img src="Docs/readme/learning_curves.png" width="90%" alt="Training and held-out loss per epoch for v1 and v4">

The training loss keeps falling, but the loss on held-out sessions stays flat or rises. Early
stopping keeps the best epoch, which is very early. The model memorises how the training sessions
were drawn faster than it learns something that carries over to a new session: a sign that it needs
more, and more varied, data rather than a bigger model.

### What we learned
- **Speed is learned.** Every version except v2 beats the baseline on speed, up to 15% (v4). Hands
  slow down in curves, and the model picks that up from the shape.
- **Pressure and tilt are not learned yet.** Board calibration noise (±2–5 mm on some boards) is as
  large as the pressure differences, and tilt is mostly a personal habit (most sessions don't say
  who drew them).
- **More inputs made it worse (v2).** With under 1,000 strokes, extra features gave the model more
  ways to memorise.

Run your own: `cd stroke_capture && python experiment.py --name my_run`. The result is saved in
`data/training/runs/` and appears on the website's Training page.

## 7. Learning the drawing order

A photo doesn't show which stroke came first, or which end the pen started from. Our recordings do,
so [`ai/order_model.py`](stroke_capture/ai/order_model.py) learns a next-stroke policy from them,
using only features a photo also has: the jump from the last stroke, whether it touches it, where each
end sits, which way the stroke runs, how much it bends at the start, and its length.

<img src="Docs/readme/order_direction.png" width="80%" alt="Direction accuracy of rules and learned order models">

- On whole recorded strokes the learned model gets the start end right **64%** of the time, against
  39% for the "top-left first" rule. Its strongest cue: the pen starts where a stroke bends most
  (curls start at their centre).
- On the **pieces a photo is traced into**, every method falls to about 50%: a piece cut out of a
  line loses that cue. Details and the photo-piece experiment: [`ai/README.md`](stroke_capture/ai/README.md).

## 8. Extra data: the DifferSketching experiment

Can a large public dataset make up for having only ~1,000 recorded strokes? We tested
**[DifferSketching](https://chufengxiao.github.io/DifferSketching/)** (SIGGRAPH Asia 2022): 3,614
tablet sketches of 3D objects by 106 people, 206,055 strokes with pen pressure and timing (no tilt).
Pressure was used as a stand-in for pen height; tilt was left out of the loss.

**Setup:** pre-train the manner LSTM (2 × 48 units) on 40,000 DifferSketching strokes, then fine-tune
on our recordings. Compared with training on recordings only, **leave-one-session-out on 18 sessions
× 3 seeds, scored only on real Vive strokes**.

<img src="Docs/readme/manner_errors.png" width="90%" alt="Depth, speed and tilt error for baseline, recordings-only and pre-trained models">

| Result | |
|---|---|
| Manner, per session | Pre-training helps a little: depth −0.08 mm, speed −5.7 mm/s, tilt −0.9°; better in 12–13 of 18 sessions. Speed (p = 0.05) and tilt (p = 0.02) are significant, depth is not. |
| Manner, weighted by strokes | The speed gain disappears (82.9 vs 82.5 mm/s): the gain comes from the small sessions. |
| Against the baseline | Both LSTMs are still **worse than the average-stroke baseline on depth and tilt**. |
| Tablet data alone | Predicts speeds about 6× too high: tablet sketching is not drawing on a board. |
| Order model | **DifferSketching makes it worse** (64% → 47%). Tablet sketchers go top-to-bottom, left-to-right; our Vive drawers don't. The order model stays trained on recordings only. |

**Conclusion:** public sketch data is not a substitute for recording. More varied Vive recordings
(the drawing sheets) matter more.

> Code: [`pipeline/external_differsketching.py`](stroke_capture/pipeline/external_differsketching.py)
> (loader) and [`pipeline/pretrain_differsketching.py`](stroke_capture/pipeline/pretrain_differsketching.py)
> (pre-training). Runs: [`20261204_095821_lstm_differsketching_pretrain`](stroke_capture/data/training/runs/20261204_095821_lstm_differsketching_pretrain/)
> and [`20261204_095821_lstm_loso_recordings_only`](stroke_capture/data/training/runs/20261204_095821_lstm_loso_recordings_only/).
> The raw dataset (~2 GB) is not in git: download it into `stroke_capture/data/external/`.

## 9. From a photo to a robot drawing

**Example: a notebook sketch of three hatched cubes**, photographed on ruled paper
([`pipeline/examples/cubes/`](stroke_capture/pipeline/examples/cubes/)):

<img src="Docs/readme/cubes_pipeline.png" width="100%" alt="Photo, cleaned image, ordered strokes and predicted pressure">

1. **Clean the photo** ([`prep_cubes.py`](stroke_capture/pipeline/examples/cubes/prep_cubes.py)): the
   ruled lines were as dark as the pencil but much thinner (~2 px vs 6–12 px), so they are removed by
   thickness. The page edge and the table are cut away.
2. **Photo → strokes** ([`photo_to_strokes.py`](stroke_capture/pipeline/photo_to_strokes.py)): ink
   mask → skeleton → traced lines, joined where one pen stroke was split; order and direction from the
   learned order model. 86 strokes; the dense hatching comes out in several pieces.
3. **Predict the manner** ([`predict.py`](stroke_capture/pipeline/predict.py)): pressure, speed and
   tilt for every point.
4. **Export for the robot** ([`export_robot.py`](stroke_capture/pipeline/export_robot.py)): 2,045 robot
   targets (drawing + pen-up travel, tool direction, speed) →
   [`gh_read_strokes.py`](stroke_capture/pipeline/gh_read_strokes.py) in Grasshopper.

The same chain on a simpler drawing:

<img src="Docs/readme/house_from_drawing.gif" width="40%" alt="House drawing re-drawn with predicted manner">

```bash
cd stroke_capture
python pipeline/photo_to_strokes.py sheet.jpg --corners "u1,v1 u2,v2 u3,v3 u4,v4" --size 420 297 \
    --join --order-model ai/models/order_model.json --out sheet_strokes.json
python pipeline/predict.py sheet_strokes.json --model <run>/model.pt --out-prefix sheet
python pipeline/export_robot.py sheet_B_model.json --name sheet_B --image sheet.jpg
```

More on the pipeline: [`stroke_capture/pipeline/README.md`](stroke_capture/pipeline/README.md).

## 10. The website

**https://iaac-maai.github.io/re-VIVE_SmartConstruction_Group5_Bo_Sanjana_Sneha/**

| Page | What it shows |
|---|---|
| Overview | Totals and progress of the dataset |
| Strokes | Every stroke, filterable, with its depth, speed and tilt profile |
| Drawings | Every session replayed with a 3D pen on the board |
| Training | All training runs with their scores against the baseline |
| AI | The order model, the photo pipeline results, the drawing sheets |

The site is rebuilt from `stroke_capture/data/` by [`site_build.py`](stroke_capture/site_build.py) and
published by GitHub Actions ([`.github/workflows/pages.yml`](.github/workflows/pages.yml)) on every push
to `main` or `stroke-capture`. Local preview:
`cd stroke_capture && python site_build.py --serve` → http://127.0.0.1:8000.

## 11. Other parts of the project

| Part | What it is | Status |
|---|---|---|
| [`revive_mock/`](revive_mock/) | Streamlit prototype of the restoration workspace: upload a facade photo, annotate strokes as EXISTING / INFERRED / PROPOSED, preview repeats, export DXF | Prototype, no trained AI |
| Facade segmentation (branch [`cmp-facade-segmentation`](https://github.com/iaac-maai/re-VIVE_SmartConstruction_Group5_Bo_Sanjana_Sneha/tree/cmp-facade-segmentation)) | DeepLabV3 fine-tuned on the [CMP Facade Database](https://cmp.felk.cvut.cz/~tylecr1/facade/) to find windows, cornices, balconies in a photo | Script written, not trained yet |
| [`stroke_capture/ai/`](stroke_capture/ai/) | Order model, drawing sheets, facade element library, photo-split evaluation, result comparison | Working |
| [`Docs/`](Docs/) | Restoration scenario PDF, project notebook, tensor → JSON notebook | — |

## 12. Command cheat sheet

All from `stroke_capture/`:

| Goal | Command |
|---|---|
| Calibrate tip / board | `python calibrate_tip.py` · `python calibrate_board.py --out board.json` |
| Record a session | `python record.py --board board.json --label "waves 01" --layer EXISTING` |
| Look at a session | `python view.py sessions/<id>` |
| Add sessions, export training data | `python stroke_db.py add --all` · `python stroke_db.py export --points 64` |
| Dataset totals | `python stroke_db.py stats` |
| Save and push (Windows) | `save_and_push.bat` (or `python publish.py`) |
| Train and score a model | `python experiment.py --name my_run` |
| Photo → robot | see [section 9](#9-from-a-photo-to-a-robot-drawing) |
| Website preview | `python site_build.py --serve` |
| Tests | `python -m pytest tests` |
| Rebuild this README's graphs | `python ../Docs/readme/make_media.py` |

## 13. Honest limits and next steps

| Limit | What we do next |
|---|---|
| Latest models trained on 1,075 of 1,837 strokes | Retrain the manner and order models on the full dataset |
| Pressure and tilt are not beaten yet; board calibration noise is as large as the signal | Re-level boards; label who drew each session so tilt can be learned per person |
| The model memorises sessions (flat held-out loss) | More varied recordings from the drawing sheets; more drawers |
| Direction from a photo is ~50% on traced pieces | Use line width at each end (ink is heavier where the pen lands) |
| Dense hatching splits into many pieces | Trace fills as regions instead of lines |
| Facade photos: segmentation model not trained yet | Train the DeepLabV3 script on the CMP facade set |
| Nothing drawn by the robot yet | Run the CSV through Grasshopper, photograph the result, score it with `ai/compare_result.py` |

## 14. Repository map and branches

| Path | What |
|---|---|
| [`stroke_capture/`](stroke_capture/) | Recording, stroke detection, database, website, model training ([README](stroke_capture/README.md)) |
| [`stroke_capture/pipeline/`](stroke_capture/pipeline/) | Photo → strokes → model → robot CSV ([README](stroke_capture/pipeline/README.md)) |
| [`stroke_capture/ai/`](stroke_capture/ai/) | Order model, drawing sheets, facade elements, result check ([README](stroke_capture/ai/README.md)) |
| [`stroke_capture/data/`](stroke_capture/data/) | All recordings, database, CSVs, training tensors, training runs |
| [`stroke_capture/web/`](stroke_capture/web/) | Website front end (3D pen viewer) |
| [`stroke_capture/tests/`](stroke_capture/tests/) | Stroke detection tests on simulated recordings |
| [`revive_mock/`](revive_mock/) | Streamlit restoration-workspace prototype |
| [`Docs/`](Docs/) | Project explainer, notebooks |
| [`Docs/readme/`](Docs/readme/) | Graphs and animations in this README, and the script that makes them |

| Branch | Purpose |
|---|---|
| `main` | Stable version; GitHub's front page |
| `stroke-capture` | Day-to-day work: recordings, training, pipeline, website. Merged into `main` by pull request |
| `differsketching-pretrain` | The DifferSketching experiment (merged) |
| `cmp-facade-segmentation` | Facade segmentation training script |

## 15. Team and references

**Bo De Roeck, Sanjana Kiran, Sneha Sachin Shenoy** — IAAC, Smart Construction Studio 2026/27.
Façade restoration with generative AI through human–computer interaction.

- Xiao, C., Su, W., Liao, J., Lian, Z., Song, Y.-Z., Fu, H. *DifferSketching: How Differently Do People
  Sketch 3D Objects?* ACM Transactions on Graphics (SIGGRAPH Asia), 2022.
- Tyleček, R., Šára, R. *Spatial Pattern Templates for Recognition of Objects with Regular Structure.*
  GCPR 2013 (CMP Facade Database).
- HTC Vive tracking through [OpenVR](https://github.com/ValveSoftware/openvr) / [pyopenvr](https://github.com/cmbruns/pyopenvr).
