"""re:VIVE stroke database: collect every recorded session into one place.

    python stroke_db.py add sessions\\20261130_160824     # add one (or more) sessions
    python stroke_db.py add --all                         # add everything in sessions/
    python stroke_db.py stats                             # totals
    python stroke_db.py exclude 20261130_154047 --note "no tip calibration"
    python stroke_db.py viewer                            # -> data/stroke_viewer.html
    python stroke_db.py export --points 64                # -> data/dataset/ (for training)

Layout (all under data/, committed to git):
  sessions/<id>/raw.jsonl.gz      raw recording (gzipped; source of truth)
  sessions/<id>/strokes.json.gz   detected strokes as processed
  sessions/<id>/strokes.png       quick-look plot (view.py)
  strokes.db                      SQLite: sessions + strokes tables
  stroke_viewer.html              browse all strokes / drawings in a browser
  dataset/                        fixed-size tensors for the re-engineering model

Re-adding a session replaces its rows, so it is safe to run `add --all` often.
Open strokes.db with any SQLite browser (VS Code: "SQLite Viewer" extension).
"""
import argparse
import gzip
import json
import math
import os
import shutil
import sqlite3
import sys
import zlib
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
SESS = os.path.join(DATA, "sessions")
DB = os.path.join(DATA, "strokes.db")

SHORT_MM, SHORT_S = 15.0, 0.20   # below either -> quality "short"

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
  session_id TEXT PRIMARY KEY,
  label TEXT, layer TEXT, start_iso TEXT,
  duration_s REAL, n_samples INTEGER, hz REAL,
  serial TEXT, tip_offset_json TEXT, tip_calibrated INTEGER,
  board_json TEXT, detection_json TEXT,
  n_strokes INTEGER,
  status TEXT DEFAULT 'ok',          -- ok | excluded
  note TEXT,
  ingested_at TEXT
);
CREATE TABLE IF NOT EXISTS strokes (
  uid INTEGER PRIMARY KEY AUTOINCREMENT,
  stroke_id TEXT UNIQUE,            -- stable id: <session_id>_<stroke_idx:03d>
  session_id TEXT REFERENCES sessions(session_id),
  stroke_idx INTEGER,               -- order within the session (drawing sequence)
  layer TEXT, label TEXT,
  t_start REAL, duration_s REAL,
  length_mm REAL, chord_mm REAL, straightness REAL, direction_deg REAL,
  mean_speed REAL, max_speed REAL,
  min_depth REAL, mean_depth REAL,
  n_samples INTEGER,
  entry_x REAL, entry_y REAL, exit_x REAL, exit_y REAL,
  bbox_xmin REAL, bbox_ymin REAL, bbox_w REAL, bbox_h REAL,
  quality TEXT,                     -- ok | short | excluded
  points_json TEXT,                 -- simplified polyline [[x,y,depth],...] board mm
  resampled_json TEXT,              -- 64 pts [[x,y,depth,speed,t_norm],...]
  samples_blob BLOB,                -- zlib(JSON [[t,x,y,depth,qw,qx,qy,qz],...]) full rate
  tags TEXT, notes TEXT,
  UNIQUE(session_id, stroke_idx)
);
CREATE INDEX IF NOT EXISTS ix_strokes_session ON strokes(session_id);
CREATE INDEX IF NOT EXISTS ix_strokes_quality ON strokes(quality);
"""


def connect():
    os.makedirs(SESS, exist_ok=True)
    con = sqlite3.connect(DB)
    con.executescript(SCHEMA)
    return con


# ---------- geometry helpers ----------
def resample(samples, k=64):
    """Arc-length resample to k points: [x, y, depth, speed, t_norm]."""
    P = [s["p"] for s in samples]
    if len(P) < 2:
        return [[*P[0], 0.0, 0.0]] * k if P else []
    d = [0.0]
    for a, b in zip(P, P[1:]):
        d.append(d[-1] + math.dist(a[:2], b[:2]))
    total = d[-1] or 1e-9
    t0, t1 = samples[0]["t"], samples[-1]["t"]
    out, j = [], 0
    for i in range(k):
        target = total * i / (k - 1)
        while j < len(d) - 2 and d[j + 1] < target:
            j += 1
        seg = d[j + 1] - d[j]
        f = 0.0 if seg <= 0 else (target - d[j]) / seg
        lerp = lambda a, b: a + (b - a) * f
        s0, s1 = samples[j], samples[j + 1]
        out.append([round(lerp(s0["p"][0], s1["p"][0]), 2), round(lerp(s0["p"][1], s1["p"][1]), 2),
                    round(lerp(s0["p"][2], s1["p"][2]), 2), round(lerp(s0.get("v", 0), s1.get("v", 0)), 1),
                    round((lerp(s0["t"], s1["t"]) - t0) / ((t1 - t0) or 1e-9), 4)])
    return out


def stroke_row(sid, s, session_status):
    st = s["stats"]
    smp = s["samples"]
    e, x = s["entry"]["p"], s["exit"]["p"]
    xs = [p["p"][0] for p in smp] or [e[0]]
    ys = [p["p"][1] for p in smp] or [e[1]]
    chord = math.dist(e[:2], x[:2])
    length = st["length_mm"]
    speeds = [p.get("v", 0) for p in smp] or [0]
    depths = [p["p"][2] for p in smp] or [0]
    if session_status != "ok":
        quality = "excluded"
    elif length < SHORT_MM or st["duration_s"] < SHORT_S:
        quality = "short"
    else:
        quality = "ok"
    full = [[p["t"], *p["p"], *(p.get("q") or [1, 0, 0, 0])] for p in smp]
    return dict(
        stroke_id=f"{sid}_{s['id']:03d}", session_id=sid, stroke_idx=s["id"], layer=s.get("layer"), label=None,
        t_start=s["entry"]["t"], duration_s=st["duration_s"],
        length_mm=length, chord_mm=round(chord, 2),
        straightness=round(chord / length, 3) if length else 0.0,
        direction_deg=round(math.degrees(math.atan2(x[1] - e[1], x[0] - e[0])), 1),
        mean_speed=st["mean_speed_mm_s"], max_speed=round(max(speeds), 1),
        min_depth=st["min_depth_mm"], mean_depth=round(sum(depths) / len(depths), 3),
        n_samples=st["n_samples"],
        entry_x=e[0], entry_y=e[1], exit_x=x[0], exit_y=x[1],
        bbox_xmin=round(min(xs), 2), bbox_ymin=round(min(ys), 2),
        bbox_w=round(max(xs) - min(xs), 2), bbox_h=round(max(ys) - min(ys), 2),
        quality=quality,
        points_json=json.dumps([[round(v, 2) for v in p] for p in s["points_mm"]]),
        resampled_json=json.dumps(resample(smp) if smp else []),
        samples_blob=zlib.compress(json.dumps(full).encode()),
    )


# ---------- ingest ----------
def _gzip_bytes(data):
    """Deterministic gzip (no name/mtime) so identical content gives identical
    bytes on every machine -> no spurious git changes."""
    import io
    buf = io.BytesIO()
    with gzip.GzipFile(filename="", mode="wb", fileobj=buf, mtime=0) as g:
        g.write(data)
    return buf.getvalue()


def _store_gz(src_path, dest_gz):
    """Write src (plain or .gz) to dest_gz, only if the content changed."""
    data = gzip.open(src_path).read() if src_path.endswith(".gz") else open(src_path, "rb").read()
    if os.path.exists(dest_gz) and os.path.abspath(src_path) != os.path.abspath(dest_gz):
        if gzip.open(dest_gz).read() == data:
            return
    elif os.path.abspath(src_path) == os.path.abspath(dest_gz):
        return
    blob = _gzip_bytes(data)
    with open(dest_gz, "wb") as f:
        f.write(blob)


def _pick(folder, name):
    for f in (name, name + ".gz"):
        if os.path.exists(os.path.join(folder, f)):
            return os.path.join(folder, f)
    return None


def _load_json_any(path):
    if os.path.exists(path):
        return json.load(open(path))
    return json.load(gzip.open(path + ".gz", "rt"))


def add_session(con, folder, status=None, note=None):
    folder = os.path.abspath(folder.rstrip("\\/"))
    sid = os.path.basename(folder)
    dest = os.path.join(SESS, sid)
    os.makedirs(dest, exist_ok=True)
    src_strokes = _pick(folder, "strokes.json")
    if not src_strokes:
        print(f"  skip {sid}: no strokes.json (stop record.py with Ctrl+C, or run process.py)")
        return 0
    for name in ("raw.jsonl", "strokes.json"):
        src = _pick(folder, name)
        if src:
            _store_gz(src, os.path.join(dest, name + ".gz"))
    same = os.path.normcase(folder) == os.path.normcase(dest)
    for name in ("raw.jsonl", "strokes.json"):   # leftovers from older versions
        if same and os.path.exists(os.path.join(dest, name)):
            os.remove(os.path.join(dest, name))
    png = os.path.join(folder, "strokes.png")
    if not same and os.path.exists(png) and not os.path.exists(os.path.join(dest, "strokes.png")):
        shutil.copy2(png, os.path.join(dest, "strokes.png"))   # first plot wins (avoid churn)
    sj = json.load(gzip.open(os.path.join(dest, "strokes.json.gz"), "rt"))

    st_path = os.path.join(dest, "status.json")
    if status is not None:
        json.dump({"status": status, "note": note}, open(st_path, "w"), indent=1)
    saved = json.load(open(st_path)) if os.path.exists(st_path) else {}

    meta = sj.get("session") or {}
    n_samples, dur = None, None
    raw = os.path.join(dest, "raw.jsonl.gz")
    if os.path.exists(raw):
        sys.path.insert(0, HERE)
        from process import read_raw
        _, smp = read_raw(raw)
        n_samples = len(smp)
        dur = smp[-1]["t"] if smp else 0.0
    tip = meta.get("tip_offset_mm") or [0, 0, 0]
    tip_ok = any(abs(v) > 1e-6 for v in tip)
    status = saved.get("status") or ("ok" if tip_ok else "excluded")
    note = saved.get("note") if "status" in saved else (None if tip_ok else "recorded before tip calibration")

    con.execute("DELETE FROM strokes WHERE session_id=?", (sid,))
    con.execute("INSERT OR REPLACE INTO sessions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
        sid, meta.get("label"), meta.get("layer"), meta.get("start_iso"),
        dur, n_samples, round(n_samples / dur, 1) if n_samples and dur else None,
        meta.get("serial"), json.dumps(tip), int(tip_ok),
        json.dumps(meta.get("board")), json.dumps(sj.get("detection")),
        len(sj["strokes"]), status, note, datetime.now().isoformat(timespec="seconds")))
    for s in sj["strokes"]:
        r = stroke_row(sid, s, status)
        r["label"] = meta.get("label")
        cols = ",".join(r)
        con.execute(f"INSERT INTO strokes ({cols}) VALUES ({','.join('?' * len(r))})", tuple(r.values()))
    con.commit()
    print(f"  {sid}: {len(sj['strokes'])} strokes, status {status}" + (f" ({note})" if note else ""))
    return len(sj["strokes"])


def rebuild_all():
    """Recreate strokes.db from data/sessions (+ new folders in sessions/).
    The database is a pure derivative of the session folders."""
    if os.path.exists(DB):
        os.remove(DB)
    con = connect()
    seen = set()
    for root in (SESS, os.path.join(HERE, "sessions")):
        if os.path.isdir(root):
            for d in sorted(os.listdir(root)):
                if d not in seen and os.path.isdir(os.path.join(root, d)):
                    seen.add(d)
                    add_session(con, os.path.join(root, d))
    con.execute("VACUUM")
    con.close()


def cmd_add(a):
    con = connect()
    if a.all and not a.folders:
        con.close()
        rebuild_all()
        return cmd_stats(a)
    folders = list(a.folders)
    if a.all:
        for root in (os.path.join(HERE, "sessions"), SESS):
            if os.path.isdir(root):
                folders += [os.path.join(root, d) for d in sorted(os.listdir(root))
                            if os.path.isdir(os.path.join(root, d))]
    seen = set()
    for f in folders:
        sid = os.path.basename(os.path.abspath(f.rstrip("\\/")))
        if sid in seen:
            continue
        seen.add(sid)
        add_session(con, f)
    cmd_stats(a, con)
    con.close()
    cmd_csv()          # keep sessions.csv in step: training reads its status column


def cmd_exclude(a):
    if not os.path.isdir(os.path.join(SESS, a.session)):
        raise SystemExit(f"unknown session {a.session} (not in data/sessions)")
    con = connect()
    status = "ok" if a.include else "excluded"
    add_session(con, os.path.join(SESS, a.session), status, None if a.include else a.note)
    con.close()
    cmd_csv()


def cmd_stats(a, con=None):
    own = con is None
    con = con or connect()
    q = lambda sql: con.execute(sql).fetchone()
    ns, ns_ok = q("SELECT COUNT(*), SUM(status='ok') FROM sessions")
    tot, ok, short, exc = q("SELECT COUNT(*), SUM(quality='ok'), SUM(quality='short'), "
                            "SUM(quality='excluded') FROM strokes")
    L, T = q("SELECT COALESCE(SUM(length_mm),0), COALESCE(SUM(duration_s),0) FROM strokes WHERE quality='ok'")
    print(f"sessions {ns} ({ns_ok or 0} ok) | strokes {tot}: {ok or 0} ok, {short or 0} short, "
          f"{exc or 0} excluded | usable drawing {L / 1000:.2f} m in {T / 60:.1f} min "
          f"| goal 1000: {100 * (ok or 0) / 1000:.1f}%")
    if own:
        con.close()   # Windows: an open db file can't be replaced by git


# ---------- csv ----------
STROKE_COLS = ["stroke_id", "session_id", "stroke_idx", "label", "layer", "quality",
               "length_mm", "duration_s", "mean_speed AS mean_speed_mm_s", "max_speed AS max_speed_mm_s",
               "min_depth AS min_depth_mm", "mean_depth AS mean_depth_mm", "straightness",
               "direction_deg", "entry_x", "entry_y", "exit_x", "exit_y",
               "bbox_w AS bbox_w_mm", "bbox_h AS bbox_h_mm", "n_samples", "t_start AS t_start_s"]
SESSION_COLS = ["s.session_id", "s.label", "s.layer", "s.start_iso", "ROUND(s.duration_s,2) AS duration_s",
                "s.n_samples", "s.hz", "s.n_strokes",
                "(SELECT COUNT(*) FROM strokes k WHERE k.session_id=s.session_id AND k.quality='ok') AS ok_strokes",
                "(SELECT ROUND(COALESCE(SUM(length_mm),0),1) FROM strokes k WHERE k.session_id=s.session_id "
                "AND k.quality='ok') AS ok_length_mm",
                "s.status", "s.note", "s.tip_calibrated"]


def cmd_csv(a=None):
    """data/strokes.csv + data/sessions.csv: plain tables (no geometry blobs) for VS Code,
    Excel and GitHub, which renders .csv files as tables."""
    import csv
    con = connect()
    for name, sql in (
            ("strokes.csv", f"SELECT {', '.join(STROKE_COLS)} FROM strokes ORDER BY session_id, stroke_idx"),
            ("sessions.csv", f"SELECT {', '.join(SESSION_COLS)} FROM sessions s ORDER BY s.session_id")):
        cur = con.execute(sql)
        path = os.path.join(DATA, name)
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow([d[0] for d in cur.description])
            for row in cur:
                w.writerow(["" if v is None else (round(v, 3) if isinstance(v, float) else v) for v in row])
        print(f"wrote {path}")
    con.close()


# ---------- viewer ----------
def cmd_viewer(a):
    cmd_csv()
    con = connect()
    sessions = []
    for r in con.execute("SELECT session_id,label,layer,start_iso,duration_s,n_strokes,status,note,"
                         "board_json FROM sessions ORDER BY session_id"):
        b = json.loads(r[8] or "null") or {}
        sessions.append({"id": r[0], "label": r[1] or "", "layer": r[2] or "", "start": r[3] or "",
                         "dur": r[4], "n": r[5], "status": r[6], "note": r[7] or "",
                         "extent": b.get("extent_mm")})
    strokes = []
    for r in con.execute("SELECT stroke_id,session_id,stroke_idx,layer,label,length_mm,duration_s,mean_speed,"
                         "min_depth,straightness,direction_deg,quality,points_json,resampled_json,"
                         "entry_x,entry_y,exit_x,exit_y,t_start FROM strokes ORDER BY session_id,stroke_idx"):
        rs = json.loads(r[13] or "[]")
        strokes.append({"uid": r[0], "s": r[1], "i": r[2], "layer": r[3] or "", "label": r[4] or "",
                        "len": r[5], "dur": r[6], "spd": r[7], "dmin": r[8], "str": r[9], "dir": r[10],
                        "q": r[11], "pts": [[p[0], p[1]] for p in json.loads(r[12])],
                        "depth": [p[2] for p in rs], "speed": [p[3] for p in rs],
                        "entry": [r[14], r[15]], "exit": [r[16], r[17]], "t0": r[18]})
    con.close()
    tpl = open(os.path.join(HERE, "viewer_template.html"), encoding="utf-8").read()
    payload = json.dumps({"sessions": sessions, "strokes": strokes,
                          "built": datetime.now().isoformat(timespec="seconds")}, separators=(",", ":"))
    out = os.path.join(DATA, "stroke_viewer.html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(tpl.replace("/*__DATA__*/null", payload.replace("</", "<\\/")))
    print(f"wrote {out} ({len(strokes)} strokes, {os.path.getsize(out) / 1e6:.2f} MB)")
    if not a.no_open and sys.platform == "win32":
        os.startfile(out)


# ---------- dataset export ----------
def cmd_export(a):
    import numpy as np
    con = connect()
    rows = con.execute("SELECT stroke_id,session_id,stroke_idx,entry_x,entry_y,length_mm,duration_s,"
                       "direction_deg,resampled_json,quality FROM strokes "
                       f"WHERE quality IN ({','.join('?' * len(a.quality))}) ORDER BY session_id,stroke_idx",
                       a.quality).fetchall()
    con.close()
    if not rows:
        raise SystemExit("no strokes to export")
    X, meta = [], []
    for uid, sid, idx, ex, ey, L, T, ang, rs, q in rows:
        r = resample_from(json.loads(rs), a.points)
        # shape relative to the entry point; absolute entry kept in meta to rebuild drawings
        X.append([[p[0] - ex, p[1] - ey, p[2], p[3], p[4]] for p in r])
        meta.append({"stroke_id": uid, "session_id": sid, "stroke_idx": idx, "entry_x": ex, "entry_y": ey,
                     "length_mm": L, "duration_s": T, "direction_deg": ang, "quality": q})
    X = np.asarray(X, dtype=np.float32)
    outd = os.path.join(DATA, "dataset")
    os.makedirs(outd, exist_ok=True)
    base = os.path.join(outd, f"strokes_{a.points}")
    cols = ["dx_mm", "dy_mm", "depth_mm", "speed_mm_s", "t_norm"]
    np.savez_compressed(base + ".npz", X=X, stroke_id=np.array([m["stroke_id"] for m in meta]),
                        columns=np.array(cols))
    with open(base + "_meta.json", "w") as f:
        json.dump({"columns": cols, "shape": list(X.shape), "strokes": meta}, f, indent=1)
    # same contract as Docs/tensor_to_json.ipynb
    with open(base + ".json", "w") as f:
        json.dump({"shape": list(X.shape), "dtype": "torch.float32", "columns": cols,
                   "data": X.round(3).tolist()}, f)
    try:   # local convenience only (.pt is git-ignored; npz/json are the shared copies)
        import torch
        torch.save(torch.from_numpy(X), base + ".pt")
        pt = " + .pt (local)"
    except ImportError:
        pt = ""
    print(f"exported {X.shape} -> {base}.npz / .json / _meta.json{pt}")


def resample_from(r, k):
    if len(r) == k:
        return r
    out = []
    for i in range(k):
        f = i * (len(r) - 1) / (k - 1)
        j = min(int(f), len(r) - 2)
        w = f - j
        out.append([r[j][c] + (r[j + 1][c] - r[j][c]) * w for c in range(5)])
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("add")
    p.add_argument("folders", nargs="*")
    p.add_argument("--all", action="store_true")
    p.set_defaults(fn=cmd_add)
    p = sub.add_parser("stats")
    p.set_defaults(fn=cmd_stats)
    p = sub.add_parser("exclude")
    p.add_argument("session")
    p.add_argument("--note", default="excluded by hand")
    p.add_argument("--include", action="store_true", help="undo: mark the session ok again")
    p.set_defaults(fn=cmd_exclude)
    p = sub.add_parser("csv")
    p.set_defaults(fn=cmd_csv)
    p = sub.add_parser("viewer")
    p.add_argument("--no-open", action="store_true")
    p.set_defaults(fn=cmd_viewer)
    p = sub.add_parser("export")
    p.add_argument("--points", type=int, default=64)
    p.add_argument("--quality", nargs="+", default=["ok"])
    p.set_defaults(fn=cmd_export)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
