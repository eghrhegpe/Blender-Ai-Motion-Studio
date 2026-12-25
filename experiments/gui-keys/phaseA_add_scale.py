"""第 1 段（真键鼠）：建 6 边圆柱并缩到 0.045，收到 END_A 就存盘交接。"""
import bpy, json, os

bpy.ops.wm.read_factory_settings(use_empty=True)
DONE = "/tmp/gk/endA"


def watch():
    if os.path.exists(DONE):
        o = [x for x in bpy.data.objects if x.type == "MESH"][0]
        row = {"verts": len(o.data.vertices), "faces": len(o.data.polygons),
               "dims": [round(d, 6) for d in o.dimensions],
               "scale": [round(x, 5) for x in o.scale]}
        json.dump(row, open("/tmp/gk/phaseA.json", "w"))
        print("PHASE_A", row, flush=True)
        bpy.ops.wm.save_as_mainfile(filepath="/tmp/gk/phaseA.blend")
        bpy.ops.wm.quit_blender()
        return None
    return 0.5


bpy.app.timers.register(watch, first_interval=1.0)
bpy.app.timers.register(lambda: bpy.ops.wm.quit_blender(), first_interval=120.0)
