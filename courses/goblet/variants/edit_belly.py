"""Manual Blender experiment: widen only the goblet belly after native replay.

Run from the repo root:
  blender -b --factory-startup --python-exit-code 1 -P engine/export.py -- courses/goblet/goblet.json
  blender -b -t 2 courses/goblet/output/goblet/model.blend --python-exit-code 1 \
      -P courses/goblet/variants/edit_belly.py -- /tmp/goblet-belly-evidence
"""
import argparse
import copy
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

GOBLET = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(GOBLET.parents[1]), str(GOBLET)]
from engine.vessel_evidence_core import validate_vessel
from vessel_evidence import CONTRACT
from vessel_probe import PROFILE, build_evidence, evaluated_object

# Multipliers at three actual profile rings, including shoulders of the widest
# ring. The original cup mouth, neck, low belly, stem, and foot are anchors.
TAPER = {1.18: 1.10, 1.28: 1.15, 1.48: 1.09}
EPS = 2e-5


def coordinates(obj, evaluated=False):
    if evaluated:
        obj = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return [tuple(obj.matrix_world @ v.co) for v in obj.data.vertices]


def apply_scale(obj, factors, original):
    assert obj.data.users == 1, "experiment requires unique editable goblet mesh"
    inverse = obj.matrix_world.inverted()
    counts = {z: 0 for z in factors}
    for vertex, (x, y, z) in zip(obj.data.vertices, original):
        height = round(z, 2)
        if height in factors:
            assert abs(z - height) < EPS
            scale = factors[height]
            vertex.co = inverse @ Vector((x * scale, y * scale, z))
            counts[height] += 1
    assert counts and set(counts.values()) == {32}, counts
    obj.data.update()
    bpy.context.view_layer.update()


def measure(obj):
    obj, bm = evaluated_object(obj.name)
    try:
        return build_evidence(obj, bm, PROFILE)
    finally:
        bm.free()


def validate_locality(before, after, affected, *, evaluated=False):
    assert len(before) == len(after)
    unchanged = 0
    for a, b in zip(before, after):
        if ((evaluated and a[2] <= 0.76)
                or (not evaluated and round(a[2], 2) not in affected)):
            if math.dist(a, b) > EPS:
                raise ValueError("protected profile region moved")
            unchanged += 1
    assert unchanged
    return unchanged


def radial_hits(obj):
    _, bm = evaluated_object(obj.name)
    try:
        tree = BVHTree.FromBMesh(bm)
        direction = Vector((1, 0, 0))
        origin = Vector((0, 0, 1.30))
        radii = []
        for _ in range(2):
            location, *_ = tree.ray_cast(origin, direction)
            if location is None:
                break
            radii.append(location.x)
            origin = location + direction * 0.0001
        return radii
    finally:
        bm.free()


def solidify_direction(obj):
    inner, outer = radial_hits(obj)
    solidify, = [m for m in obj.modifiers if m.type == "SOLIDIFY"]
    solidify.show_viewport = False
    try:
        bpy.context.view_layer.update()
        mid, = radial_hits(obj)
    finally:
        solidify.show_viewport = True
        bpy.context.view_layer.update()
    assert abs(mid - inner) < EPS and outer - mid > 0.015
    return {"pre_solidify_radius": mid, "final_inner_radius": inner, "final_outer_radius": outer}


def variant_contract():
    target = copy.deepcopy(CONTRACT)
    for row in target["loops"]["semantic"]:
        if row["z"] == 1.28:
            row["r"] *= 1.15
    target["overall"]["max_radius_m"] = (0.65, 0.69)
    # Enlarged cavity should gain water volume without changing cup opening or
    # bottom. This is an experiment envelope, not a replacement course spec.
    target["cavity"]["volume_m3"] = (0.95, 1.22)
    return target


def run(output):
    output.mkdir(parents=True, exist_ok=True)
    source = bpy.data.filepath
    obj = bpy.data.objects[PROFILE["object"]]
    control = coordinates(obj)
    evaluated = coordinates(obj, True)
    base = measure(obj)
    validate_vessel(base, CONTRACT, "baseline")
    base["solidify_direction"] = solidify_direction(obj)
    (output / "baseline.json").write_text(json.dumps(base, ensure_ascii=False, indent=2))
    for name, factors in (
        ("global_xy", {round(z, 2): 1.15 for _, _, z in control}),
        ("pinch", {**TAPER, 1.18: 0.65}),
        ("wider", TAPER),
    ):
        bpy.ops.wm.open_mainfile(filepath=source)
        obj = bpy.data.objects[PROFILE["object"]]
        apply_scale(obj, factors, control)
        evidence = measure(obj)
        (output / f"{name}.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2))
        try:
            # Match the requested transformation, not what the candidate chose
            # to alter: global scale must fail even if it is still watertight.
            n_control = validate_locality(control, coordinates(obj), TAPER)
            validate_vessel(evidence, variant_contract(), name)
            n_eval = validate_locality(evaluated, coordinates(obj, True), TAPER, evaluated=True)
        except ValueError as err:
            assert name != "wider", str(err)
            failure = "protected profile region moved" if name == "global_xy" else "profile corridor"
            assert failure in str(err), (name, err)
            print(f"{name}: correctly rejected ({err})", flush=True)
            continue
        assert name == "wider", f"{name} incorrectly passed"
        assert evidence["rays"]["top_center"] == base["rays"]["top_center"]
        assert evidence["rays"]["bottom_center"] == base["rays"]["bottom_center"]
        rings = {row["z"]: row["r_max"] for row in evidence["control_rings"]}
        base_rings = {row["z"]: row["r_max"] for row in base["control_rings"]}
        assert abs(rings[1.28] / base_rings[1.28] - 1.15) < 0.001
        assert evidence["cavity"]["volume_m3"] > base["cavity"]["volume_m3"] * 1.05
        # The protected mouth cage is exact. After Solidify, a changed shoulder
        # alters the adjacent normals slightly; bound real evaluated rim drift.
        evaluated_after = coordinates(obj, True)
        rim_movement = max(math.dist(a, b) for a, b in zip(evaluated, evaluated_after)
                           if a[2] >= 1.84)
        assert rim_movement < 0.001, rim_movement
        evidence.update(solidify_direction=solidify_direction(obj), rim_max_delta_m=rim_movement,
                        unaffected_control_vertices=n_control, protected_evaluated_vertices=n_eval)
        (output / "wider.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2))
        model = output / "wider.blend"
        edited = coordinates(obj)
        bpy.ops.wm.save_as_mainfile(filepath=str(model))
        bpy.ops.wm.open_mainfile(filepath=str(model))
        obj = bpy.data.objects[PROFILE["object"]]
        assert coordinates(obj) == edited
        assert [m.type for m in obj.modifiers] == ["SUBSURF", "SOLIDIFY"]
        assert obj.modifiers[0].levels == 1
        assert abs(obj.modifiers[1].thickness - 0.02) < EPS and obj.modifiers[1].offset == -1
        print(f"{name}: passed, {n_control} protected control and {n_eval} "
              "evaluated vertices unchanged; reopened with live modifiers", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    run(parser.parse_args(sys.argv[sys.argv.index("--") + 1:]).output.resolve())
