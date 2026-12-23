# -*- coding: utf-8 -*-
"""Engine-external Blender probes for Route A step-reduction hypotheses.

This script deliberately does not modify engine/**.  It records the native Blender
behaviour behind the course commands and the topology comparison that the course
engine cannot currently express (zero Z scale, cursor pivot, proportional edit
falloff, and 16-gon FILL vs Grid Fill).

Run:
  /home/user/bin/blender -b --factory-startup --python \
    courses/sock-loop/tools/route_opt_probe.py -- build/route-opt/probe.json
"""
import bpy
import bmesh
import json
import math
import sys
from pathlib import Path
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "engine"))
import mesh_ops  # noqa: E402

out = Path(sys.argv[sys.argv.index("--") + 1]) if "--" in sys.argv else ROOT / "build/route-opt/probe.json"
out.parent.mkdir(parents=True, exist_ok=True)


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.cursor.location = (0.0, 0.0, 0.0)


def mesh_report(ob, evaluated_subdiv=1):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    base = {
        "verts": len(bm.verts),
        "edges": len(bm.edges),
        "faces": len(bm.faces),
        "quads": sum(len(f.verts) == 4 for f in bm.faces),
        "ngons": sum(len(f.verts) > 4 for f in bm.faces),
        "triangles": sum(len(f.verts) == 3 for f in bm.faces),
        "boundary_edges": sum(e.is_boundary for e in bm.edges),
        "nonmanifold_edges": sum((not e.is_manifold) and (not e.is_boundary) for e in bm.edges),
        "degenerate_faces": sum(f.calc_area() < 1e-10 for f in bm.faces),
        "nonquad_vertices": sum(len(v.link_faces) != 4 for v in bm.verts),
        "uv_layers": len(ob.data.uv_layers),
    }
    bm.free()
    mod = ob.modifiers.new("probe_subdiv", "SUBSURF")
    mod.levels = evaluated_subdiv
    mod.render_levels = evaluated_subdiv
    deps = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(deps)
    me = ev.to_mesh()
    bm2 = bmesh.new()
    bm2.from_mesh(me)
    base["evaluated_triangles"] = sum(len(f.verts) - 2 for f in bm2.faces)
    tree = BVHTree.FromBMesh(bm2)
    pairs = tree.overlap(tree)
    seen = set()
    for a, b in pairs:
        if a != b:
            seen.add((min(a, b), max(a, b)))
    base["evaluated_self_intersection_pairs"] = len(seen)
    base["bbox_min"] = [min((ob.matrix_world @ v.co)[i] for v in bm2.verts) for i in range(3)]
    base["bbox_max"] = [max((ob.matrix_world @ v.co)[i] for v in bm2.verts) for i in range(3)]
    bm2.free()
    ev.to_mesh_clear()
    ob.modifiers.remove(mod)
    return base


def add_circle(n=16, radius=0.044, z=0.0):
    bpy.ops.mesh.primitive_circle_add(vertices=n, radius=radius, fill_type="NOTHING", location=(0, 0, z))
    ob = bpy.context.object
    ob.name = "Probe"
    return ob


def verts_world(ob):
    return [ob.matrix_world @ v.co for v in ob.data.vertices]


def zero_z_scale():
    reset()
    ob = add_circle()
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    before = [v.co.copy() for v in ob.data.vertices]
    error = None
    try:
        bpy.ops.transform.resize(value=(1.0, 1.0, 0.0), center_override=Vector((0, 0, 0)))
    except Exception as exc:  # pragma: no cover - Blender-version dependent
        error = f"{type(exc).__name__}: {exc}"
    after = [v.co.copy() for v in ob.data.vertices]
    bpy.ops.object.mode_set(mode="OBJECT")
    return {
        "operator": "bpy.ops.transform.resize(value=(1,1,0), center_override=(0,0,0))",
        "error": error,
        "before_z_range": [min(v.z for v in before), max(v.z for v in before)],
        "after_z_range": [min(v.z for v in after), max(v.z for v in after)],
        "all_z_equal": len({round(v.z, 12) for v in after}) == 1,
        "expected_if_allowed": "All selected z coordinates become their median z (0 for a planar ring).",
        "engine_validation": "engine/scene.py:279 rejects val=0 with 'invalid command or arguments'; scene.py:103 only validates positive expect ratios.",
    }


def cursor_pivot():
    reset()
    cur = Vector((0.20, 0.30, 0.40))
    bpy.context.scene.cursor.location = cur
    bpy.ops.mesh.primitive_cube_add(size=2.0, location=(0.10, 0.0, 0.0))
    ob = bpy.context.object
    ob.name = "CursorPivot"
    bpy.context.scene.tool_settings.transform_pivot_point = "CURSOR"
    bpy.context.view_layer.update()
    def world_center():
        return sum((ob.matrix_world @ v.co for v in ob.data.vertices), Vector()) / len(ob.data.vertices)

    before = world_center()
    bpy.ops.transform.resize(value=(2, 2, 2), center_override=cur)
    bpy.context.view_layer.update()
    after_scale = world_center()
    bpy.ops.transform.rotate(value=math.radians(90), orient_axis="Z", orient_type="GLOBAL",
                             constraint_axis=(False, False, True), center_override=cur)
    bpy.context.view_layer.update()
    after_rotate = world_center()
    expected_scale = cur + 2 * (before - cur)
    # Rotate the post-scale center around Z by +90 degrees.
    dx, dy = after_scale.x - cur.x, after_scale.y - cur.y
    expected_rotate = Vector((cur.x - dy, cur.y + dx, after_scale.z))
    bpy.context.scene.tool_settings.transform_pivot_point = "MEDIAN_POINT"
    pivot_after_restore = bpy.context.scene.tool_settings.transform_pivot_point
    return {
        "cursor": list(cur),
        "before_center": list(before),
        "scale_actual": list(after_scale),
        "scale_expected": list(expected_scale),
        "scale_max_abs_error_m": max(abs(a-b) for a, b in zip(after_scale, expected_scale)),
        "rotate_actual": list(after_rotate),
        "rotate_expected": list(expected_rotate),
        "rotate_max_abs_error_m": max(abs(a-b) for a, b in zip(after_rotate, expected_rotate)),
        "pivot_after_median_restore": pivot_after_restore,
        "edit_mode_note": "engine/mesh_ops.py:325-332 passes center_override for G/S/R in edit mode too; native_replay.py:202-210 does the same for object mode.",
    }


def proportional_semantics():
    reset()
    ob = add_circle(radius=0.044)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_mode(type="VERT")
    bpy.ops.mesh.select_all(action="DESELECT")
    bm = bmesh.from_edit_mesh(ob.data)
    bm.verts.ensure_lookup_table()
    for v in list(bm.verts)[1:5]:
        v.select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(ob.data)
    bpy.context.scene.tool_settings.use_proportional_edit = True
    bpy.context.scene.tool_settings.proportional_edit_falloff = "SMOOTH"
    bpy.context.scene.tool_settings.proportional_size = 0.05
    before = [v.co.copy() for v in ob.data.vertices]
    bpy.ops.transform.resize(value=(1.2, 1.0, 1.0),
                            use_proportional_edit=True,
                            proportional_edit_falloff="SMOOTH",
                            proportional_size=0.05)
    bmesh.update_edit_mesh(ob.data)
    after = [v.co.copy() for v in ob.data.vertices]
    bpy.ops.object.mode_set(mode="OBJECT")
    displacements = []
    for a, b in zip(before, after):
        displacements.append((b-a).length)
    return {
        "command": "SOFT S X 1.2 0.05 (native proportional resize)",
        "radius_m": 0.05,
        "selected_vertex_displacement_m": max(displacements[1:5]),
        "max_other_displacement_m": max(displacements[:1] + displacements[5:]),
        "affected_vertices": sum(d > 1e-8 for d in displacements),
        "semantics": "SMOOTH falloff is distance-based in the current edit mesh; selected vertices get full scale and nearby vertices get a smooth weight. Radius is an absolute mesh-space distance, not a ring percentage.",
        "step_count_effect": "Replacing a normal S with SOFT keeps one selection + one transform step; it does not reduce step count. It can merge local contour tuning only when one radius/falloff genuinely replaces several independent selections.",
    }


def custom_pg_ps():
    results = {}
    for op, args, select_count in [
        ("PG", ["Z", "0.010", "0.050"], 4),
        ("PS", ["1.2", "0.050"], 4),
    ]:
        reset()
        ob = add_circle()
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="DESELECT")
        bm = bmesh.from_edit_mesh(ob.data)
        bm.verts.ensure_lookup_table()
        for v in list(bm.verts)[:select_count]:
            v.select_set(True)
        bm.select_flush_mode()
        before = [v.co.copy() for v in ob.data.vertices]
        step = {"op": op, "args": args, "near": None, "axis": None, "expect": {}}
        mesh_ops.edit(ob, step, {"v": [list(v) for v in before]})
        after = [v.co.copy() for v in ob.data.vertices]
        bpy.ops.object.mode_set(mode="OBJECT")
        moved = [(i, (b-a).length) for i, (a, b) in enumerate(zip(before, after)) if (b-a).length > 1e-9]
        results[op] = {
            "args": args,
            "moved_vertices": len(moved),
            "selected_max_move_m": max((d for i, d in moved if i < select_count), default=0.0),
            "neighbor_max_move_m": max((d for i, d in moved if i >= select_count), default=0.0),
            "semantics": "engine/mesh_ops.py PG/PS builds a KDTree from selected vertices and applies smoothstep weight by Euclidean distance; PG translates along one axis, PS scales about selected-vertex centroid.",
        }
    return results


def cap_topology():
    results = {}
    # FILL n-gon
    reset()
    ob = add_circle()
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.edge_face_add()
    bpy.ops.object.mode_set(mode="OBJECT")
    results["fill_ngon"] = mesh_report(ob)

    # Grid Fill on a fresh 16-edge loop.
    reset()
    ob = add_circle()
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    grid_error = None
    grid_props = []
    try:
        grid_props = list(bpy.ops.mesh.fill_grid.get_rna_type().properties.keys())
        bpy.ops.mesh.fill_grid()
    except Exception as exc:
        grid_error = f"{type(exc).__name__}: {exc}"
    bpy.ops.object.mode_set(mode="OBJECT")
    results["grid_fill"] = {"error": grid_error, "operator_properties": grid_props,
                            **mesh_report(ob)} if grid_error is None else {
        "error": grid_error, "operator_properties": grid_props}
    results["comparison"] = {
        "need": "If a quad-only toe/sole cap is required, Grid Fill needs a suitable boundary/grid context and the course engine currently has no GRID_FILL verb. FILL remains the only generic cap verb; a native-script probe cannot be promoted to a course step without a real command/key sequence.",
        "uv_note": "Both probes retain Blender's default UV layer, but neither performs a UV unwrap. UV seams/island layout therefore remain unvalidated; topology readiness is not a finished UV workflow.",
    }
    return results


def main():
    report = {
        "zero_z_scale": zero_z_scale(),
        "cursor_pivot": cursor_pivot(),
        "proportional_native": proportional_semantics(),
        "proportional_custom": custom_pg_ps(),
        "cap_topology": cap_topology(),
    }
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("ROUTE_OPT_PROBE_OK", out)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
