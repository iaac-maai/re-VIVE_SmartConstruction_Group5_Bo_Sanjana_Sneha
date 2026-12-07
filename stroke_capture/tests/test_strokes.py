"""Run: python -m pytest tests   (from stroke_capture/)  or  python tests/test_strokes.py"""
import json
import math
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from board import Board  # noqa: E402
from process import read_raw  # noqa: E402
from simulate import generate  # noqa: E402
from strokes import Params, detect_strokes, to_export  # noqa: E402


def run_sim():
    d = generate(tempfile.mkdtemp())
    header, samples = read_raw(os.path.join(d, "raw.jsonl"))
    board = Board.load(os.path.join(d, "board.json"))
    local = [dict(s, p=board.to_local(s["p"])) for s in samples]
    truth = json.load(open(os.path.join(d, "truth.json")))
    return board, local, truth


def test_board_fit():
    board, _, _ = run_sim()
    assert board.rms_mm < 1.0
    assert abs(board.size_mm[0] - 400) < 3 and abs(board.size_mm[1] - 300) < 3


def test_detects_three_strokes_with_entry_exit():
    _, local, truth = run_sim()
    strokes, rejected = detect_strokes(local, Params())
    assert len(strokes) == 3, [s["stats"] for s in strokes]
    assert rejected >= 1  # the accidental tap
    for s, tr in zip(strokes, truth):
        assert math.dist(s["entry"]["p"][:2], tr["entry"]) < 3.0, (s["entry"], tr)
        assert math.dist(s["exit"]["p"][:2], tr["exit"]) < 3.0, (s["exit"], tr)
        assert s["exit"]["t"] > s["entry"]["t"]
        assert all(abs(x["depth"]) < 5 for x in s["samples"])
    assert strokes[2]["stats"]["min_depth_mm"] < -0.3   # the pressed wave stroke


def test_long_gap_splits_stroke():
    _, local, _ = run_sim()
    strokes, _ = detect_strokes(local, Params(max_gap=0.02))
    assert len(strokes) == 4   # 40 ms dropout splits the arc


def test_export_layout_matches_app():
    _, local, _ = run_sim()
    strokes, _ = detect_strokes(local, Params())
    ex = to_export(strokes, {}, Params())
    assert ex["columns"] == ["stroke_id", "point_index", "x", "y", "z"]
    assert ex["shape"][0] == len(ex["data"]) == sum(len(s["points_mm"]) for s in strokes)
    assert all("points_mm" in s and "layer" in s for s in ex["strokes"])
    json.dumps(ex)


def test_tensor_roundtrip_matches_notebook():
    """strokes.pt -> Docs/tensor_to_json.ipynb logic -> same shape/dtype/data as strokes.json."""
    try:
        import torch
    except ImportError:
        print("skip: torch not installed")
        return
    from process import write_tensor
    _, local, _ = run_sim()
    strokes, _ = detect_strokes(local, Params())
    ex = to_export(strokes, {}, Params())
    path = os.path.join(tempfile.mkdtemp(), "strokes.pt")
    write_tensor(ex, path)
    t = torch.load(path, map_location="cpu", weights_only=True)      # as in the notebook
    nb = {"shape": list(t.shape), "dtype": str(t.dtype), "data": t.detach().cpu().tolist()}
    assert nb["shape"] == ex["shape"] and nb["dtype"] == ex["dtype"]
    back = torch.tensor(ex["data"], dtype=torch.float32)            # JSON -> tensor (app.py way)
    assert torch.equal(back, t)
    json.dumps(nb, allow_nan=False)


def test_pivot_calibration_recovers_offset():
    import numpy as np
    from calibrate_tip import solve_pivot
    from vive import mat_to_quat, quat_to_mat
    rng = np.random.default_rng(0)
    d_true = np.array([12.0, -35.0, 148.0])
    c_true = np.array([300.0, -1750.0, -1900.0])
    P, Rs = [], []
    for _ in range(600):
        ax = rng.normal(size=3); ax /= np.linalg.norm(ax)
        ang = np.radians(rng.uniform(0, 40))
        K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]])
        R = np.eye(3) + np.sin(ang) * K + (1 - np.cos(ang)) * K @ K
        R = np.array(quat_to_mat(mat_to_quat(R.tolist())))   # through the same quat path as recording
        P.append(c_true - R @ d_true + rng.normal(0, 0.4, 3))
        Rs.append(R)
    d, c, rms, _ = solve_pivot(np.array(P), np.array(Rs))
    assert np.linalg.norm(d - d_true) < 1.0, d
    assert np.linalg.norm(c - c_true) < 1.0 and rms < 1.0


def test_read_raw_skips_partial_line():
    from process import read_raw
    path = os.path.join(tempfile.mkdtemp(), "raw.jsonl")
    with open(path, "w") as f:
        f.write('{"type": "header"}\n{"t": 0.0, "p": [0, 0, 0]}\n{"t": 0.01, "p": [0,')
    header, samples = read_raw(path)
    assert header and len(samples) == 1


def test_board_side_from_tracker_overrides_wrong_above_point():
    import numpy as np
    corners = [[0, 0, 0], [200, 0, 0], [200, 150, 0], [0, 150, 0]]
    tracker = [[c[0], c[1], 135.0] for c in corners]       # tracker body above the board
    wrong_above = [100, 75, -50]                            # 'held off' point on the wrong side
    b = Board.from_points(corners, wrong_above, tracker)
    assert b.to_local([100, 75, 30])[2] > 0                 # air side is +z
    assert np.allclose(np.cross(b.x, b.y), b.n)             # right-handed
    f = b.flipped()
    assert f.to_local([100, 75, 30])[2] < 0 and np.allclose(np.cross(f.x, f.y), f.n)


def test_touches_outside_board_are_ignored():
    def sweep(x0, x1, y, t0):
        return [{"t": t0 + i / 90, "p": [x0 + (x1 - x0) * i / 89, y, 0.0 if 10 <= i < 80 else 20.0],
                 "valid": True} for i in range(90)]
    samples = sweep(20, 180, 50, 0.0) + sweep(20, 180, -300, 2.0)   # 2nd is far off the board
    extent = [0, 200, 0, 150]
    strokes, _ = detect_strokes(samples, Params(), extent=extent)
    assert len(strokes) == 1
    strokes, _ = detect_strokes(samples, Params(board_margin=-1), extent=extent)
    assert len(strokes) == 2


def test_relevel_recovers_drifting_board():
    """Board sinks 25 mm and tilts ~1 degree during the session (tracking drift): without the
    repair, hovering counts as drawing; with it, every line is found with ~0 depth."""
    from relevel import apply, relevel_dz
    samples, t, n = [], 0.0, 30

    def surface(t, x):
        return -25.0 * t / (n * 2.0) + 0.02 * x
    for k in range(n):
        y = 10 + 4 * k
        for i in range(120):                       # draw left -> right (1.33 s)
            x = 10 + 170 * i / 119
            samples.append({"t": t, "p": [x, y, surface(t, x)], "valid": True}); t += 1 / 90
        for i in range(60):                        # lift 25 mm and fly back (0.67 s)
            x = 180 - 170 * i / 59
            samples.append({"t": t, "p": [x, y + 2, surface(t, x) + 25 * math.sin(math.pi * i / 59) ** 0.3],
                            "valid": True}); t += 1 / 90
    extent = [0, 200, 0, 150]
    bad, _ = detect_strokes(samples, Params(), extent=extent)
    rl = relevel_dz(samples, extent)
    good, _ = detect_strokes(apply(samples, rl), Params(), extent=extent)
    assert len(bad) != n
    assert len(good) == n, len(good)
    assert abs(rl["tilt"][0] - 0.02) < 0.01
    assert all(abs(x["depth"]) < 3 for s in good for x in s["samples"])


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
