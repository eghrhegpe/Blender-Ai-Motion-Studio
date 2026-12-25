"""2x2 对照的第 3 格：GUI 新建（模拟 F3 搜索）+ F9 用 event_simulate。"""
import bpy, json
bpy.ops.wm.read_factory_settings(use_empty=True)
W = bpy.context.window_manager.windows[0]
area = [a for a in W.screen.areas if a.type == "VIEW_3D"][0]
CX, CY = area.x + area.width // 2, area.y + area.height // 2
FIELD = (CX + 220, CY + 56)
K = {" ": "SPACE"}

def key(t, ch="", **mods):
    kw = dict(x=CX, y=CY); kw.update(mods)
    if ch:
        W.event_simulate(type=t, value="PRESS", unicode=ch, **kw)
    else:
        W.event_simulate(type=t, value="PRESS", **kw)
    W.event_simulate(type=t, value="RELEASE", **kw)

def click(x, y):
    W.event_simulate(type="MOUSEMOVE", value="NOTHING", x=x, y=y)
    W.event_simulate(type="LEFTMOUSE", value="PRESS", x=x, y=y)
    W.event_simulate(type="LEFTMOUSE", value="RELEASE", x=x, y=y)

def typ(s):
    for ch in s:
        key(K.get(ch, ch.upper()), ch)

def a_esc(): key("ESC"); return None
def a_f3(): key("F3"); return None
def a_name(): typ("Add Cylinder"); return None
def a_ret(): key("RET"); print("after RET objects", [o.name for o in bpy.data.objects], flush=True); return None
def a_f9(): key("F9"); print("F9 sent", flush=True); return None
def a_click(): click(*FIELD); return None
def a_six(): key("SIX", "6"); return None
def a_ret2(): key("RET"); return None
def a_dump():
    obs = [o for o in bpy.data.objects if o.type == "MESH"]
    out = {"objects": [o.name for o in bpy.data.objects],
           "verts": [len(o.data.vertices) for o in obs],
           "dims": [[round(d, 5) for d in o.dimensions] for o in obs]}
    json.dump(out, open("/tmp/gk/cell3.json", "w")); print("DUMP", out, flush=True)
    bpy.ops.wm.quit_blender(); return None

for fn, t in ((a_esc, 4.0), (a_f3, 5.5), (a_name, 7.0), (a_ret, 9.0), (a_f9, 11.5),
              (a_click, 12.5), (a_six, 13.5), (a_ret2, 14.5), (a_dump, 16.5)):
    bpy.app.timers.register(fn, first_interval=t)
