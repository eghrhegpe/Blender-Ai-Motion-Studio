"""真实键鼠驱动的空白场景 + 定时落盘。

脚本只建空场景、到点把场景里的网格对象导出成 JSON；
键鼠动作全部由外部（verify_hex_cup_gui.sh 里的 xdotool）打进真实窗口。

环境变量：
  GUI_DUMP_OUT  结果路径，默认 /tmp/gui_probe/gui_dump.json
  GUI_DUMP_AT   落盘时刻（秒），默认 26
"""
import bpy, json, os

OUT = os.environ.get("GUI_DUMP_OUT", "/tmp/gui_probe/gui_dump.json")
AT = float(os.environ.get("GUI_DUMP_AT", "26"))

bpy.ops.wm.read_factory_settings(use_empty=True)


def dump():
    obs = [o for o in bpy.data.objects if o.type == "MESH"]
    out = {
        "objects": [o.name for o in bpy.data.objects],
        "verts": [len(o.data.vertices) for o in obs],
        "faces": [len(o.data.polygons) for o in obs],
        "dims": [[round(d, 5) for d in o.dimensions] for o in obs],
    }
    with open(OUT, "w") as f:
        json.dump(out, f)
    print("DUMP", out, flush=True)
    bpy.ops.wm.quit_blender()
    return None


bpy.app.timers.register(dump, first_interval=AT)