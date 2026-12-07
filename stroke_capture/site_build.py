"""Build the re:VIVE website (static, for GitHub Pages) from data/.

    python site_build.py            # -> stroke_capture/site/ (open site/index.html via a web server)
    python site_build.py --serve    # build and preview at http://127.0.0.1:8000

Output:
  site/index.html, app.js, style.css       copied from web/
  site/data/index.json                     sessions + stroke summaries
  site/data/motion/<session>.json          pen motion for the animations (tip position,
                                           height above the board, pen axis + roll, stroke id)
  site/pen_model.json                      the Vive pen mesh (export_pen_model.py, from Rhino)
  site/data/training.json                  training runs + reconstructions (see README)
  site/data/ai.json, site/data/ai/         results of the AI steps (stroke_capture/ai/results) + pictures
  site/data/training/...                   images referenced by training.json
The GitHub Actions workflow .github/workflows/pages.yml runs this on every push.
"""
import argparse
import glob
import gzip
import json
import math
import os
import shutil
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from board import Board  # noqa: E402
from process import read_raw  # noqa: E402
from relevel import apply as apply_relevel  # noqa: E402
from vive import quat_to_mat  # noqa: E402

DATA = os.path.join(HERE, "data")
WEB = os.path.join(HERE, "web")
OUT = os.path.join(HERE, "site")
MAX_HEIGHT_MM = 250.0


def r1(v):
    return round(v, 1)


def session_motion(folder, rate_hz):
    """Columnar pen motion in board coordinates, downsampled to rate_hz."""
    sj = json.load(gzip.open(os.path.join(folder, "strokes.json.gz"), "rt"))
    meta = sj.get("session") or {}
    board = Board.from_dict(meta["board"])
    tip = meta.get("tip_offset_mm") or [0, 0, 0]
    tip_len = math.sqrt(sum(v * v for v in tip))
    _, samples = read_raw(os.path.join(folder, "raw.jsonl.gz"))
    relevel = (meta.get("board") or {}).get("relevel")
    windows = [(s["entry"]["t"], s["exit"]["t"], s["id"]) for s in sj["strokes"]]
    cols = {k: [] for k in ("t", "x", "y", "z", "ax", "ay", "az", "rx", "ry", "rz", "k")}
    last_t, w = -1e9, 0
    for s in samples:
        if not s.get("valid", True) or s["t"] - last_t < 1.0 / rate_hz:
            continue
        last_t = s["t"]
        x, y, z = board.to_local(s["p"])
        if relevel:
            z = apply_relevel([{"t": s["t"], "p": [x, y, z]}], relevel)[0]["p"][2]
        R = quat_to_mat(s["q"])
        if tip_len > 1:   # tip -> tracker direction = -R * tip
            a = [-sum(R[r][c] * tip[c] for c in range(3)) / tip_len for r in range(3)]
        else:
            a = [R[r][2] for r in range(3)]
        ax, ay, az = (sum(a[i] * v[i] for i in range(3)) for v in (board.x, board.y, board.n))
        rx, ry, rz = (sum(R[i][0] * v[i] for i in range(3)) for v in (board.x, board.y, board.n))  # tracker x axis (pen roll)
        while w < len(windows) and windows[w][1] < s["t"]:
            w += 1
        k = windows[w][2] if w < len(windows) and windows[w][0] <= s["t"] <= windows[w][1] else -1
        cols["t"].append(round(s["t"], 3))
        cols["x"].append(r1(x))
        cols["y"].append(r1(y))
        cols["z"].append(r1(max(-20.0, min(MAX_HEIGHT_MM, z))))
        cols["ax"].append(round(ax, 3))
        cols["ay"].append(round(ay, 3))
        cols["az"].append(round(az, 3))
        cols["rx"].append(round(rx, 2))
        cols["ry"].append(round(ry, 2))
        cols["rz"].append(round(rz, 2))
        cols["k"].append(k)
    cols["pen_length_mm"] = round(tip_len + 30, 1) if tip_len > 1 else 150.0
    cols["d_on"] = (sj.get("detection") or {}).get("d_on", 2.0)
    return cols


def training_data(out_dir):
    """Collect data/training/runs/<run>/run.json (+ recon/*.json, images)."""
    runs = []
    for run_json in sorted(glob.glob(os.path.join(DATA, "training", "runs", "*", "run.json"))):
        run_dir = os.path.dirname(run_json)
        rid = os.path.basename(run_dir)
        run = json.load(open(run_json))
        run["id"] = rid
        recons = []
        for rj in sorted(glob.glob(os.path.join(run_dir, "recon", "*.json"))):
            rec = json.load(open(rj))
            rec["id"] = os.path.splitext(os.path.basename(rj))[0]
            for key in ("image", "robot_photo"):
                if rec.get(key):
                    src = os.path.join(run_dir, "recon", rec[key])
                    if os.path.exists(src):
                        dst = os.path.join(out_dir, "training", rid, rec[key])
                        os.makedirs(os.path.dirname(dst), exist_ok=True)
                        shutil.copy2(src, dst)
                        rec[key] = f"data/training/{rid}/{rec[key]}"
                    else:
                        rec[key] = None
            recons.append(rec)
        run["reconstructions"] = recons
        runs.append(run)
    ds = os.path.join(DATA, "dataset", "strokes_64_meta.json")
    dataset = None
    if os.path.exists(ds):
        m = json.load(open(ds))
        dataset = {"name": "strokes_64", "shape": m["shape"], "columns": m["columns"],
                   "sessions": len({s["session_id"] for s in m["strokes"]})}
    return {"dataset": dataset, "runs": runs}


def ai_data(out_dir):
    """Results of the AI steps (ai/results/*.json) + their pictures, for the AI page."""
    A = os.path.join(HERE, "ai")
    if not os.path.isdir(A):
        return None
    dst = os.path.join(out_dir, "ai")
    os.makedirs(dst, exist_ok=True)

    def load(*p):
        f = os.path.join(A, *p)
        return json.load(open(f)) if os.path.exists(f) else None

    def img(*p):
        f = os.path.join(A, *p)
        if not os.path.exists(f):
            return None
        name = "_".join(p[-2:]) if len(p) > 1 else p[0]
        shutil.copy2(f, os.path.join(dst, name))
        return f"data/ai/{name}"

    order = load("results", "order_eval.json")
    photo = load("results", "photo_split_eval.json")
    sim = load("results", "sim_experiment.json")
    facade = load("results", "facade_demo", "elements.json")
    sheets = []
    for code, title in (("H1", "House"), ("H2", "Straight lines and corners"), ("C1", "Cornice profiles"),
                        ("C2", "Cornice ornaments"), ("W1", "Windows and arches"), ("B1", "Balustrade"),
                        ("R1", "Rosettes and curls"), ("T1", "Hatching and fills")):
        src = img("sheets", f"{code}.png")
        if src:
            sheets.append({"code": code, "title": title, "img": src})
    pdf = os.path.join(A, "sheets", "drawing_sheets.pdf")
    if os.path.exists(pdf):
        shutil.copy2(pdf, os.path.join(dst, "drawing_sheets.pdf"))
    return {
        "order": order and {"summary": order["summary"], "weights": order.get("weights"),
                            "n_drawings": len(order.get("per_drawing", [])),
                            "n_strokes": sum(r["n"] for r in order.get("per_drawing", []))},
        "photo": photo and {"summary": photo["summary"],
                            "n_recorded": sum(v["recorded"] for v in photo["pieces"].values()),
                            "n_pieces": sum(v["split"] for v in photo["pieces"].values()),
                            "n_joined": sum(v["joined"] for v in photo["pieces"].values())},
        "sim": sim and {"summary": sim["summary"], "n_real": sim["n_real"], "n_sim": sim["n_sim"],
                        "people": sim["config"].get("sim_people")},
        "facade": facade and {"elements": facade["elements"], "img": img("results", "facade_demo", "elements.png")},
        "compare": [x for x in (
            {"img": img("results", "compare_test", "house_B_model_render_compare.png"),
             "caption": "House drawn by the model vs original: 0.13 mm line distance, 98.7% covered, lines 2x too wide"},
            {"img": img("results", "compare_test", "shift3.png"),
             "caption": "The same drawing shifted 3 mm: 1.26 mm line distance, only 58% covered"}) if x["img"]],
        "sheets": sheets,
        "sheets_pdf": "data/ai/drawing_sheets.pdf" if os.path.exists(pdf) else None,
    }


def build():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(os.path.join(OUT, "data", "motion"))
    for f in os.listdir(WEB):
        shutil.copy2(os.path.join(WEB, f), os.path.join(OUT, f))

    con = sqlite3.connect(os.path.join(DATA, "strokes.db"))
    sessions = []
    for r in con.execute("SELECT session_id,label,layer,start_iso,duration_s,n_strokes,status,note,"
                         "board_json FROM sessions ORDER BY session_id"):
        b = json.loads(r[8] or "null") or {}
        sessions.append({"id": r[0], "label": r[1] or "", "layer": r[2] or "", "start": r[3] or "",
                         "dur": r[4], "n": r[5], "status": r[6], "note": r[7] or "",
                         "extent": b.get("extent_mm")})
    strokes = []
    for r in con.execute("SELECT stroke_id,session_id,stroke_idx,layer,label,length_mm,duration_s,"
                         "mean_speed,min_depth,straightness,direction_deg,quality,points_json,"
                         "resampled_json,entry_x,entry_y,exit_x,exit_y,t_start FROM strokes "
                         "ORDER BY session_id,stroke_idx"):
        rs = json.loads(r[13] or "[]")
        strokes.append({"id": r[0], "s": r[1], "i": r[2], "layer": r[3] or "", "label": r[4] or "",
                        "len": r[5], "dur": r[6], "spd": r[7], "dmin": r[8], "str": r[9], "dir": r[10],
                        "q": r[11], "pts": [[p[0], p[1]] for p in json.loads(r[12])],
                        "depth": [p[2] for p in rs], "speed": [p[3] for p in rs],
                        "entry": [r[14], r[15]], "exit": [r[16], r[17]], "t0": r[18], "t1": r[18] + r[6]})
    con.close()

    total = 0
    for s in sessions:
        folder = os.path.join(DATA, "sessions", s["id"])
        if not os.path.exists(os.path.join(folder, "raw.jsonl.gz")):
            continue
        m = session_motion(folder, 60 if s["status"] == "ok" else 10)
        p = os.path.join(OUT, "data", "motion", s["id"] + ".json")
        json.dump(m, open(p, "w"), separators=(",", ":"))
        s["motion"] = True
        total += os.path.getsize(p)

    json.dump({"sessions": sessions, "strokes": strokes}, open(os.path.join(OUT, "data", "index.json"), "w"),
              separators=(",", ":"))
    json.dump(training_data(os.path.join(OUT, "data")), open(os.path.join(OUT, "data", "training.json"), "w"),
              separators=(",", ":"))
    json.dump(ai_data(os.path.join(OUT, "data")), open(os.path.join(OUT, "data", "ai.json"), "w"),
              separators=(",", ":"))
    open(os.path.join(OUT, ".nojekyll"), "w").close()
    print(f"site built: {len(sessions)} sessions, {len(strokes)} strokes, motion {total / 1e6:.2f} MB -> {OUT}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--serve", action="store_true")
    a = ap.parse_args()
    build()
    if a.serve:
        import functools
        import http.server
        h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=OUT)
        print("preview: http://127.0.0.1:8000  (Ctrl+C to stop)")
        http.server.ThreadingHTTPServer(("127.0.0.1", 8000), h).serve_forever()


if __name__ == "__main__":
    main()
