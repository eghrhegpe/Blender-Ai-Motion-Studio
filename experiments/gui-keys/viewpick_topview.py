"""顶视图下点击选面是否有效：逐步读 Edit BMesh，并给每一步回执。"""
import bpy, bmesh, json, os, glob

LOG, seen = [], []
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=1.0, depth=2.0)
ob = bpy.context.view_layer.objects.active
ob.scale = (0.045, 0.045, 0.045)
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
ob.location.z = 0.045


def state(tag):
    if ob.mode == "EDIT":
        bm = bmesh.from_edit_mesh(ob.data)
        row = {"tag": tag, "mode": "EDIT", "v": len(bm.verts), "f": len(bm.faces),
               "sel_v": sum(v.select for v in bm.verts), "sel_f": sum(f.select for f in bm.faces),
               "mode_sel": list(bpy.context.tool_settings.mesh_select_mode)}
    else:
        me = ob.data
        row = {"tag": tag, "mode": "OBJECT", "v": len(me.vertices), "f": len(me.polygons),
               "sel_f": sum(p.select for p in me.polygons)}
    LOG.append(row); print("V", json.dumps(row, ensure_ascii=False), flush=True)


def watch():
    for f in sorted(glob.glob("/tmp/gk/ph3/*")):
        n = os.path.basename(f)
        if n in seen: continue
        seen.append(n)
        if n == "END":
            json.dump(LOG, open("/tmp/gk/viewpick.json", "w"), ensure_ascii=False, indent=1)
            print("SAVED", flush=True); bpy.ops.wm.quit_blender(); return None
        state(n)
        open("/tmp/gk/ack3/" + n, "w").write("1")
    return 0.2


bpy.app.timers.register(watch, first_interval=0.8)
bpy.app.timers.register(lambda: bpy.ops.wm.quit_blender(), first_interval=120.0)
