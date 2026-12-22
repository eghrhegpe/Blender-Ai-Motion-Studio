"""Independent QA of the frozen 32-column skirt experiment in Blender."""
from collections import Counter
import math
from pathlib import Path
import sys

import bpy
from mathutils import Color, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from engine.geometry_structure import boundary_loops
from tools.solidify_direction_probe import probe, snapshot

MAIN, WAIST = "Skirt_Main", "Skirt_Waistband"
NAVY, WHITE = "M_Skirt_Navy", "M_Skirt_White"
TOL = 2e-6


def _world_layer_separation(obj, index, n):
    # Existing probe established exact local layer identity. Measure the
    # same pairs in world units before later modifiers, not inferred from RNA.
    stack = list(obj.modifiers)
    enabled = [m.show_viewport for m in stack]
    try:
        for modifier in stack[index + 1:]:
            modifier.show_viewport = False
        after = snapshot(obj)
        if len(after) != 2 * n:
            raise ValueError("Solidify layers changed during world measurement")
        world = obj.matrix_world.to_3x3()
        sizes = [(world @ (after[i][0] - after[n+i][0])).length for i in range(n)]
        return [min(sizes), max(sizes)]
    finally:
        for modifier, show in zip(stack, enabled):
            modifier.show_viewport = show
        bpy.context.view_layer.update()


def _capture_object(obj):
    world = obj.matrix_world
    verts = [list(world @ v.co) for v in obj.data.vertices]
    faces = [list(f.vertices) for f in obj.data.polygons]
    loops = boundary_loops(len(verts), faces)
    if len(loops) != 2 or any(not r["closed"] or r["vertices"] != 32 for r in loops):
        raise ValueError(f"{obj.name}: expected two closed 32-point control loops")
    loops.sort(key=lambda r: sum(verts[i][2] for i in r["vertex_list"]))
    basis = world.to_3x3()
    isometry_error = max(abs(basis.col[i].dot(basis.col[j]) - (i == j))
                         for i in range(3) for j in range(3))
    solid = [(i, m) for i, m in enumerate(obj.modifiers) if m.type == "SOLIDIFY"]
    if len(solid) != 1 or not solid[0][1].show_viewport:
        raise ValueError(f"{obj.name}: expected one active Solidify")
    i, _ = solid[0]
    measured = probe(obj, i)
    slots = [m.name if m else None for m in obj.data.materials]
    props = {"SUBSURF": ("levels", "render_levels"), "BEVEL": ("width", "segments", "limit_method", "angle_limit"),
             "SOLIDIFY": ("thickness", "offset")}
    modifiers = [[m.type, m.show_viewport, [getattr(m, p) for p in props.get(m.type, ())]]
                 for m in obj.modifiers]
    crease = {a.name: [v.value for v in a.data] for a in obj.data.attributes
              if a.name in {"crease_edge", "crease_vert"}}
    return dict(vertices=verts, faces=faces, bottom=loops[0]["vertex_list"],
                top=loops[1]["vertex_list"], bottom_edges=loops[0]["edge_list"],
                top_edges=loops[1]["edge_list"],
                material_faces=[slots[f.material_index] for f in obj.data.polygons],
                modifiers=modifiers, crease=crease,
                matrix=[list(r) for r in world], isometry_error=isometry_error,
                solid=measured, world_pair_separation_m=_world_layer_separation(obj, i, measured["paired_vertices"]))


def capture():
    """Read the real Blender state and restore modifier visibility after probing."""
    main, waist = (bpy.data.objects[n] for n in (MAIN, WAIST))
    props = {}
    for name in (NAVY, WHITE):
        mat = bpy.data.materials[name]
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        rgb = Color(bsdf.inputs["Base Color"].default_value[:3]).from_scene_linear_to_srgb()
        props[name] = dict(color="#%02X%02X%02X" % tuple(round(v * 255) for v in rgb),
                           roughness=float(bsdf.inputs["Roughness"].default_value),
                           metallic=float(bsdf.inputs["Metallic"].default_value))
    navy = bpy.data.materials[NAVY]
    return {MAIN: _capture_object(main), WAIST: _capture_object(waist), "materials": props,
            "shared_navy": any(m == navy for m in main.data.materials)
            and any(m == navy for m in waist.data.materials)}


def _loop(obj, key):
    return [obj["vertices"][i] for i in obj[key]]


def _angular(points):
    return sorted(points, key=lambda p: math.atan2(p[1], p[0]))


def _phase(points):
    r = [math.hypot(*p[:2]) for p in _angular(points)]
    return [1 if x > max(r[i - 1], r[(i + 1) % len(r)]) + TOL else
            -1 if x < min(r[i - 1], r[(i + 1) % len(r)]) - TOL else 0
            for i, x in enumerate(r)]


def _error(actual, expected):
    return max(math.dist(a, b) for a, b in zip(actual, expected, strict=True))


def _seam_pairs(old_a, old_b):
    mapping = {}
    for i in old_a["top"]:
        matches = [j for j in old_b["bottom"]
                   if math.dist(old_a["vertices"][i], old_b["vertices"][j]) <= TOL]
        if len(matches) != 1:
            raise ValueError("Ambiguous baseline interface")
        mapping[i] = matches[0]
    mapped = {tuple(sorted((mapping[i], mapping[j]))) for i, j in old_a["top_edges"]}
    if len(set(mapping.values())) != 32 or mapped != {tuple(e) for e in old_b["bottom_edges"]}:
        raise ValueError("Baseline interface is not one-to-one with equal connectivity")
    return mapping


def verify(baseline):
    checks = {}

    def check(name, ok, **evidence):
        checks[name] = dict(passed=bool(ok), **evidence)

    try:
        current = capture()
        a, b = current[MAIN], current[WAIST]
        old_a, old_b = baseline[MAIN], baseline[WAIST]
        pairs = _seam_pairs(old_a, old_b)
    except (KeyError, ValueError) as ex:
        check("capture", False, error=str(ex))
        return dict(passed=False, checks=checks)
    ring_gap = max(math.dist(a["vertices"][i], b["vertices"][j]) for i, j in pairs.items())
    check("control_interface", ring_gap <= TOL, pairs=len(pairs), max_gap_m=ring_gap)
    center = sum(map(Vector, _loop(old_a, "top")), Vector()) / 32

    def target(points):
        return [(center.x+(x-center.x)*1.15, center.y+(y-center.y)*1.07, z) for x, y, z in points]

    for name, obj, old, key in ((MAIN, a, old_a, "top"), (WAIST, b, old_b, "bottom")):
        err = _error(_loop(obj, key), target(_loop(old, key)))
        check(f"{name}_waist_target", err <= TOL, max_error_m=err)
    hem, old_hem = _loop(a, "bottom"), _loop(old_a, "bottom")
    hem_err = _error(hem, [(x, y, z - .04) for x, y, z in old_hem])
    check("hem_unchanged_xy_lowered_40mm", hem_err <= TOL, max_error_m=hem_err)
    # Compare extrema at the same original control vertex, not just a count.
    phases, old_phases = _phase(hem), _phase(old_hem)
    check("hem_pleat_phase", phases == old_phases and phases.count(1) == phases.count(-1) == 16,
          peaks=phases.count(1), troughs=phases.count(-1))
    top_error = _error(_loop(b, "top"), target(_loop(old_b, "top")))
    seam_b = _loop(b, "bottom")
    height = sum(p[2] for p in _loop(b, "top")) / 32 - sum(p[2] for p in seam_b) / 32
    check("waistband_height_and_taper", abs(height - .04) <= TOL and top_error <= TOL,
          height_m=height, upper_ring_max_error_m=top_error)
    check("shared_material_properties", current["shared_navy"] and current["materials"] == baseline["materials"],
          shared_navy=current["shared_navy"], materials=current["materials"])
    for name, thickness, counts in ((MAIN, .002, {NAVY: 192, WHITE: 64}), (WAIST, .004, {NAVY: 32})):
        now, old = current[name], baseline[name]
        check(f"{name}_topology_material_assignment", now["faces"] == old["faces"]
              and now["top"] == old["top"] and now["bottom"] == old["bottom"]
              and now["crease"] == old["crease"] and now["material_faces"] == old["material_faces"]
              and Counter(now["material_faces"]) == counts,
              material_faces=dict(Counter(now["material_faces"])))
        solid = now["solid"]
        lo, hi = solid["layers_local"]
        local = [lo["min"] - hi["max"], lo["max"] - hi["min"]]
        world = now["world_pair_separation_m"]
        unchanged = now["matrix"] == old["matrix"] and now["isometry_error"] <= 1e-6
        check(f"{name}_solidify", now["modifiers"] == old["modifiers"]
              and abs(solid["offset"]) <= 1e-7 and abs(solid["thickness_local"] - thickness) <= TOL
              and unchanged and all(abs(d-thickness) <= TOL for d in local+world),
              parameter_m=solid["thickness_local"], offset=solid["offset"],
              local_normal_pair_separation_m=local, world_pair_separation_m=world,
              world_transform_unchanged=unchanged, paired_vertices=solid["paired_vertices"])
    return dict(passed=all(row["passed"] for row in checks.values()), checks=checks)
