"""对比真机 GUI 结果与引擎产物。"""
import bpy, json
from mathutils import Vector

def load(path):
    bpy.ops.wm.open_mainfile(filepath=path)
    objs = [o for o in bpy.data.objects if o.type == "MESH"]
    ob = max(objs, key=lambda o: len(o.data.vertices))
    mw = ob.matrix_world
    vs = [mw @ v.co for v in ob.data.vertices]
    return {"name": ob.name, "verts": len(ob.data.vertices), "faces": len(ob.data.polygons),
            "dims": [round(d, 6) for d in ob.dimensions],
            "coords": vs}

gui = load("/tmp/gk2/final.blend")
eng = load("/home/user/worktrees/baams-master/build/hex-cup/output/hex-cup/model.blend")

def nn_dist(A, B):
    import math
    worst = 0.0
    for a in A:
        d = min((a - b).length for b in B)
        worst = max(worst, d)
    return worst

out = {"gui": {k: gui[k] for k in ("name", "verts", "faces", "dims")},
       "engine": {k: eng[k] for k in ("name", "verts", "faces", "dims")},
       "same_counts": [gui["verts"] == eng["verts"], gui["faces"] == eng["faces"]]}
if gui["verts"] and eng["verts"]:
    d = max(nn_dist(gui["coords"], eng["coords"]), nn_dist(eng["coords"], gui["coords"]))
    out["hausdorff_approx_m"] = d            # 不四舍五入，避免把 0.4 µm 说成 0
    out["hausdorff_reported_m"] = round(d, 6)
json.dump(out, open("/tmp/gk2/compare.json", "w"), ensure_ascii=False, indent=1)
print("CMP", json.dumps({k: v for k, v in out.items()}, ensure_ascii=False))
