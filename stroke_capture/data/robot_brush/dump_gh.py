#! python3
"""dump_gh.py - run in Rhino 8 (ScriptEditor > Run, or drag the file onto the viewport).

Opens each cad/<code>.gh with its cad/<code>.3dm, computes it, and writes export/<code>_dump.json:
every component's wiring, slider / panel values and the data it computed (planes, curves, numbers).
ai/robot_brush_depth.py rebuilds the robot targets (depth, speed) from that dump.

- The curves the definitions reference are read from the .3dm and internalised in the in-memory copy
  only: the open Rhino document is not touched and the .gh files are not saved.
- Without the Robots plug-in its components load as placeholders; the native Grasshopper parts that
  build the target planes and speeds still compute.
"""
import json
import os
import Grasshopper as GH

HERE = os.path.dirname(os.path.abspath(__file__))

def run(code):
    GH_FILE = os.path.join(HERE, "cad", code + ".gh")
    DM = os.path.join(HERE, "cad", code + ".3dm")
    OUT = os.path.join(HERE, "export", code + "_dump.json")
    io = GH.Kernel.GH_DocumentIO()
    io.Open(GH_FILE)
    doc = io.Document
    # The curves this definition references live in rb03_grid16x12.3dm, which is not the open
    # Rhino document: read them from the file and internalise them in this in-memory copy only.
    import Rhino
    f3 = Rhino.FileIO.File3dm.Read(DM)
    geo = {}
    for ob in f3.Objects:
        geo[str(ob.Id)] = ob.Geometry
    swapped = []
    for o in doc.Objects:
        if not hasattr(o, "PersistentData"):
            continue
        try:
            items = list(o.PersistentData.AllData(False))
        except Exception:
            continue
        refs = [g for g in items if getattr(g, "IsReferencedGeometry", False)]
        if not refs:
            continue
        new, miss = [], 0
        for g in refs:
            gg = geo.get(str(g.ReferenceID))
            if gg is None:
                miss += 1
                continue
            if isinstance(gg, Rhino.Geometry.Point):
                new.append(GH.Kernel.Types.GH_Point(gg.Location))
            elif isinstance(gg, Rhino.Geometry.Curve):
                new.append(GH.Kernel.Types.GH_Curve(gg))
            elif isinstance(gg, Rhino.Geometry.Brep):
                new.append(GH.Kernel.Types.GH_Brep(gg))
        if new:
            o.PersistentData.Clear()
            for g in new:
                o.PersistentData.Append(g)
            o.ExpireSolution(False)
        swapped.append({"guid": str(o.InstanceGuid), "name": o.Name, "refs": [str(g.ReferenceID) for g in refs],
                        "found": len(new), "missing": miss})
    doc.Enabled = True
    doc.NewSolution(True)

    groups = {}
    for g in doc.Objects:
        if isinstance(g, GH.Kernel.Special.GH_Group):
            for gid in g.ObjectIDs:
                groups.setdefault(str(gid), []).append(g.NickName)


    def owner(p):
        try:
            a = p.Attributes.GetTopLevel.DocObject
            return {"name": a.Name, "nick": a.NickName, "guid": str(a.InstanceGuid)}
        except Exception:
            return None


    def val(g):
        v = getattr(g, "Value", g)
        t = type(v).__name__
        try:
            if t == "Plane":
                return {"o": [v.OriginX, v.OriginY, v.OriginZ], "x": [v.XAxis.X, v.XAxis.Y, v.XAxis.Z],
                        "z": [v.ZAxis.X, v.ZAxis.Y, v.ZAxis.Z]}
            if t in ("Point3d", "Vector3d"):
                return [v.X, v.Y, v.Z]
            if t in ("Double", "Int32", "Boolean", "String", "float", "int", "bool", "str"):
                return v
            if hasattr(v, "PointAtStart") and hasattr(v, "GetLength"):
                n = 24
                d = v.Domain
                pts = [v.PointAt(d.T0 + (d.T1 - d.T0) * i / (n - 1)) for i in range(n)]
                return {"curve": [[p.X, p.Y, p.Z] for p in pts], "len": v.GetLength()}
        except Exception as e:
            return "ERR %s" % e
        return str(v)[:80]


    def tree(p, limit=4000):
        out, k = [], 0
        for i in range(p.VolatileData.PathCount):
            path = p.VolatileData.Paths[i]
            br = p.VolatileData.get_Branch(path)
            items = []
            for g in br:
                if k >= limit:
                    break
                items.append(val(g))
                k += 1
            out.append({"path": str(path), "items": items})
        return out


    objs = []
    for o in doc.Objects:
        rec = {"guid": str(o.InstanceGuid), "name": o.Name, "nick": o.NickName, "type": type(o).__name__,
               "groups": groups.get(str(o.InstanceGuid), []),
               "pivot": [o.Attributes.Pivot.X, o.Attributes.Pivot.Y]}
        if hasattr(o, "Params"):
            rec["inputs"], rec["outputs"] = [], []
            for p in o.Params.Input:
                rec["inputs"].append({"nick": p.NickName, "n": p.VolatileDataCount,
                                      "sources": [owner(s) for s in p.Sources]})
            for p in o.Params.Output:
                d = {"nick": p.NickName, "n": p.VolatileDataCount,
                     "recipients": [owner(r) for r in p.Recipients]}
                if 0 < p.VolatileDataCount <= 4000:
                    d["data"] = tree(p)
                rec["outputs"].append(d)
        else:
            if hasattr(o, "Sources"):
                rec["sources"] = [owner(s) for s in o.Sources]
            if hasattr(o, "Recipients"):
                rec["recipients"] = [owner(r) for r in o.Recipients]
            if hasattr(o, "VolatileData") and 0 < o.VolatileDataCount <= 4000:
                rec["data"] = tree(o)
            if type(o).__name__ == "GH_NumberSlider":
                s = o.Slider
                rec["slider"] = {"value": float(s.Value), "min": float(s.Minimum), "max": float(s.Maximum)}
            if type(o).__name__ == "GH_Panel":
                rec["text"] = o.UserText[:2000]
            if type(o).__name__ == "GH_ValueList":
                try:
                    rec["selected"] = [i.Name for i in o.SelectedItems]
                except Exception:
                    pass
            if hasattr(o, "Code"):
                rec["code"] = o.Code[:6000]
        if hasattr(o, "Code") and "code" not in rec:
            rec["code"] = o.Code[:6000]
        objs.append(rec)

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"file": GH_FILE, "swapped": swapped, "objects": objs}, f)
    print("dump written: %s (%d objects)" % (OUT, len(objs)))


for code in ["rb01_test", "rb02_formal", "rb03_grid16x12"]:
    try:
        run(code)
    except Exception:
        import traceback
        open(os.path.join(HERE, "export", code + "_error.txt"), "w").write(traceback.format_exc())
