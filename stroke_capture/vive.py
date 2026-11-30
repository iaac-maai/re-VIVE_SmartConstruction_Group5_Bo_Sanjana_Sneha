"""Live HTC Vive pose source (OpenVR, Background mode).

Background mode reads poses and buttons without the SteamVR compositor, so it
works even when SteamVR shows error 461 (e.g. inside Parallels).
All positions are returned in millimetres in the SteamVR standing frame.
"""
import math
import time

BUTTON_BITS = {"system": 0, "menu": 1, "grip": 2, "trackpad": 32, "trigger": 33}


def mat_to_quat(R):
    """3x3 rotation (row-major nested lists) -> quaternion [w, x, y, z]."""
    tr = R[0][0] + R[1][1] + R[2][2]
    if tr > 0:
        s = math.sqrt(tr + 1.0) * 2
        w, x = 0.25 * s, (R[2][1] - R[1][2]) / s
        y, z = (R[0][2] - R[2][0]) / s, (R[1][0] - R[0][1]) / s
    elif R[0][0] > R[1][1] and R[0][0] > R[2][2]:
        s = math.sqrt(1.0 + R[0][0] - R[1][1] - R[2][2]) * 2
        w, x = (R[2][1] - R[1][2]) / s, 0.25 * s
        y, z = (R[0][1] + R[1][0]) / s, (R[0][2] + R[2][0]) / s
    elif R[1][1] > R[2][2]:
        s = math.sqrt(1.0 + R[1][1] - R[0][0] - R[2][2]) * 2
        w, x = (R[0][2] - R[2][0]) / s, (R[0][1] + R[1][0]) / s
        y, z = 0.25 * s, (R[1][2] + R[2][1]) / s
    else:
        s = math.sqrt(1.0 + R[2][2] - R[0][0] - R[1][1]) * 2
        w, x = (R[1][0] - R[0][1]) / s, (R[0][2] + R[2][0]) / s
        y, z = (R[1][2] + R[2][1]) / s, 0.25 * s
    return [round(v, 6) for v in (w, x, y, z)]


def quat_to_mat(q):
    w, x, y, z = q
    return [[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
            [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
            [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]]


def resolve_tip(arg, path="tip.json"):
    """--tip given -> use it; else tip.json from calibrate_tip.py; else 0 with a warning."""
    import json
    import os
    if arg is not None:
        return [float(v) for v in arg]
    if os.path.exists(path):
        d = json.load(open(path))
        print(f"Using tip offset {d['tip_offset_mm']} mm from {path} (pivot RMS {d.get('rms_mm')} mm)")
        return d["tip_offset_mm"]
    print("WARNING: no tip.json and no --tip: recording the tracker origin, NOT the pen tip. "
          "Run calibrate_tip.py first.")
    return [0.0, 0.0, 0.0]


class ViveSource:
    """Reads one tracker (or controller) and returns the pen-tip pose.

    tip_offset_mm: tip position in the tracker's own frame. Leave at 0,0,0 if
    the tracker origin is already calibrated to the tip.
    """

    def __init__(self, device=None, tip_offset_mm=(0.0, 0.0, 0.0)):
        import openvr  # imported here so offline tools run without SteamVR
        self.ov = openvr
        self.vr = openvr.init(openvr.VRApplication_Background)
        self.tip = [float(v) for v in tip_offset_mm]
        self.device = self._find_device() if device is None else int(device)
        self.serial = self._prop_str(openvr.Prop_SerialNumber_String)

    def _find_device(self):
        ov = self.ov
        found = {}
        for i in range(ov.k_unMaxTrackedDeviceCount):
            found.setdefault(self.vr.getTrackedDeviceClass(i), []).append(i)
        for cls in (ov.TrackedDeviceClass_GenericTracker, ov.TrackedDeviceClass_Controller):
            if found.get(cls):
                return found[cls][0]
        raise RuntimeError("No tracker or controller found. Is it on and tracked in SteamVR?")

    def _prop_str(self, prop):
        try:
            return self.vr.getStringTrackedDeviceProperty(self.device, prop)
        except Exception:
            return ""

    def read(self):
        """Returns dict: p (tip, mm), q (wxyz), valid, btn."""
        ov = self.ov
        poses = self.vr.getDeviceToAbsoluteTrackingPose(
            ov.TrackingUniverseStanding, 0, ov.k_unMaxTrackedDeviceCount)
        pose = poses[self.device]
        m = pose.mDeviceToAbsoluteTracking
        R = [[m[r][c] for c in range(3)] for r in range(3)]
        o = [m[r][3] * 1000.0 for r in range(3)]
        p = [o[r] + sum(R[r][c] * self.tip[c] for c in range(3)) for r in range(3)]
        btn = {k: False for k in BUTTON_BITS}
        try:
            ok, st = self.vr.getControllerState(self.device)
            if ok:
                for k, bit in BUTTON_BITS.items():
                    btn[k] = bool(st.ulButtonPressed & (1 << bit))
                btn["trigger"] = btn["trigger"] or st.rAxis[1].x > 0.2
        except Exception:
            pass
        valid = bool(pose.bPoseIsValid) and pose.eTrackingResult == ov.TrackingResult_Running_OK
        return {"p": [round(v, 3) for v in p], "q": mat_to_quat(R), "valid": valid, "btn": btn,
                "o": [round(v, 3) for v in o]}

    def average(self, seconds=0.5, hz=90):
        """Average tip and tracker-origin position over a short window.
        Returns (tip, n_samples, tracker_origin)."""
        pts, org = [], []
        end = time.perf_counter() + seconds
        while time.perf_counter() < end:
            s = self.read()
            if s["valid"]:
                pts.append(s["p"])
                org.append(s["o"])
            time.sleep(1.0 / hz)
        if not pts:
            raise RuntimeError("Tracker not tracked during the measurement.")
        mean = lambda a: [sum(c) / len(a) for c in zip(*a)]
        return mean(pts), len(pts), mean(org)

    def close(self):
        self.ov.shutdown()
