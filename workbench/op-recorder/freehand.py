"""Foreign trace: model a mug the way a human would, then ask how much of it the
engine's vocabulary can express.

Recorded with `recorder.install(with_state=True)` so the silent edits (modifier
sliders, transforms) show up too.  This session is deliberately written without
looking at the 68-token vocabulary -- it uses joins, origin changes and a
subdivision modifier because that is what the modelling actually needs.

    blender -b --factory-startup -noaudio --python freehand.py -- out.json
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bpy
import recorder
import vocab_map


def session():
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete()
    # 杯身：圆柱 → 内插一圈 → 向下挤出成杯腔
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=0.5, depth=0.8)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.inset(thickness=0.04, depth=0.0)
    bpy.ops.mesh.extrude_region_move(TRANSFORM_OT_translate={"value": (0, 0, -0.68)})
    bpy.ops.mesh.select_all(action='DESELECT')
    bpy.ops.object.mode_set(mode='OBJECT')
    # 把手：圆环 → 转正 → 并进杯身
    bpy.ops.mesh.primitive_torus_add(major_radius=0.12, minor_radius=0.022,
                                     location=(0.52, 0, 0), rotation=(1.5708, 0, 0))
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.join()
    bpy.ops.object.origin_set(type='ORIGIN_GEOMETRY', center='BOUNDS')
    # 造型收口：平滑 + 细分 + 底边倒角（参数都是面板里改的，不是操作符调用）
    bpy.ops.object.shade_smooth()
    bpy.ops.object.modifier_add(type='SUBSURF')
    ob = bpy.context.object
    ob.modifiers["Subdivision"].levels = 1
    ob.modifiers["Subdivision"].render_levels = 2
    bpy.ops.object.modifier_add(type='BEVEL')
    ob.modifiers["Bevel"].width = 0.006
    ob.modifiers["Bevel"].segments = 3
    ob.modifiers["Bevel"].limit_method = 'ANGLE'
    bpy.ops.object.modifier_apply(modifier="Bevel")
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    bpy.ops.object.mode_set(mode='OBJECT')
    return ob


def main():
    out = Path(sys.argv[sys.argv.index("--") + 1])
    log = recorder.install(with_state=True)
    ob = session()
    payload = {"name": "freehand-mug", "steps": log,
               "final": recorder.signature_digest(recorder.signature()),
               "final_sig": recorder.signature(),
               "mesh": {"verts": len(ob.data.vertices), "faces": len(ob.data.polygons)}}
    out.write_text(json.dumps(payload, indent=1, ensure_ascii=False), encoding="utf-8")
    rep = vocab_map.report(payload)
    print("RECORDED", len(log), "calls", payload["mesh"])
    print("STEP_COVERAGE", f'{rep["mapped"]}/{rep["steps"]}', rep["step_coverage"])
    print("SILENT", rep["silent_edits"], "foldable", rep["silent_foldable"],
          "unfoldable", rep["silent_unfoldable"])
    for r in rep["unmapped"]:
        print("UNMAPPED", r["i"], r["id"], r["note"])


if __name__ == "__main__":
    main()