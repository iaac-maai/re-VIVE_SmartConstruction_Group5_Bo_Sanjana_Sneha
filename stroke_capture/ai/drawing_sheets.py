#!/usr/bin/env python3
"""
drawing_sheets.py - step 1 of the AI plan: decide WHAT to record (data design).

Writes ai/sheets/drawing_sheets.pdf: printable A4 sheets with facade motifs drawn as light
grey guide lines. Tape a sheet on the board, trace it with the Vive pen and record it with
the sheet code in the label, e.g.   record.bat  ->  name: "C2 dentils bo"

Why: the manner model can only learn what it has seen. Our recordings so far are mostly
curls and fills, so it has never seen straight walls, sharp corners, arches or dentils, and
it guesses badly on a house. These sheets cover the motifs a facade restorer redraws.

The PATHS on these sheets are designed (by Claude, from facade typology); every recorded
STROKE is still real: real pressure, speed and tilt from a real hand. That is the
difference from generating strokes synthetically (see ai/README.md).

Each page: a 180 x 180 mm drawing area (fits the 194 x 190 mm board) with corner crosses,
so a photo of the traced sheet can be rectified with photo_to_strokes.py --corners.

    python ai/drawing_sheets.py            -> ai/sheets/drawing_sheets.pdf (+ one PNG per sheet)
"""
import math
import os

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "sheets")
A4 = (210.0, 297.0)
AREA = 180.0                  # drawing area, mm
X0, Y0 = 15.0, 70.0           # area's lower-left corner on the page, mm
GUIDE = dict(color="#9a9a9a", lw=0.55, solid_capstyle="round")
MM = 1 / 25.4


# ------------------------------------------------------------- primitives ----
def arc(cx, cy, r, a0, a1, n=60):
    t = np.radians(np.linspace(a0, a1, n))
    return np.c_[cx + r * np.cos(t), cy + r * np.sin(t)]


def rect(x0, y0, x1, y1):
    return np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]])


def line(*pts):
    return np.array(pts, float)


def ellipse(cx, cy, rx, ry, n=60):
    t = np.linspace(0, 2 * math.pi, n)
    return np.c_[cx + rx * np.cos(t), cy + ry * np.sin(t)]


def spiral(cx, cy, r0, r1, turns, n=200, a0=0):
    t = np.linspace(0, 1, n)
    a = np.radians(a0) + 2 * math.pi * turns * t
    r = r0 + (r1 - r0) * t
    return np.c_[cx + r * np.cos(a), cy + r * np.sin(a)]


# ------------------------------------------------------------------ sheets ----
def house():
    P = [rect(30, 20, 150, 95), line((22, 90), (90, 150), (158, 90)),
         line((75, 20), (75, 62), (105, 62), (105, 20))]
    for x in (40, 118):
        P += [rect(x, 55, x + 24, 80), line((x + 12, 55), (x + 12, 80)), line((x, 67.5), (x + 24, 67.5))]
    roof = lambda x: 150 - (x - 90) * 60 / 68
    P += [line((110, roof(110)), (110, 142), (124, 142), (124, roof(124)))]   # chimney on the roof
    return "H1", "House", "Walls, roof, door, windows: long straight lines and sharp corners.", P


def lines_corners():
    P = []
    for i in range(5):                                                # horizontals, verticals, diagonals
        P.append(line((10, 165 - 8 * i), (80, 165 - 8 * i)))
        P.append(line((100 + 8 * i, 170), (100 + 8 * i, 125)))
        P.append(line((10 + 10 * i, 85), (40 + 10 * i, 115)))
        P.append(line((100 + 10 * i, 115), (130 + 10 * i, 85)))
    for i in range(3):                                                # L corners and rectangles
        P.append(line((15 + 25 * i, 70), (15 + 25 * i, 45), (35 + 25 * i, 45)))
        P.append(rect(100 + 25 * i, 45, 118 + 25 * i, 72))
    P.append(np.c_[np.linspace(15, 165, 11), [10 if k % 2 else 30 for k in range(11)]])   # zigzag
    return "H2", "Straight lines and corners", "Lines in four directions, L-corners, rectangles, a zigzag.", P


def cornice_profiles():
    P = []
    # stepped moulding profile (section through a cornice)
    P.append(line((10, 150), (10, 160), (30, 160), (30, 165), (60, 165), (60, 172), (80, 172)))
    # cyma recta (S-curve) and cyma reversa
    t = np.linspace(0, 1, 60)
    s = 0.5 - 0.5 * np.cos(math.pi * t)
    P.append(np.c_[100 + 70 * t, 150 + 22 * (s + 0.12 * np.sin(2 * math.pi * t))])
    P.append(np.c_[100 + 70 * t, 115 + 22 * (s - 0.12 * np.sin(2 * math.pi * t))])
    P.append(arc(15, 95, 25, 0, 90))                                  # ovolo (quarter round, convex)
    P.append(arc(85, 120, 25, 180, 270))                              # cavetto (concave)
    for k in range(4):                                                # long parallel cornice lines
        P.append(line((10, 60 - 7 * k), (170, 60 - 7 * k)))
    P.append(np.c_[np.linspace(10, 170, 200), 20 + 3 * np.sin(np.linspace(0, 16 * math.pi, 200))])  # wave band
    return "C1", "Cornice profiles", "Stepped moulding, cyma curves, ovolo, cavetto, long parallel lines.", P


def cornice_ornaments():
    P = [line((10, 160), (170, 160)), line((10, 130), (170, 130))]
    for x in range(14, 170, 12):                                      # dentils
        P.append(rect(x, 135, x + 7, 155))
    P += [line((10, 115), (170, 115)), line((10, 85), (170, 85))]
    for x in range(20, 170, 22):                                      # egg-and-dart
        P.append(ellipse(x, 100, 7, 11))
        P.append(line((x + 11, 89), (x + 11, 108)))
        P.append(line((x + 8, 104), (x + 11, 111), (x + 14, 104)))
    for x in (25, 75, 125):                                           # modillions (scroll brackets)
        P.append(line((x, 70), (x + 35, 70)))
        P.append(spiral(x + 35, 60, 2, 10, 1.25, a0=90))
        P.append(spiral(x + 6, 40, 2, 8, 1.25, a0=270))
        P.append(line((x + 6, 32), (x + 35, 50)))
    return "C2", "Cornice ornaments", "Dentils, egg-and-dart, modillion scrolls.", P


def windows_arches():
    P = []
    P += [line((15, 100), (15, 140)), arc(35, 140, 20, 180, 0), line((55, 140), (55, 100)), line((10, 100), (60, 100))]
    h = math.degrees(math.acos(20 / 32))                              # segmental arch: radius 32 over a 40 mm span
    P += [line((75, 100), (75, 140)), arc(95, 140 - math.sqrt(32 ** 2 - 20 ** 2), 32, 180 - h, h), line((115, 140), (115, 100)), line((70, 100), (120, 100))]
    P += [line((135, 100), (135, 135)), arc(175, 135, 40, 180, 120), arc(135, 135, 40, 60, 0),      # pointed (equilateral) arch
          line((175, 135), (175, 100)), line((130, 100), (180, 100))]
    P += [rect(30, 15, 90, 75), line((60, 15), (60, 75)), line((30, 45), (90, 45)),        # window
          line((24, 12), (96, 12)), line((24, 8), (96, 8)), line((26, 80), (94, 80)), line((22, 86), (98, 86))]
    P += [arc(140, 45, 30, 180, 0), arc(140, 45, 22, 180, 0)]                               # double arch
    for a in range(20, 161, 20):                                      # voussoir joints
        r = math.radians(a)
        P.append(line((140 + 22 * math.cos(r), 45 + 22 * math.sin(r)), (140 + 30 * math.cos(r), 45 + 30 * math.sin(r))))
    return "W1", "Windows and arches", "Round, segmental and pointed arches; window with sill and lintel; voussoirs.", P


def balustrade():
    P = [line((10, 150), (170, 150)), line((10, 140), (170, 140)), line((10, 35), (170, 35)), line((10, 25), (170, 25))]
    y = np.linspace(35, 140, 80)
    u = (y - 35) / 105
    prof = 4 + 5 * np.exp(-((u - 0.32) / 0.16) ** 2) + 2 * np.exp(-((u - 0.85) / 0.05) ** 2)   # vase shape
    for x in range(25, 170, 22):
        P.append(np.c_[x - prof, y]); P.append(np.c_[x + prof, y])
    return "B1", "Balustrade", "Rails and vase-shaped balusters (mirrored curves).", P


def rosettes_curls():
    P = []
    for cx, cy in ((45, 135), (135, 135)):
        P.append(ellipse(cx, cy, 6, 6))
        for k in range(8):
            a = k * math.pi / 4
            pet = ellipse(0, 0, 18, 6)
            R = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
            P.append((pet + [24, 0]) @ R.T + [cx, cy])
    P.append(spiral(45, 55, 3, 30, 2.25))                             # volute
    P.append(spiral(135, 55, 3, 22, 1.5, a0=180))
    P.append(np.r_[spiral(110, 20, 2, 10, 1.0, a0=180)[::-1], line((110, 10), (160, 10))])     # scroll + tail
    return "R1", "Rosettes and curls", "Rosette petals, volute spirals, scrolls.", P


def hatching():
    P = []
    for k in range(12):                                               # 45 deg hatching in a square
        d = 6 * k
        P.append(line((15 + max(0, d - 60), 100 + min(d, 60)), (15 + min(d, 60), 100 + max(0, d - 60))))
    P.append(rect(15, 100, 75, 160))
    for k in range(10):                                               # cross hatching
        P.append(line((100, 100 + 6 * k), (160, 100 + 6 * k)))
        P.append(line((100 + 6 * k, 100), (100 + 6 * k, 160)))
    P.append(rect(100, 100, 160, 160))
    for k in range(14):                                               # short shading strokes along a curve
        a = math.radians(200 + 10 * k)
        P.append(line((60 + 45 * math.cos(a), 75 + 45 * math.sin(a)), (60 + 35 * math.cos(a), 75 + 35 * math.sin(a))))
    P.append(arc(60, 75, 45, 190, 350))
    P.append(np.c_[np.linspace(110, 170, 9), [20 if k % 2 else 70 for k in range(9)]])     # fill zigzag
    return "T1", "Hatching and fills", "Parallel and cross hatching, shading along a curve, zigzag fill.", P


SHEETS = [house, lines_corners, cornice_profiles, cornice_ornaments, windows_arches, balustrade, rosettes_curls, hatching]


def page(fn):
    code, title, desc, paths = fn()
    fig = plt.figure(figsize=(A4[0] * MM, A4[1] * MM))
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, A4[0]); ax.set_ylim(0, A4[1]); ax.axis("off")
    for p in paths:
        p = np.asarray(p, float)
        assert p[:, 0].min() >= -0.5 and p[:, 0].max() <= AREA + 0.5 and p[:, 1].min() >= -0.5 and p[:, 1].max() <= AREA + 0.5, (code, p.min(0), p.max(0))
        ax.plot(X0 + p[:, 0], Y0 + p[:, 1], **GUIDE)
    for cx, cy in ((X0, Y0), (X0 + AREA, Y0), (X0 + AREA, Y0 + AREA), (X0, Y0 + AREA)):   # corner crosses
        ax.plot([cx - 5, cx + 5], [cy, cy], color="k", lw=0.8); ax.plot([cx, cx], [cy - 5, cy + 5], color="k", lw=0.8)
    ax.text(X0, 282, f"re:VIVE drawing sheet {code}  ·  {title}", fontsize=13, weight="bold", va="top")
    ax.text(X0, 274, desc, fontsize=9, va="top", color="#444")
    ax.text(X0, 266, f'Record with label:  "{code} {title.split()[0].lower()} <your name>"   ·   trace at your normal pace, '
            "in any order and direction you like", fontsize=8, va="top", color="#444")
    ax.text(X0, 60, "Corner crosses = 180 mm apart. Tape the sheet so the drawing area is on the calibrated board.\n"
            "Afterwards, photograph the sheet (all 4 crosses visible) and save it as sheet.jpg in the session folder.",
            fontsize=7.5, va="top", color="#666")
    return code, title, fig


def main():
    os.makedirs(OUT, exist_ok=True)
    pdf_path = os.path.join(OUT, "drawing_sheets.pdf")
    with PdfPages(pdf_path) as pdf:
        for fn in SHEETS:
            code, title, fig = page(fn)
            pdf.savefig(fig)
            fig.savefig(os.path.join(OUT, f"{code}.png"), dpi=60)
            plt.close(fig)
            print(f"  {code}  {title}")
    print("wrote", pdf_path, "(print at 100% / actual size)")


if __name__ == "__main__":
    main()
