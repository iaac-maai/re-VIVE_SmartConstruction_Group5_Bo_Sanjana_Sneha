# re:VIVE — test pitch, Thursday 10 Dec 2026

10 minutes · three speakers · 18 slides + a 55 s demo · same identity as the app:
giant light type, cobalt / neon / black / white sections, 2px rules, outline pills, ✳ for what is learned,
real line data as the only graphics, one sentence per slide.

Not problem → solution. The arc is a **trajectory**: how talking to robots got easier, where it is
heading, what we built on that curve, what broke, and what it opens.

| # | Tone | Sentence on the slide (the heading) | What is on it | Speaker · time |
|---|---|---|---|---|
| 01 | white | **Which one is the hand?** | Two replays of the same 468 mm line, side by side. A: the real recording (speed and pressure as recorded). B: the same path at one constant speed, as a robot program draws it. The room votes; click reveals. | Bo · 0:35 |
| 02 | cobalt | **A robot draws the line. It forgets the hand.** | Reveal: A = hand (Vive pen, 90 samples/s), B = robot path. Giant "re:VIVE", team ovals. | Bo · 0:20 |
| 03 | white | **Sixty years of telling robots what to do.** | Timeline on a true time axis: 1961 teach & replay → pendants → offline programming → visual scripting → hand-guiding → learning from demonstration → language → sketches. The gaps shrink: the curve is getting steeper. | Sanjana · 0:50 |
| 04 | grey | **The interface is moving to how people already work.** | Three findings from the papers, each one line + source: demonstrations (Ravichandar 2020), sketches as commands (Zhi 2024; Sketch-to-Skill 2025), language and vision in construction (Hu 2025). Plus: programming is over 30% of a robot system's cost (VDE, Wandelbots). | Sanjana · 0:40 |
| 05 | white | **Nobody takes a photo in and gives the hand's manner out.** | State of the art map, 2 × 2: input (recorded movement ↔ only a photo) × output (the line ↔ the hand's manner). re:VIVE alone top right. | Sanjana · 0:35 |
| 06 | neon | **If a drawing can be a program, everyone who draws can program a robot.** | Statement. The opportunity, not a problem. | Sanjana · 0:15 |
| 07 | cobalt | **We recorded our own hands first.** | 1,837 strokes · 31 sessions · 212,000 pen samples, 90/s. The recorded-stroke gallery. | Bo · 0:30 |
| 08 | white | **One photo in, one robot file out.** | System diagram from the app's About: browser lane, server lane, the two learned steps ✳. | Bo · 0:20 |
| 08b | grey | **A photo is enough.** | Room photo as a flat sheet → the room traced, white on cobalt. A4 · photo or scan; 412 strokes found. | Bo · 0:20 |
| 08c | white | **The line gets its hand back.** | The About page's model diagram: recorded stroke → Manner model ✳ (BiLSTM) → speed / pressure / tilt; stroke 01 of the room: 290 mm/s, 0.88 mm, 21°. | Bo · 0:30 |
| 08d | black | **Then the robot draws it.** | Blender UR10e video (the room, 446 s at 18.6×) + 5,063 targets · 7.55 m · 1,042 places a joint is too fast. | Bo · 0:25 |
| 08e | neon | **One file for the robot.** | First rows of model_robot.csv; 5,063 rows, one per target. | Bo · 0:15 |
| 09 | black | **Demo** | 55 s screen recording of the real app on the room drawing: upload → trace → hand simulation → robot simulation → Compare (demo/revive-demo.mp4; re-record with demo/record.mjs). | Bo · 1:05 |
| 10 | grey | **What broke, and what we did next.** | Failure log, five rows: tried → what happened → what we did. | Sneha · 1:10 |
| 11 | cobalt | **What held.** | Big numbers: speed +24% vs the average stroke; direction 64% vs 42% for a rule; 98% of the ink within 1 mm (tracing). | Sneha · 0:35 |
| 12 | black | **Where it may stay broken.** | Pressure and tilt with this sensor; direction from a photo (~50%); the robot has not drawn on paper yet. | Sneha · 0:35 |
| 13 | white | **What it opens, in the next few years.** | Now → next → horizon on the same steep curve: photo → robot file (now) · the robot checks its own drawing (next) · craft learned from video, intent to site (horizon). Impact in three lines: fab labs, site setting-out, surfaces and panels. | Sneha → Bo · 0:40 |
| 14 | neon | **Your turn.** | Ask: what would you draw? Link to the app. | Bo · 0:20 |

Total ≈ 10:00 (the four step slides 08b–e added 1:30; trimmed from the others). Step slides use the app's Home and About figures; numbers from the app's room example, 8 Dec 2026.

## The failure log (slide 10), all from the repo README / ai/README, stroke-capture branch

| Tried | What happened | What we did |
|---|---|---|
| More inputs to the manner model (v2) | Worse on every target, overall −9.2% | Back to shape only; depth relative to each session (v3) |
| Learning pressure from the pen | Board noise ±2–5 mm, as big as the signal | Board fit logged per session; 4 bad sessions excluded; calibration protocol |
| 206,055 public tablet strokes (DifferSketching) | Order got worse: 64% → 47% | Order model stays on our own recordings |
| 640 simulated strokes from hand rules | No clear gain; it learns the rules we wrote | Record real variety instead: 8 printed drawing sheets |
| Direction on photo pieces | 64% on whole strokes → ~50% on traced pieces | Trained on photo pieces: next stroke 31% → 35%; direction still open |

## Sources of every number
- Repo, stroke-capture branch, README.md and stroke_capture/ai/README.md (7 Dec 2026).
- The 98% / 0.34 mm: the app's Compare view on the room example (8 Dec 2026). It measures the tracing, not a robot drawing.
- Timeline, state-of-the-art map and the 30% cost figure: Sanjana's draft deck and its source list.
- Hook stroke: Vive session 20261207_114644, stroke 28 (`data/hook_stroke.json`).
