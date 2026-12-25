"""第 2 段（模拟事件）：从 phaseA.blend 继续跑 hex-cup 第 3-12 步。"""
import bpy, json
from bpy_extras.view3d_utils import (location_3d_to_region_2d, region_2d_to_origin_3d,
                                     region_2d_to_vector_3d)

LOG = []
bpy.ops.wm.open_mainfile(filepath="/tmp/gk/phaseA.blend")
W = bpy.context.window_manager.windows[0]
area = [a for a in W.screen.areas if a.type == "VIEW_3D"][0]
region = [r for r in area.regions if r.type == "WINDOW"][0]
rv3d = area.spaces.active.region_3d
CX = area.x + region.x + region.width // 2
CY = area.y + region.y + region.height // 2
K = {" ": "SPACE", ".": "PERIOD", "-": "MINUS", "0": "ZERO", "1": "ONE", "2": "TWO",
     "3": "THREE", "4": "FOUR", "5": "FIVE", "6": "SIX", "7": "SEVEN", "8": "EIGHT", "9": "NINE"}


def key(t, ch="", **mods):
    kw = dict(x=CX, y=CY); kw.update(mods)
    if ch:
        W.event_simulate(type=t, value="PRESS", unicode=ch, **kw)
    else:
        W.event_simulate(type=t, value="PRESS", **kw)
    W.event_simulate(type=t, value="RELEASE", **kw)


def typ(s):
    for ch in s:
        key(K.get(ch, ch.upper()), ch)


def click(x, y):
    W.event_simulate(type="MOUSEMOVE", value="NOTHING", x=x, y=y)
    W.event_simulate(type="LEFTMOUSE", value="PRESS", x=x, y=y)
    W.event_simulate(type="LEFTMOUSE", value="RELEASE", x=x, y=y)


def snap(tag):
    o = [x for x in bpy.data.objects if x.type == "MESH"][0]
    me = o.data
    row = {"tag": tag, "verts": len(me.vertices), "faces": len(me.polygons),
           "sel_f": sum(1 for p in me.polygons if p.select),
           "dims": [round(d, 6) for d in o.dimensions],
           "loc": [round(x, 5) for x in o.location],
           "scale": [round(x, 5) for x in o.scale], "mode": bpy.context.mode}
    LOG.append(row); print("SNAP", json.dumps(row, ensure_ascii=False), flush=True)


def face_pixel():
    o = [x for x in bpy.data.objects if x.type == "MESH"][0]
    sc = bpy.context.scene
    me = o.data
    tgt = max(me.polygons, key=lambda p: (o.matrix_world.to_3x3() @ p.normal).normalized().z)
    center = o.matrix_world @ (sum((me.vertices[i].co for i in tgt.vertices), start=me.vertices[0].co * 0.0) / len(tgt.vertices))
    co = location_3d_to_region_2d(region, rv3d, center)
    dg = bpy.context.evaluated_depsgraph_get()
    rx, ry = int(co.x), int(co.y)

    def hits(px, py):
        origin = region_2d_to_origin_3d(region, rv3d, (px, py))
        direction = region_2d_to_vector_3d(region, rv3d, (px, py)).normalized()
        hit, loc, nor, idx, ob, mat = sc.ray_cast(dg, origin, direction)
        return bool(ob) and ob.name == o.name and idx == tgt.index

    best = (rx, ry) if hits(rx, ry) else None
    for rad in (4, 8, 14, 22, 34, 50):
        for dx, dy in ((rad, 0), (-rad, 0), (0, rad), (0, -rad)):
            if hits(rx + dx, ry + dy):
                best = (rx + dx, ry + dy); break
        if best: break
    best = best or (rx, ry)
    print("FACE_PIXEL", tgt.index, best, flush=True)
    click(area.x + region.x + best[0], area.y + region.y + best[1])


def finish():
    bpy.ops.wm.save_as_mainfile(filepath="/tmp/gk/phaseB.blend")
    json.dump(LOG, open("/tmp/gk/phaseB.json", "w"), ensure_ascii=False, indent=1)
    print("SAVED", len(LOG), flush=True)
    bpy.ops.wm.quit_blender()


REST = [
    (0.8, lambda: key("ESC")),
    (2.0, lambda: snap("3a-起点")),
    (3.2, lambda: key("A", ctrl=True)),
    (4.2, lambda: key("DOWN_ARROW")),
    (4.8, lambda: key("DOWN_ARROW")),
    (5.4, lambda: key("DOWN_ARROW")),
    (6.2, lambda: key("RET")),
    (7.8, lambda: snap("3b-应用缩放")),
    (9.2, lambda: key("G")),
    (10.0, lambda: key("Z")),
    (11.0, lambda: typ("0.045")),
    (12.2, lambda: key("RET")),
    (13.8, lambda: snap("4-落地")),
    (15.2, lambda: key("TAB")),
    (16.6, lambda: key("THREE")),
    (17.8, lambda: key("A", alt=True)),
    (19.0, lambda: key("NUMPAD_PERIOD")),
    (20.6, lambda: key("NUMPAD_7")),
    (22.0, lambda: snap("5-编辑模式顶视图")),
    (23.0, lambda: bpy.ops.wm.save_as_mainfile(filepath="/tmp/gk/phaseB.blend")),
    (24.0, lambda: json.dump(LOG, open("/tmp/gk/phaseB.json", "w"), ensure_ascii=False, indent=1)),
    (25.0, lambda: print("PHASE_B_SAVED", flush=True)),
    (26.0, lambda: bpy.ops.wm.quit_blender()),
]
for delay, fn in REST:
    bpy.app.timers.register(fn, first_interval=delay)
