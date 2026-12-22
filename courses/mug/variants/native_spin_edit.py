"""Independent native Blender Spin/bridge/editability experiment (not a lesson command).

Run from the repository:
  blender -b -t 2 --factory-startup --python-exit-code 1 \
    -P courses/mug/variants/native_spin_edit.py
Optionally append -- --out /path/to/new-directory to retain .blend evidence there.
The course source is copied into a fresh directory; nothing is written to the
formal course or an existing build. Blender operators are executable equivalents
of GUI steps, not a human click-time measurement.
"""
import argparse
import json
import math
from pathlib import Path
import runpy
import shutil
import sys
import tempfile

import bmesh
import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[3]
COURSE = ROOT / "courses/mug/mug.json"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--out", type=Path)
args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
if args.out is None:
    work = Path(tempfile.mkdtemp(prefix="mug-native-spin-"))
else:
    work = args.out.resolve()
    # Do not overwrite an existing course/build, even when empty.
    work.mkdir(parents=True, exist_ok=False)
src = work / COURSE.name
shutil.copyfile(COURSE, src)
spec = json.loads(src.read_text(encoding="utf-8"))["chapters"][-1]["expect"]["马克杯"]
sys.path.insert(0, str(ROOT / "engine"))
sys.argv = [sys.argv[0], "--", str(src)]
import scene  # noqa: E402

# Retain the actual engine/lesson up to the upper root cap. A source-layout
# change should fail this experiment rather than silently sweeping another face.
base = scene.S.copy()
matches = [i for i, s in enumerate(base) if s["op"] == "E" and s["args"] == ["X", "0.29"]]
assert len(matches) == 1, matches
cut = matches[0]
scene.S = base[:cut + 1]
runpy.run_path(str(ROOT / "engine/export.py"), run_name="__main__")
ob = bpy.context.object
assert ob.mode == "EDIT"
bpy.ops.object.mode_set(mode="OBJECT")
checkpoint = work / "checkpoint.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(checkpoint))


def bmget():
    return bmesh.from_edit_mesh(bpy.context.object.data)


def centroid(vs):
    return sum((bpy.context.object.matrix_world @ v.co for v in vs), Vector()) / len(vs)


def topology():
    bm = bmget()
    return {
        "vertices": len(bm.verts), "edges": len(bm.edges), "faces": len(bm.faces),
        "selection": [sum(v.select for v in bm.verts), sum(e.select for e in bm.edges),
                      sum(f.select for f in bm.faces)],
        "boundaries": sum(e.is_boundary for e in bm.edges),
        "wires": sum(e.is_wire for e in bm.edges),
        "nonmanifold": sum(not e.is_manifold for e in bm.edges),
        "winding_conflicts": sum(e.is_manifold and not e.is_contiguous for e in bm.edges),
    }


def build(clearance, rounded=False, only_faces=False):
    bpy.ops.wm.open_mainfile(filepath=str(checkpoint))
    ob = bpy.context.object
    bpy.ops.object.mode_set(mode="EDIT")
    bm = bmget()
    start = topology()
    assert start["selection"] == [6, 7, 2] and start["boundaries"] == 6
    assert start["wires"] == 0
    a = centroid([v for v in bm.verts if v.select])
    b = centroid({v for e in bm.edges if e.is_boundary for v in e.verts})
    up = Vector((0, 0, 1))
    out = a - b
    out -= up * out.dot(up)
    assert out.length > 1e-6
    out.normalize()
    axis = up.cross(out)
    cursor = (a + b + clearance * out) / 2
    if rounded:
        cursor = Vector(tuple(round(x, 3) for x in cursor))
    bpy.context.scene.cursor.location = cursor
    # Front orthographic (X-Z) and Spin tool's Last Operation panel expose
    # center, axis, angle and steps. Keep Duplicate and Auto Merge off.
    assert bpy.ops.mesh.spin(
        steps=8, angle=-math.pi, center=bpy.context.scene.cursor.location, axis=axis,
        dupli=False, use_auto_merge=False,
    ) == {"FINISHED"}
    bpy.ops.mesh.select_mode(type="FACE")
    assert topology()["selection"] == [6, 7, 2]
    bpy.ops.mesh.delete(type="ONLY_FACE" if only_faces else "FACE")
    cap_removed = topology()
    assert cap_removed["boundaries"] == 12
    assert cap_removed["wires"] == int(only_faces)
    bpy.ops.mesh.select_mode(type="EDGE")
    bpy.ops.mesh.select_all(action="DESELECT")
    # Select > Select All by Trait > Non-Manifold, Boundary checked ONLY.
    bpy.ops.mesh.select_non_manifold(
        extend=False, use_wire=False, use_boundary=True,
        use_multi_face=False, use_non_contiguous=False, use_verts=False,
    )
    bm = bmget()
    assert sum(e.select for e in bm.edges) == 12
    assert all(e.is_boundary for e in bm.edges if e.select)
    assert bpy.ops.mesh.bridge_edge_loops() == {"FINISHED"}
    result = topology()
    assert result["boundaries"] == 0
    if only_faces:
        # Native Only Faces leaves the cap's internal shared edge dangling,
        # even though the two six-edge boundary loops have closed.
        assert result["wires"] == result["nonmanifold"] == 1
        return {"negative": "Only Faces leaves one wire edge", **result}
    assert (result["vertices"], result["edges"], result["faces"]) == (502, 976, 474)
    assert result["wires"] == result["nonmanifold"] == result["winding_conflicts"] == 0
    bpy.ops.object.mode_set(mode="OBJECT")
    mod = ob.modifiers.new("Subdivision", "SUBSURF")
    mod.levels = mod.render_levels = 2
    for poly in ob.data.polygons:
        poly.use_smooth = True
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = ev.to_mesh()
    vs = [ob.matrix_world @ v.co for v in mesh.vertices]
    dims = [max(v[k] for v in vs) - min(v[k] for v in vs) for k in range(3)]
    ev.to_mesh_clear()
    size_ok = all(abs(m - t) <= spec["tol"] for m, t in zip(dims, spec["size"]))
    assert size_ok == (clearance != .10), (clearance, dims, spec["size"])
    file = work / f"spin-{clearance}-{rounded}.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(file))
    bpy.ops.wm.open_mainfile(filepath=str(file))
    assert bpy.context.object.modifiers[0].type == "SUBSURF"
    return {
        "clearance": clearance, "rounded_cursor": rounded,
        "cap_center": list(a), "hole_center": list(b), "cursor": list(cursor),
        "evaluated_size": dims, "size_ok": size_ok, "file": file.name, **result,
    }


records = [build(d) for d in (.10, .12, .14)]
records.append(build(.12, only_faces=True))
records.append(build(.12, rounded=True))

# An independent saved editable mesh: X-ray, box-select the region x>1.15
# (free handle controls) then G X .02. This is not a live Spin modifier.
ob = bpy.context.object
before = [ob.matrix_world @ v.co for v in ob.data.vertices]
faces = [tuple(p.vertices) for p in ob.data.polygons]
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_mode(type="VERT")
bpy.ops.mesh.select_all(action="DESELECT")
bm = bmget()
for v in bm.verts:
    v.select_set((ob.matrix_world @ v.co).x > 1.15)
bm.select_flush_mode()
bmesh.update_edit_mesh(ob.data)
n = sum(v.select for v in bm.verts)
assert n == 48
bpy.ops.transform.translate(value=(.02, 0, 0), orient_type="GLOBAL",
                            constraint_axis=(True, False, False))
assert topology()["nonmanifold"] == topology()["winding_conflicts"] == 0
bpy.ops.object.mode_set(mode="OBJECT")
after = [ob.matrix_world @ v.co for v in ob.data.vertices]
assert faces == [tuple(p.vertices) for p in ob.data.polygons]
for v, w in zip(before, after):
    delta = Vector((.02, 0, 0)) if v.x > 1.15 else Vector()
    assert (w - v - delta).length < 1e-6
assert abs(max(v.x for v in after) - max(v.x for v in before) - .02) < 1e-6
mod = ob.modifiers[0]
assert mod.type == "SUBSURF" and mod.levels == 2
edited = work / "spin-edited.blend"
bpy.ops.wm.save_as_mainfile(filepath=str(edited))
bpy.ops.wm.open_mainfile(filepath=str(edited))
ob = bpy.context.object
assert [tuple(ob.matrix_world @ v.co) for v in ob.data.vertices] == [tuple(v) for v in after]
assert faces == [tuple(p.vertices) for p in ob.data.polygons]
assert ob.modifiers[0].type == "SUBSURF" and ob.modifiers[0].levels == 2
report = {
    "blender": bpy.app.version_string, "candidates": records,
    "reopened_edit": {"moved": n, "fixed": len(before) - n, "delta_x": .02,
                      "same_faces": True, "subdivision": 2, "file": edited.name},
    "scope": "native operators, size, topology and saved edit propagation; not GUI timing or surface-form oracle",
}
(work / "native-spin-edit.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
print(json.dumps(report, indent=2))
print("Native Spin GUI-equivalent proof PASS:", work)
