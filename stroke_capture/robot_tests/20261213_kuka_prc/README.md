# 13 Dec 2026: re:VIVE CSV → Grasshopper → KUKA (PRC) simulation

Shows that the robot CSV exported by the re:VIVE app simulates as a full robot toolpath in
Grasshopper with PRC (Parametric Robot Control) on a KUKA Agilus KR6-10 R1100-2, with no manual edits.

| Folder / file | What |
|---|---|
| `grasshopper_kuka_prc_test.ipynb` | the write-up: checks on the CSV, plots, PRC results, how to repeat |
| `input/` | the CSV exported by the app for this test |
| `grasshopper/` | `.gh` + `.3dm` and the three Python 3 Script components as `.py` |
| `media/` | screenshots and screen recordings of the simulation |

Open the notebook in VS Code and **Run All** (needs `numpy` and `matplotlib`, already in `stroke_capture/requirements.txt`).
