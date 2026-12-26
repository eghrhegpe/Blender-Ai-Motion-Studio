"""观测器校准：同一时刻分别读 Mesh 与 Edit BMesh，并打印区域坐标。"""
import bpy, bmesh, json, os, glob

LOG, seen = [], []
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_cube_add(size=2.0, location=(0, 0, 0))
ob = bpy.context.view_layer.objects.active

W = bpy.context.window_manager.windows[0]
area = [a for a in W.screen.areas if a.type == "VIEW_3D"][0]
region = [r for r in area.regions if r.type == "WINDOW"][0]
print("GEOM", json.dumps({"win": [W.width, W.height],
                          "area": [area.x, area.y, area.width, area.height],
                          "region": [region.x, region.y, region.width, region.height],
                          "area_plus_region": [area.x + region.x, area.y + region.y]}), flush=True)


def read_both(tag):
    mesh_view = {"mode": ob.mode, "verts": len(ob.data.vertices), "faces": len(ob.data.polygons),
                 "sel_f": sum(1 for p in ob.data.polygons if p.select)}
    if ob.mode == "EDIT":
        bm = bmesh.from_edit_mesh(ob.data)
        bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table()
        edit_view = {"verts": len(bm.verts), "edges": len(bm.edges), "faces": len(bm.faces),
                     "sel_v": sum(1 for v in bm.verts if v.select),
                     "sel_e": sum(1 for e in bm.edges if e.select),
                     "sel_f": sum(1 for f in bm.faces if f.select),
                     "select_mode": tuple(bpy.context.tool_settings.mesh_select_mode)}
    else:
        edit_view = None
    row = {"tag": tag, "mesh": mesh_view, "edit": edit_view}
    LOG.append(row)
    print("OBS", json.dumps(row, ensure_ascii=False), flush=True)


def watch():
    for f in sorted(glob.glob("/tmp/gk/pho/*")):
        name = os.path.basename(f)
        if name in seen:
            continue
        seen.append(name)
        if name == "END":
            json.dump(LOG, open("/tmp/gk/observer.json", "w"), ensure_ascii=False, indent=1)
            print("SAVED", len(LOG), flush=True)
            bpy.ops.wm.quit_blender()
            return None
        read_both(name)
    return 0.4


bpy.app.timers.register(watch, first_interval=1.0)
bpy.app.timers.register(lambda: bpy.ops.wm.quit_blender(), first_interval=180.0)