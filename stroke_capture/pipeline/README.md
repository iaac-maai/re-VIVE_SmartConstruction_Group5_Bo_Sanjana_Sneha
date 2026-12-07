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
| `external_differsketching.py` | Loader: DifferSketching tablet sketches → the same stroke format (pressure as a depth proxy, tilt missing). See *Extra training data* below | any |
| `pretrain_differsketching.py` | Experiment: pretrain on DifferSketching, fine-tune on our recordings, compare with recordings-only under the same leave-one-session-out test; writes the site runs | laptop (hours) |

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

## Extra training data: DifferSketching (tested 3 Dec 2026)
[DifferSketching](https://chufengxiao.github.io/DifferSketching/) (SIGGRAPH Asia 2022): 3,620 pen-tablet
sketches of 3D objects by 106 novices and professionals, with stroke order, per-point pressure and
start/end times. We tested whether it helps our two models. **The raw data is not in git**
(`data/external/` is in `.gitignore`).

**Get it:** download the dataset from the project page and unzip it into
`data/external/differsketching/DifferSketching_Dataset/` (only the `*/original_json/` folders are read). Then:
```
python pipeline/external_differsketching.py data/external/differsketching/DifferSketching_Dataset   # cache + stats
python pipeline/pretrain_differsketching.py --data data          # manner comparison (hours; resumable)
python pipeline/pretrain_differsketching.py --write-run          # two runs for the site
python ai/order_model.py --differsketching data/external/differsketching/cache/differsketching_strokes.pkl
```

**How a tablet stroke becomes a pipeline stroke** (details in the loader's docstring):

| Column | From | Honest? |
|---|---|---|
| x, y | canvas pixels × **1.815 mm/px**, y flipped. The scale makes the median DS stroke as long as our median stroke (135 mm); a pixel has no known physical size | scale is a choice |
| t | spread evenly between each stroke's start and end time (the tablet samples at a steady rate; per-point times are not stored) | close |
| speed | from path and t (central difference over 25 ms) | real timing, but a tablet hand: at equal length about 2.3× faster than on the Vive board (median 491 vs 215 mm/s) |
| depth | **PROXY, not measured depth.** Pen pressure normalised per sketch: `depth = -1.0 - 1.5 × (p - median)/robust_sd`, so harder pressing = deeper, with the median and spread of our recorded depth | proxy |
| tilt, ax, ay | **missing** (NaN). `train.py` now masks missing targets out of the loss, so nothing is learned about tilt from this data | — |

Construction (guide) lines (`draw_type 1`) are kept for the manner model (real hand movement) and
dropped for the order model (our recordings and photos only show ink). The `use_pressure` flag is
only a display setting; pressure is recorded in every sketch.

**Manner model (depth, speed).** Leave one recorded session out (18 sessions, 1,075 strokes) × 3 seeds, scored
only on the held-out Vive recordings. Pretraining: 8 epochs on 40,000 DS strokes (ink and construction);
fine-tuning: 60 epochs, lr 0.001 (fixed before seeing results). Recordings only = `train.py` as it is.

| Mean error per held-out session | Depth (mm) | Speed (mm/s) | Tilt (°) |
|---|---|---|---|
| profile baseline (average manner along the stroke) | **1.56** | 91.5 | **10.1** |
| power-law baseline | 1.56 | 89.5 | 10.1 |
| LSTM, recordings only | 2.24 | 86.9 | 11.4 |
| **LSTM, DS pretrain + fine-tune** | 2.16 | **81.2** | 10.5 |
| LSTM, DS only (no fine-tune) | 1.54 | 558 | 19.7 |

Pretraining minus recordings-only, per session (mean over seeds): depth −0.08 mm (better in 12/18,
Wilcoxon p = 0.17), speed −5.7 mm/s (12/18, p = 0.05), tilt −0.9° (13/18, p = 0.02). The sign is the
same for each of the 3 seeds. **But weighted by strokes** (big sessions count more) the speed gain
disappears: 82.9 vs 82.5 mm/s (depth 2.13 vs 2.20, tilt 10.3 vs 11.0). So: pretraining helps a little,
mostly on small sessions; it does **not** fix depth, where both LSTMs are still worse than the
profile baseline. Tablet speed alone does not transfer (DS-only is about 6× too fast); its depth
error equals the profile only because the proxy was scaled to our recorded depth. Worth keeping as
an option, not as the default model. Site runs: `data/training/runs/20261204_095821_lstm_loso_recordings_only`
and `..._lstm_differsketching_pretrain` (with `model.pt`: pretrain + fine-tune on all 18 sessions).

**Order / direction model** (`ai/order_model.py`, leave one drawing out over 19 recorded drawings,
400 DS sketches = 16,886 ink strokes, weighted by strokes):

| Trained on | Direction right | Next stroke right | Order τ |
|---|---|---|---|
| rule (top/left first) | 39% | 9% | +0.05 |
| nearest stroke | 49% | 28% | +0.03 |
| **recordings only** | **64%** | 27% | +0.01 |
| DifferSketching only | 45% | 25% | −0.05 |
| both | 47% | 25% | −0.03 |
| both, weighted equally | 55% | 26% | −0.00 |

DifferSketching makes direction worse (DS-only worse than recordings-only in 13 of 17 drawings
where they differ). The fitted weights show why: tablet sketchers draw top→bottom and left→right,
our Vive drawers do not. The default order model stays trained on recordings only; the DS variant is
saved separately (`ai/models/order_model_differsketching.json`, `ai/results/order_eval_differsketching.json`).

**Notes.** The manner test froze the 18 sessions (1,075 strokes) present when it started
(`sessions_frozen.json`); session `20261203_113824` arrived during the run and is not in it.
The order test used all 19 drawings; every condition saw the same data.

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
