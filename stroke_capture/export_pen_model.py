"""Export the HTC Vive pen (tracker + holder + marker) from end-efector.3dm to web/pen_model.json
for the website's technical-style pen.  Needs: pip install rhino3dm
    python export_pen_model.py "../HRC-HTCVIVE-PORTABLE/rinho/end-efector.3dm" web/pen_model.json
Frame: tip at origin, +z from the tip towards the tracker (mm)."""
import json, sys
from collections import defaultdict, deque
import rhino3dm as r
SRC, OUT = sys.argv[1], sys.argv[2]
IDS = {"c3999a4c-495e-4355-b304-79d040f96b33": "tracker",
       "187fb2b3-ffd3-4283-b37e-bda737676f5a": "holder",
       "c602c774-bb7e-4e27-8b88-b7839aa3fc26": "marker"}
m = r.File3dm.Read(SRC)
meshes = {}
for o in m.Objects:
    n = IDS.get(str(o.Attributes.Id))
    if not n: continue
    g = o.Geometry
    ms = [g] if isinstance(g, r.Mesh) else [f.GetMesh(r.MeshType.Any) for f in g.Faces]
    meshes[n] = ms
tipz = -151.1
parts = []
for name in ("tracker", "holder", "marker"):
    key, pos, tris = {}, [], []
    def vid(p):
        k = (round(p.X, 2), round(p.Y, 2), round(p.Z - tipz, 2))
        if k not in key: key[k] = len(pos); pos.append(k)
        return key[k]
    for mm in meshes[name]:
        V = mm.Vertices
        for i in range(len(mm.Faces)):
            f = mm.Faces[i]
            ids = [vid(V[j]) for j in f[:4]]
            for t in ([ids[0], ids[1], ids[2]], [ids[0], ids[2], ids[3]] if ids[2] != ids[3] else None):
                if t and len(set(t)) == 3: tris.append(t)
    # consistent winding: BFS over manifold edges
    emap = defaultdict(list)
    for ti, t in enumerate(tris):
        for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])): emap[(min(a, b), max(a, b))].append(ti)
    seen, flips = [False] * len(tris), 0
    for s0 in range(len(tris)):
        if seen[s0]: continue
        seen[s0] = True; q = deque([s0])
        while q:
            ti = q.popleft(); t = tris[ti]
            for a, b in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
                nb = emap[(min(a, b), max(a, b))]
                if len(nb) != 2: continue
                o = nb[0] if nb[1] == ti else nb[1]
                if seen[o]: continue
                u = tris[o]
                same = any((u[i], u[(i + 1) % 3]) == (a, b) for i in range(3))   # same direction -> inconsistent
                if same: tris[o] = [u[0], u[2], u[1]]; flips += 1
                seen[o] = True; q.append(o)
    cnt = defaultdict(int)
    for k, v in emap.items(): cnt[len(v)] += 1
    print(name, "verts", len(pos), "tris", len(tris), "flipped", flips, "edge-valence", dict(cnt))
    parts.append({"name": name, "pos": [c for p in pos for c in p], "idx": [i for t in tris for i in t]})
json.dump({"source": "rinho/end-efector.3dm", "units": "mm", "frame": "tip at origin, +z towards tracker",
           "length_mm": round(39.4 - tipz, 1), "parts": parts}, open(OUT, "w"), separators=(",", ":"))
import os; print("size", os.path.getsize(OUT))
