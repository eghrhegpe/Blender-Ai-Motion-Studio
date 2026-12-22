"""Blender probe: measure the evaluated final model of the goblet FILL lesson.

Open the built model.blend and run with Blender:

    blender -b courses/goblet/output/goblet/model.blend --python-exit-code 1 \
        --python courses/goblet/vessel_probe.py -- /tmp/goblet-probe.json

The formal 35-step FILL lesson is a thin shell produced by SUBSURF + SOLIDIFY.
Its geometry is measured with the same shared ``engine.vessel_geometry`` ruler
as the cavity baseline: top-ray seed + connected flood partition, face-centre /
normal-ray / exact triangle-triangle wall distances, single-loop mouth cap and
mesh volume, plus multi-resolution independent vertical-ray integration.
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from engine import geometry_structure as gs  # noqa: E402
from engine import vessel_geometry as vg  # noqa: E402


def evaluated_object():
    for name in ("高脚花器",):
        obj = bpy.data.objects.get(name)
        if obj is not None and obj.type == "MESH":
            break
    else:
        meshes = [o for o in bpy.context.scene.objects if o.type == "MESH"]
        if not meshes:
            raise SystemExit("no mesh object in model.blend")
        obj = meshes[0]
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    mesh = bpy.data.meshes.new_from_object(ev)
    mesh.transform(obj.matrix_world)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.normal_update()
    bpy.data.meshes.remove(mesh)
    return obj, bm


def topology(bm):
    coords = [tuple(v.co) for v in bm.verts]
    faces = [tuple(v.index for v in f.verts) for f in bm.faces]
    t = gs.surface_topology(len(coords), faces)
    boundary = t["boundary_edges"]
    nonmanifold = sum(1 for e in bm.edges if len(e.link_faces) != 2)
    wire = sum(1 for e in bm.edges if len(e.link_faces) == 0)
    closed = t["closed"]
    oriented = t["orientation_consistent"] if closed else False
    genus = t["genus"] if (closed and t["connected_components"] == 1 and oriented) else None
    return {"vertices": t["vertices"], "edges": t["edges"], "faces": t["faces"],
            "euler": t["euler"], "boundary_edges": boundary,
            "nonmanifold_edges": nonmanifold, "wire_edges": wire,
            "connected_components": t["connected_components"],
            "orientation_consistent": oriented, "closed": closed, "genus": genus}


def control_rings(obj):
    """Control-cage vertex rings (pre-modifier), grouped by height."""
    mw = obj.matrix_world
    pts = sorted((mw @ v.co for v in obj.data.vertices), key=lambda p: p.z)
    groups, cur = [], [pts[0]]
    for p in pts[1:]:
        if p.z - cur[-1].z > 0.01:
            groups.append(cur)
            cur = [p]
        else:
            cur.append(p)
    groups.append(cur)
    rings = []
    for group in groups:
        z = sum(p.z for p in group) / len(group)
        rs = [math.hypot(p.x, p.y) for p in group]
        rings.append({"z": round(z, 4), "r_min": round(min(rs), 4),
                      "r_max": round(max(rs), 4), "vertices": len(group)})
    return rings


def self_intersections(bm):
    """Pairs of non-adjacent faces whose triangles intersect."""
    tree = BVHTree.FromBMesh(bm, epsilon=0.0)
    pairs = tree.overlap(tree)
    bad = set()
    for a, b in pairs:
        if a == b:
            continue
        fa, fb = bm.faces[a], bm.faces[b]
        if set(fa.verts) & set(fb.verts):
            continue  # neighbours share edge/vertex by design
        bad.add((min(a, b), max(a, b)))
    sample = []
    for a, b in sorted(bad)[:5]:
        ca = bm.faces[a].calc_center_median()
        sample.append([[round(c, 4) for c in ca], [round(c, 4) for c in bm.faces[b].calc_center_median()]])
    return len(bad), sample


def hit(bvh, origin, direction, dist=10.0):
    loc, _n, index, _d = bvh.ray_cast(Vector(origin), Vector(direction), dist)
    return None if loc is None else (loc.x, loc.y, loc.z, index)


def rays(bvh, zmax):
    out = {"top_center": hit(bvh, (0, 0, zmax + 0.5), (0, 0, -1)),
           "bottom_center": hit(bvh, (0, 0, -0.5), (0, 0, 1)),
           "top_r0.30": hit(bvh, (0.30, 0, zmax + 0.5), (0, 0, -1)),
           "bottom_r0.30": hit(bvh, (0.30, 0, -0.5), (0, 0, 1)),
           "top_r0.05": hit(bvh, (0.05, 0, zmax + 0.5), (0, 0, -1)),
           "top_nx0.30": hit(bvh, (-0.30, 0, zmax + 0.5), (0, 0, -1)),
           "top_ny0.30": hit(bvh, (0, -0.30, zmax + 0.5), (0, 0, -1))}
    return {k: (None if v is None else {"x": round(v[0], 5), "y": round(v[1], 5), "z": round(v[2], 5)})
            for k, v in out.items()}


def bottom_profile(bvh, radii):
    profile = []
    for r in radii:
        h = hit(bvh, (r, 0, -0.5), (0, 0, 1))
        profile.append({"r": r, "z": None if h is None else round(h[2], 5)})
    return profile


def main():
    obj, bm = evaluated_object()
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    bvh = BVHTree.FromBMesh(bm, epsilon=0.0)
    coords = [tuple(v.co) for v in bm.verts]
    faces = [[v.index for v in f.verts] for f in bm.faces]
    rs = [math.hypot(c[0], c[1]) for c in coords]
    zs = [c[2] for c in coords]
    zmin, zmax, rmax = min(zs), max(zs), max(rs)
    height = zmax - zmin

    topo = topology(bm)
    nself, self_sample = self_intersections(bm)

    # Rays: preserve the formal lesson contract keys plus normalised probes.
    ztop = zmax + height + 0.5
    ray_hits = {
        "top_center": hit(bvh, (0, 0, ztop), (0, 0, -1)),
        "bottom_center": hit(bvh, (0, 0, zmin - 0.5), (0, 0, 1)),
        "top_r0.30": hit(bvh, (0.30, 0, ztop), (0, 0, -1)),
        "bottom_r0.30": hit(bvh, (0.30, 0, zmin - 0.5), (0, 0, 1)),
        "top_r0.05": hit(bvh, (0.05, 0, ztop), (0, 0, -1)),
        "top_nx0.30": hit(bvh, (-0.30, 0, ztop), (0, 0, -1)),
        "top_ny0.30": hit(bvh, (0, -0.30, ztop), (0, 0, -1)),
    }
    clean = lambda v: (None if v is None else
                       {"x": round(v[0], 5), "y": round(v[1], 5), "z": round(v[2], 5)})
    ray_hits = {k: clean(v) for k, v in ray_hits.items()}
    rays_norm = {}
    for pct in (0.10, 0.25, 0.50):
        r = pct * rmax
        rays_norm[f"top_r{int(pct * 100)}pct"] = clean(hit(bvh, (r, 0, ztop), (0, 0, -1)))
        rays_norm[f"bottom_r{int(pct * 100)}pct"] = clean(hit(bvh, (r, 0, zmin - 0.5), (0, 0, 1)))
    r = 0.50 * rmax
    rays_norm["top_nx50pct"] = clean(hit(bvh, (-r, 0, ztop), (0, 0, -1)))
    rays_norm["top_ny50pct"] = clean(hit(bvh, (0, -r, ztop), (0, 0, -1)))

    contact = {}
    for tol in (0.0005, 0.001, 0.002, 0.003, 0.005, 0.01, 0.015):
        chosen = [(r, z) for r, z in zip(rs, zs) if z <= zmin + tol]
        contact[f"{tol * 1000:g}mm"] = {
            "vertices": len(chosen),
            "max_r": round(max((r for r, _ in chosen), default=0.0), 4),
            "max_z": round(max((z for _, z in chosen), default=0.0), 5)}
    radii = [0, 0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.42, 0.44,
             0.46, 0.48, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9,
             0.95, 1.0]
    radii = sorted({round(r, 4) for r in radii if r <= rmax + 1e-6})
    profile = bottom_profile(bvh, radii)
    zc = profile[0]["z"]
    flat = {}
    for tol in (0.001, 0.002, 0.005, 0.01, 0.015):
        ok = [p["r"] for p in profile if p["z"] is not None and zc is not None and p["z"] <= zc + tol]
        flat[f"{tol * 1000:g}mm"] = max(ok) if ok else None

    stem = [(r, z) for r, z in zip(rs, zs) if 0.25 <= z <= 0.75 and r > 0.005]
    if stem:
        stem_min = min(stem, key=lambda p: p[0])
        stem_waist = {"min_r": round(stem_min[0], 5), "at_z": round(stem_min[1], 5),
                      "ratio_to_max_r": round(stem_min[0] / rmax, 5) if rmax else None}
    else:
        stem_waist = {"min_r": None, "at_z": None, "ratio_to_max_r": None}

    # Unified geometry partition: seed at the top-centre hit, flood the interior.
    seed_face = None
    if ray_hits.get("top_center") is not None:
        # Re-cast via the shared triangulated BVH so face ids match its triangulation.
        tris, owner = vg.triangulate(coords, faces)
        from engine import geometry_math as gm
        sh = gm.TriangleBVH(tris).ray_cast((0.0, 0.0, ztop), (0.0, 0.0, -1.0), 1e12)
        if sh is not None:
            seed_face = owner[sh[2]]
    part = vg.classify_vessel(coords, faces, mouth_dir=(0.0, 0.0, 1.0),
                              ray_origin=(0.0, 0.0, ztop), seed_face=seed_face)
    inner_ids = sorted(part["inner"])
    outer_ids = sorted(part["outer"])
    rim_ids = sorted(part["rim"])
    inner_comps = vg.subset_components(faces, inner_ids) if inner_ids else []
    outer_comps = vg.subset_components(faces, outer_ids) if outer_ids else []
    rim_comps = vg.subset_components(faces, rim_ids) if rim_ids else []
    loop_info = vg.boundary_loop_info(coords, faces, inner_ids) if inner_ids else {
        "boundary_edges": 0, "loops": [], "loop_count": 0, "all_closed": True}

    wall = {"inner_faces": len(inner_ids), "outer_faces": len(outer_ids),
            "face_center_nearest": None, "normal_ray": None, "true_min": None}
    cavity = {"volume_m3": None, "liters": None, "pre_cap": {"faces": 0},
              "post_cap": {"closed": False}, "crosscheck_grid": {}, "multi_resolution": []}
    if inner_ids and outer_ids:
        wall = vg.wall_metrics(coords, faces, inner_ids, outer_ids)
        cavity = vg.cavity_metrics(coords, faces, inner_ids,
                                   grid_sizes=(32, 64, 96, 192), primary_grid=96)
    wall["radial_distribution"] = []
    if cavity.get("volume_m3") and ray_hits.get("top_center"):
        floor_z = ray_hits["top_center"]["z"]
        zlist = [floor_z + (zmax - floor_z) * f for f in (0.15, 0.30, 0.45, 0.60, 0.75, 0.88)]
        wall["radial_distribution"] = vg.radial_wall_rows(
            coords, faces, inner_ids, outer_ids, zlist, x_start=3.0)
    wall["radial_wall_at_heights"] = vg.radial_wall_rows(
        coords, faces, inner_ids, outer_ids, [1.15, 1.30, 1.45, 1.60, 1.75, 1.85], x_start=3.0)
    inner_zs = [math.fsum(coords[v][2] for v in faces[i]) / len(faces[i]) for i in inner_ids]
    outer_zs = [math.fsum(coords[v][2] for v in faces[i]) / len(faces[i]) for i in outer_ids]
    wall["classification"] = {
        "inner_faces": len(inner_ids), "outer_faces": len(outer_ids),
        "rim_faces": len(rim_ids), "inner_components": len(inner_comps),
        "outer_components": len(outer_comps), "rim_components": len(rim_comps),
        "inner_min_z": None if not inner_zs else round(min(inner_zs), 4),
        "inner_max_z": None if not inner_zs else round(max(inner_zs), 4),
        "outer_min_z": None if not outer_zs else round(min(outer_zs), 4),
        "outer_max_z": None if not outer_zs else round(max(outer_zs), 4),
        "boundary_loops": loop_info["loop_count"],
        "boundary_loop_detail": loop_info["loops"],
        "boundary_edges": loop_info["boundary_edges"],
        "floor_face": part.get("floor_index"),
        "reason": part.get("reason"),
        "rim_band_m": part.get("rim_band_m"),
        "method": part.get("method"),
    }

    # Control cage rings: keep z-level groups for the formal contract; also run
    # the shared topological ring extractor for cross-course loop evidence.
    rings = control_rings(obj)
    mw = obj.matrix_world
    cage_verts = [tuple(mw @ v.co) for v in obj.data.vertices]
    cage_edges = [tuple(e.vertices) for e in obj.data.edges]
    loops_info = vg.control_cage_loops(cage_verts, cage_edges)

    evidence = {
        "object": "高脚花器",
        "schema": 2,
        "measurement_engine": "engine.vessel_geometry",
        "control_loops": loops_info,
        "control_rings": rings,
        "wall": wall,
        "cavity": cavity,
        "evaluated": topo,
        "self_intersections": {"pairs": nself, "sample_face_centers": self_sample},
        "rays": ray_hits,
        "rays_normalized": rays_norm,
        "bounds": {"z_min": round(zmin, 5), "z_max": round(zmax, 5), "max_radius": round(rmax, 5)},
        "contact": {"lowest_vertex_z": round(zmin, 5), "vertex_bands": contact,
                    "bottom_profile": profile, "flat_contact_radius": flat},
        "wall_thickness": wall["radial_wall_at_heights"],
        "stem_waist": stem_waist,
        "rim_top_band_vertices": len([z for z in zs if z >= zmax - 0.005]),
    }
    bm.free()
    text = json.dumps(evidence, ensure_ascii=False, indent=1)
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if args:
        Path(args[0]).write_text(text + "\n", encoding="utf-8")
    print("===VESSEL_PROBE===")
    print(text)
    print("===END_VESSEL_PROBE===")


if __name__ == "__main__":
    main()
