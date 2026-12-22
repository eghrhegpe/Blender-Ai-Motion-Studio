"""Exercise native editable Screw/Subdivision/Solidify against Goblet ring targets.
Run: blender -b -t 2 --factory-startup --python-exit-code 1 -P courses/goblet/variants/native_screw_edit.py -- /tmp/goblet-screw
"""
import json
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2]))
from engine.geometry_structure import signed_volume, surface_topology  # noqa: E402

EPS = 3e-6
STEM_BASE, STEM_TOP = .26, .76
DELTA = (STEM_TOP - STEM_BASE) * .2


def build(target):
    rings = [(r["radius"], r["z"]) for c in target["chapters"]
             if c["kind"] == "profile" for r in c["rings"]]
    end = next(c for c in target["chapters"] if c["kind"] == "finish")
    verts = [(0, 0, rings[0][1])] + [(r, 0, z) for r, z in rings]
    mesh = bpy.data.meshes.new("Editable meridian")
    mesh.from_pydata(verts, [(i, i + 1) for i in range(len(verts) - 1)], [])
    obj = bpy.data.objects.new("Goblet", mesh)
    bpy.context.collection.objects.link(obj)
    screw = obj.modifiers.new("Revolve meridian", "SCREW")
    screw.axis, screw.steps, screw.render_steps = "Z", target["segments"], target["segments"]
    screw.use_merge_vertices = True
    screw.use_normal_flip = True
    screw.use_smooth_shade = True
    sub = obj.modifiers.new("Smooth ceramic profile", "SUBSURF")
    sub.levels = sub.render_levels = end["subsurf"]
    solid = obj.modifiers.new("Interior wall thickness", "SOLIDIFY")
    solid.thickness, solid.offset = end["thickness"], end["offset"]
    return obj


def evaluate(obj):
    bpy.context.view_layer.update()
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = ev.to_mesh()
    try:
        return [tuple(v.co) for v in mesh.vertices], [tuple(p.vertices) for p in mesh.polygons]
    finally:
        ev.to_mesh_clear()


def solid_geometry(obj):
    xyz, faces = evaluate(obj)
    topo = surface_topology(len(xyz), faces)
    assert topo["connected_components"] == 1 and topo["boundary_edges"] == 0 and topo["nonmanifold_edges"] == 0, topo
    assert topo["euler"] == 2 and topo["orientation_consistent"], topo
    assert signed_volume(xyz, faces) > 0, "Screw has inward normals"
    return xyz, faces


def gap(xyz, faces, z):
    bvh = BVHTree.FromPolygons(xyz, faces)
    orig = Vector((0, 0, z))
    axis = Vector((1, 0, 0))
    inner = bvh.ray_cast(orig, axis)[0]
    assert inner is not None, "Cavity missing"
    outer = bvh.ray_cast(inner + axis * 1e-4, axis)[0]
    assert outer is not None, "Outer wall missing"
    return outer.x - inner.x, outer.x


def shift(vs, old, new, delta=0):
    assert len(old) == len(new)
    return max(abs(new[i][j] - old[i][j] - (delta if j == 2 else 0))
               for i in vs for j in range(3))


def run(out):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    target = json.loads((HERE / "vessel_target.json").read_text())
    obj = build(target)
    ref, faces = solid_geometry(obj)
    thickness, ref_outer = gap(ref, faces, 1.32)
    assert .018 < thickness < .025, thickness

    for vertex in obj.data.vertices:
        z = vertex.co.z
        if z > STEM_BASE:
            vertex.co.z += DELTA * min(1, (z - STEM_BASE) / (STEM_TOP - STEM_BASE))
    obj.data.update()
    tall, tall_faces = solid_geometry(obj)
    assert tall_faces == faces
    foot = [i for i, v in enumerate(ref) if v[2] <= .11]
    foot_shoulder = [i for i, v in enumerate(ref) if v[2] <= .13]
    bowl = [i for i, v in enumerate(ref) if v[2] >= 1.06]
    assert min(len(foot), len(bowl)) > 60, (len(foot), len(bowl))
    assert shift(foot, ref, tall) < EPS
    # Subdivision+Solidify may propagate minute normal changes into the shoulder.
    assert shift(foot_shoulder, ref, tall) < .00005
    assert shift(bowl, ref, tall, DELTA) < EPS

    solid = obj.modifiers[-1]
    solid.thickness = .03
    thicker, thicker_faces = solid_geometry(obj)
    assert thicker_faces == faces
    thick_gap, thick_outer = gap(thicker, faces, 1.32 + DELTA)
    assert .027 < thick_gap < .037 and thick_gap > thickness + .008
    assert abs(thick_outer - ref_outer) < EPS

    solid.show_viewport = False
    shell, shell_faces = evaluate(obj)
    topology = surface_topology(len(shell), shell_faces)
    assert topology["boundary_edges"] == target["segments"] * 2, topology
    assert shift(range(len(shell)), shell, thicker[:len(shell)]) < EPS, "Exterior moved"
    solid.offset = 1
    solid.show_viewport = True
    wrong_offset, wrong_faces = evaluate(obj)
    _, wrong_outer = gap(wrong_offset, wrong_faces, 1.32 + DELTA)
    assert wrong_outer - thick_outer > .02, "Negative offset test failed"
    solid.offset = -1
    solid.show_viewport = False
    assert shift([i for i in foot_shoulder if i < len(shell)], ref, tall) < EPS
    obj.modifiers[0].use_merge_vertices = False
    raw, raw_faces = evaluate(obj)
    cracked = surface_topology(len(raw), raw_faces)["boundary_edges"]
    assert cracked > topology["boundary_edges"], (cracked, topology)
    obj.modifiers[0].use_merge_vertices = True
    solid.show_viewport = True

    out.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out / "editable-goblet.blend"))
    bpy.ops.wm.open_mainfile(filepath=str(out / "editable-goblet.blend"))
    saved = bpy.data.objects["Goblet"]
    assert len(saved.data.vertices) == 14
    assert [m.type for m in saved.modifiers] == ["SCREW", "SUBSURF", "SOLIDIFY"]
    assert solid_geometry(saved) == (thicker, thicker_faces)
    saved.modifiers[-1].thickness = .025
    after, after_faces = solid_geometry(saved)
    updated_gap, updated_outer = gap(after, after_faces, 1.32 + DELTA)
    assert thickness < updated_gap < thick_gap
    assert abs(updated_outer - thick_outer) < EPS

    result = {
        "blender": bpy.app.version_string, "stem_added_m": DELTA,
        "unchanged_foot_vertices": len(foot), "rigid_bowl_vertices": len(bowl),
        "foot_max_error_m": shift(foot, ref, tall),
        "foot_through_shoulder_max_error_m": shift(foot_shoulder, ref, tall),
        "exterior_foot_through_shoulder_max_error_m": shift(
            [i for i in foot_shoulder if i < len(shell)], ref, tall
        ),
        "bowl_max_error_m": shift(bowl, ref, tall, DELTA),
        "wall_gaps_m": [thickness, thick_gap, updated_gap],
        "exterior_radii_m": [ref_outer, thick_outer, updated_outer],
        "open_shell_boundary_edges_merged_unmerged": [topology["boundary_edges"], cracked],
        "wrong_offset_exterior_delta_m": wrong_outer - thick_outer,
    }
    (out / "stem-wall-report.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    run(Path(sys.argv[sys.argv.index("--") + 1]).resolve())
