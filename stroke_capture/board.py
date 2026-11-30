"""Board (drawing surface) frame: fitted from touched points.

Local board frame, in mm:
  origin = corner 1 (projected onto the plane)
  +x     = towards corner 2
  +z     = normal pointing out of the board, towards the pen side
  z      = signed distance from the board ("depth"; negative = pressed in)
"""
import json
import numpy as np


def fit_plane(points):
    P = np.asarray(points, float)
    c = P.mean(axis=0)
    _, s, vt = np.linalg.svd(P - c)
    n = vt[2] / np.linalg.norm(vt[2])
    rms = float(np.sqrt(np.mean(((P - c) @ n) ** 2)))
    return c, n, rms


class Board:
    def __init__(self, origin, xaxis, yaxis, normal, rms_mm=0.0, size_mm=None, touched=None,
                 extent=None):
        self.o = np.asarray(origin, float)
        self.x = np.asarray(xaxis, float)
        self.y = np.asarray(yaxis, float)
        self.n = np.asarray(normal, float)
        self.rms_mm = rms_mm
        self.size_mm = size_mm
        self.touched = touched or []
        self.extent = extent  # [xmin, xmax, ymin, ymax] of touched points, board mm

    @classmethod
    def from_points(cls, corners, above_point=None, tracker_points=None):
        """corners: >=3 touched tip points (first = origin, second = +x direction).
        tracker_points: tracker-origin positions at those touches. The tracker body is
          always on the drawing (air) side, so this orients +z reliably.
        above_point: tip held off the board on the drawing side (fallback / cross-check)."""
        if len(corners) < 3:
            raise ValueError("Need at least 3 touched points")
        c, n, rms = fit_plane(corners)
        votes = {}
        if tracker_points is not None:
            h = float(np.mean([np.dot(np.asarray(p, float) - c, n) for p in tracker_points]))
            if abs(h) > 20:   # tracker clearly off the plane -> tip offset is set
                votes["tracker"] = 1 if h > 0 else -1
        if above_point is not None:
            h = float(np.dot(np.asarray(above_point, float) - c, n))
            if abs(h) > 10:
                votes["above"] = 1 if h > 0 else -1
        if not votes:
            raise ValueError("Cannot tell which side of the board is up: no tip offset and the "
                             "'above' point was not clearly off the board.")
        if len(set(votes.values())) > 1:
            print("WARNING: the 'hold the pen off the board' point is on the other side from the "
                  "tracker. Trusting the tracker side.")
        if votes.get("tracker", votes.get("above")) < 0:
            n = -n
        proj = lambda p: np.asarray(p, float) - np.dot(np.asarray(p, float) - c, n) * n
        o = proj(corners[0])
        x = proj(corners[1]) - o
        x /= np.linalg.norm(x)
        y = np.cross(n, x)
        b = cls(o, x, y, n, rms)
        loc = np.array([b.to_local(p) for p in corners])
        b.size_mm = [round(float(loc[:, 0].max() - loc[:, 0].min()), 1),
                     round(float(loc[:, 1].max() - loc[:, 1].min()), 1)]
        b.extent = [round(float(v), 1) for v in (loc[:, 0].min(), loc[:, 0].max(),
                                                 loc[:, 1].min(), loc[:, 1].max())]
        b.touched = [list(map(float, p)) for p in corners]
        return b

    def flipped(self):
        """Same board seen from the other side (fixes a board.json with +z into the board)."""
        b = Board(self.o, -self.x, self.y, -self.n, self.rms_mm, self.size_mm, self.touched)
        if self.touched:
            loc = np.array([b.to_local(p) for p in self.touched])
            b.extent = [round(float(v), 1) for v in (loc[:, 0].min(), loc[:, 0].max(),
                                                     loc[:, 1].min(), loc[:, 1].max())]
        return b

    def to_local(self, p):
        d = np.asarray(p, float) - self.o
        return [float(d @ self.x), float(d @ self.y), float(d @ self.n)]

    def to_dict(self):
        return {"schema": "revive-board/1", "units": "mm", "frame": "steamvr_standing",
                "origin": self.o.tolist(), "xaxis": self.x.tolist(), "yaxis": self.y.tolist(),
                "normal": self.n.tolist(), "plane_fit_rms_mm": round(self.rms_mm, 3),
                "size_mm": self.size_mm, "extent_mm": self.extent, "touched_points": self.touched}

    def save(self, path):
        with open(path, "w") as f:
            json.dump(self.to_dict(), f, indent=2)

    @classmethod
    def load(cls, path):
        d = json.load(open(path))
        return cls.from_dict(d)

    @classmethod
    def from_dict(cls, d):
        b = cls(d["origin"], d["xaxis"], d["yaxis"], d["normal"], d.get("plane_fit_rms_mm", 0.0),
                d.get("size_mm"), d.get("touched_points"), d.get("extent_mm"))
        if b.extent is None and b.touched:
            loc = np.array([b.to_local(p) for p in b.touched])
            b.extent = [round(float(v), 1) for v in (loc[:, 0].min(), loc[:, 0].max(),
                                                     loc[:, 1].min(), loc[:, 1].max())]
        return b
