"""Research probe: can a normal reversal preserve the delivered FILL goblet?

blender -b <formal-model.blend> --python-exit-code 1 -P \
    courses/goblet/variants/solidify_normal_compat.py -- <new-report.json>
"""
import json
import sys
from collections import Counter
from pathlib import Path

import bpy
from mathutils.kdtree import KDTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from native_screw import cage_normals, evidence, nearest_errors, surface_samples


EPS = 2e-6
RADIAL_RAY = "0.0000,1.320"


def mesh_data(obj):
    """Get evaluated points and faces with mapped material names and smooth flags."""
    bpy.context.view_layer.update()
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        points = [evaluated.matrix_world @ v.co for v in mesh.vertices]
        faces = [
            (tuple(p.vertices), mesh.materials[p.material_index].name if len(mesh.materials) else None, p.use_smooth)
            for p in mesh.polygons
        ]
        return points, faces
    finally:
        evaluated.to_mesh_clear()


def oriented_keys(faces, index):
    out = Counter()
    for vertices, material, smooth in faces:
        ring = tuple(index[i] for i in vertices)
        start = ring.index(min(ring))
        out[ring[start:] + ring[:start], material, smooth] += 1
    return out


def compare_faces(reference, candidate):
    xyz, faces = reference
    other_xyz, other_faces = candidate
    tree = KDTree(len(xyz))
    for i, point in enumerate(xyz):
        tree.insert(point, i)
    tree.balance()
    matched = [tree.find(v) for v in other_xyz]
    mapping = [entry[1] for entry in matched]
    bijective = len(xyz) == len(mapping) == len(set(mapping))
    expected = oriented_keys(faces, range(len(xyz)))
    actual = oriented_keys(other_faces, mapping)
    return {
        "bijective": bijective,
        "max_mapping_error_m": max(entry[2] for entry in matched),
        "unmatched_oriented_faces": sum((expected - actual).values()) + sum((actual - expected).values()),
    }


def run():
    source = bpy.data.objects["高脚花器"]
    assert [m.type for m in source.modifiers] == ["SUBSURF", "SOLIDIFY"]
    assert source.modifiers[-1].offset == -1
    assert cage_normals(source.data)["side_radial_dot"] < -0.8
    base = evidence(source)
    samples, mesh = surface_samples(source), mesh_data(source)
    out = {
        "blender": bpy.app.version_string,
        "baseline": base,
        "baseline_cage_normals": cage_normals(source.data),
        "baseline_face_materials": dict(Counter(material or "(none)" for _, material, _ in mesh[1])),
    }
    for name, flip, offset in (("both", True, 1), ("only_normals", True, -1), ("only_offset", False, 1)):
        ob = source.copy()
        ob.data = source.data.copy()
        bpy.context.scene.collection.objects.link(ob)
        try:
            if flip:
                for polygon in ob.data.polygons:
                    polygon.flip()
                ob.data.update()
            ob.modifiers[-1].offset = offset
            report = evidence(ob)
            report["cage_normals"] = cage_normals(ob.data)
            report["offset"] = offset
            report["differential"] = nearest_errors(samples, surface_samples(ob))
            report["oriented_faces"] = compare_faces(mesh, mesh_data(ob))
            report["landing_delta_m"] = report["bounds"][2][0] - base["bounds"][2][0]
            same_rays = all(len(hits) == len(base["rays"][key]) for key, hits in report["rays"].items())
            report["ray_delta_m"] = (
                max(abs(a - b) for key, hits in report["rays"].items() for a, b in zip(hits, base["rays"][key]))
                if same_rays else None
            )
            out[name] = report
        finally:
            bpy.data.objects.remove(ob, do_unlink=True)
    return out


def check(out):
    base, both = out["baseline"], out["both"]
    assert both["cage_normals"]["side_radial_dot"] > 0.8
    assert both["topology"] == base["topology"]
    assert abs(both["signed_volume"] - base["signed_volume"]) < 1e-7
    assert both["nonadjacent_intersections"] == base["nonadjacent_intersections"] == 0
    for key in ("vertex_m", "face_center_m"):
        assert both["differential"][key] < EPS
    assert both["differential"]["normal_vector_distance"] < 1e-4
    assert both["oriented_faces"]["bijective"] and both["oriented_faces"]["max_mapping_error_m"] < EPS
    assert both["oriented_faces"]["unmatched_oriented_faces"] == 0
    assert both["ray_delta_m"] is not None and both["ray_delta_m"] < EPS
    assert abs(both["landing_delta_m"]) < EPS
    for name in ("only_normals", "only_offset"):
        candidate = out[name]
        assert candidate["differential"]["vertex_m"] > 0.01
        assert abs(candidate["rays"][RADIAL_RAY][-1] - base["rays"][RADIAL_RAY][-1]) > 0.01
        assert abs(candidate["landing_delta_m"]) > 0.01


if __name__ == "__main__":
    result = run()
    path = Path(sys.argv[sys.argv.index("--") + 1])
    with path.open("x", encoding="utf-8") as file:
        json.dump(result, file, ensure_ascii=False, indent=2)
    check(result)
    print("Normal reversal + opposite Solidify offset: compatibility checks passed")
