"""LOOP boundary-top：把目标边界环投影到屏幕，挑可见、够长的边中点，给出可点击像素。"""
import bpy, bmesh, json, math
from mathutils import Vector

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.resolution_x, sc.render.resolution_y = 960, 540
W, H = sc.render.resolution_x, sc.render.resolution_y

# 两端开放的 16 边圆筒（cap_ends=False）
me = bpy.data.meshes.new("tube")
bm = bmesh.new()
bmesh.ops.create_cone(bm, cap_ends=False, cap_tris=False, segments=16,
                      radius1=1.0, radius2=1.0, depth=2.0)
bm.to_mesh(me)
bm.free()
ob = bpy.data.objects.new("筒", me)
sc.collection.objects.link(ob)
bpy.context.view_layer.objects.active = ob

bound = [e for e in me.edges if sum(1 for p in me.polygons if set(e.vertices) <= set(p.vertices)) == 1]

by_v = {}
for e in bound:
    for v in e.vertices:
        by_v.setdefault(v, []).append(e.index)
adj = {e.index: {o for v in e.vertices for o in by_v[v] if o != e.index} for e in bound}
seen, loops = set(), []
for e in bound:
    if e.index in seen:
        continue
    stack, comp = [e.index], []
    while stack:
        i = stack.pop()
        if i in seen:
            continue
        seen.add(i); comp.append(i); stack.extend(adj[i] - seen)
    loops.append(comp)


def zmean(comp):
    zs = [me.vertices[v].co.z for i in comp for v in me.edges[i].vertices]
    return sum(zs) / len(zs)


loops.sort(key=zmean, reverse=True)
top = loops[0]

cam_data = bpy.data.cameras.new("Cam"); cam_data.lens = 50
cam = bpy.data.objects.new("Cam", cam_data); sc.collection.objects.link(cam); sc.camera = cam
cam.location = (0.0, -3.2, 2.2)
cam.rotation_euler = (Vector((0, 0, 0)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
dg = bpy.context.evaluated_depsgraph_get()
frame = cam.data.view_frame(scene=sc)


def to_px(p):
    from bpy_extras.object_utils import world_to_camera_view
    co = world_to_camera_view(sc, cam, p)
    return co.x * W, (1 - co.y) * H


def ray(px, py):
    u, v = (px + 0.5) / W, (py + 0.5) / H
    pl = frame[3].lerp(frame[0], u).lerp(frame[2].lerp(frame[1], u), v)
    origin = cam.matrix_world.translation
    direction = (cam.matrix_world.to_3x3() @ pl).normalized()
    hit, loc, nor, idx, o, m = sc.ray_cast(dg, origin, direction)
    return (o.name if o else None), idx, loc


cands = []
for i in top:
    e = me.edges[i]
    a, b = me.vertices[e.vertices[0]].co, me.vertices[e.vertices[1]].co
    mid = (a + b) / 2 * 0.985          # 往环内挪一点，避开边界线本身
    px, py = to_px(mid)
    if not (2 <= px < W - 2 and 2 <= py < H - 2):
        continue
    name, idx, loc = ray(px, py)
    if name != ob.name:
        continue
    ax, ay = to_px(a); bx, by = to_px(b)
    cands.append({"edge": i, "px": round(px, 1), "py": round(py, 1),
                  "screen_len": round(math.hypot(ax - bx, ay - by), 1),
                  "hit_face": idx,
                  "hit_offset_m": round((loc - mid).length, 4)})

cands.sort(key=lambda c: -c["screen_len"])
out = {"loops": [{"edges": len(l), "zmean": round(zmean(l), 3)} for l in loops],
       "top_boundary_edges": len(top),
       "candidates": len(cands),
       "best": cands[0] if cands else None}
json.dump(out, open("/tmp/gk/loop_pick.json", "w"), ensure_ascii=False, indent=1)
print("RESULT", json.dumps(out, ensure_ascii=False))
