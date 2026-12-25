"""只做一件事：用模拟事件建圆柱，然后空等，由外部真键盘按 F9。"""
import bpy
bpy.ops.wm.read_factory_settings(use_empty=True)
W = bpy.context.window_manager.windows[0]
area = [a for a in W.screen.areas if a.type == "VIEW_3D"][0]
CX, CY = area.x + area.width // 2, area.y + area.height // 2

def key(t, ch=""):
    if ch:
        W.event_simulate(type=t, value="PRESS", unicode=ch, x=CX, y=CY)
    else:
        W.event_simulate(type=t, value="PRESS", x=CX, y=CY)
    W.event_simulate(type=t, value="RELEASE", x=CX, y=CY)

def typ(s):
    for ch in s:
        key({" ": "SPACE"}.get(ch, ch.upper()), ch)

for fn, t in ((lambda: key("ESC"), 4.0), (lambda: key("F3"), 5.5),
              (lambda: typ("Add Cylinder"), 7.0), (lambda: key("RET"), 9.0),
              (lambda: print("OBJ", [o.name for o in bpy.data.objects], flush=True), 10.5),
              (lambda: bpy.ops.wm.quit_blender(), 22.0)):
    bpy.app.timers.register(fn, first_interval=t)
