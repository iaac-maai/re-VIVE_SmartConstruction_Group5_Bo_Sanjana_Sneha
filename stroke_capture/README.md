# stroke_capture — HTC Vive pen recording + automatic stroke detection

Records the tip-calibrated Vive tracker to JSON Lines, then splits the motion
into strokes automatically from the tip's distance to the board. No button
press is needed per stroke.

## Setup (Windows, SteamVR running, tracker tracked)
```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
```
(Or reuse the HRC venv: `C:\HRC-HTCVIVE-PORTABLE\python\venv` + `pip install numpy`.)
OpenVR is opened in **Background** mode, so this runs alongside the
`tracker_udp.py` → Grasshopper stream and works despite SteamVR error 461.

## 1. Calibrate the tip (once per pen/tracker mount)
```
python calibrate_tip.py
```
The tracker sees its own puck, not the pen tip. Put the tip in a small dent
so it can't slide, press Enter, and rock/twist the pen around that point for
15 s (30+ degrees each way). Writes `tip.json` (offset of the tip in the
tracker frame). Aim for RMS < 1 mm. All other scripts read `tip.json`
automatically. **Redo this whenever the tracker is re-mounted on the pen.**

## 2. Calibrate the board (once per board placement, after step 1)
```
python calibrate_board.py --out board.json
```
Touch corner 1 (origin), corner 2 (+X), then 1–2 more corners, `d`, then hold
the pen ~5 cm off the board. Aim for plane RMS < 1 mm. Which side is "up" is
taken from where the tracker body is (always on the drawing side); the
"hold off" point is only a cross-check. Touches more than 15 mm outside the
touched corners are ignored (`--board-margin`), so parking the pen next to the
board does not create strokes.

## 3. Record
```
python record.py --board board.json --label "cornice test" --layer EXISTING
```
The console shows live depth (mm from the board), `DRAWING`/`air`, and each
stroke as it is detected. Ctrl+C stops and writes `sessions/<time>/`:

| file | content |
|---|---|
| `raw.jsonl` | header line, then `{"t","p","q","valid","btn"}` per sample, SteamVR frame, mm, ~90 Hz |
| `strokes.json` | detected strokes in board coordinates |

## 4. Re-process with other thresholds (no re-recording)
```
python process.py sessions/<time>/raw.jsonl --d-on 3 --d-off 8
```

## 5. Check the output
```
python view.py sessions\20261130_155547
```
(use the folder name `record.py` printed, e.g. `sessions\20261130_155547`)
Writes and opens `strokes.png`: strokes on the board (o entry, x exit) and tip
depth over time with the thresholds. Good data: depth sits near 0 while
drawing (a few mm below at most), strokes stay inside the board outline.
Depth far below 0 (tens of mm) while drawing = tip offset wrong -> redo step 1 and 2.
Depth hugely negative in the AIR and ~0 on the board = board side flipped
(boards calibrated before the tracker-side fix): `python process.py <raw.jsonl> --flip-normal`.

## 6. Add sessions to the stroke database
```
python stroke_db.py add --all          # every folder in sessions\ (safe to re-run)
python stroke_db.py viewer             # builds + opens data\stroke_viewer.html
python stroke_db.py stats              # totals and progress toward 1000 strokes
python stroke_db.py exclude <session> --note "why"   # keep it, but out of the dataset
python stroke_db.py export --points 64 # training tensors in data\dataset\
```
**Save + push in one step (Windows):** double-click `save_and_push.bat`
(or `python publish.py`). It pulls teammates' data, adds your new sessions,
rebuilds the viewer/dataset, commits and pushes, and opens the viewer. The
first push asks you to sign in to GitHub in a browser window.

Everything the team collects lives in `data/` (committed to git):

| path | what |
|---|---|
| `data/sessions/<id>/` | `raw.jsonl.gz` (raw recording), `strokes.json.gz`, `strokes.png` |
| `data/strokes.db` | SQLite: `sessions` + `strokes` (stats, entry/exit, simplified path, 64-pt resample, full samples incl. pen orientation) |
| `data/stroke_viewer.html` | open in any browser: every stroke as a thumbnail, filters, per-session drawing rebuilt from its strokes (with replay of stroke order), charts |
| `data/dataset/strokes_64.*` | `(N, 64, 5)` float32 `[dx, dy, depth, speed, t_norm]` relative to each stroke's entry; `_meta.json` keeps session, order and absolute entry so drawings can be re-assembled. `.json` uses the same `shape/dtype/data` layout as `Docs/tensor_to_json.ipynb` (a local `.pt` is also written where torch is installed; load the shared copy with `torch.from_numpy(np.load('strokes_64.npz')['X'])`) |

Quality flags: `ok`; `short` (< 15 mm or < 0.2 s: taps, dots); `excluded`
(session marked bad, e.g. recorded before tip calibration). Only `ok` strokes
are exported by default (`--quality ok short` to include taps).
Raw files are gzipped (~10x smaller) so thousands of strokes stay git-friendly.

## Detection rules (`strokes.py`)
| param | default | meaning |
|---|---|---|
| `--d-on` | 2 mm | contact starts when depth < d_on |
| `--d-off` | 5 mm | stroke ends when depth > d_off (hysteresis) |
| `--max-gap` | 0.10 s | a tracking dropout longer than this ends the stroke |
| `--min-length` | 3 mm | shorter strokes (span from entry) are discarded as taps |
| `--min-duration` | 0.08 s | shorter strokes are discarded |
| `--button` | none | e.g. `trigger`: only draw while held (fallback mode) |
| `--simplify` | 0.5 mm | RDP tolerance for `points_mm` |

Entry/exit points are interpolated where the tip crosses `d_on`; the
lift-off tail above `d_on` is trimmed. Depth is negative when the tip
presses into the board.

## strokes.json
Same top level as `revive_mock/app.py` export (`columns`, `shape`, `data`,
`strokes[].layer`, `strokes[].points_mm`), plus per stroke:
`entry {t,p}`, `exit {t,p}`, `samples [{t,p,q,depth,v}]`, `stats`.
Units mm; x,y on the board, z = depth; origin = calibration corner 1.

**Tensor:** `shape`, `dtype` (`torch.float32`), `data` match
`Docs/tensor_to_json.ipynb`, so `torch.tensor(j["data"], dtype=torch.float32)`
gives the `(N, 5)` tensor `[stroke_id, point_index, x, y, z]`. If torch is
installed, `strokes.pt` is also written next to `strokes.json` and can be
opened directly by the notebook.

## Test without a Vive
```
python tests/test_strokes.py
python simulate.py --out sim && python process.py sim/raw.jsonl
```
