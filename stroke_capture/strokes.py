"""Automatic stroke detection from tip depth relative to the board.

A stroke starts when the tip comes closer than `d_on` to the board and ends
when it moves further than `d_off` (hysteresis, so jitter can't flicker a
stroke on/off). Entry/exit are interpolated where the tip crosses `d_on`.
Strokes are also split on tracking gaps longer than `max_gap`, and strokes
that are too short (length or duration) are discarded as noise.

Works streaming (feed one sample at a time, used live by record.py) or
offline (detect_strokes over a whole recording, used by process.py).
"""
import math
from dataclasses import dataclass, asdict


@dataclass
class Params:
    d_on: float = 2.0         # mm: contact when depth < d_on
    d_off: float = 5.0        # mm: lift-off when depth > d_off
    max_gap: float = 0.10     # s: tracking dropout longer than this ends the stroke
    min_length: float = 3.0   # mm
    min_duration: float = 0.08  # s
    button: str = ""          # optional: only record while this button is held ("trigger")
    simplify_tol: float = 0.5   # mm, RDP tolerance for points_mm
    board_margin: float = 15.0  # mm around the calibrated corners; touches outside are ignored (<0 = off)


def _lerp(a, b, f):
    return [a[i] + (b[i] - a[i]) * f for i in range(len(a))]


def _crossing(s0, s1, level):
    """Interpolate the point where depth passes `level` between two samples."""
    z0, z1 = s0["p"][2], s1["p"][2]
    f = 0.0 if z1 == z0 else min(1.0, max(0.0, (level - z0) / (z1 - z0)))
    return {"t": round(s0["t"] + (s1["t"] - s0["t"]) * f, 4),
            "p": [round(v, 3) for v in _lerp(s0["p"], s1["p"], f)]}


def rdp(points, tol):
    if len(points) < 3:
        return points
    a, b = points[0], points[-1]
    ab = [b[i] - a[i] for i in range(3)]
    L = math.sqrt(sum(v * v for v in ab)) or 1e-9
    best, idx = -1.0, 0
    for i in range(1, len(points) - 1):
        ap = [points[i][k] - a[k] for k in range(3)]
        cx = [ab[1] * ap[2] - ab[2] * ap[1], ab[2] * ap[0] - ab[0] * ap[2], ab[0] * ap[1] - ab[1] * ap[0]]
        d = math.sqrt(sum(v * v for v in cx)) / L
        if d > best:
            best, idx = d, i
    if best <= tol:
        return [a, b]
    return rdp(points[:idx + 1], tol)[:-1] + rdp(points[idx:], tol)


class StrokeDetector:
    """Feed samples {t, p:[x,y,depth] in board mm, q, valid, btn}."""

    def __init__(self, params=None, layer="EXISTING", extent=None):
        self.P = params or Params()
        self.layer = layer
        self.extent = extent if (extent and self.P.board_margin >= 0) else None
        self.next_id = 0
        self.prev = None          # last valid sample
        self.cur = None           # samples of the stroke in progress
        self.entry = None
        self.exit_cand = None     # (index, crossing) of last upward d_on crossing
        self.rejected = 0

    @property
    def in_stroke(self):
        return self.cur is not None

    def _inside(self, p):
        if self.extent is None:
            return True
        m = self.P.board_margin
        x0, x1, y0, y1 = self.extent
        return x0 - m <= p[0] <= x1 + m and y0 - m <= p[1] <= y1 + m

    def _gate(self, s):
        return not self.P.button or bool(s.get("btn", {}).get(self.P.button))

    def feed(self, s):
        """Returns a finished stroke dict, or None."""
        done = None
        if not s.get("valid", True):
            return None
        if self.cur is not None and s["t"] - self.prev["t"] > self.P.max_gap:
            done = self._finish(self.prev, gap=True)
            self.prev = None
        z = s["p"][2]
        prev = self.prev
        inside = self._inside(s["p"])
        if self.cur is None:
            if z < self.P.d_on and self._gate(s) and inside:
                if prev is not None and prev["p"][2] >= self.P.d_on:
                    self.entry = _crossing(prev, s, self.P.d_on)
                else:
                    self.entry = {"t": round(s["t"], 4), "p": [round(v, 3) for v in s["p"]]}
                self.cur = [s]
                self.exit_cand = None
        elif not inside:
            done = self._finish(prev)       # slid off the board: end at last sample on it
        else:
            self.cur.append(s)
            if prev["p"][2] < self.P.d_on <= z:
                self.exit_cand = (len(self.cur) - 1, _crossing(prev, s, self.P.d_on))
            elif z < self.P.d_on:
                self.exit_cand = None
            if z > self.P.d_off or not self._gate(s):
                done = self._finish(s)
        self.prev = s
        return done

    def flush(self):
        return self._finish(self.prev) if self.cur is not None else None

    def _finish(self, last, gap=False):
        samples, entry = self.cur, self.entry
        if self.exit_cand is not None:
            k, exit_ = self.exit_cand
            samples = samples[:k]          # drop the lift-off tail above d_on
        else:
            exit_ = {"t": round(last["t"], 4), "p": [round(v, 3) for v in last["p"]]}
        self.cur = self.entry = self.exit_cand = None
        stroke = self._build(samples, entry, exit_, gap)
        if stroke is None:
            self.rejected += 1
        return stroke

    def _build(self, samples, entry, exit_, gap):
        pts = [entry["p"]] + [s["p"] for s in samples] + [exit_["p"]]
        ts = [entry["t"]] + [s["t"] for s in samples] + [exit_["t"]]
        dur = ts[-1] - ts[0]
        # span (furthest point from entry) is robust to jitter; raw path length is not
        span = max(math.dist(p[:2], pts[0][:2]) for p in pts)
        if span < self.P.min_length or dur < self.P.min_duration:
            return None
        simple = rdp([[round(c, 3) for c in p] for p in pts], self.P.simplify_tol)
        length = sum(math.dist(simple[i][:2], simple[i + 1][:2]) for i in range(len(simple) - 1))
        out = []
        for i, s in enumerate(samples):
            a = samples[i - 1] if i else entry
            dt = s["t"] - a["t"]
            v = math.dist(s["p"][:2], a["p"][:2]) / dt if dt > 0 else 0.0
            out.append({"t": round(s["t"], 4), "p": [round(c, 3) for c in s["p"]],
                        "q": s.get("q"), "depth": round(s["p"][2], 3), "v": round(v, 1)})
        sid = self.next_id
        self.next_id += 1
        depths = [s["p"][2] for s in samples] or [0.0]
        return {
            "id": sid,
            "layer": self.layer,
            "entry": entry,
            "exit": exit_,
            "ended_by_tracking_gap": gap,
            "samples": out,
            "points_mm": simple,
            "stats": {"length_mm": round(length, 2), "duration_s": round(dur, 3),
                      "mean_speed_mm_s": round(length / dur, 1) if dur else 0.0,
                      "min_depth_mm": round(min(depths), 3), "n_samples": len(samples)},
        }


def detect_strokes(local_samples, params=None, layer="EXISTING", extent=None):
    det = StrokeDetector(params, layer, extent)
    strokes = []
    for s in local_samples:
        st = det.feed(s)
        if st:
            strokes.append(st)
    st = det.flush()
    if st:
        strokes.append(st)
    return strokes, det.rejected


def to_export(strokes, meta, params):
    """Same top-level layout as revive_mock/app.py export (columns + strokes)."""
    rows = [[float(s["id"]), float(j), *map(float, p)]
            for s in strokes for j, p in enumerate(s["points_mm"])]
    return {
        # shape/dtype/data/columns = same contract as Docs/tensor_to_json.ipynb
        # and revive_mock/app.py: torch.tensor(data, dtype=torch.float32)
        "dtype": "torch.float32",
        "schema": "revive-strokes/1",
        "units": "mm",
        "frame": "board (x,y on surface, z = depth out of board)",
        "session": meta,
        "detection": asdict(params),
        "columns": ["stroke_id", "point_index", "x", "y", "z"],
        "shape": [len(rows), 5],
        "data": rows,
        "strokes": strokes,
    }
