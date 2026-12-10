"""Tracing detail: short lines, coloured ink, crossings, uneven light (Bo's trace.py)."""

import numpy as np
from PIL import Image, ImageDraw

from revive_server import pipeline, trace

P, _, _ = pipeline.modules()
PPM = trace.PX_PER_MM


def sheet(w_mm, h_mm, lines, ink=(32, 32, 176), width_mm=0.5, paper=(255, 255, 255)):
    """Draw lines given in mm (x right, y DOWN from the top) on an RGB sheet in [0, 1]."""
    W, H = round(w_mm * PPM), round(h_mm * PPM)
    img = Image.new("RGB", (W, H), paper)
    d = ImageDraw.Draw(img)
    for (x0, y0), (x1, y1) in lines:
        d.line([(x0 * PPM, y0 * PPM), (x1 * PPM, y1 * PPM)], fill=ink, width=max(1, round(width_mm * PPM)))
    return np.asarray(img, np.float32) / 255.0


def trace_it(rgb, w_mm, h_mm):
    strokes, _ = trace.photo_to_strokes(rgb, w_mm, h_mm, P)
    return strokes


def length(s):
    p = np.asarray(s["pts"])[:, :2]
    return float(np.linalg.norm(np.diff(p, axis=0), axis=1).sum())


def test_short_hatching_is_kept():
    # ten 4 mm hatch lines: the team's default (10 mm minimum) drops every one of them
    lines = [((10 + 3 * k, 20), (13 + 3 * k, 16)) for k in range(10)]
    strokes = trace_it(sheet(60, 40, lines), 60, 40)
    assert len(strokes) == 10
    assert all(3.0 <= length(s) <= 6.0 for s in strokes)


def test_blue_ink_and_faint_ink_are_found():
    for ink in [(32, 32, 176), (40, 120, 230), (150, 150, 150)]:  # dark blue, light blue, pencil-grey
        strokes = trace_it(sheet(60, 40, [((10, 20), (50, 20))], ink=ink), 60, 40)
        assert len(strokes) == 1, ink
        assert abs(length(strokes[0]) - 40) < 2.0


def test_crossing_lines_stay_two_whole_strokes():
    strokes = trace_it(sheet(60, 60, [((10, 10), (50, 50)), ((10, 50), (50, 10))]), 60, 60)
    assert len(strokes) == 2
    assert all(abs(length(s) - 40 * 2**0.5) < 3.0 for s in strokes)


def test_sharp_corner_keeps_its_full_length():
    # a V: the corner must not be cut off or rounded away
    strokes = trace_it(sheet(60, 60, [((10, 50), (30, 10)), ((30, 10), (50, 50))]), 60, 60)
    total = sum(length(s) for s in strokes)
    assert abs(total - 2 * 44.7) < 4.0


def test_uneven_light_is_not_traced_as_ink():
    rgb = sheet(80, 60, [((10, 30), (70, 30))])
    shade = np.linspace(1.0, 0.55, rgb.shape[1], dtype=np.float32)[None, :, None]  # a shadow across the sheet
    strokes = trace_it(rgb * shade, 80, 60)
    assert len(strokes) == 1
    assert abs(length(strokes[0]) - 60) < 2.0


def test_blank_paper_has_no_strokes():
    assert trace_it(sheet(60, 40, []), 60, 40) == []


def test_coordinates_are_on_the_sheet_with_y_up():
    strokes = trace_it(sheet(60, 40, [((10, 5), (50, 5))]), 60, 40)  # a line 5 mm from the TOP
    p = np.asarray(strokes[0]["pts"])[:, :2]
    assert np.allclose(p[:, 1], 35, atol=0.6)  # y is measured up from the bottom edge, like the pipeline
    assert p[:, 0].min() < 11 and p[:, 0].max() > 49
