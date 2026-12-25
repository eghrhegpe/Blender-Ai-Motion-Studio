"""模拟 LEFTMOUSE 能不能选中物体：两个方块，点屏幕中心那个。"""
import bpy, json
bpy.ops.wm.read_factory_settings(use_empty=True)
W = bpy.context.window_manager.windows[0]
area = [a for a in W.screen.areas if a.type == "VIEW_3D"][0]
CX, CY = area.x + area.width // 2, area.y + area.height // 2

bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0)); A = bpy.context.view_layer.objects.active; A.name = "A"
bpy.ops.mesh.primitive_cube_add(size=1.0, location=(3, 0, 0)); B = bpy.context.view_layer.objects.active; B.name = "B"
bpy.ops.object.select_all(action="DESELECT")
bpy.context.view_layer.objects.active = B

def key(t):
    W.event_simulate(type=t, value="PRESS", x=CX, y=CY)
    W.event_simulate(type=t, value="RELEASE", x=CX, y=CY)

def click(x, y):
    W.event_simulate(type="MOUSEMOVE", value="NOTHING", x=x, y=y)
    W.event_simulate(type="LEFTMOUSE", value="PRESS", x=x, y=y)
    W.event_simulate(type="LEFTMOUSE", value="RELEASE", x=x, y=y)

def a_esc(): key("ESC"); return None
def a_click(): click(CX, CY); print("CLICKED", CX, CY, flush=True); return None
def a_dump():
    out = {"active": (bpy.context.view_layer.objects.active.name if bpy.context.view_layer.objects.active else None),
           "selected": sorted(o.name for o in bpy.context.selected_objects)}
    json.dump(out, open("/tmp/gk/mouse.json", "w")); print("DUMP", out, flush=True)
    bpy.ops.wm.quit_blender(); return None

for fn, t in ((a_esc, 4.0), (a_click, 6.5), (a_dump, 9.0)):
    bpy.app.timers.register(fn, first_interval=t)
