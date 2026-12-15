"""
re:VIVE robot cell, rendered in Blender (headless).

A UR10e (the arm in the lab; --robot UR5e for the smaller one) built from the same Denavit-Hartenberg
parameters the web app uses, a blue marker on its
flange, and the room example drawing (app/public/samples/room, model file). The arm follows the
robot CSV row by row: joints from a numerical inverse kinematics on the same flange targets as
Bo/app/src/lib/ur/plan.ts (UR10e: board at 500, -200 mm; UR5e: 300, -100 mm; pen 150 mm), times from the same rule as
Bo/app/src/lib/timeline.ts. The ink grows along each stroke as the pen passes.

Run:
  /Applications/Blender.app/Contents/MacOS/Blender -b -P Bo/blender/robot_cell.py -- [--preview] [--csv FILE] [--seconds 24] [--check] [--robot UR10e|UR5e]

The video is sped up to fit about --seconds (the room takes 446 s of robot time); the speed-up is
printed and burnt into nothing, so say it wherever the video is shown.

Writes to Bo/app/public/media/:
  robot-draws.mp4     the arm drawing the example (H.264, loopable)
  robot-poster.webp   first frame of the video
  robot-check.webp    with --check only: the finished drawing as one still, to check framing
"""

import csv
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(HERE, "..", "app")
ARGS = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []


def arg(name, default):
    return ARGS[ARGS.index(name) + 1] if name in ARGS else default


CSV = arg("--csv", os.path.join(APP, "public", "samples", "room", "model_robot.csv"))
OUT = os.path.join(APP, "public", "media")
PREVIEW = "--preview" in ARGS
CHECK = "--check" in ARGS
TARGET_S = float(arg("--seconds", "24"))

# --- identity -------------------------------------------------------------------------------
COBALT = (0x19 / 255, 0x2A / 255, 0x9C / 255)
NEON = (0xDF / 255, 0xFF / 255, 0x3C / 255)
GRAPHITE = (0x1C / 255, 0x1C / 255, 0x22 / 255)
ALU = (0.86, 0.87, 0.9)

# --- the arm, standard DH (Universal Robots), same numbers as Bo/app/src/lib/ur/models.ts -----
# SH, EL: offsets of the upper arm and forearm along the shared joint 2/3/4 axis (for the shapes).
# R: how much thicker the housings are than the UR5e's.
ROBOTS = {
    "UR10e": dict(D=[0.1807, 0, 0, 0.17415, 0.11985, 0.11655], A=[0, -0.6127, -0.57155, 0, 0, 0], SH=0.176, EL=0.039, R=1.3, BOARD=[0.5, -0.2, 0.0]),
    "UR5e": dict(D=[0.1625, 0, 0, 0.1333, 0.0997, 0.0996], A=[0, -0.425, -0.3922, 0, 0, 0], SH=0.138, EL=0.007, R=1.0, BOARD=[0.3, -0.1, 0.0]),
}
ROBOT = arg("--robot", "UR10e")
_R = ROBOTS[ROBOT]
D, A, RS = _R["D"], _R["A"], _R["R"]
ALPHA = [math.pi / 2, 0, 0, math.pi / 2, -math.pi / 2, 0]
HOME = np.array([math.pi, -math.pi / 2, math.pi / 2, -math.pi / 2, -math.pi / 2, 0.0])
BOARD = np.array(_R["BOARD"])
TOOL = 0.15
FPS = 24


def dh(theta, d, a, alpha):
    ct, st, ca, sa = math.cos(theta), math.sin(theta), math.cos(alpha), math.sin(alpha)
    return np.array([[ct, -st * ca, st * sa, a * ct], [st, ct * ca, -ct * sa, a * st], [0, sa, ca, d], [0, 0, 0, 1]])


def frames(q):
    T = np.eye(4)
    out = [T.copy()]
    for j in range(6):
        T = T @ dh(q[j], D[j], A[j], ALPHA[j])
        out.append(T.copy())
    return out


def target(row):
    tip = BOARD + np.array([row["x"], row["y"], row["z"]]) / 1000.0
    z = np.array([row["nx"], row["ny"], row["nz"]])
    z /= np.linalg.norm(z)
    ref = np.array([1.0, 0, 0])
    x = ref - ref.dot(z) * z
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    T = np.eye(4)
    T[:3, 0], T[:3, 1], T[:3, 2], T[:3, 3] = x, y, z, tip - z * TOOL
    return T


def err(q, T):
    F = frames(q)[-1]
    dp = T[:3, 3] - F[:3, 3]
    R = T[:3, :3] @ F[:3, :3].T
    w = 0.5 * np.array([R[2, 1] - R[1, 2], R[0, 2] - R[2, 0], R[1, 0] - R[0, 1]])
    return np.concatenate([dp, w])


def ik(T, q0):
    q = q0.copy()
    for _ in range(200):
        e = err(q, T)
        if np.linalg.norm(e) < 1e-7:
            break
        J = np.zeros((6, 6))
        h = 1e-6
        for j in range(6):
            dq = q.copy()
            dq[j] += h
            J[:, j] = -(err(dq, T) - e) / h
        lam = 1e-4
        q = q + J.T @ np.linalg.solve(J @ J.T + lam * np.eye(6), e)
    return q, float(np.linalg.norm(err(q, T)))


# --- the robot file and its clock (same rule as timeline.ts) --------------------------------
rows = []
with open(CSV, newline="") as f:
    for r in csv.DictReader(f):
        rows.append(
            {
                "stroke": int(r["stroke"]),
                "kind": r["kind"],
                "x": float(r["x"]),
                "y": float(r["y"]),
                "z": float(r["z"]),
                "nx": float(r["nx"]),
                "ny": float(r["ny"]),
                "nz": float(r["nz"]),
                "speed": float(r["speed_mm_s"]),
                "t": float(r["t_s"]) if r["t_s"] else None,
            }
        )

clock = [0.0]
for a, b in zip(rows, rows[1:]):
    drawing = a["kind"] == "draw" and b["kind"] == "draw" and a["stroke"] == b["stroke"]
    if drawing and a["t"] is not None and b["t"] is not None and b["t"] > a["t"]:
        dt = b["t"] - a["t"]
    else:
        dt = math.dist((a["x"], a["y"], a["z"]), (b["x"], b["y"], b["z"])) / b["speed"]
    clock.append(clock[-1] + dt)
duration = clock[-1]
SPEEDUP = max(1.5, duration / TARGET_S)  # video plays the drawing this many times faster than the robot file
frame_of = [1 + round(t / SPEEDUP * FPS) for t in clock]
last_frame = frame_of[-1] + FPS  # hold one second on the finished drawing

q = HOME.copy()
joints = []
worst = 0.0
for r in rows:
    q, e = ik(target(r), q)
    worst = max(worst, e)
    joints.append(q.copy())
print(f"{ROBOT}  rows {len(rows)}  duration {duration:.2f} s  speed-up {SPEEDUP:.1f}x  frames {last_frame}  worst IK error {worst:.2e}")

# --- scene ----------------------------------------------------------------------------------
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.fps = FPS
scene.frame_start = 1
scene.frame_end = last_frame


def mat(name, rgb, rough=0.45, metal=0.0, emit=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    bsdf = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    bsdf.inputs["Base Color"].default_value = (*rgb, 1)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if emit:
        bsdf.inputs["Emission Color"].default_value = (*rgb, 1)
        bsdf.inputs["Emission Strength"].default_value = emit
    return m


M_ALU = mat("aluminium", ALU, 0.35, 0.2)
M_CAP = mat("cobalt cap", COBALT, 0.4)
M_DARK = mat("graphite", GRAPHITE, 0.6)
M_PAPER = mat("paper", (0.97, 0.97, 0.96), 0.85)
M_TABLE = mat("table", GRAPHITE, 0.8)
M_INK = mat("marker ink", COBALT, 0.5)
M_WHITE = mat("marker body", (0.96, 0.96, 0.97), 0.3)
M_NEON = mat("neon", NEON, 0.4, emit=0.4)


def cylinder(name, r, h, m, parent=None, verts=48, scale=True):
    if scale:  # arm housings get thicker with the arm; the marker does not
        r = r * RS
    bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=h, vertices=verts)
    o = bpy.context.object
    o.name = name
    o.data.materials.append(m)
    bpy.ops.object.shade_smooth()
    if parent:
        o.parent = parent
    return o


def empty(name, parent=None):
    o = bpy.data.objects.new(name, None)
    scene.collection.objects.link(o)
    o.parent = parent
    return o


def along(o, a, b):
    """Place a z-aligned unit object between local points a and b (in its parent's frame)."""
    a, b = Vector(a), Vector(b)
    d = b - a
    o.location = (a + b) / 2
    o.rotation_mode = "QUATERNION"
    o.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(d.normalized())
    o.scale.z = d.length / o.dimensions.z if o.dimensions.z else 1


# Link empties, one per DH frame; their matrices are keyed per frame from the joints.
links = [empty(f"link{j}") for j in range(7)]

# Base (frame 0): fixed to the table.
b = cylinder("base", 0.075, 0.09, M_ALU, links[0])
b.location = (0, 0, 0.045)
cylinder("base ring", 0.077, 0.012, M_CAP, links[0]).location = (0, 0, 0.09)

# Shoulder: housing along z1 (horizontal), at frame 1 origin, spanning offset 0 .. 0.138
SH, EL = _R["SH"], _R["EL"]  # upper arm and forearm offsets along the shared joint 2/3/4 axis
h = cylinder("shoulder", 0.062, 0.15, M_ALU, links[1])
along(h, (0, 0, -0.02), (0, 0, SH + 0.05))
cylinder("shoulder cap", 0.063, 0.012, M_CAP, links[1]).location = (0, 0, SH + 0.06)
# Pan housing (joint 1, vertical) sits on the base under frame 1.
p = cylinder("pan", 0.064, 0.11, M_ALU, links[0])
p.location = (0, 0, D[0] - 0.02)

# Upper arm: from frame 1 origin to frame 2 origin, offset along z (frames 1 and 2 share z).
ua = cylinder("upper arm", 0.045, 1, M_ALU, links[2])
along(ua, (-A[1], 0, SH), (0, 0, SH))  # frame 2's origin is at the arm's far end; x2 points back along it
el = cylinder("elbow", 0.05, 0.16, M_ALU, links[2])
along(el, (0, 0, EL - 0.03), (0, 0, SH + 0.04))
cylinder("elbow cap", 0.051, 0.012, M_CAP, links[2]).location = (0, 0, SH + 0.045)

# Forearm: frame 2 origin to frame 3 origin at offset EL.
fa = cylinder("forearm", 0.036, 1, M_ALU, links[3])
along(fa, (-A[2], 0, EL), (0, 0, EL))
w1 = cylinder("wrist 1", 0.042, 0.15, M_ALU, links[3])
along(w1, (0, 0, EL - 0.03), (0, 0, D[3] + 0.04))
cylinder("wrist 1 cap", 0.043, 0.012, M_CAP, links[3]).location = (0, 0, EL - 0.035)

# Wrist 2 (axis z4), wrist 3 (axis z5), flange (frame 6).
w2 = cylinder("wrist 2", 0.042, 0.13, M_ALU, links[4])
along(w2, (0, 0, -0.04), (0, 0, D[4] + 0.03))
cylinder("wrist 2 cap", 0.043, 0.012, M_CAP, links[4]).location = (0, 0, D[4] + 0.035)
w3 = cylinder("wrist 3", 0.04, 0.07, M_ALU, links[5])
along(w3, (0, 0, -0.01), (0, 0, D[5] - 0.005))
cylinder("flange", 0.032, 0.01, M_DARK, links[6]).location = (0, 0, 0.0)

# Marker on the flange: holder, white body, cobalt grip and tip, along flange z, tip at TOOL.
holder = cylinder("holder", 0.022, 0.04, M_DARK, links[6], scale=False)
holder.location = (0, 0, 0.02)
body = cylinder("marker body", 0.0095, 0.09, M_WHITE, links[6], scale=False)
body.location = (0, 0, 0.04 + 0.045)
band = cylinder("marker band", 0.0098, 0.012, M_CAP, links[6], scale=False)
band.location = (0, 0, 0.12)
bpy.ops.mesh.primitive_cone_add(radius1=0.0095, radius2=0.0025, depth=0.02, vertices=32)
cone = bpy.context.object
cone.name = "marker tip"
cone.data.materials.append(M_INK)
cone.parent = links[6]
cone.location = (0, 0, TOOL - 0.01)
bpy.ops.object.shade_smooth()

# Table, paper (A4 portrait around the drawing), backdrop.
bpy.ops.mesh.primitive_plane_add(size=6)
table = bpy.context.object
table.name = "table"
table.location = (0.2, 0, -0.0015)
table.data.materials.append(M_TABLE)

xs = [r["x"] for r in rows if r["kind"] == "draw"]
ys = [r["y"] for r in rows if r["kind"] == "draw"]
cx, cy = (min(xs) + max(xs)) / 2000, (min(ys) + max(ys)) / 2000
bpy.ops.mesh.primitive_plane_add(size=1)
paper = bpy.context.object
paper.name = "paper A4"
paper.scale = (0.297, 0.21, 1)  # A4 landscape, like the example drawings
paper.location = (BOARD[0] + cx, BOARD[1] + cy, -0.0005)
paper.data.materials.append(M_PAPER)

# Ink: one curve per stroke; bevel_factor_end follows the pen.
strokes = {}
for k, r in enumerate(rows):
    if r["kind"] == "draw":
        strokes.setdefault(r["stroke"], []).append(k)
for s, idx in strokes.items():
    cu = bpy.data.curves.new(f"ink{s}", "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = 0.0011
    cu.bevel_resolution = 2
    cu.use_fill_caps = True
    sp = cu.splines.new("POLY")
    sp.points.add(len(idx) - 1)
    lengths = [0.0]
    for n, k in enumerate(idx):
        r = rows[k]
        sp.points[n].co = (BOARD[0] + r["x"] / 1000, BOARD[1] + r["y"] / 1000, 0.0006, 1)
        if n:
            p0 = rows[idx[n - 1]]
            lengths.append(lengths[-1] + math.dist((p0["x"], p0["y"]), (r["x"], r["y"])))
    o = bpy.data.objects.new(f"ink stroke {s:02d}", cu)
    o.data.materials.append(M_INK)
    scene.collection.objects.link(o)
    total = lengths[-1] or 1
    cu.bevel_factor_mapping_end = "SPLINE"
    cu.bevel_factor_end = 0
    cu.keyframe_insert("bevel_factor_end", frame=frame_of[idx[0]])
    seen = set()
    for n, k in enumerate(idx):
        fr = frame_of[k]
        if fr in seen:
            continue
        seen.add(fr)
        cu.bevel_factor_end = lengths[n] / total
        cu.keyframe_insert("bevel_factor_end", frame=fr)
    cu.bevel_factor_end = 1
    cu.keyframe_insert("bevel_factor_end", frame=frame_of[idx[-1]] + 1)

# Joint keyframes: link matrices from FK; one key per distinct video frame.
for L in links:
    L.rotation_mode = "QUATERNION"
seen = set()
for k, q in enumerate(joints):
    fr = frame_of[k]
    if fr in seen and k != len(joints) - 1:
        continue
    seen.add(fr)
    for L, F in zip(links, frames(q)):
        L.matrix_world = Matrix(F.tolist())
        L.keyframe_insert("location", frame=fr)
        L.keyframe_insert("rotation_quaternion", frame=fr)
for o in list(links) + [o for o in scene.objects if o.name.startswith("ink")]:
    data = o.data if o.name.startswith("ink") else o
    ad = data.animation_data
    if not ad or not ad.action:
        continue
    for fc in getattr(ad.action, "fcurves", []):
        for kp in fc.keyframe_points:
            kp.interpolation = "LINEAR"

# Light and world: soft studio, cobalt backdrop.
world = bpy.data.worlds.new("world")
scene.world = world
world.use_nodes = True
bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
bg.inputs["Color"].default_value = (*COBALT, 1)
bg.inputs["Strength"].default_value = 0.25

for name, loc, energy, size in [("key", (1.6, -1.4, 2.2), 160, 2.0), ("fill", (-1.4, -1.2, 1.4), 45, 3.0), ("rim", (-0.6, 1.6, 1.8), 90, 1.5)]:
    ld = bpy.data.lights.new(name, "AREA")
    ld.energy = energy
    ld.size = size
    lo = bpy.data.objects.new(name, ld)
    scene.collection.objects.link(lo)
    lo.location = loc
    lo.rotation_euler = (Vector((0.25, -0.05, 0.1)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()

# Backdrop sweep in cobalt so the table edge never shows.
bpy.ops.mesh.primitive_plane_add(size=12)
wall = bpy.context.object
wall.name = "backdrop"
wall.location = (-1.6, 0, 3)
wall.rotation_euler = (0, math.pi / 2, 0)
wall.data.materials.append(mat("backdrop", COBALT, 0.9))

# Camera on a slow orbit around the cell.
pivot = empty("camera pivot")
CS = 1.0 if ROBOT == "UR5e" else 1.35  # camera distance for the bigger arm
pivot.location = (0.22, -0.05, 0.22) if ROBOT == "UR5e" else (0.34, -0.1, 0.36)
cam_data = bpy.data.cameras.new("camera")
cam_data.lens = 33
cam = bpy.data.objects.new("camera", cam_data)
scene.collection.objects.link(cam)
cam.parent = pivot
cam.location = (1.02 * CS, -1.1 * CS, 0.62 * CS)
cam.rotation_euler = (Vector((0, 0, -0.02)) - cam.location).to_track_quat("-Z", "Y").to_euler()
scene.camera = cam
pivot.rotation_euler = (0, 0, math.radians(-14))
pivot.keyframe_insert("rotation_euler", frame=1)
pivot.rotation_euler = (0, 0, math.radians(18))
pivot.keyframe_insert("rotation_euler", frame=last_frame)

# --- render settings --------------------------------------------------------------------------
engines = [i.identifier for i in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items]
scene.render.engine = next(e for e in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT") if e in engines)
try:
    scene.eevee.taa_render_samples = 16 if PREVIEW else 64
except AttributeError:
    pass
vts = [i.identifier for i in scene.view_settings.bl_rna.properties["view_transform"].enum_items]
scene.view_settings.view_transform = "AgX" if "AgX" in vts else "Standard"
scene.view_settings.exposure = -0.3
os.makedirs(OUT, exist_ok=True)


def still(path, frame, w, h):
    scene.frame_set(frame)
    scene.render.resolution_x, scene.render.resolution_y = w, h
    scene.render.resolution_percentage = 50 if PREVIEW else 100
    s = scene.render.image_settings
    if hasattr(s, "media_type"):
        s.media_type = "IMAGE"
    s.file_format = "WEBP"
    s.quality = 88
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print("wrote", path)


if CHECK:
    still(os.path.join(OUT, "robot-check.webp"), frame_of[-1], 1280, 720)
    sys.exit(0)
still(os.path.join(OUT, "robot-poster.webp"), 1, 1280, 720)

scene.render.resolution_x, scene.render.resolution_y = 1280, 720
scene.render.resolution_percentage = 50 if PREVIEW else 100
s = scene.render.image_settings
if hasattr(s, "media_type"):
    s.media_type = "VIDEO"
s.file_format = "FFMPEG"
scene.render.ffmpeg.format = "MPEG4"
scene.render.ffmpeg.codec = "H264"
scene.render.ffmpeg.constant_rate_factor = "MEDIUM"
scene.render.ffmpeg.audio_codec = "NONE"
if PREVIEW:
    scene.frame_end = min(last_frame, 48)
scene.render.filepath = os.path.join(OUT, "robot-draws.mp4")
bpy.ops.render.render(animation=True)
print("wrote robot-draws.mp4")
