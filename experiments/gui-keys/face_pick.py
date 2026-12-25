"""FACE +Z 逆向选择实验：找出使 Pick(像素)=目标面 的点，并对比"投影面中心"的朴素做法。"""
import bpy, json, math
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene

# 六棱笔筒（课程里的几何：6 边、缩放 0.045 后的尺寸）
bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=1.0, depth=2.0, location=(0, 0, 0))
cup = bpy.context.object
cup.scale = (0.045, 0.045, 0.045)
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)

# 目标面：法线接近 +Z 的顶盖面
target = max(cup.data.polygons, key=lambda p: p.normal.z)
tf_center_world = cup.matrix_world @ target.center
tno = (cup.matrix_world.to_3x3() @ target.normal).normalized()

# 遮挡物：放在相机→面中心 连线的中段，专门挡住"投影面中心"这个点击位
cam_guess = Vector((0.16, -0.22, 0.18))
block_at = cam_guess.lerp(tf_center_world, 0.45)
bpy.ops.mesh.primitive_cube_add(size=0.012, location=block_at)
occ = bpy.context.object
occ.name = "遮挡块"

cam_data = bpy.data.cameras.new("Cam"); cam_data.lens = 50
cam = bpy.data.objects.new("Cam", cam_data); sc.collection.objects.link(cam); sc.camera = cam
cam.location = (0.16, -0.22, 0.18)
d = (Vector((0, 0, 0.045)) - cam.location)
cam.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()

sc.render.resolution_x, sc.render.resolution_y = 960, 540
W, H = sc.render.resolution_x, sc.render.resolution_y
depsgraph = bpy.context.evaluated_depsgraph_get()

def pick(px, py):
    """把像素转成视线并做射线检测，返回首个命中的物体与面索引。"""
    u, v = (px + 0.5) / W, (py + 0.5) / H
    # 取相机视图框架构造方向
    frame = cam.data.view_frame(scene=sc)  # 左下/右下/右上/左上 (相机空间)
    p_local = frame[3].lerp(frame[0], u).lerp(frame[2].lerp(frame[1], u), v)
    origin = cam.matrix_world.translation
    direction = (cam.matrix_world.to_3x3() @ p_local).normalized()
    hit, loc, nor, idx, obj, mat = sc.ray_cast(depsgraph, origin, direction)
    return (obj.name if hit else None), idx

# 朴素做法：把面中心投影到像素，然后在那里点
co = world_to_camera_view(sc, cam, tf_center_world)
naive_px = (int(co.x * W), int((1 - co.y) * H))
naive_hit = pick(*naive_px)

# 逆向搜索：全屏扫描，找首个命中就是目标面的像素
hits = []
step = 4
for py in range(0, H, step):
    for px in range(0, W, step):
        name, idx = pick(px, py)
        if name == cup.name and idx == target.index:
            hits.append((px, py))
cxs = sum(h[0] for h in hits) / len(hits) if hits else None
cys = sum(h[1] for h in hits) / len(hits) if hits else None

# 取可见像素里最靠近目标的点（对遮挡最不敏感的点击位置）
best = None
if hits:
    best = min(hits, key=lambda h: (h[0] - naive_px[0]) ** 2 + (h[1] - naive_px[1]) ** 2)

out = {
    "target_face_index": target.index,
    "target_center_world": [round(c, 4) for c in tf_center_world],
    "naive_pixel": list(naive_px),
    "naive_pick": list(naive_hit),
    "visible_pixels": len(hits),
    "visible_ratio": round(len(hits) / ((W // step) * (H // step)), 4),
    "centroid_pixel": [round(cxs, 1), round(cys, 1)] if hits else None,
    "safe_click_pixel": list(best) if best else None,
    "safe_click_pick": pick(*best) if best else None,
}
json.dump(out, open("/tmp/gui_probe/face_pick.json", "w"), ensure_ascii=False, indent=1)
print("RESULT " + json.dumps(out, ensure_ascii=False))
