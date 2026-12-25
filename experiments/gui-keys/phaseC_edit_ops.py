"""第 3 段（真键鼠）：从 phaseB.blend 继续，选顶面 → 内插 → 抬 6° → 挤出 → 倒角。"""
import bpy, json, os, glob

LOG, seen = [], []
bpy.ops.wm.open_mainfile(filepath="/tmp/gk/phaseB.blend")


def snap(tag):
    o = [x for x in bpy.data.objects if x.type == "MESH"][0]
    me = o.data
    row = {"tag": tag, "verts": len(me.vertices), "faces": len(me.polygons),
           "sel_v": sum(1 for v in me.vertices if v.select),
           "sel_f": sum(1 for p in me.polygons if p.select),
           "dims": [round(d, 6) for d in o.dimensions],
           "loc": [round(x, 5) for x in o.location],
           "scale": [round(x, 5) for x in o.scale], "mode": bpy.context.mode}
    LOG.append(row); print("SNAP", json.dumps(row, ensure_ascii=False), flush=True)


def watch():
    for f in sorted(glob.glob("/tmp/gk/phc/*")):
        name = os.path.basename(f)
        if name in seen: continue
        seen.append(name)
        if name == "END":
            bpy.ops.wm.save_as_mainfile(filepath="/tmp/gk/phaseC.blend")
            json.dump(LOG, open("/tmp/gk/phaseC.json", "w"), ensure_ascii=False, indent=1)
            print("SAVED", len(LOG), flush=True)
            bpy.ops.wm.quit_blender(); return None
        snap(name)
    return 0.4


bpy.app.timers.register(watch, first_interval=1.0)
bpy.app.timers.register(lambda: bpy.ops.wm.quit_blender(), first_interval=180.0)
