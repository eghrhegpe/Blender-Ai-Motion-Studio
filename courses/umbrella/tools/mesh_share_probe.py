"""在 Blender 里实测：关联复制（Alt+D）产生的物体是否真的共享一份网格、改一片是否全部同步。

用法：
    blender -b build/fan-linked/preview/output/fan-linked/model.blend \
        --python courses/umbrella/tools/mesh_share_probe.py -- report.json
"""
import json
import sys

import bpy

out = sys.argv[sys.argv.index("--") + 1]
objs = [o for o in bpy.data.objects if o.type == "MESH"]
report = {"objects": [{"name": o.name, "mesh": o.data.name, "mesh_users": o.data.users,
                       "verts": len(o.data.vertices)} for o in objs]}

# 同步修改探针：把第一片扇叶的共享网格沿局部 Y 缩到 85%，逐物体量世界坐标下的叶片宽度
def world_width_y(obj):
    # 沿物体自身局部 Y 轴在世界里的方向量宽度：旋转不改变它，只随网格数据变化
    from mathutils import Vector
    axis = (obj.matrix_world.to_3x3() @ Vector((0.0, 1.0, 0.0))).normalized()
    proj = [(obj.matrix_world @ v.co).dot(axis) for v in obj.data.vertices]
    return max(proj) - min(proj)

blades = sorted([o for o in objs if o.name.startswith("扇叶")], key=lambda o: o.name)
if blades:
    before = {o.name: round(world_width_y(o), 4) for o in blades}
    mesh = blades[0].data
    for v in mesh.vertices:
        v.co.y *= 0.85
    mesh.update()
    after = {o.name: round(world_width_y(o), 4) for o in blades}
    report["sync_probe"] = {
        "edited_object": blades[0].name,
        "shared_mesh": mesh.name,
        "width_before": before,
        "width_after": after,
        "all_blades_share_mesh": len({o.data.name for o in blades}) == 1,
    }

open(out, "w", encoding="utf-8").write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
print("probe written:", out)