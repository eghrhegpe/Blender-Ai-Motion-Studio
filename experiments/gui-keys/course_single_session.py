"""hex-cup 全程真实键鼠；脚本只读观察。

观测规则（本轮修正）：编辑模式必须读 bmesh.from_edit_mesh(ob.data)，obj.data 在编辑模式下是陈旧副本。
坐标规则：VIEW_3D 的 WINDOW region.x/y 已是窗口坐标，不再叠加 area.x/y。
"""
import bpy, bmesh, json, os, glob

LOG, seen = [], []
bpy.ops.wm.read_factory_settings(use_empty=True)


def read_state(tag):
    obs = [o for o in bpy.data.objects if o.type == "MESH"]
    if not obs:
        LOG.append({"tag": tag, "objects": []}); print("OBS", tag, "no mesh", flush=True); return
    o = obs[0]
    row = {"tag": tag, "mode": o.mode,
           "dims": [round(d, 6) for d in o.dimensions],
           "loc": [round(x, 5) for x in o.location],
           "scale": [round(x, 5) for x in o.scale]}
    if o.mode == "EDIT":
        bm = bmesh.from_edit_mesh(o.data)
        bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table()
        row.update({"verts": len(bm.verts), "edges": len(bm.edges), "faces": len(bm.faces),
                    "sel_v": sum(1 for v in bm.verts if v.select),
                    "sel_e": sum(1 for e in bm.edges if e.select),
                    "sel_f": sum(1 for f in bm.faces if f.select),
                    "select_mode": list(bpy.context.tool_settings.mesh_select_mode),
                    "source": "bm"})
    else:
        me = o.data
        row.update({"verts": len(me.vertices), "edges": len(me.edges), "faces": len(me.polygons),
                    "sel_v": sum(1 for v in me.vertices if v.select),
                    "sel_e": sum(1 for e in me.edges if e.select),
                    "sel_f": sum(1 for p in me.polygons if p.select),
                    "select_mode": list(bpy.context.tool_settings.mesh_select_mode),
                    "source": "mesh"})
    LOG.append(row); print("OBS", json.dumps(row, ensure_ascii=False), flush=True)


def watch():
    for f in sorted(glob.glob("/tmp/gk/ph4/*")):
        name = os.path.basename(f)
        if name in seen:
            continue
        seen.append(name)
        if name == "END":
            o = [x for x in bpy.data.objects if x.type == "MESH"][0]
            o.select_set(True)
            bpy.context.view_layer.objects.active = o
            bpy.ops.wm.save_as_mainfile(filepath="/tmp/gk/course_real2.blend")
            json.dump(LOG, open("/tmp/gk/course_real2.json", "w"), ensure_ascii=False, indent=1)
            print("SAVED", len(LOG), flush=True)
            bpy.ops.wm.quit_blender()
            return None
        read_state(name)
        open("/tmp/gk/ack4/" + name, "w").write("1")
    return 0.15


bpy.app.timers.register(watch, first_interval=1.0)
bpy.app.timers.register(lambda: (json.dump(LOG, open("/tmp/gk/course_real2.json", "w"), ensure_ascii=False, indent=1),
                                 print("TIMEOUT", flush=True), bpy.ops.wm.quit_blender()), first_interval=200.0)