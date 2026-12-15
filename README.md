# re:VIVE — no-code robot programming: from a photo of a drawing to a robot-ready file

**IAAC MaAI · Smart Construction Studio 26/27 · Operable Futures · Group 5: Bo De Roeck, Sanjana Kiran, Sneha Sachin Shenoy**

Can a photo of a drawing become a program a robot can run, **without writing code**?

re:VIVE says yes. We recorded how people draw with an HTC Vive tracker on a pen, trained AI models that learn
**how** a line is drawn (speed, pressure, tilt) and **in what order**, and built a web app that takes a photo of a
drawing and returns a file a robot can run. The app shows the hand drawing it, simulates a Universal Robots UR10e
arm redrawing it with every joint checked, and exports the robot CSV. No KRL, no URScript, no Rhino, no Grasshopper.
The same CSV also loads unchanged into Grasshopper and simulates on a KUKA arm in PRC ([test](stroke_capture/robot_tests/20261213_kuka_prc/)).

<p align="center">
  <img src="Docs/readme/app_steps.png" width="100%" alt="The five steps of the re:VIVE web app: upload, hand simulation, robot simulation, review and export, and the drawings dashboard">
</p>
<p align="center"><sub>The re:VIVE web app on the room drawing: <b>01</b> upload a photo · <b>02</b> hand simulation (strokes in order, with predicted speed, pressure and tilt) · <b>03</b> robot simulation (a UR10e redraws it, every joint checked) · <b>04</b> review: is it good enough? (98% of the ink drawn, the robot checks, a verdict) · <b>05</b> export the robot CSV · and your drawings, with the examples.</sub></p>

| | |
|---|---|
| **Web app** | https://revive-f25i.onrender.com — photo in, robot file out; source in [`Bo/app`](Bo/app). Free hosting: after 15 minutes without visitors the pipeline server sleeps and takes about a minute to wake up |
| **Stroke library** | https://iaac-maai.github.io/re-VIVE_SmartConstruction_Group5_Bo_Sanjana_Sneha/ — every recorded stroke and session in 3D, training results |
| **Pitch** | https://claude.ai/artifact/6z2UtexUPr8UGrQCeyv4C9 — the scrolling presentation (source in [`Bo/pitch`](Bo/pitch)) |
| **Training data** | **1,979 strokes recorded**, 1,837 usable · 31 sessions · 350 m of line · 212,000 pen samples · plus 206,055 public DifferSketching strokes for pre-training |
| **Models** | Manner model (bidirectional LSTM) · drawing-order model (learned next-stroke policy) · photo → strokes tracer |
| **Output** | Robot CSV (11 columns per target) → simulated on a UR10e in the app, and on a KUKA Agilus in Grasshopper + PRC (6 drawings checked, 4 simulated) · running it on a real robot is our future exploration |
| **Examples in the app** | 10 drawings for everyone who opens it: the room and vase, four architectural sketches, two patterns, a parametric panel and a feature wall |

---

## Contents
1. [The project](#1-the-project)
2. [How it works](#2-how-it-works)
3. [The web app](#3-the-web-app)
4. [Example drawings in the app](#4-example-drawings-in-the-app)
5. [Hardware and setup](#5-hardware-and-setup)
6. [Recording with the Vive pen](#6-recording-with-the-vive-pen)
7. [The training data](#7-the-training-data)
8. [Training the manner model](#8-training-the-manner-model)
9. [Learning the drawing order](#9-learning-the-drawing-order)
10. [Extra data: the DifferSketching experiment](#10-extra-data-the-differsketching-experiment)
11. [Robot brush data: a real photo benchmark](#11-robot-brush-data-a-real-photo-benchmark)
12. [From a photo to a robot file (command line)](#12-from-a-photo-to-a-robot-file-command-line)
13. [The robot: why a UR10e, and how the file maps onto it](#13-the-robot-why-a-ur10e-and-how-the-file-maps-onto-it)
14. [Results](#14-results)
15. [Impact on AEC and smart construction](#15-impact-on-aec-and-smart-construction)
16. [The stroke library website](#16-the-stroke-library-website)
17. [Other parts of the project](#17-other-parts-of-the-project)
18. [Command cheat sheet](#18-command-cheat-sheet)
19. [Honest limits and next steps](#19-honest-limits-and-next-steps)
20. [Repository map and branches](#20-repository-map-and-branches)
21. [Team and references](#21-team-and-references)

---

## 1. The project

Robots can already draw, mark, cut and engrave in construction. What stops most people from using them is the
programming. re:VIVE is research in **no-code robot programming**: the program is a photo of a drawing.

**Three barriers between a drawing and a robot**

| | Barrier | Why it matters |
|---|---|---|
| 01 | **Language** | The same 100 mm pen line is `LIN` in KUKA KRL, `MoveL` in ABB RAPID and `movel` in Universal Robots URScript. Every brand needs its own specialist. |
| 02 | **Skills and cost** | Programming is over 30% of the cost of a robot system (VDE; Wandelbots), and construction already lacks skilled labour. People who can program robots are rarer still. |
| 03 | **Workflow** | A sketch is redrawn in CAD, scripted in Grasshopper, passed through a robot plug-in and compiled into brand code: five tools and a specialist. Only the geometry survives; how the line was drawn is lost. |

**What no-code means here.** *Code*: you write the program (KRL, RAPID, URScript). *Low-code*: you connect blocks
(Grasshopper with KUKA|prc, UR PolyScope). *No-code*: you show what you want (demonstrate, sketch, photograph) and the
software writes the program. re:VIVE sits at the no-code end, and adds what other no-code tools leave out: the
**manner** of the hand.

**Where it sits.** Demonstration learning and calligraphy robots reproduce a hand's movement but need the movement
recorded. Parametric tools (KUKA|prc, COMPAS FAB) give the path without the manner. Painting robots (Paul, e-David,
FRIDA) copy the image. Handwriting recovery finds order and path from an image, but no pressure and no robot.
**Nobody takes a photo in and gives the hand's manner out.** That corner is re:VIVE.

re:VIVE treats the problem as **learning from demonstration**:

| Step | What happens | Learned or designed |
|---|---|---|
| Perceive | Trace the strokes of a drawing from a photo | Designed (ink mask → skeleton → trace) |
| Decide | Which stroke next, and from which end | **Learned** from recordings (order model) |
| Generate | Pressure, speed and tilt along every stroke | **Learned** from recordings (manner model) |
| Act | A robot draws it | Robot CSV, simulated on a UR10e in the app |
| Check | Compare the result with the original | Designed metric ([`ai/compare_result.py`](stroke_capture/ai/compare_result.py)) and the app's Review step |

> The project started as a façade-restoration scenario ([`Docs/reVIVE_restoration_scenario_explained.pdf`](Docs/reVIVE_restoration_scenario_explained.pdf),
> [`revive_mock/`](revive_mock/)). It has since been reframed around no-code robot programming for AEC; the recordings,
> models and pipeline are the same.

## 2. How it works

```
 RECORD                        LEARN                                USE (the web app)
 ┌─────────────────────┐       ┌─────────────────────────────┐      ┌────────────────────────────────────┐
 │ Vive tracker on pen │       │ manner model (BiLSTM):      │      │ 01 photo of a drawing              │
 │ → tip x, y, depth,  │──────►│  stroke shape → pressure,   │      │    → strokes (photo_to_strokes)    │
 │   speed, tilt, 90 Hz│       │  speed, tilt per point      │─────►│    → order + direction (learned)   │
 │ strokes found       │       │ order model:                │      │ 02 hand simulation (manner)        │
 │ automatically       │──────►│  which stroke next, which end│────►│ 03 robot simulation (UR10e, checks) │
 │ + DifferSketching   │       │ pre-trained on 206,055      │      │ 04 review: how close, go or not    │
 │   206,055 strokes   │       │ tablet strokes              │      │ 05 export robot CSV → UR robot     │
 └─────────────────────┘       └─────────────────────────────┘      └────────────────────────────────────┘
```

**One rule for every learned part:** it has to beat a simple non-AI rule on drawings it has **never seen**, and
when it doesn't, we report it as worse.

## 3. The web app

The app lives in [`Bo/`](Bo/) ([README](Bo/README.md)): a web app (React + TypeScript + Vite, three.js for the robot)
that works on a phone and a laptop, and a pipeline server (FastAPI) that runs the team's pipeline in
[`stroke_capture/pipeline`](stroke_capture/pipeline) without changing it.

| Step | Tone | What you see |
|---|---|---|
| 01 Upload | white | A photo, scan or robot CSV and the sheet size. The sheet is found, the drawing traced |
| 02 Hand simulation | cobalt | A marker on paper in 3D, drawing the strokes in the learned order, with live speed, pressure, tilt and lean |
| 03 Robot simulation | black | A UR3e / UR5e / UR10e arm in 3D redrawing it. Reach, wrist singularity, stretched elbow, arm flips and joint speed against the e-Series limits are checked at every target |
| 04 Review | grey | Is it good enough? How close the robot line is to the ink (98% of the ink drawn for the room), the four robot checks, and a verdict: ready for a dry run, check what's left out, or not close yet. Then export, or go back and fix it |
| 05 Export | neon | Model or path-only file, dry run +30 mm, CSV download. With warnings the button turns red and says how many ("Download dry-run CSV with 1,042 warnings"); the file still downloads |

The rest of the app: a landing page ("No code.") with a pad to draw on and download your own line as a robot file,
**Your drawings** (your projects and the examples), **Guideline**, **About**, and **Feedback**, a form that emails
the three of us (through [FormSubmit](https://formsubmit.co), no server of ours). The buttons follow one rule: one
neon main action per page, outlined secondary buttons, plain links for the rest.

**Accounts.** Log in, sign up ("Don't have an account? Sign up here", with an email confirmation) and "Forgot your
password?" (a link by email to `/reset-password`) run on [Supabase](https://supabase.com) Auth when its two keys are
set at build time; without them the app falls back to a demo log-in where any email works. Only the account lives at
Supabase: drawings are stored in the visitor's browser.

What is real and what is a stand-in (from [`Bo/README.md`](Bo/README.md)): the robot CSV parser, the timeline and
the UR kinematics (official DH parameters, closed-form IK, tested on 600 random poses) are real. The robot's housings
are simplified, and projects are stored in the visitor's browser.

### Run it

You need **Node.js 20+** and **[uv](https://docs.astral.sh/uv/)**.

```bash
cd Bo/app && npm install && cd ../server && uv sync     # once
```

Two terminals, from `Bo/app`:

```bash
npm run server    # pipeline server on :8000 (only needed for "photo of a drawing")
npm run dev       # the app on http://localhost:5173
```

The server looks for the pipeline in a `repo_tmp` folder next to `Bo` (Bo's set-up). In this repository, point it at
the pipeline and model first:

```powershell
# Windows PowerShell, from Bo/app
$env:REVIVE_PIPELINE = (Resolve-Path ..\..\stroke_capture\pipeline).Path
$env:REVIVE_MODEL = (Resolve-Path ..\..\stroke_capture\pipeline\examples\house\model.pt).Path
npm run server
```

```bash
# macOS / Linux, from Bo/app
REVIVE_PIPELINE="$(pwd)/../../stroke_capture/pipeline" \
REVIVE_MODEL="$(pwd)/../../stroke_capture/pipeline/examples/house/model.pt" npm run server
```

Check before every change: `npm run check:all` (TypeScript, ESLint, unit tests, build, Ruff, server tests).
Shareable build: `npm run build:share` writes `Bo/app/dist-share/`, a single-page version for an artifact link.

### Deploy (Render)

The live app runs on [Render](https://render.com) (free plan) from [`render.yaml`](render.yaml), a Blueprint with
two services that redeploy on every push to `main`:

| Service | What | Address |
|---|---|---|
| `revive` | Static site: `Bo/app`, `npm ci && npm run build`; `/api/*` is forwarded to the server, every other path goes to the app | https://revive-f25i.onrender.com |
| `revive-server` | Python web service: `Bo/server` (FastAPI), PyTorch CPU-only on Linux through `[tool.uv.sources]` in `Bo/server/pyproject.toml` | https://revive-server-npef.onrender.com/api/health |

For real accounts, set `VITE_SUPABASE_URL` and `VITE_SUPABASE_PUBLISHABLE_KEY` in Render › `revive` › Environment
and redeploy; in Supabase › Authentication › URL Configuration, set the Site URL to the app's address and add
`https://revive-f25i.onrender.com/**` to the Redirect URLs, so the confirmation and reset links come back to the app.

## 4. Example drawings in the app

Everyone who opens the app finds 10 example drawings on **Your drawings**, each a ready project they can open in
the hand simulation, the robot simulation, the review and the export.

<img src="Docs/readme/app_examples.png" width="100%" alt="The 10 example drawings in the app with their stroke counts">

| Example | Shows | Strokes |
|---|---|---|
| Room · Vase | Pen sketches (the original two) | 412 · 493 |
| Curved connection · Circular pavilion · Columns · Ramp up | Our architectural sketches | 261 · 199 · 620 · 334 |
| Nested figures · Cell pattern | Patterns: line work and cells | 117 · 351 |
| Parametric panel | A panel pattern for façades | 1,124 |
| Feature wall | An interior wall drawing | 165 |

Every example is a folder in [`Bo/app/public/samples/`](Bo/app/public/samples/) (`drawing.jpg`, `model_robot.csv`,
`path_only_robot.csv`, `meta.json`), made by the same pipeline as the server. To add one, put the image in
[`Bo/samples_src/`](Bo/samples_src/), give it an id, name and sheet size in `samples.json`, and run from `Bo/server`:

```bash
uv run python scripts/make_samples.py                 # all drawings in Bo/samples_src
uv run python scripts/make_samples.py --only ramp-up  # one again
uv run python scripts/make_samples.py --remove columns # take one out
```

The script writes the folders, `public/samples/index.json` and `src/lib/samples.generated.ts`, the list the app
reads. Room and vase stay first and are offered on the upload page too. The four sketches also draw the landing
page's "No code." animation (`Bo/app/public/media/*-traced.svg`).

## 5. Hardware and setup
| | |
|---|---|
| Tracking | HTC Vive tracker on a pen, SteamVR base stations, Windows PC with SteamVR running |
| Drawing surface | Any flat board, calibrated by touching its corners with the pen |
| Robot side | The web app simulates a UR10e from the exported CSV. Rhino 8 + Grasshopper read the same file with [`gh_csv_reader.py`](stroke_capture/robot_tests/20261213_kuka_prc/grasshopper/gh_csv_reader.py), and PRC simulates it on a KUKA Agilus (tested, [section 13](#13-the-robot-why-a-ur10e-and-how-the-file-maps-onto-it)) |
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

## 6. Recording with the Vive pen
1. **Calibrate the tip** (`python calibrate_tip.py`, once per tracker mount): put the tip in a dent and
   rock the pen for 15 s. The tracker only sees its puck; this finds the tip in the puck's frame
   (aim for RMS < 1 mm).
2. **Calibrate the board** (`python calibrate_board.py --out board.json`, once per board placement):
   touch 3–4 corners. This fits the drawing plane.
3. **Record** (`python record.py --board board.json --label "waves 01" --layer EXISTING`): the
   tracker is streamed at ~90 Hz. Strokes are split **automatically** from the tip's height above the
   board: contact below 2 mm, lift-off above 5 mm. No button press per stroke.
4. **Check** (`python view.py sessions/<id>`) and **add to the database**
   (`python stroke_db.py add --all`). On Windows, `save_and_push.bat` does the database update, the
   viewer and the git push in one step.

Each session keeps the raw motion, the detected strokes and the pen plane at every sample, so
Grasshopper can rebuild the pen on the board. Full instructions: [`stroke_capture/README.md`](stroke_capture/README.md).

## 7. The training data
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
architectural elements.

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

## 8. Training the manner model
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

## 9. Learning the drawing order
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

## 10. Extra data: the DifferSketching experiment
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

## 11. Robot brush data: a real photo benchmark

The IAAC robotics department shared a brush-painting study, *Stroke: Anatomy of the Machine*
(MRAC Studio, Term 1, Oct 2025; ABB IRB140 with a brush). It is the reverse of our recordings:
for every mark we know exactly what the machine did, and we have a photo of the result.
Files and credits: [`stroke_capture/data/robot_brush/`](stroke_capture/data/robot_brush/).

**It is not a hand, so it is not training data.** Machine motion would teach the manner model robot
speeds. It is tagged `source=robot`, lives outside `data/sessions`, and both training loaders skip
`source=robot`. We use it to **test** the photo side of re:VIVE on real paint.

**The benchmark (rb03, 16 × 12 grid).** The 1:1 vector drawing
([`rb03_grid16x12_logic.pdf`](stroke_capture/data/robot_brush/drawings/rb03_grid16x12_logic.pdf))
gives all 192 paths, where the brush lands, and the order: dip, paint one column from the bottom
row up, dip again. [`ai/robot_brush.py`](stroke_capture/ai/robot_brush.py) reads it, fits the photo
onto it, runs our photo → strokes tracer, and scores the result against the truth.

<img src="Docs/readme/robot_brush_benchmark.png" width="100%" alt="Robot brush grid photo with the 192 true paths and the traced pieces">

| Test | Result |
|---|---|
| Strokes visible in the photo | 111 of 192: the two outer columns were not painted, and the last 3–4 strokes of each dip are nearly dry |
| Tracing (photo → strokes) | Finds **80%** of the visible strokes, in **3 pieces** each on average; 85% of what it traces lies on a true stroke |
| Order: top-left rule | Kendall tau **−0.18**: the robot painted bottom-up and right to left |
| Order: learned model (our recordings) | **−0.25**: what it learned from people doesn't carry over to this robot |
| Order from paint alone, within one dip | **+0.93**: the heavier the mark, the earlier it was painted |
| Direction: rule / learned model | **47% / 53%**, a coin flip |
| Direction: darker end first, on traced pieces | **67%** |
| Direction: darker end first, on the true path | **90%** |

<img src="Docs/readme/robot_brush_paint.png" width="100%" alt="Paint and mark width per stroke after a dip, and direction accuracy per method">

**What this shows**
- **The paint cue is real and strong.** The brush lands loaded and lifts off drier. The darker end
  gives the start 90% of the time when the path is right. It drops to 67% on traced pieces, because
  the tracer splits a wide brush mark into several pieces. Better tracing is now the bottleneck, not
  the cue. This is the "use line width at each end" idea from our limits list, now measured on real
  paint.
- **Paint load sets the mark more than anything else.** The painted width falls from about **15 mm**
  on the first stroke after a dip to about **1 mm** by the ninth.
- **Depth and speed barely change the mark.** We rebuilt every robot target of the rb01 test
  (12 S strokes, 228 targets) from the Grasshopper definition, with its brush depth (1–10 mm,
  ramped along each stroke and stepped per row) and its speed (20–100 mm/s along each stroke).
  We then fitted the photo onto them (88% of the path lies on paint). Over those ranges, depth and speed
  explain only **6%** of the variation in painted width and **14%** in paint coverage. Strokes with
  the same depths differ as much as strokes with different depths. The brush lays a 20–25 mm mark
  once it touches, so paint load is the lever. Mapping pen pressure onto brush depth will not make
  lines visibly thicker.
- **A brush tool profile** comes out of this: the robot export now has `--tool brush` (15–20 mm
  depth, mapped from the predicted pen pressure, a 40 mm hover, and a dip every 6 strokes at
  `--dip-point`, before the brush runs dry).

```bash
cd stroke_capture
python ai/robot_brush.py                      # truth, registration, tracing, scores, graphs
python ai/robot_brush_depth.py                # rb01: width and coverage vs brush depth and speed
python pipeline/export_robot.py drawing_B_model.json --name drawing_brush --tool brush --dip-point -50 0
```

<img src="Docs/readme/robot_brush_depth.png" width="100%" alt="rb01 robot paths on the photo, and painted width and coverage against brush depth">

Still to do: add the students' names to the credits before reusing the images elsewhere.

## 12. From a photo to a robot file (command line)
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
   the app's robot simulation, or Grasshopper with [`gh_csv_reader.py`](stroke_capture/robot_tests/20261213_kuka_prc/grasshopper/gh_csv_reader.py) (tested with PRC on a KUKA, section 13).

The same chain on a simpler drawing:

<img src="Docs/readme/house_from_drawing.gif" width="40%" alt="House drawing re-drawn with predicted manner">

```bash
cd stroke_capture
python pipeline/photo_to_strokes.py sheet.jpg --corners "u1,v1 u2,v2 u3,v3 u4,v4" --size 420 297 \
    --join --order-model ai/models/order_model.json --out sheet_strokes.json
python pipeline/predict.py sheet_strokes.json --model <run>/model.pt --out-prefix sheet
python pipeline/export_robot.py sheet_B_model.json --name sheet_B --image sheet.jpg
```

The web app runs exactly this chain through its server (section 3). More on the pipeline: [`stroke_capture/pipeline/README.md`](stroke_capture/pipeline/README.md).

## 13. The robot: why a UR10e, and how the file maps onto it

**Why a Universal Robots arm**

| | |
|---|---|
| Works next to people | Collaborative arm: studio or site, no cage, after a risk assessment |
| Takes plain text over the network | URScript sent from the app over Wi-Fi (port 30002): nothing to compile |
| Specs fit drawing | UR10e: 1,300 mm reach · ±0.05 mm repeatability · ±360° per joint, 120°/s (base, shoulder) and 180°/s (elbow, wrists) |
| Feels the pen | Force/torque sensor at the flange: force mode can hold the pen pressure |

The usual route, Rhino → Grasshopper → KUKA|prc → KRL file → KUKA, becomes **app → CSV → URScript → UR10e**.

**Same quantities, same units as the pendant**

| re:VIVE app | UR · pendant / URScript | KUKA · smartPAD / KRL |
|---|---|---|
| J1–J6 angles | Base, Shoulder, Elbow, Wrist 1–3 · ±360° | A1–A6 · limits per model |
| speed vs limit | 120–180°/s per joint (UR10e) | per model, in machine data |
| pen tip X, Y · mm | TCP pose: mm on the pendant, m in URScript | X, Y, Z in mm |
| pen tilt nx, ny, nz | rotation vector RX, RY, RZ | Euler angles A, B, C |
| speed · mm/s | `movel` v = mm/s ÷ 1000 (m/s) | `$VEL.CP` in m/s |
| one CSV line | one `movel(pose_trans(board, p[…]))` | one `LIN`, usually via KUKA|prc |
| reach 1.3 m | UR10e: 1,300 mm | depends on model |

**In simulation.** A UR10e in Blender ([`Bo/blender/robot_cell.py`](Bo/blender/robot_cell.py)) runs the room file:
5,063 targets, all in reach, 7.55 m of line. The app's checks flag 1,042 places where a joint would move faster than
its limit, mostly where the predicted tilt changes 1–3° between targets a few milliseconds apart. A real UR would
slow down there. These checks are what we look at before a real robot runs a file.

**Cross-check on a KUKA: Grasshopper + PRC** ([`robot_tests/20261213_kuka_prc/`](stroke_capture/robot_tests/20261213_kuka_prc/)).
Six robot CSVs exported by the app were loaded unchanged into Rhino 8 + Grasshopper with one Python script, turned
into PRC LIN motions and simulated on a KUKA Agilus KR6-10 R1100-2, with no KUKA|prc scripting and no edits to the files.
One CSV, two robot brands.

| Drawing | Targets | PRC time | Result (fixed 15° tool tilt) |
|---|---|---|---|
| Hartmut Böhm *Lineare Kompositionen* | 1,643 | 112 s | **clear**: reachable, no collision, no singularity, inside joint limits |
| Nested Figures 04 | 3,885 | 124 s | **clear** (8 critical issues with the tool straight down, as in the CSV) |
| Room | 5,063 | 487 s | runs to the end; wrist axes A4/A6 out of range, 24 singularity spans |
| Parametric panel | 7,996 | 1,826 s | runs to the end; wrist axes A4/A6 out of range, 25 singularity spans |

All six CSVs pass the input checks; the two sketches were not simulated yet. Two lessons for the export: never send a
perfectly vertical tool to a KUKA, because that is a wrist singularity, and split or reset the wrist on long programs.
Notebook with every check, plot and PDF: [`grasshopper_kuka_prc_test.ipynb`](stroke_capture/robot_tests/20261213_kuka_prc/grasshopper_kuka_prc_test.ipynb).

**Future exploration: running the file on a UR arm.** Nothing has run on a robot yet.

1. **Teach the board.** With the pen tip as the tool point, touch P1 (origin), P2 (along X) and P3 (in the plane).
   The robot stores the board as a plane feature: the same three corners we use for the Vive board.
2. **Load the file.** Each CSV row becomes `movel(pose_trans(board, p[x, y, z, rx, ry, rz]), a, v, r)`, mm → m.
3. **Draw.** Blend the 2 mm targets, lift 20 mm between strokes, stay under 0.25 m/s.
4. **Check.** RTDE (port 30004) logs the real tip speed; `ai/compare_result.py` scores a photo of the result.

Interfaces: URScript on 30002, RTDE on 30004, Dashboard on 29999 (load, play, stop). Test on URSim first, then a
dry run 30 mm above the board. Pressure needs a spring-loaded pen holder or UR force mode.

## 14. Results

Measured on sessions and drawings the models never saw.

| | Result | Against |
|---|---|---|
| **Speed** (manner model, leave-one-session-out, 18 sessions, 1,075 strokes, DifferSketching pre-training) | **81 mm/s** error | 90–92 mm/s for the non-AI rules (average stroke, two-thirds power law) |
| **Order** (learned next-stroke policy) | **64%** right starting end | 39% for a top-left rule |
| **Tracing** (app Review step, room example) | **98%** of the ink within 1 mm of the robot line | — |
| **KUKA simulation** (Grasshopper + PRC, KR6-10 R1100-2, fixed 15° tilt) | **2 of 4** drawings clear, all 4 run to the end | 6 of 6 CSVs pass the input checks · 8 → 0 critical issues on Nested Figures 04 |

**Full chain on a drawing outside the training set** (error against the recorded hand, lower is better;
[`pipeline/examples/demo_metrics.json`](stroke_capture/pipeline/examples/demo_metrics.json)):

| | Depth | Speed | Tilt |
|---|---|---|---|
| A · path only (one speed, one depth) | 1.36 mm | 71 mm/s | 9.2° |
| **B · model** | **1.01 mm** | **57 mm/s** | **6.3°** |

**What broke, and what we did next**

| Tried | What happened | What we did |
|---|---|---|
| More inputs to the manner model | Worse on every target (−9.2%) | Back to shape only; depth per session |
| Pressure from the pen | Board noise ±2–5 mm ≈ the signal | Board fit logged; 4 bad sessions out |
| 206,055 public strokes for order | Order got worse: 64% → 47% | Order stays on our recordings |
| 640 simulated strokes | It learned the rules we wrote | Record real variety: 8 drawing sheets |
| Direction from a photo | 64% on whole strokes → ~50% on traced pieces | Train on pieces: next stroke 31% → 35% |

**Key finding:** speed transfers from the hand to the model today. Pressure and tilt are limited by measurement,
not by the model. Better measurement, not a bigger model, is the lever.

## 15. Impact on AEC and smart construction

In construction the drawing is already the language: sketches on site, marked-up plans, pattern drawings for panels.
re:VIVE makes it the robot program.

| On site | Prefab | Design & interiors | Training & QA |
|---|---|---|---|
| Mark a site change on the slab | Engrave and score panels | 1:1 mock-ups for clients | Teach robotics with a pen |
| Drill and anchor points | Formliners for concrete | Feature walls and wall drawings | Robot draws, photographs, scores itself |
| MEP routes on walls | Sealant and adhesive beads | Craft finishes: sgraffito, incision | |
| Cut lines on boards and tiles | Setting-out lines on panels | | |
| Site graphics and safety zones | | | |

**Now** in the app (studio, fab lab, teaching) · **next** with a tool swap or a fixed board (prefab) · **later** with
a mobile base and site positioning (on-site marking). Layout and drilling robots (Dusty FieldPrinter, HP SitePrint,
Hilti Jaibot) already work from a BIM or CAD model; re:VIVE covers what is drawn on site and never makes it into the
model.

**Who benefits:** the architect sketches and gets a robot drawing without a script; the engineer checks the path
before material; the contractor sends a file, not a specialist; the client approves the simulation; the artisan keeps
the hand in the work; fab labs and schools teach robotics with a pen; researchers get an open stroke library.

- **Social:** robots for everyone who draws.
- **Economic:** no programmer per project; one file format instead of a script per job and per robot brand.
- **Material:** simulate before you draw; errors are caught in the app, not in material.

## 16. The stroke library website
**https://iaac-maai.github.io/re-VIVE_SmartConstruction_Group5_Bo_Sanjana_Sneha/** — the recorded data and training
(the app itself is in section 3).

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

## 17. Other parts of the project

| Part | What it is | Status |
|---|---|---|
| [`Bo/`](Bo/) | Web app, pipeline server, Blender robot cell, pitch source, design drafts | Working ([README](Bo/README.md)) |
| [`Bo/samples_src/`](Bo/samples_src/) + [`Bo/server/scripts/make_samples.py`](Bo/server/scripts/make_samples.py) | The example drawings and the script that turns them into app examples | Working |
| [`about_the_project_reVIVE.ipynb`](about_the_project_reVIVE.ipynb) | The project in one notebook: question, data, method, results, app, robot, AEC impact | Up to date |
| [`stroke_capture/ai/`](stroke_capture/ai/) | Order model, drawing sheets, element library, photo-split evaluation, result comparison | Working |
| [`revive_mock/`](revive_mock/) | Early Streamlit prototype from the façade-restoration phase: annotate a photo, export DXF | Prototype, no trained AI |
| Facade segmentation (branch [`cmp-facade-segmentation`](https://github.com/iaac-maai/re-VIVE_SmartConstruction_Group5_Bo_Sanjana_Sneha/tree/cmp-facade-segmentation)) | DeepLabV3 on the CMP Facade Database | Script written, not trained |
| [`Docs/`](Docs/) | Restoration scenario PDF (earlier framing), tensor → JSON notebook, README media | — |

## 18. Command cheat sheet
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
| Photo → robot | see [section 12](#12-from-a-photo-to-a-robot-file-command-line) |
| Robot brush benchmark (from `stroke_capture/`) | `python ai/robot_brush.py` |
| Robot brush width vs depth and speed | `python ai/robot_brush_depth.py` |
| KUKA simulation test (Grasshopper + PRC) | open `robot_tests/20261213_kuka_prc/grasshopper_kuka_prc_test.ipynb` in VS Code · Run All |
| Website preview | `python site_build.py --serve` |
| Tests | `python -m pytest tests` |
| Rebuild this README's graphs | `python ../Docs/readme/make_media.py` |

From `Bo/app` (the web app):

| Goal | Command |
|---|---|
| Install | `npm install` · `cd ../server && uv sync` |
| Run the app / the pipeline server | `npm run dev` · `npm run server` |
| Check everything | `npm run check:all` |
| Shareable build | `npm run build:share` |
| Make the example drawings (from `Bo/server`) | `uv run python scripts/make_samples.py` |
| Deploy | push to `main`: Render rebuilds both services from `render.yaml` |

## 19. Honest limits and next steps

| Limit | What we do next |
|---|---|
| Nothing has been drawn by a real robot yet; every score comes from simulation and tracing | Run a CSV on a UR arm (URSim first, then a dry run), photograph it, score it with `ai/compare_result.py` |
| Joint-speed warnings in the robot simulation (1,042 on the room) where the predicted tilt changes fast | Smooth the tilt along each stroke before export, or let the UR slow down and report the real time |
| A tool pointing straight down is a KUKA wrist singularity: 8 critical issues on Nested Figures 04 in PRC | Keep the exported tool at least 10–15° from vertical (15° gave 0 issues) |
| Long programs (Room 487 s, Parametric panel 1,826 s) run the KUKA wrist axes A4/A6 out of range in PRC | Split the file, reset A6 with a joint move during pen-up travel, or turn the board; re-run PRC |
| The learned tilt has not been tested in PRC; every KUKA run used a fixed 15° tilt | Re-run Room in PRC with the CSV's own tilt, smoothed |
| Pressure and tilt are not beaten yet; board calibration noise is as large as the signal | Re-level boards; label who drew each session so tilt can be learned per person |
| Latest models trained on 1,075 of 1,837 usable strokes | Retrain the manner and order models on the full dataset |
| The model memorises sessions (flat held-out loss) | More varied recordings from the drawing sheets; more drawers |
| Direction from a photo is ~50% on traced pieces | Paint cue tested on the robot brush grid: darker end first is right 90% on true paths, 67% on traced pieces; improve tracing of wide marks, then use the cue in the pipeline |
| Brush depth and speed barely change the mark (rb01: R² 0.06 for width), so pen pressure can't be shown as a thicker brush line | Vary paint load (dip timing) or brush size instead of depth; test a wider depth range |
| Dense hatching and filled areas trace as outlines and many pieces | Trace fills as regions instead of lines |
| The app's server expects Bo's `repo_tmp` layout; some server tests need it | Default to `stroke_capture/pipeline` in this repository |

## 20. Repository map and branches

| Path | What |
|---|---|
| [`Bo/app/`](Bo/app/) | The re:VIVE web app (React, TypeScript, Vite, three.js) and its example drawings in `public/samples/` |
| [`Bo/server/`](Bo/server/) | Pipeline server (FastAPI) and `scripts/make_samples.py` |
| [`Bo/samples_src/`](Bo/samples_src/) | Source images and settings of the app's example drawings |
| [`Bo/blender/`](Bo/blender/) · [`Bo/pitch/`](Bo/pitch/) | UR10e robot cell render · pitch source and figures |
| [`render.yaml`](render.yaml) | Render Blueprint: the live app and the pipeline server |
| [`stroke_capture/`](stroke_capture/) | Recording, stroke detection, database, stroke library website, model training ([README](stroke_capture/README.md)) |
| [`stroke_capture/pipeline/`](stroke_capture/pipeline/) | Photo → strokes → model → robot CSV ([README](stroke_capture/pipeline/README.md)) |
| [`stroke_capture/ai/`](stroke_capture/ai/) | Order model, drawing sheets, element library, result check ([README](stroke_capture/ai/README.md)) |
| [`stroke_capture/data/`](stroke_capture/data/) | All recordings, database, CSVs, training tensors, training runs |
| [`stroke_capture/data/robot_brush/`](stroke_capture/data/robot_brush/) | MRAC robot brush data (test only, `source=robot`): CAD, drawings, photos, ground truth, benchmark results |
| [`stroke_capture/robot_tests/`](stroke_capture/robot_tests/) | Robot simulation tests of the app's CSVs: Grasshopper + PRC on a KUKA Agilus (13 Dec 2026), notebook, PDFs, recordings |
| [`stroke_capture/web/`](stroke_capture/web/) | Stroke library front end (3D pen viewer) |
| [`stroke_capture/tests/`](stroke_capture/tests/) | Stroke detection tests on simulated recordings |
| [`revive_mock/`](revive_mock/) | Early Streamlit prototype (restoration phase) |
| [`Docs/`](Docs/) · [`Docs/readme/`](Docs/readme/) | Project documents · graphs and animations in this README |
| [`about_the_project_reVIVE.ipynb`](about_the_project_reVIVE.ipynb) | The whole project in one notebook |

| Branch | Purpose |
|---|---|
| `main` | Stable version; GitHub's front page |
| `stroke-capture` | Day-to-day work on recordings, training, pipeline, website |
| `bo-app` | The web app and pipeline server (merged, PR #7) |
| `add-aec-examples` | The 14 AEC example drawings in the app (merged, PR #8) |
| `differsketching-pretrain` | The DifferSketching experiment (merged) |
| `add-robot-brush-data` | The MRAC robot brush data (merged, PR #10) |
| `kuka-prc-test` · `kuka-prc-results` | Grasshopper + PRC KUKA simulation test and its results (merged, PRs #12, #13) |
| `render-deploy` · `render-server-url` | Deploy on Render (merged, PRs #15, #16) |
| `site-updates-14dec` | New sketches, Feedback page, examples revised (merged, PR #17) |
| `cmp-facade-segmentation` | Facade segmentation training script |

## 21. Team and references

**Bo De Roeck, Sanjana Kiran, Sneha Sachin Shenoy** — IAAC MaAI, Smart Construction Studio 2026/27, Operable Futures.

- Xiao, C. et al. *DifferSketching: How Differently Do People Sketch 3D Objects?* ACM TOG (SIGGRAPH Asia), 2022.
- Ravichandar, H. et al. *Recent Advances in Robot Learning from Demonstration.* Annual Review of Control, Robotics, and Autonomous Systems, 2020.
- Ijspeert, A. et al. *Dynamical Movement Primitives.* Neural Computation, 2013.
- Ha, D., Eck, D. *A Neural Representation of Sketch Drawings* (sketch-rnn). ICLR, 2018.
- Lacquaniti, F., Terzuolo, C., Viviani, P. *The law relating the kinematic and figural aspects of drawing movements.* Acta Psychologica 54, 1983.
- Berio, D. et al. *Image-driven robot drawing with rapid lognormal movements.* 2025. arXiv:2507.03166
- Schaldenbrand, P., McCann, J., Oh, J. *FRIDA.* ICRA 2023 · Tresset & Leymarie, *Paul*, 2013 · Deussen et al., *e-David*, 2012.
- Zhi et al. 2024 (CMU); Bhaskar et al. *Sketch-to-Skill*, 2025 · Bhunia et al. 2018; *TRACE*, ICDAR 2021.
- Liang, C.-J., Wang, X., Kamat, V., Menassa, C. *Human–Robot Collaboration in Construction.* ASCE, 2021.
- Hu, Yu, Chandramouli, Liang. *Robot skill learning for construction tasks.* 2025. arXiv:2512.14031
- Brugnaro & Hanna 2017–18 (Bartlett UCL); Shaked et al., Automation in Construction 129, 2021; Mitterberger et al., *Interactive robotic plastering*, CHI 2022.
- Wandelbots TracePen · KUKA|prc · COMPAS FAB · Universal Robots (URScript, RTDE, URSim) · HP SitePrint · Dusty Robotics FieldPrinter · Hilti Jaibot.
- VDE; A3 robotics in construction; Zurich, *Beyond 2030* (2026).
- Tyleček, R., Šára, R. *Spatial Pattern Templates for Recognition of Objects with Regular Structure.* GCPR 2013 (CMP Facade Database).
- HTC Vive tracking through [OpenVR](https://github.com/ValveSoftware/openvr) / [pyopenvr](https://github.com/cmbruns/pyopenvr).
