import bpy, json
bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=1.0, depth=2.0)
ob = bpy.context.view_layer.objects.active
ob.name = "笔筒"
W = bpy.context.window_manager.windows[0]
area = [a for a in W.screen.areas if a.type == "VIEW_3D"][0]
CX, CY = area.x + area.width // 2, area.y + area.height // 2
DIG = {".": "PERIOD", "0": "ZERO", "1": "ONE", "2": "TWO", "3": "THREE", "4": "FOUR",
       "5": "FIVE", "6": "SIX", "7": "SEVEN", "8": "EIGHT", "9": "NINE"}

def press(t, ch=""):
    if ch:
        W.event_simulate(type=t, value="PRESS", unicode=ch, x=CX, y=CY)
    else:
        W.event_simulate(type=t, value="PRESS", x=CX, y=CY)
    W.event_simulate(type=t, value="RELEASE", x=CX, y=CY)

def t_esc(): press("ESC"); print("ESC"); return None
def t_s(): press("S"); print("S"); return None
def t_num():
    for ch in "0.045":
        press(DIG[ch], ch)
    print("NUM"); return None
def t_ret(): press("RET"); print("RET"); return None
def t_dump():
    out = {"scale": list(ob.scale), "dims": list(ob.dimensions)}
    json.dump(out, open("/tmp/gui_probe/s3.json", "w"))
    print("DUMP", out)
    bpy.ops.wm.quit_blender(); return None

for fn, t in ((t_esc, 4.0), (t_s, 5.5), (t_num, 6.5), (t_ret, 8.0), (t_dump, 9.5)):
    bpy.app.timers.register(fn, first_interval=t)
