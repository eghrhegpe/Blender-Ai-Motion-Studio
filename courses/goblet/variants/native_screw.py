"""Test whether the official goblet cage can be edited as a native Screw profile.

Run inside Blender against the official lesson's exported model.blend:
  blender -b <model.blend> --python-exit-code 1 -P \
      courses/goblet/variants/native_screw.py -- <new evidence directory>
"""
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from engine import geometry_structure as gs
from engine.vessel_probe import evaluated_object, self_intersections, topology


def extract_profile(source):
    """Measure local cage rings; reject unsupported cages rather than guessing."""
    if any(abs(source.matrix_world[i][j] - (i == j)) > 1e-6
           for i in range(3) for j in range(3)) or any(abs(source.location[i]) > 1e-6 for i in (0, 1)):
        raise ValueError("expected an unrotated, unscaled vertical profile at the origin")
    by_height = defaultdict(list)
    for vertex in source.data.vertices:
        x, y, z = vertex.co
        by_height[round(z, 5)].append((x, y, z))
    profile = []
    for _, ring in sorted(by_height.items()):
        radii = [math.hypot(x, y) for x, y, _ in ring]
        # Check not only circularity but the seam phase and all 32 angular slots.
        slots = [((math.atan2(y, x) / math.tau) * 32) for x, y, _ in ring]
        if (len(ring) != 32 or max(radii) - min(radii) > 2e-6
                or any(abs(slot - round(slot)) > 2e-5 for slot in slots)
                or len({round(slot) % 32 for slot in slots}) != 32):
            raise ValueError("expected circular 32-vertex rings")
        profile.append((sum(radii) / len(ring), sum(p[2] for p in ring) / len(ring)))
    if len(profile) != 13 or sorted(len(f.vertices) for f in source.data.polygons).count(32) != 1:
        raise ValueError("expected the formal 13-ring mesh with its filled base")
    return [(0.0, profile[0][1]), *profile]


def build(source, profile, name, *, merge=True, flip=False, dissolve=False, final=True):
    """Build the live native candidate without changing the source object."""
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(r, 0.0, z) for r, z in profile],
                     [(i, i + 1) for i in range(len(profile) - 1)], [])
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.matrix_world = source.matrix_world.copy()
    for material in source.data.materials:
        mesh.materials.append(material)
    screw = obj.modifiers.new("Revolve profile", "SCREW")
    screw.axis = "Z"
    screw.angle = math.tau
    screw.steps = screw.render_steps = 32
    screw.use_merge_vertices = merge
    screw.merge_threshold = 1e-5
    screw.use_normal_calculate = False
    # Match the source cage's inward orientation, NOT the usual outward shell
    # orientation. Reversing it would reverse the effective Solidify offset.
    screw.use_normal_flip = flip
    screw.use_smooth_shade = True
    if dissolve:
        planar = obj.modifiers.new("Restore planar foot cap", "DECIMATE")
        planar.decimate_type = "DISSOLVE"
        # Only the triangulated foot cap is coplanar in this particular
        # profile; dissolving its spokes recovers the original 32-gon.
        planar.angle_limit = 1e-3
        planar.delimit = set()
    if final:
        if [m.type for m in source.modifiers] != ["SUBSURF", "SOLIDIFY"]:
            raise ValueError("unexpected formal goblet modifier stack")
        for old, properties in zip(source.modifiers, (
            ("subdivision_type", "levels", "render_levels", "boundary_smooth",
             "use_creases", "use_limit_surface", "quality"),
            ("thickness", "offset", "use_rim", "use_rim_only",
             "use_even_offset", "use_quality_normals", "thickness_clamp"),
        )):
            new = obj.modifiers.new(old.name, old.type)
            for prop in properties:
                setattr(new, prop, getattr(old, prop))
    return obj


def evidence(obj):
    bpy.context.view_layer.update()
    _, bm = evaluated_object(obj.name)
    try:
        bm.verts.index_update()
        bm.faces.ensure_lookup_table()
        bm.faces.index_update()
        verts = [tuple(v.co) for v in bm.verts]
        faces = [tuple(v.index for v in f.verts) for f in bm.faces]
        tree = BVHTree.FromBMesh(bm, epsilon=0)
        def hits(origin, axis):
            start, direction = Vector(origin), Vector(axis).normalized()
            out, cursor = [], start.copy()
            for _ in range(6):
                loc, _, _, _ = tree.ray_cast(cursor, direction, 5)
                if loc is None:
                    break
                out.append((loc - start).dot(direction))
                cursor = loc + direction * 1e-5
            return out
        rays = {}
        for angle in (0.0, math.pi / 32, math.pi / 2):
            for z in (0.025, 0.04, 0.08, 0.12, 0.20, 0.41, 0.65, 0.88, 1.10, 1.28, 1.32, 1.78, 1.84):
                rays[f"{angle:.4f},{z:.3f}"] = hits((0, 0, z), (math.cos(angle), math.sin(angle), 0))
        for r in (0.0, 0.05, 0.2, 0.3, 0.43, 0.49):
            rays[f"axis_down:{r}"] = hits((r, 0, 2.2), (0, 0, -1))
        topo = topology(bm)
        return dict(topology=topo, degenerate_faces=sum(f.calc_area() < 1e-10 for f in bm.faces),
                    signed_volume=gs.signed_volume(verts, faces), bounds=[[min(a), max(a)] for a in zip(*verts)],
                    nonadjacent_intersections=self_intersections(bm)[0], rays=rays,
                    fully_horizontal_faces=sum(abs(f.normal.z) > 0.999999 for f in bm.faces))
    finally:
        bm.free()


def surface_samples(obj):
    """Full evaluated vertex cloud and oriented polygon-centre samples."""
    _, bm = evaluated_object(obj.name)
    try:
        return [v.co.copy() for v in bm.verts], [(f.calc_center_median(), f.normal.copy()) for f in bm.faces]
    finally:
        bm.free()


def nearest_errors(canonical, candidate):
    """Report 2-way nearest distances and corresponding oriented face normals."""
    def compare(a, b):
        def index(points):
            tree = KDTree(len(points))
            for i, point in enumerate(points):
                tree.insert(point, i)
            tree.balance()
            return tree
        vertices = index(b[0])
        face_centers = index([c for c, _ in b[1]])
        vertex_distance = max(vertices.find(v)[2] for v in a[0])
        nearest_faces = [(face_centers.find(c), n) for c, n in a[1]]
        face_distance = max(hit[2] for hit, _ in nearest_faces)
        normal_difference = max((n - b[1][hit[1]][1]).length for hit, n in nearest_faces)
        return vertex_distance, face_distance, normal_difference
    return {k: v for k, v in zip(("vertex_m", "face_center_m", "normal_vector_distance"),
                                map(max, zip(compare(canonical, candidate), compare(candidate, canonical))))}


def show_only(obj, retained):
    bpy.ops.object.select_all(action="DESELECT")
    for item in retained:
        item.hide_render = item is not obj
        item.hide_set(item is not obj)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def cage_normals(mesh):
    """Check the signed orientation before Solidify, not just final topology."""
    bottom = min(mesh.polygons, key=lambda face: face.center.z)
    side = min(mesh.polygons, key=lambda face: abs(face.center.z - 1.30))
    radial = Vector((side.center.x, side.center.y, 0)).normalized()
    return {"bottom_z": bottom.normal.z, "side_radial_dot": side.normal.dot(radial)}


def screw_cage_normals(obj):
    dg = bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(dg)
    mesh = evaluated.to_mesh()
    try:
        return cage_normals(mesh)
    finally:
        evaluated.to_mesh_clear()


def solidify_witness(obj, enabled):
    """Distinguish offset direction with actual radial and axis ray hits."""
    solid = obj.modifiers[-1]
    if solid.type != "SOLIDIFY":
        raise ValueError("expected Solidify last")
    old = solid.show_viewport
    solid.show_viewport = enabled
    try:
        report = evidence(obj)
        return {k: report["rays"][k] for k in ("0.0000,1.320", "axis_down:0.0")}
    finally:
        solid.show_viewport = old


def verify_reopened(path):
    """Verify a live wall edit and a planar support-ring negative on disk."""
    bpy.ops.wm.open_mainfile(filepath=str(path))
    reference = bpy.data.objects["高脚花器"]
    obj = bpy.data.objects["screw_exact"]
    before = evidence(obj)
    original = [tuple(v.co) for v in obj.data.vertices]
    profile = [(r, z) for r, _, z in original]
    # An intentionally collinear new point adds one ring to native Screw.
    i = 9
    a, b = profile[i - 1:i + 1]
    profile.insert(i, ((a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5))
    plain = build(reference, profile, "Added support ring before Dissolve", final=False)
    with_dissolve = build(reference, profile, "Added support ring after Dissolve", dissolve=True)
    raw = evidence(plain)["topology"]
    neutral = evidence(with_dissolve)
    neutral_diff = nearest_errors(surface_samples(obj), surface_samples(with_dissolve))
    assert raw["faces"] == 448 and neutral["topology"] == before["topology"]
    assert neutral_diff["vertex_m"] < 2e-6  # the support ring was optimized away
    obj.modifiers[-1].thickness = 0.024
    after = evidence(obj)
    ray = "0.0000,1.320"
    assert [tuple(v.co) for v in obj.data.vertices] == original
    assert after["rays"][ray][0] == before["rays"][ray][0]
    assert after["rays"][ray][1] > before["rays"][ray][1] + 0.003
    assert after["topology"] == before["topology"] and after["nonadjacent_intersections"] == 0
    return {"wall_before": before["rays"][ray], "wall_after": after["rays"][ray],
            "collinear_point_count": len(profile), "collinear_raw_faces": raw["faces"],
            "collinear_final_faces": neutral["topology"]["faces"], "collinear_differential": neutral_diff}


def main():
    output = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
    output.mkdir(parents=True, exist_ok=True)
    for artifact in ("screw.blend", "screw-exact.blend", "native-screw.json"):
        if (output / artifact).exists():
            raise FileExistsError(f"use a fresh evidence directory: {output / artifact}")
    source = bpy.data.objects["高脚花器"]
    profile = extract_profile(source)
    findings = {"blender": bpy.app.version_string, "profile": profile, "formal": evidence(source),
                "formal_cage_normals": cage_normals(source.data),
                "formal_without_solidify": solidify_witness(source, False)}
    formal_samples = surface_samples(source)
    keep = {}
    for key, kwargs in (
        ("screw", {}),
        ("screw_open", {"final": False}),
        ("merge_off", {"merge": False, "final": False}),
        ("reverse_normals_open", {"flip": True, "final": False}),
        ("reverse_normals", {"flip": True}),
        ("screw_exact", {"dissolve": True}),
    ):
        obj = build(source, profile, key, **kwargs)
        findings[key] = evidence(obj)
        if key in {"screw_open", "reverse_normals_open"}:
            findings[key]["cage_normals"] = screw_cage_normals(obj)
        if key in {"reverse_normals", "screw_exact"}:
            findings[key]["without_solidify"] = solidify_witness(obj, False)
        if key in {"screw", "reverse_normals", "screw_exact"}:
            findings[key]["differential"] = nearest_errors(formal_samples, surface_samples(obj))
        if key in {"screw", "screw_exact"}:
            keep[key] = obj
        else:
            bpy.data.objects.remove(obj, do_unlink=True)
    formal, exact = findings["formal"], findings["screw_exact"]
    for mesh in (formal, exact, findings["screw"]):
        t = mesh["topology"]
        assert t["closed"] and t["euler"] == 2 and t["connected_components"] == 1 and t["orientation_consistent"]
        assert t["wire_edges"] == mesh["degenerate_faces"] == mesh["nonadjacent_intersections"] == 0
    assert findings["screw_open"]["topology"]["boundary_edges"] == 32  # open rim only
    assert findings["merge_off"]["topology"]["boundary_edges"] == 64   # adds collapsed but unwelded axis
    for normals in (findings["formal_cage_normals"], findings["screw_open"]["cage_normals"]):
        assert normals["bottom_z"] > 0.999 and normals["side_radial_dot"] < -0.8
    reversed_normals = findings["reverse_normals_open"]["cage_normals"]
    assert reversed_normals["bottom_z"] < -0.89 and reversed_normals["side_radial_dot"] > 0.8
    for report, no_solid in ((formal, findings["formal_without_solidify"]),
                             (exact, exact["without_solidify"])):
        for ray in ("0.0000,1.320", "axis_down:0.0"):
            assert len(no_solid[ray]) == 1
            first, second = report["rays"][ray]
            assert abs(no_solid[ray][0] - first) < 2e-6 and second - first > 0.019
    assert exact["topology"] == formal["topology"]
    assert abs(exact["signed_volume"] - formal["signed_volume"]) < 1e-7
    assert exact["differential"]["vertex_m"] < 2e-6 and exact["differential"]["face_center_m"] < 2e-6
    assert exact["differential"]["normal_vector_distance"] < 1e-4
    assert findings["reverse_normals"]["differential"]["vertex_m"] > 0.01
    assert findings["screw"]["differential"]["vertex_m"] > 0.01
    assert all(len(exact["rays"][k]) == len(hits) for k, hits in formal["rays"].items())
    exact["max_ray_hit_delta_m"] = max(abs(x - y) for k, a in exact["rays"].items()
                                       for x, y in zip(a, formal["rays"][k]))
    assert exact["max_ray_hit_delta_m"] < 2e-6

    retained = [source, *keep.values()]
    for key, artifact in (("screw", "screw.blend"), ("screw_exact", "screw-exact.blend")):
        show_only(keep[key], retained)
        bpy.ops.wm.save_as_mainfile(filepath=str(output / artifact))
    findings["reopened"] = verify_reopened(output / "screw-exact.blend")
    (output / "native-screw.json").write_text(json.dumps(findings, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
