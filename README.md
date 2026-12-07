# re:VIVE — teaching a robot to draw like a restorer's hand

**Smart Construction · IAAC MAAI · Group 5: Bo, Sanjana, Sneha**

We record how a person draws with a tracked pen: where the tip goes, how hard it presses, how fast it
moves and how it tilts. An AI model learns that "manner" from the recordings. Then a **photo of a
drawing** is enough: the pipeline finds the strokes, predicts how each one was drawn, and writes
targets a robot can redraw.

<p align="center">
  <img src="Docs/readme/cubes_recorded.gif" width="45%" alt="A real Vive pen recording being replayed">
  &nbsp;
  <img src="Docs/readme/cubes_from_photo.gif" width="45%" alt="A notebook sketch re-drawn by the pipeline">
</p>
<p align="center"><sub><b>Left:</b> a real recording with the Vive pen (session <code>cubes 01 sanj</code>), measured pen height below.
<b>Right:</b> a phone photo of a different notebook sketch, turned into strokes and re-drawn with the <i>predicted</i>
pressure and order. Thicker line = pressing harder; orange ring = pen on the paper, grey = pen up.</sub></p>

**Live site** (every stroke and session replayed, training results):
https://iaac-maai.github.io/re-VIVE_SmartConstruction_Group5_Bo_Sanjana_Sneha/
(local preview: `cd stroke_capture && python site_build.py --serve` → http://127.0.0.1:8000)

---

## Contents
1. [How it works](#1-how-it-works)
2. [Recording with the Vive pen](#2-recording-with-the-vive-pen)
3. [The dataset](#3-the-dataset)
4. [Training the manner model](#4-training-the-manner-model)
5. [Learning the drawing order](#5-learning-the-drawing-order)
6. [Extra data: the DifferSketching experiment](#6-extra-data-the-differsketching-experiment)
7. [From a photo to a robot drawing](#7-from-a-photo-to-a-robot-drawing)
8. [Honest limits and next steps](#8-honest-limits-and-next-steps)
9. [Repository map](#9-repository-map)

---

## 1. How it works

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

Every learned part has to beat a simple non-AI rule on drawings it has **never seen**, and we report
it as worse when it doesn't. The full reasoning (why this is an AI system and not just one model) is in
[`stroke_capture/ai/README.md`](stroke_capture/ai/README.md).

## 2. Recording with the Vive pen

- A Vive tracker is mounted on a pen. A tip calibration finds the pen tip in the tracker's frame
  (`calibrate_tip.py`), and a board calibration finds the drawing surface (`calibrate_board.py`).
- `record.py` streams the tracker at about 90 Hz. Strokes are split **automatically** from the tip's
  height above the board (contact below 2 mm, lift-off above 5 mm), so no button is pressed per stroke.
- Each session stores the raw motion, the detected strokes and the pen plane at every sample, so
  Grasshopper can rebuild the pen on the board.

Step-by-step instructions: [`stroke_capture/README.md`](stroke_capture/README.md).
SteamVR / tracker streaming setup: the `HRC-HTCVIVE-PORTABLE` package (patch, `tracker_udp.py`, Grasshopper bridge).

## 3. The dataset

<img src="Docs/readme/dataset_growth.png" width="80%" alt="Cumulative usable strokes per recording session">

- **1,680 usable strokes** from 32 sessions by several people (as of 2026-12-07), plus 76 short
  taps and 64 strokes from sessions excluded for bad calibration.
- Motifs so far: cornice curls, circles, lines, squares, fills and hatching, triangles, stars, waves,
  cubes, spirals, leaves, flowers and free drawings.
- Stored in [`stroke_capture/data/`](stroke_capture/data/): a SQLite database, CSV tables (one row per
  stroke / per session), gzipped raw recordings and a training export of shape `(N, 64, 5)`.
- Printable [drawing sheets](stroke_capture/ai/sheets/drawing_sheets.pdf) (house, cornices, windows,
  balustrades, rosettes, hatching) set what to record next, so the data covers facade elements.

## 4. Training the manner model

**Task:** from the shape of a stroke only (what a photo shows), predict along the stroke:
pen **height/pressure**, **speed** and **tilt**. Model: bidirectional LSTM
([`train_lstm.py`](stroke_capture/train_lstm.py), [`pipeline/train.py`](stroke_capture/pipeline/train.py)).

**How it is tested:** cross-validation **by session**. A whole session is held out and scored by a
model that never trained on it, because strokes of one session look alike and would flatter the model.
The score is compared with a baseline that draws every stroke "the average way".

<img src="Docs/readme/model_versions.png" width="90%" alt="Skill of model versions v1 to v4 per target">

| Version | Change | Strokes | Score vs baseline |
|---|---|---|---|
| v1 | path → manner | 834 | −1.5% |
| v2 | + curvature, position, length as inputs | 834 | −9.2% |
| v3 | depth relative to each session (removes calibration offset) | 834 | −1.3% |
| v4 | v3 retrained with more sessions | 909 | −3.7% |

What we learned:
- **Speed is learned.** Every version but v2 beats the baseline on speed, up to +15% (v4): hands slow
  down in curves, and the model picks that up from the shape.
- **Pressure and tilt are not learned yet.** Board calibration noise (±2–5 mm) is as large as the
  pressure differences, and tilt is mostly a personal habit (drawers are not labelled yet).

Run it: `cd stroke_capture && python experiment.py --name my_run` (results appear on the site's Training page).

## 5. Learning the drawing order

A photo doesn't show which stroke came first, or which end the pen started from. Our recordings do,
so [`ai/order_model.py`](stroke_capture/ai/order_model.py) learns a next-stroke policy from them,
using only features a photo also has.

<img src="Docs/readme/order_direction.png" width="80%" alt="Direction accuracy of rules and learned order models">

- On whole recorded strokes the learned model gets the start end right **64%** of the time, against
  39% for the "top-left first" rule. Its strongest cue: the pen starts where a stroke bends most
  (curls start at their centre).
- On the **pieces a photo is traced into**, every method falls to about 50%: a piece cut out of a
  line loses that cue. Details and the photo-piece experiment: [`ai/README.md`](stroke_capture/ai/README.md).

## 6. Extra data: the DifferSketching experiment

Can a large public dataset make up for having only ~1,000 recorded strokes? We tested
**[DifferSketching](https://chufengxiao.github.io/DifferSketching/)** (SIGGRAPH Asia 2022): 3,614
tablet sketches of 3D objects by 106 people, 206,055 strokes with pen pressure and timing (no tilt).
Pressure was used as a stand-in for pen height; tilt was left out of the loss.

**Setup:** pre-train the manner LSTM on 40,000 DifferSketching strokes, then fine-tune on our
recordings. Compared with training on recordings only, **leave-one-session-out on 18 sessions × 3
seeds, scored only on real Vive strokes**.

<img src="Docs/readme/manner_errors.png" width="90%" alt="Depth, speed and tilt error for baseline, recordings-only and pre-trained models">

| Result | |
|---|---|
| Manner, per session | Pre-training helps a little: depth −0.08 mm, speed −5.7 mm/s, tilt −0.9°; better in 12–13 of 18 sessions. Speed (p = 0.05) and tilt (p = 0.02) are significant, depth is not. |
| Manner, weighted by strokes | The speed gain disappears (82.9 vs 82.5 mm/s): the gain comes from the small sessions. |
| Against the baseline | Both LSTMs are still **worse than the average-stroke baseline on depth and tilt**. |
| Tablet data alone | Predicts speeds about 6× too high: tablet sketching is not drawing on a board. |
| Order model | **DifferSketching makes it worse** (64% → 47%). Tablet sketchers go top-to-bottom, left-to-right; our Vive drawers don't. The order model stays trained on recordings only. |

**Conclusion:** public sketch data is not a substitute for recording. More varied Vive recordings
(the drawing sheets) matter more. Since this test ran, the dataset has grown from 1,075 to 1,680
strokes, so the next step is to retrain on all of it.

> Code: [`pipeline/external_differsketching.py`](stroke_capture/pipeline/external_differsketching.py)
> (loader) and [`pipeline/pretrain_differsketching.py`](stroke_capture/pipeline/pretrain_differsketching.py)
> (pre-training). Runs: [`20261204_095821_lstm_differsketching_pretrain`](stroke_capture/data/training/runs/20261204_095821_lstm_differsketching_pretrain/)
> and [`20261204_095821_lstm_loso_recordings_only`](stroke_capture/data/training/runs/20261204_095821_lstm_loso_recordings_only/).
> The raw dataset (~2 GB) is not in git: download it into `stroke_capture/data/external/`.

## 7. From a photo to a robot drawing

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

## 8. Honest limits and next steps

| Limit | What we do next |
|---|---|
| Pressure and tilt are not beaten yet; board calibration noise is as large as the signal | Retrain on all 1,680 strokes; re-level boards; label drawers so tilt can be per person |
| Direction from a photo is ~50% on traced pieces | Use line width at each end (ink is heavier where the pen lands) |
| Dense hatching splits into many pieces | Trace fills as regions instead of lines |
| Facade photos: segmentation model not trained yet | Train Sanjana's DeepLabV3 on the CMP facade set |
| Nothing drawn by the robot yet | Run the CSV through Grasshopper, photograph the result, score it with `ai/compare_result.py` |

## 9. Repository map

| Path | What |
|---|---|
| [`stroke_capture/`](stroke_capture/) | Recording, stroke detection, database, website, model training ([README](stroke_capture/README.md)) |
| [`stroke_capture/pipeline/`](stroke_capture/pipeline/) | Photo → strokes → model → robot CSV ([README](stroke_capture/pipeline/README.md)) |
| [`stroke_capture/ai/`](stroke_capture/ai/) | Order model, drawing sheets, facade elements, result check ([README](stroke_capture/ai/README.md)) |
| [`stroke_capture/data/`](stroke_capture/data/) | All recordings, database, CSVs, training runs |
| [`revive_mock/`](revive_mock/) | Early mock of the stroke export format |
| [`Docs/`](Docs/) | Project explainer (restoration scenario), notebooks |
| [`Docs/readme/`](Docs/readme/) | Graphs and animations in this README; rebuild with `python Docs/readme/make_media.py` |
