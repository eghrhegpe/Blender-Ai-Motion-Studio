"""Blender-only experiment on a disposable copy of the stock final scene."""
import argparse
import json
import math
import sys
from pathlib import Path

import bpy

LOWER, UPPER = "下层抽屉", "上层抽屉"
FIXED = ("柜体", "顶板")
TOL = 1e-6


def activate(obj):
    for other in bpy.context.scene.objects:
        other.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def geometry(obj):
    deps = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(deps)
    mesh = ev.to_mesh()
    try:
        return [tuple(ev.matrix_world @ v.co) for v in mesh.vertices]
    finally:
        ev.to_mesh_clear()


def mesh_shape(obj):
    data = obj.data
    return ([tuple(v.co) for v in data.vertices],
            [tuple(e.vertices) for e in data.edges],
            [(tuple(p.vertices), p.material_index, p.use_smooth) for p in data.polygons],
            tuple(data.materials), tuple(data.uv_layers.keys()))


def close(a, b, delta=(0., 0., 0.)):
    return len(a) == len(b) and all(
        math.dist(tuple(x + d for x, d in zip(p, delta)), q) <= TOL
        for p, q in zip(a, b))


def width(obj):
    x = [v[0] for v in geometry(obj)]
    return round(max(x) - min(x), 6)


def narrow(obj, factor):
    activate(obj)
    bpy.context.scene.tool_settings.transform_pivot_point = 'MEDIAN_POINT'
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.transform.resize(value=(factor, 1., 1.))
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.context.view_layer.update()


def save_new(path):
    assert not path.exists(), path
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("scenario", choices=("duplicate", "linked"))
    ap.add_argument("result", type=Path)
    ap.add_argument("--evidence", type=Path)
    args = ap.parse_args(sys.argv[sys.argv.index("--")+1:])
    linked = args.scenario == "linked"
    lower, upper = [bpy.data.objects[n] for n in (LOWER, UPPER)]
    authored_linked = lower.data == upper.data
    assert not authored_linked or linked
    assert len(lower.modifiers) == len(upper.modifiers) == 0
    assert mesh_shape(lower) == mesh_shape(upper), "cannot link unlike stock drawers"
    objects = [lower, upper, *(bpy.data.objects[n] for n in FIXED)]
    assert [width(o) for o in (lower, upper)] == [.36, .36]
    before = {o.name: geometry(o) for o in objects}
    assert close(before[LOWER], before[UPPER], (0., -.14, .22))
    upper_matrix = upper.matrix_world.copy()
    scene = bpy.context.scene

    # The new lesson already executes Alt+D through the real exporter.
    # Keep the original-drawer duplicate route as an independent control
    # and as the unlike-mesh rejection path, but do not recreate a linked
    # pair after export and mistake that for authentic lesson authoring.
    if not authored_linked:
        for collection in list(upper.users_collection):
            collection.objects.unlink(upper)
        upper.name = "reference-upper-off-scene"
        activate(lower)
        bpy.ops.object.duplicate(linked=linked)
        upper = bpy.context.object
        upper.name = UPPER
        bpy.ops.transform.translate(value=(0., 0., .22))
        bpy.ops.transform.translate(value=(0., -.14, 0.))
        bpy.context.view_layer.update()
    assert all(abs(a-b) <= TOL for ra, rb in zip(upper.matrix_world, upper_matrix)
               for a, b in zip(ra, rb))
    assert (upper.data == lower.data) == linked
    assert len({o.data.as_pointer() for o in (lower, upper)}) == (1 if linked else 2)
    assert {o.name for o in scene.objects if o.type == 'MESH'} == set(before)
    for name, points in before.items():
        assert close(points, geometry(scene.objects[name])), name

    if args.evidence:
        args.evidence.mkdir(parents=True, exist_ok=True)
        save_new(args.evidence / "initial.blend")

    before_yz = [[p[1:] for p in geometry(o)] for o in (lower, upper)]
    narrow(lower, .95)
    expected = [.342, .342 if linked else .36]
    assert [width(o) for o in (lower, upper)] == expected
    assert all(len(old) == len(geometry(obj)) and all(
        math.dist(a, b[1:]) <= TOL for a, b in zip(old, geometry(obj)))
        for old, obj in zip(before_yz, (lower, upper)))
    assert not close(before[LOWER], geometry(lower))
    assert close(before[UPPER], geometry(upper)) != linked
    # Pose remains distinct and the cabinet and top remain exact controls.
    for name in FIXED:
        assert close(before[name], geometry(scene.objects[name])), name
    after_width = [geometry(o) for o in (lower, upper)]
    lower_matrix = lower.matrix_world.copy()
    if args.evidence:
        save_new(args.evidence / "width.blend")

    activate(upper)
    bpy.ops.transform.translate(value=(0., -.03, 0.))
    bpy.context.view_layer.update()
    assert lower.matrix_world == lower_matrix
    assert close(after_width[0], geometry(lower))
    assert close(after_width[1], geometry(upper), (0., -.03, 0.))
    assert abs((lower.location.y - upper.location.y) - .17) <= TOL
    assert (upper.data == lower.data) == linked
    for name in FIXED:
        assert close(before[name], geometry(scene.objects[name])), name
    if args.evidence:
        save_new(args.evidence / "open.blend")

    # Show that either user of a shared mesh can be the edit source.
    narrow(upper, .99)
    assert [width(o) for o in (lower, upper)] == (
        [.33858, .33858] if linked else [.342, .3564])
    if linked:
        # Single-user conversion must preserve visible geometry, then stop sharing.
        split_before = [geometry(o) for o in (lower, upper)]
        activate(upper)
        bpy.ops.object.make_single_user(object=True, obdata=True)
        bpy.context.view_layer.update()
        assert upper.data != lower.data
        assert all(close(a, geometry(o)) for a, o in zip(split_before, (lower, upper)))
        narrow(lower, .99)
        assert not close(split_before[0], geometry(lower))
        assert close(split_before[1], geometry(upper))
    for name in FIXED:
        assert close(before[name], geometry(scene.objects[name])), name
    result = dict(blender=bpy.app.version_string, scenario=args.scenario,
                  authored_linked=authored_linked,
                  original_shape_equal=True, initial_width_m=[.36, .36],
                  mesh_data_blocks=1 if linked else 2, after_width_m=expected,
                  upper_extension_m=.17, fixed_parts_unchanged=True,
                  edit_other_user=True, single_user_isolation=linked)
    with args.result.open("x", encoding="utf-8") as output:
        json.dump(result, output, ensure_ascii=False)


if __name__ == "__main__":
    main()
