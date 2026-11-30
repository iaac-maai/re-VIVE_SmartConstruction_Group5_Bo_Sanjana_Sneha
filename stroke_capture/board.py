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
    def __init__(self, origin, xaxis, yaxis, normal, rms_mm=0.0, size_mm=None, touched=None):
        self.o = np.asarray(origin, float)
        self.x = np.asarray(xaxis, float)
        self.y = np.asarray(yaxis, float)
        self.n = np.asarray(normal, float)
        self.rms_mm = rms_mm
        self.size_mm = size_mm
        self.touched = touched or []

    @classmethod
    def from_points(cls, corners, above_point):
        """corners: >=3 touched points (first = origin, second = +x direction).
        above_point: a point held off the board on the pen side, to orient +z."""
        if len(corners) < 3:
            raise ValueError("Need at least 3 touched points")
        c, n, rms = fit_plane(corners)
        if np.dot(np.asarray(above_point, float) - c, n) < 0:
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
        b.touched = [list(map(float, p)) for p in corners]
        return b

    def to_local(self, p):
        d = np.asarray(p, float) - self.o
        return [float(d @ self.x), float(d @ self.y), float(d @ self.n)]

    def to_dict(self):
        return {"schema": "revive-board/1", "units": "mm", "frame": "steamvr_standing",
                "origin": self.o.tolist(), "xaxis": self.x.tolist(), "yaxis": self.y.tolist(),
                "normal": self.n.tolist(), "plane_fit_rms_mm": round(self.rms_mm, 3),
                "size_mm": self.size_mm, "touched_points": self.touched}

    def save(self, path):
        with open(path, "w") as f:
            json.dump(self.to_dict(), f, indent=2)

    @classmethod
    def load(cls, path):
        d = json.load(open(path))
        return cls(d["origin"], d["xaxis"], d["yaxis"], d["normal"],
                   d.get("plane_fit_rms_mm", 0.0), d.get("size_mm"), d.get("touched_points"))
