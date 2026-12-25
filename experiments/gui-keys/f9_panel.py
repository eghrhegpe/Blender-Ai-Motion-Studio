import bpy, json
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=1.0, depth=2.0)
ob = bpy.context.view_layer.objects.active
W = bpy.context.window_manager.windows[0]
area = [a for a in W.screen.areas if a.type == "VIEW_3D"][0]
CX, CY = area.x + area.width // 2, area.y + area.height // 2

def press(t, ch=""):
    if ch:
        W.event_simulate(type=t, value="PRESS", unicode=ch, x=CX, y=CY)
    else:
        W.event_simulate(type=t, value="PRESS", x=CX, y=CY)
    W.event_simulate(type=t, value="RELEASE", x=CX, y=CY)

def t_esc(): press("ESC"); return None
def t_f9(): press("F9"); print("F9"); return None
def t_tab(): press("TAB"); print("TAB"); return None
def t_six(): press("SIX", "6"); print("SIX"); return None
def t_ret(): press("RET"); print("RET"); return None
def t_dump():
    out = {"verts": len(ob.data.vertices), "dims": [round(d, 4) for d in ob.dimensions]}
    json.dump(out, open("/tmp/gui_probe/f9b.json", "w"))
    print("DUMP", out)
    bpy.ops.wm.quit_blender(); return None

for fn, t in ((t_esc, 3.0), (t_f9, 4.5), (t_tab, 5.5), (t_six, 6.5), (t_ret, 7.5), (t_dump, 9.0)):
    bpy.app.timers.register(fn, first_interval=t)
