"""Session used to close the loop: only vocabulary-expressible ops, engine defaults.

Everything here is deliberately written the way the engine's own primitives behave
(cylinder radius 1 / depth 2, inset with even offset, extrude by an axis delta), so
that a trace->lesson->native_replay round trip can be compared against the direct
replay of the same session.

    blender -b --factory-startup -noaudio --python body_session.py -- record trace.json
    blender -b --factory-startup -noaudio --python body_session.py -- compare trace.json model.blend
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bpy
import recorder
from roundtrip import compare

OUTER = 0.25      # inset thickness
DEPTH = -1.6      # extrude delta along Z


def aggregate():
    """Scene-level geometry, independent of object names (the engine renames objects)."""
    dg = bpy.context.evaluated_depsgraph_get()
    verts = faces = 0
    lo = [1e9] * 3
    hi = [-1e9] * 3
    for ob in bpy.data.objects:
        if ob.type != 'MESH':
            continue
        me = ob.evaluated_get(dg).to_mesh()
        verts += len(me.vertices)
        faces += len(me.polygons)
        for v in me.vertices:
            co = ob.matrix_world @ v.co
            for i in range(3):
                lo[i] = min(lo[i], co[i])
                hi[i] = max(hi[i], co[i])
        ob.evaluated_get(dg).to_mesh_clear()
    return {"verts": verts, "faces": faces, "bbox": lo + hi}


def session():
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete()
    bpy.ops.mesh.primitive_cylinder_add(vertices=32)
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.mesh.inset(thickness=OUTER, depth=0.0, use_even_offset=True)
    bpy.ops.mesh.extrude_region_move(TRANSFORM_OT_translate={"value": (0.0, 0.0, DEPTH)})
    bpy.ops.mesh.select_all(action='DESELECT')
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.shade_smooth()
    bpy.ops.object.modifier_add(type='SUBSURF')
    bpy.context.object.modifiers["Subdivision"].levels = 1
    bpy.ops.object.mode_set(mode='OBJECT')


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    phase, path = argv[0], Path(argv[1])
    if phase == "record":
        log = recorder.install(with_state=True)
        session()
        payload = {"steps": log, "aggregate": aggregate()}
        path.write_text(json.dumps(payload, indent=1, ensure_ascii=False), encoding="utf-8")
        print("RECORDED", len(log), "calls", payload["aggregate"])
    elif phase == "compare":
        bpy.ops.wm.open_mainfile(filepath=str(Path(argv[2]).resolve()))
        want = json.loads(path.read_text(encoding="utf-8"))["aggregate"]
        got = aggregate()
        same_counts = (want["verts"], want["faces"]) == (got["verts"], got["faces"])
        delta = max(abs(a - b) for a, b in zip(want["bbox"], got["bbox"]))
        print("COMPARE counts", "SAME" if same_counts else "DIFFERENT",
              f'{want["verts"]}/{want["faces"]} vs {got["verts"]}/{got["faces"]}',
              "bbox_delta_m", round(delta, 9))
        raise SystemExit(0 if same_counts and delta <= 1e-6 else 3)
    else:
        raise SystemExit("phase must be record or compare")


if __name__ == "__main__":
    main()