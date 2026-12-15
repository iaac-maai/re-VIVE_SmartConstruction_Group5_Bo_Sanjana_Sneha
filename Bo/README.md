# re:VIVE app — Bo's workspace

Photo of a drawing → the hand's drawing, simulated → a Universal Robots arm drawing it, simulated → robot CSV.

This folder is separate from the team repository. It **reads** the team's pipeline in
`../repo_tmp/stroke_capture/pipeline` and never writes to it.

```
Bo/
  app/      web app (React + TypeScript + Vite, three.js for the robot) — works on phone and laptop
  server/   pipeline server (FastAPI): own detailed tracing (server/revive_server/trace.py, reuses the team's skeleton walker) → predict → export_robot, team code unchanged
  blender/  robot_cell.py: the UR10e drawing the house, rendered for the site (video + stills)
  docs/     interface ideas, decisions
```

## The workflow (each step keeps its colour everywhere)

| Step | Tone | Page |
|---|---|---|
| 01 Upload | white | `/new`: photo, scan or robot CSV, sheet size, analysis |
| 02 Hand simulation | cobalt | `/project/:id/hand`: blue marker on paper in 3D, live speed, pressure, tilt, lean, stroke order |
| 03 Robot simulation | black | `/project/:id/robot`: UR arm in 3D, camera shots (3/4, front, side, top, pen close-up, spin), time and speed sliders, joints and checks live |
| 04 Review | grey | `/project/:id/review`: is it good enough? Photo vs robot line (how close), the four robot checks, a verdict; then export or go back |
| 05 Export | neon | `/project/:id/export`: model or path-only file, dry run +30 mm, CSV download (red, with the warning count, when the checks found something), a confirmation after the download |

Public pages: home (scroll story), Guideline, About us, Feedback, Log in (with sign up and "Forgot your password?"),
`/reset-password`. The logo slot (top left) is `app/src/components/LogoSlot.tsx`.

Buttons: `.pill.primary` (neon; black with neon text on neon pages) is the one main action of a page, `.pill` is an
outlined secondary action, everything else is a plain link. The menu marks the page you are on with a line under it.

## Blender

```bash
/Applications/Blender.app/Contents/MacOS/Blender -b -P blender/robot_cell.py
```

Builds the UR10e from the same DH parameters as the app, solves every row of the house robot file
(numerical IK, worst error < 1e-7), and renders `app/public/media/` (video, hero, poster, marker close-up).
Add `-- --preview` for a fast half-size test.

## Run

```bash
cd app && npm install && cd ../server && uv sync
```

Two terminals:

```bash
cd app && npm run server
```

```bash
cd app && npm run dev
```

Open http://localhost:5173. Without the server, the app still works with a robot CSV or the house sample;
only "photo of a drawing" needs the server.

## Check (must be clean before every change is called done)

```bash
cd app && npm run check:all
```

= TypeScript strict typecheck, ESLint, 66 unit tests, production build, Ruff, server tests.

## What is real and what is a stand-in

| Part | Status |
|---|---|
| Robot CSV parser | Strict, exact `export_robot.py` format, every error with its line number |
| Timeline | Inside strokes: the predicted `t_s`; pen-up moves: distance / speed |
| UR kinematics | UR3e / UR5e / UR10e DH parameters from Universal Robots; closed-form IK (8 solutions), tested FK∘IK = identity on 600 random poses |
| Robot checks | Reach, wrist singularity, stretched elbow, arm flips, joint speed vs the e-Series limits |
| Robot geometry | **Stand-in**: true link lengths and joint axes, simplified housings (same in the app and in Blender). Swap for real UR meshes later |
| Sign-in | **Supabase Auth** (`app/src/lib/supabaseAuth.ts`) when `VITE_SUPABASE_URL` and `VITE_SUPABASE_PUBLISHABLE_KEY` are set at build time: sign up with email confirmation, log in, reset password by email. Without them: a demo log-in, nothing checked or stored |
| Projects | Stored in this browser (IndexedDB) |
| Feedback form | `/feedback`: sent through FormSubmit to Bo, with Sanjana and Sneha in cc; FormSubmit's one-time activation email must be confirmed once. If it can't be reached, the visitor's mail app opens, addressed to all three |
| Pipeline model | `pipeline/examples/house/model.pt` (set `REVIVE_MODEL` to use another run) |

## Frames and units

Board frame = the CSV's frame (mm, z up, z < 0 is pressed into the board). Robot frame = the UR's
kinematic (DH) base frame, metres. The controller's own "base" frame is the DH frame turned 180° about z:
any URScript export must apply that turn.

## First finding from the simulator

On the team's house example, the model (B) file asks wrist joint 4 for up to ~4× its speed limit in
108 places: the predicted tilt changes 1–3° between points 3–10 ms apart. The path-only (A) file has
no issue. A real UR would slow down there, so the robot's drawing would be slower than predicted.
