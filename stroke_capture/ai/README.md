# re:VIVE as an AI system — what is learned, what is designed, and why

## The short answer: why this is AI, not "just a trained model"

A trained model is **one function** fitted to data: input → output. re:VIVE is a **system
that learns a skill from human demonstrations and then performs it on new material**:

> It **perceives** a facade photo, **decides** what to draw and in what sequence, **generates**
> the hand movement for each stroke, **acts** through a robot, and **measures its own result**
> against the original. Each stage that needs judgement is learned from recorded human
> drawing and tested on drawings it has never seen.

In AI terms this is **learning from demonstration (imitation learning)**:
- **The demonstrations:** the restorer's hand, recorded with the Vive pen.
- **What the system learns:**
  - a *perception* model (Sanjana: facade segmentation)
  - a *policy* (the order and direction model: which stroke next, from which end)
  - a *generative motion model* (the manner model: pressure, speed and tilt along each stroke)
- **How it acts:** an embodied agent, the robot, executes what was learned.
- **How it's judged:** by comparing the robot's result with the original, not only by a model's loss.

The training data is designed on purpose (drawing sheets). Every learned part has to beat a
simple non-AI rule on unseen data, and it's reported as worse when it doesn't.

```
 facade photo ──► PERCEIVE ─────────► DECIDE ──────────────► GENERATE ──────────► ACT ──────► EVALUATE
                  facade_elements.py   order_model.py         pipeline/train.py    robot      compare_result.py
                  (Sanjana's DeepLabV3  learned policy:        BiLSTM: pressure,    export_    robot photo vs
                   + edge tracing)      next stroke + which    speed, tilt per      robot.py   original: line
                                        end to start           point of the stroke  + GH       distance, coverage
        ▲                                     ▲                       ▲                              │
        │                                     │                       │                              │
        └──────── LEARNED FROM HUMAN DEMONSTRATIONS (Vive pen recordings, drawing_sheets.py) ◄───────┘
                                                                                     feedback: what to record next
```

## What each stage is, honestly

| Stage | Script | Learned or designed? | Learns from | Status |
|---|---|---|---|---|
| Data design | `drawing_sheets.py` | designed (with Claude) | facade typology | ready to print |
| Perceive: which part of the facade | Sanjana's `model_a_cmp/train_cmp.py` | **learned** (DeepLabV3, CMP facades) | ~600 labelled facades | training script ready, not yet trained |
| Perceive: lines of that part | `facade_elements.py`, `pipeline/photo_to_strokes.py` | classical image processing (edges, skeleton) | — | works on drawings; facade photos tested on a synthetic facade only |
| Decide: order + direction | `order_model.py` | **learned** (next-stroke policy) | our recordings | **beats the rule** on direction (see results) |
| Generate: how each stroke is drawn | `pipeline/train.py` | **learned** (BiLSTM) | our recordings | speed beats the baseline; depth and tilt not yet |
| Pre-training on synthetic hands | `sim_experiment.py` | experiment | `pipeline/simulate.py` | no clear gain (see results) |
| Act | `pipeline/export_robot.py` + `gh_read_strokes.py` | designed | — | CSV ready; not run on the robot yet |
| Evaluate | `compare_result.py` | measurement | — | tested on renderings; needs a robot photo |

Classical steps such as edge detection and skeleton tracing are not "AI", and we say so. The AI is in
the steps that need **judgement a rule cannot capture**: what an element is, how a person sequences
a drawing, and how a hand moves along a line.

## Steps (run from `stroke_capture/`)

Python packages: `pip install torch numpy scipy scikit-image pillow matplotlib`
(and `torchvision` only to run Sanjana's segmentation model).

### 1. Design what to record: drawing sheets
```
python ai/drawing_sheets.py          # -> ai/sheets/drawing_sheets.pdf
```
- **What you get:** 8 A4 sheets: House (H1), Straight lines and corners (H2), Cornice profiles (C1),
  Cornice ornaments (C2), Windows and arches (W1), Balustrade (B1), Rosettes and curls (R1),
  Hatching and fills (T1).
- **How to use them:**
  - Print at 100%.
  - Tape the sheet on the calibrated board and trace it.
  - Record with the label printed on the sheet, e.g. `C2 cornice bo`.
- **Why:** the model only knows what it has seen. Our recordings were mostly curls and fills, so it
  had never seen a straight wall or an arch.
- **Why this isn't fake data:** the paths are designed, but every stroke you record is still a real
  hand, with real pressure, speed and tilt.
- **Aim:** each sheet traced by at least 2 people.

### 2. Learn the drawing order and direction
```
python ai/order_model.py --data data   # -> ai/models/order_model.json, ai/results/order_eval.json
```
- **The problem:** a photo doesn't show which stroke came first or which end the pen started from.
  Our recordings do, so the order and direction can be learned.
- **How it works:**
  - At every step the model scores each remaining stroke, in both directions.
  - It uses only features a photo also shows: the jump from the pen, contact with the previous
    stroke, which way the stroke runs, where it bends, where it sits, its length.
  - It is trained by maximum likelihood on the true sequences.
- **How it's tested:** leave one drawing out. Use it in the pipeline:
```
python pipeline/photo_to_strokes.py sheet.jpg --corners "..." --size 180 180 --order-model ai/models/order_model.json
python pipeline/run_demo.py --data data --session <id> --learned-order
```

### 2b. Train the order on what a photo gives (photo-split pieces)
```
python ai/photo_split.py --data data   # -> ai/results/photo_split_eval.json, ai/models/order_model_photo.json
python pipeline/photo_to_strokes.py sheet.jpg ... --join --order-model ai/models/order_model_photo.json
```
- **The problem it fixes:** the order model learned from whole recorded strokes, but a photo is traced
  into pieces wherever lines touch or cross. On one unseen drawing its direction fell to 7 of 18 right
  (the rule: 11).
- **Fix 1, the same input in training as in use:** every recorded drawing is rendered and traced like a
  photo. Each piece is matched back to the pen path under it, which tells us when the pen drew it and
  which way. The model is trained on those pieces.
- **Fix 2, fewer pieces:** `--join` joins pieces whose ends meet and that run on smoothly, as one pen
  stroke would. Sharp turns (a hairpin) are left apart, because a photo can't tell them from two strokes.
- **How it's tested:** leave one drawing out, scored on the pieces of the held-out drawing: rule, nearest,
  model trained on whole strokes, model trained on pieces.

**Results** (17 drawings, 977 recorded strokes traced into 2032 pieces, weighted by pieces):

| traced as | order by | direction right | next stroke right | order agreement (tau) |
|---|---|---|---|---|
| pieces | rule (top-left) | 47.4% | 4.9% | **+0.23** |
| pieces | nearest stroke | 48.7% | 27.4% | +0.02 |
| pieces | model trained on whole strokes | 50.0% | 31.0% | +0.10 |
| pieces | **model trained on pieces (fix 1)** | 50.2% | **34.8%** | +0.17 |
| joined (fix 2) | model trained on pieces | 49.2% | 34.6% | +0.12 |

What this tells us:
- **Fix 1 helps the order:** training on pieces raises "next stroke right" from 31% to 35%
  (nearest-stroke rule: 27%), and whole-order agreement from +0.10 to +0.17.
- **Fix 1 doesn't fix direction:** on photo pieces every method is at about 50%, a coin flip. The
  shape of a piece alone doesn't show which end the pen started from. The 64% on whole strokes
  came from cues (a curl starts at its centre) that a piece cut out of a line no longer has.
- **Fix 2 doesn't help on our drawings:** a photo has about twice as many pieces as there were strokes,
  mostly because dense fills and hatching overlap into solid ink that tracing shatters (one fill
  drawing: 927 pieces, 695 of them under 10 mm). Joining merges those fragments, but they are not
  whole pen strokes. `--join` stays off by default.
- **The rule keeps the best whole order** (+0.23): drawings go roughly top to bottom.
- **Next:** direction needs information the shape doesn't have. On a real photo, the ink is often
  heavier where the pen lands and thinner where it lifts off. Add the line width at each end as a
  feature, and trace fills as regions instead of as lines.

### 3. From a facade photo to strokes per element
```
python ai/facade_elements.py facade.jpg --model ../model_a_cmp/runs/cmp_v1 --classes cornice window
python ai/facade_elements.py facade.jpg --mask facade_labels.png          # label map from CMP or by hand
python ai/facade_elements.py --demo                                       # synthetic facade, tests the plumbing
```
- Each cornice, window, door and so on becomes its own stroke file, scaled to the board and ordered
  by step 2.
- Then fill in the manner and export for the robot:
  `pipeline/predict.py` → `pipeline/export_robot.py`.

### 4. Do simulated strokes help? (measured, not assumed)
```
python ai/sim_experiment.py --data data   # -> ai/results/sim_experiment.json
```
- **What it compares:** real only, real + simulated mixed, and pre-training on simulated strokes
  followed by fine-tuning on real.
- **How it's scored:** only on real sessions the model never saw.
- **Why:** simulated strokes come from textbook rules of hand movement. They are used only if they
  help on real data.

### 5. Close the loop: compare the robot's drawing with the original
```
python ai/compare_result.py original.png robot.jpg --extent 0 190 0 190 \
    --result-corners "u,v u,v u,v u,v" --size 180 180 --recon data/training/runs/<run>/recon/<name>.json
```
- **What it reports:** line distance (mm), coverage, precision, line-width ratio and SSIM, plus an
  overlay image (blue = missed, red = extra).
- **With `--recon`:** the robot photo and its scores appear on the site, next to the input.
- **Why it matters:** this scores the **whole system**, not just one model.

### 6. Claude's role
- **What Claude did:** designed the drawing sheets, wrote and tested this code, and ran the
  analyses (data checks, board-drift repair, experiments).
- **What Claude did not do:**
  - It does **not** generate training strokes. Strokes invented by a language model would teach
    the manner model Claude's guesses instead of a restorer's hand.
  - It is not part of the running pipeline. Every learned component is trained on recorded
    human data.

## Results so far (17 recorded drawings, 977 strokes)

### Order and direction (`order_model.py`, leave one drawing out, weighted by strokes)
| | direction right | next stroke right | whole-order agreement (Kendall tau) |
|---|---|---|---|
| rule (top-left, upper end first) | 42.2% | 9.8% | +0.07 |
| nearest stroke next | 50.1% | 32.4% | +0.03 |
| **learned model** | **63.6%** | **33.0%** | 0.00 |

What these numbers mean:
- **Direction:** the model clearly learned something: +21 points over the rule.
  - Strongest cue: the pen starts at the end where the stroke bends most (curls start at their centre).
  - Long strokes tend to come later.
- **Next stroke:** three times better than the rule. It mainly learned "continue next to the last
  stroke"; the nearest-stroke rule gets the same.
- **Whole order:** nobody predicts the full order well (tau ≈ 0). Errors early in a drawing push
  everything after them out of place. That's the honest limit today.

### Simulated strokes (`sim_experiment.py`, 5 groups of unseen real sessions)
977 real strokes, plus 640 simulated strokes from 8 synthetic "people" (`pipeline/simulate.py`).
Skill = how much smaller the error is than "every stroke drawn the average way"; above 0 = better.

| trained on | pressure (depth) | speed | tilt | score |
|---|---|---|---|---|
| real only | -27% | +24% | -6% | -3.0% |
| real + simulated, mixed | -18% | +23% | -10% | **-1.4%** |
| pre-train on simulated, then real | -22% | **+25%** | -12% | -2.8% |

What this tells us:
- **No clear gain.** Mixing gives the best score (-1.4% vs -3.0%), but the five test groups differ far
  more than that (pressure for the mixed model ranges from -45% to +17%). It's within the noise.
- **Speed is learned in every setup** (about +24%). Pressure and tilt aren't, with or without
  simulated strokes.
- **Conclusion:** simulated strokes from textbook hand rules don't replace recording. They teach the
  rules we wrote, not the restorer's hand. More *varied real* recording (the drawing sheets) is the next step.

### The learned order inside the full pipeline (`run_demo.py --learned-order`, one unseen drawing)
- The drawing (session 20261201_143451) was left out of the order model's training.
- On a photo, the lines are found by image processing, which splits them into pieces (18 strokes
  found). On those pieces the learned direction was right **7 of 18** times; the rule got **11 of 18**.
- **Why it's worse here:** the model learned from whole recorded strokes, and photo pieces start and
  end in different places, so cues like "starts where it bends" point the wrong way.
- **Tried next:** training on photo-split versions of the drawings (step 2b). It improved the order
  but not the direction, which stays at about 50% on photo pieces.
- Results: `ai/results/demo_143451_learned_order/metrics.json`.

## Known limits (say these out loud)
- **Direction from a photo:** about 50% on traced pieces, whatever the method (step 2b).
- **Facade photos:** Sanjana's model is not trained yet, and `facade_elements.py` was tested only on
  a synthetic facade.
- **Edges aren't strokes:** on real photos, edges include shadows and texture. A restorer would leave
  those out.
- **The manner model:** it beats the baseline on speed but not yet on depth or tilt.
  - Depth: the board calibration noise (±2–5 mm) is as large as the pressure differences we try to learn.
  - Tilt: it is mostly a personal habit, and drawers are not labelled yet.
- **Robot:** nothing has been drawn by the robot yet, so step 5 has only been tested on renderings.
