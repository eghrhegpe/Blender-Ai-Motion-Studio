"""反例留存：用 bpy.ops 在定时器里建圆柱，F9 不会弹出“调整上一步操作”。

说明上一轮“F9 打不开面板”的误判来源：对象不是从 UI 建的，没有 redo 上下文。
键鼠仍由 xdotool 打进真实窗口。"""
import bpy, json, time
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=1.0, depth=2.0)
ob = bpy.context.view_layer.objects.active
W = bpy.context.window_manager.windows[0]
area = [a for a in W.screen.areas if a.type == "VIEW_3D"][0]
CX, CY = area.x + area.width // 2, area.y + area.height // 2
open("/tmp/gk/pixel.txt", "w").write(f"{CX} {CY}")

def stage1():
    print("READY_F9", CX, CY, flush=True)
    return None

def stage2():   # 这里之前 xdotool 已经打过 F9 + 6 + Enter
    out = {"verts": len(ob.data.vertices), "dims": [round(d, 4) for d in ob.dimensions]}
    json.dump(out, open("/tmp/gk/f9_real.json", "w"))
    print("DUMP", out, flush=True)
    bpy.ops.wm.quit_blender()
    return None

bpy.app.timers.register(stage1, first_interval=4.0)
bpy.app.timers.register(stage2, first_interval=14.0)
