"""Figures for the test pitch, drawn from the team's real recordings (repo, stroke-capture branch; read only).

    python3 Bo/pitch/make_figures.py

Writes into Bo/pitch/figures/:
  hook_hand.svg / hook_robot.svg  inline SVG markup for slides 1-2 (one stroke, two ways)
  gallery.svg                     every usable session, one tile each (slide 7)
"""

import csv
import gzip
import io
import json
import math
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent / "repo_tmp"
OUT = HERE / "figures"
OUT.mkdir(exist_ok=True)
BRANCH = "origin/stroke-capture"


def git_bytes(path: str) -> bytes:
    return subprocess.run(["git", "-C", str(REPO), "show", f"{BRANCH}:{path}"], check=True, capture_output=True).stdout


# ---------------------------------------------------------------- hook: one line, drawn two ways
hook = json.loads((HERE / "data" / "hook_stroke.json").read_text())
S = hook["samples"]  # t, x, y, depth, v
x0, y0, x1, y1 = hook["bbox"]
W, H = 960, 330  # drawing box in px
pad = 24
scale = min((W - 2 * pad) / (x1 - x0), (H - 2 * pad) / (y1 - y0))


def px(x, y):
    # board y is up; svg y is down
    return (pad + (x - x0) * scale, H - pad - (y - y0) * scale)


pts = [px(s[1], s[2]) for s in S]
times = [s[0] for s in S]
seg = [math.dist(pts[i - 1], pts[i]) for i in range(1, len(pts))]
cum = [0.0]
for d in seg:
    cum.append(cum[-1] + d)
L = cum[-1]
T = times[-1]
path_d = "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in pts)


def at_length(s):
    """Point at arc length s along the polyline."""
    for i in range(1, len(cum)):
        if cum[i] >= s:
            f = (s - cum[i - 1]) / max(cum[i] - cum[i - 1], 1e-9)
            (ax, ay), (bx, by) = pts[i - 1], pts[i]
            return ax + (bx - ax) * f, ay + (by - ay) * f
    return pts[-1]


N_DOTS = 80  # one dot every T/80 s, about 15 a second


def hand_dots():
    out = []
    for k in range(N_DOTS + 1):
        t = T * k / N_DOTS
        i = min(range(len(times)), key=lambda j: abs(times[j] - t))
        depth = S[i][3]  # mm below the board surface; deeper = more pressure (negative = pressed)
        press = min(max(-depth, 0.0), 3.5) / 3.5
        out.append((*pts[i], 3.0 + 6.0 * press))
    return out


def robot_dots():
    return [(*at_length(L * k / N_DOTS), 5.0) for k in range(N_DOTS + 1)]


def svg(dots, timed: bool, ink: str):
    # dashoffset draws the line: by the real clock for the hand, evenly for the robot
    if timed:
        steps = 40
        vals, keys = [], []
        for k in range(steps + 1):
            t = T * k / steps
            i = min(range(len(times)), key=lambda j: abs(times[j] - t))
            vals.append(f"{L - cum[i]:.1f}")
            keys.append(f"{k / steps:.3f}")
        anim = f'<animate attributeName="stroke-dashoffset" dur="{T:.2f}s" begin="0.6s" values="{";".join(vals)}" keyTimes="{";".join(keys)}"/>'
    else:
        anim = f'<animate attributeName="stroke-dashoffset" dur="{T:.2f}s" begin="0.6s" from="{L:.1f}" to="0"/>'
    circles = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}"/>' for x, y, r in dots)
    return (
        f'<svg viewBox="0 0 {W} {H}" width="{W}" height="{H}" xmlns="http://www.w3.org/2000/svg">'
        f'<path d="{path_d}" fill="none" stroke="{ink}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
        f'stroke-dasharray="{L:.1f}" stroke-dashoffset="0">{anim}</path>'
        f'<g fill="{ink}" opacity="1"><animate attributeName="opacity" dur="0.6s" begin="{T + 0.8:.2f}s" from="0" to="1"/>{circles}</g>'
        "</svg>"
    )


for name, dots, timed in (("hook_hand", hand_dots(), True), ("hook_robot", robot_dots(), False)):
    for ink, suffix in (("#0B0B0F", ""), ("#FFFFFF", "_white")):
        (OUT / f"{name}{suffix}.svg").write_text(svg(dots, timed, ink))

print(f"hook: {hook['length_mm']:.0f} mm, {T:.2f} s, path {L:.0f} px, svg {len((OUT / 'hook_hand.svg').read_text()) // 1024} KB")

# ---------------------------------------------------------------- gallery: every usable session as one tile
rows = list(csv.DictReader(io.StringIO(git_bytes("stroke_capture/data/sessions.csv").decode())))
ok = [r for r in rows if r["status"] == "ok" and int(r["ok_strokes"] or 0) > 0]
COLS, TILE, GAP = 8, 180, 28
nrows = math.ceil(len(ok) / COLS)
GW, GH = COLS * TILE + (COLS - 1) * GAP, nrows * TILE + (nrows - 1) * GAP
paths = []
n_strokes = 0
for k, r in enumerate(ok):
    data = json.loads(gzip.decompress(git_bytes(f"stroke_capture/data/sessions/{r['session_id']}/strokes.json.gz")))
    strokes = [s for s in data["strokes"] if s.get("points_mm") and len(s["points_mm"]) > 2]
    if not strokes:
        continue
    xs = [p[0] for s in strokes for p in s["points_mm"]]
    ys = [p[1] for s in strokes for p in s["points_mm"]]
    bx0, by0, bx1, by1 = min(xs), min(ys), max(xs), max(ys)
    sc = (TILE - 12) / max(bx1 - bx0, by1 - by0, 1)
    ox = (k % COLS) * (TILE + GAP) + (TILE - (bx1 - bx0) * sc) / 2
    oy = (k // COLS) * (TILE + GAP) + (TILE - (by1 - by0) * sc) / 2
    for s in strokes:
        p = s["points_mm"][::2] + [s["points_mm"][-1]]
        d = "M" + " L".join(f"{ox + (q[0] - bx0) * sc:.0f} {oy + (by1 - q[1]) * sc:.0f}" for q in p)
        paths.append(d)
        n_strokes += 1
gallery = (
    f'<svg viewBox="0 0 {GW} {GH}" width="{GW}" height="{GH}" xmlns="http://www.w3.org/2000/svg">'
    f'<path d="{" ".join(paths)}" fill="none" stroke="#FFFFFF" stroke-width="1.1" stroke-linecap="round" stroke-linejoin="round"/></svg>'
)
(OUT / "gallery.svg").write_text(gallery)
print(f"gallery: {len(ok)} sessions, {n_strokes} strokes drawn, {len(gallery) // 1024} KB, {GW}x{GH}")
