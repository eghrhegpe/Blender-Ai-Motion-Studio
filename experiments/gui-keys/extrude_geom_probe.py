"""编辑模式实时几何观察器 + 挤出对照实验探针。

观察规则（本轮修正）：编辑模式读 bmesh.from_edit_mesh(ob.data)；尺寸/包围盒/选区中心
全部用 bmesh 顶点乘 matrix_world 现算，不用 obj.dimensions（编辑模式下它是陈旧值）。
"""
import bpy, bmesh, json, os, glob
from mathutils import Vector

MARK = os.environ["MARK"]; ACK = os.environ["ACK"]; OUT = os.environ["OUT"]; SAVE_TO = os.environ.get("SAVE_TO", "")
LOG, seen = [], []
if os.environ.get("LOAD"):
    bpy.ops.wm.open_mainfile(filepath=os.environ["LOAD"])
else:
    bpy.ops.wm.read_factory_settings(use_empty=True)


def state(tag):
    obs = [o for o in bpy.data.objects if o.type == "MESH"]
    if not obs:
        return {"tag": tag, "objects": []}
    o = obs[0]; mw = o.matrix_world
    row = {"tag": tag, "mode": o.mode,
           "obj_dimensions": [round(d, 6) for d in o.dimensions],
           "loc": [round(x, 5) for x in o.location],
           "scale": [round(x, 5) for x in o.scale]}
    if o.mode == "EDIT":
        bm = bmesh.from_edit_mesh(o.data)
        bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table()
        nm = mw.to_3x3().inverted().transposed()
        wv = [mw @ v.co for v in bm.verts]
        lo = [round(min(p[i] for p in wv), 6) for i in range(3)]
        hi = [round(max(p[i] for p in wv), 6) for i in range(3)]
        sel = [mw @ v.co for v in bm.verts if v.select]
        sf = [f for f in bm.faces if f.select]
        row.update({
            "verts": len(bm.verts), "edges": len(bm.edges), "faces": len(bm.faces),
            "sel_v": len(sel), "sel_e": sum(1 for e in bm.edges if e.select), "sel_f": len(sf),
            "select_mode": list(bpy.context.tool_settings.mesh_select_mode),
            "bm_bbox": {"min": lo, "max": hi,
                        "size": [round(hi[i] - lo[i], 6) for i in range(3)]},
            "sel_center": ([round(sum(p[i] for p in sel) / len(sel), 6) for i in range(3)] if sel else None),
            # 非均匀缩放时法线走逆转置，不能直接用顶点的变换矩阵
            "sel_normals": [[round(c, 4) for c in (nm @ f.normal).normalized()] for f in sf[:8]],
            "source": "bm"})
    else:
        me = o.data
        row.update({"verts": len(me.vertices), "edges": len(me.edges), "faces": len(me.polygons),
                    "sel_f": sum(1 for p in me.polygons if p.select), "source": "mesh"})
    LOG.append(row); print("OBS " + json.dumps(row, ensure_ascii=False), flush=True)
    return row


def watch():
    for f in sorted(glob.glob(MARK + "/*")):
        n = os.path.basename(f)
        if n in seen:
            continue
        seen.append(n)
        if n == "END":
            json.dump(LOG, open(OUT, "w"), ensure_ascii=False, indent=1)
            if SAVE_TO:
                bpy.ops.wm.save_as_mainfile(filepath=SAVE_TO)
            print("DONE " + OUT, flush=True)
            bpy.ops.wm.quit_blender()
            return None
        state(n)
        open(ACK + "/ack-" + n, "w").write("1")
    return 0.12


bpy.app.timers.register(watch, first_interval=1.0)
bpy.app.timers.register(lambda: (json.dump(LOG, open(OUT, "w"), ensure_ascii=False, indent=1),
                                 print("TIMEOUT", flush=True), bpy.ops.wm.quit_blender()), first_interval=180.0)
