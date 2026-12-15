# Interface ideas — re:VIVE app

The foundation is built (routes, data, simulation, checks). These are the proposals for the design pass,
ordered by how much they help a jury understand the research.

## The core screen: one play head, two simulations

1. **Hand and robot share one timeline** (built). Add a third view next to them: the **photo** with
   the traced strokes on top, so the whole chain reads left to right: photo → hand → robot.
2. **Issue markers on the timeline.** Red ticks where a robot check fails; click to jump there. The
   108 joint-speed issues of the house example would show as clusters on the tilted strokes.
3. **A / B switch.** The pipeline already makes a path-only (A) and a model (B) file. A toggle, or
   both side by side, shows exactly what the AI adds. This is the research claim, made visible.
4. **Stroke order as numbers.** Small mono numbers at each stroke start, revealed as the play head
   passes. Order is a result in itself (64% direction on whole strokes, ~50% on photo pieces).
5. **Speed as dot spacing, pressure as width.** The deck identity: dots spaced by speed along the
   line, so fast and slow parts read at a glance without a colour scale.

## Robot view

6. **Real UR meshes.** Universal Robots publish the e-Series meshes (BSD-3, `Universal_Robots_ROS2_Description`).
   Same kinematics, real look. Alternative: model the arm and the pen holder in Blender and export glTF.
7. **Camera presets:** Overview · Top (the drawing as the robot sees it) · Follow the pen.
8. **Joint gauges:** six thin bars with the limit marked, live during playback. Shows *why* a check fails.
9. **Robot time vs hand time.** Simulate the controller slowing down where joints hit their limits;
   show both durations. Honest about what the robot can actually reproduce.
10. **Drag the board in 3D** to place it, with the reach envelope as a faint dome. Replaces the x/y inputs.
11. **Dry-run toggle:** everything +30 mm above the paper, the safe first run in the lab.

## Capture (phone)

12. **Camera with a sheet overlay:** four corner handles snap to the sheet; the pipeline's own
    `rectify()` already takes four corners, so no cropping is needed and skewed photos work.
13. **Check the trace before predicting:** show the found strokes over the photo; tap to delete a
    false stroke (a shadow, a fold) before the model runs.

## Dashboard

14. Cards with the drawing itself as the thumbnail (no icons), status as text: traced · simulated ·
    checks clear · exported. Sort by date. One primary action: New drawing.

## Motion (to pace the story, never decoration)

- Page change: 250 ms rise and fade (built), switched off for anyone who asks their system for reduced motion (built).
- Landing: one real recorded stroke draws itself on (SVG stroke-dashoffset from `strokes.json.gz`).
- Results appear in order: photo, then strokes, then hand, then robot, 120 ms apart.
- Blender: a short rendered loop of the arm drawing, for the landing page and the jury.

## Identity

Cobalt drafting sheet, as in the deck: one ink `#192A9C`, one tint, square corners, mono for every
number, VT323 for the wordmark only. All of it is in `app/src/styles/tokens.css`.

## Open decisions

- **Which robot is in the lab?** UR3e / UR5e / UR10e changes reach and joint limits. Default is UR10e.
- **Pen holder length** (default 150 mm) and **board position**: measure in the cell.
- **Real sign-in:** Supabase or the IAAC account, or keep it demo-only for the jury.
- **Figma:** draft 01 of the app is at https://www.figma.com/design/SVZkC3z1oO0APpad8iPpu4
  (9 phone screens, colour variables, text styles, components, real-data drawings). Style: cobalt main,
  neon `#DFFF3C` accent, black and white secondary; Hanken Grotesk + JetBrains Mono, pill buttons.
  This replaces the square-corner identity above for the app; `tokens.css` still has to be ported.
  Figma note: opacity on a paint bound to a colour variable is reset on save; dim with node opacity.
