# 13 Dec 2026: re:VIVE CSV → Grasshopper → KUKA (PRC) simulation

The robot CSV exported by the re:VIVE app was loaded unchanged into Grasshopper and simulated as a full robot
toolpath in PRC (Parametric Robot Control) on a KUKA Agilus KR6-10 R1100-2.

| Drawing | Targets | PRC program time | PRC result (fixed 15° tilt) |
|---|---|---|---|
| Hartmut Böhm *Lineare Kompositionen* | 1,643 | 112 s | **clear**: no collision, reach, singularity or limit issue |
| Nested Figures 04 | 3,885 | 124 s | **clear** (was 8 critical issues with the tool straight down, as in the CSV) |
| Room | 5,063 | 487 s | simulates to the end; wrist axes A4/A6 run out of range, 24 singularity spans |
| Parametric panel | 7,996 | 1,826 s | simulates to the end; wrist axes A4/A6 run out of range, 25 singularity spans |
| sketch 01, sketch 02 | 2,203 · 1,662 | — | pass the input checks; not simulated in PRC yet |

All six CSVs pass every input check. Details, plots and what to try next are in the notebook.

| Folder / file | What |
|---|---|
| `grasshopper_kuka_prc_test.ipynb` | the write-up: input checks for all six CSVs, plots, PRC results, how to repeat |
| `input/` | the six CSVs exported by the app (*dry run 30 mm*: the whole program is lifted 30 mm) |
| `grasshopper/` | `.gh` + `.3dm`, and the three Python 3 Script components as `.py` |
| `media/` | per PRC run `0N`: Rhino screenshot, PRC Analysis page (PDF) and screen recording (`.mp4`, Git LFS) |

Open the notebook in VS Code and **Run All**. It needs `numpy` and `matplotlib`, which are already in `stroke_capture/requirements.txt`.
To get the videos after cloning: `git lfs pull`.
