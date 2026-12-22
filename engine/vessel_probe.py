"""Shared Blender-side vessel probe harness for schema-2 evidence.

Course entry points (``courses/goblet/vessel_probe.py`` and
``courses/goblet_cavity/vessel_probe.py``) stay thin: each passes a profile
that selects the optional compatibility views kept for that lesson.  Every
measurement is delegated to the Blender-free rulers in
``engine.vessel_geometry`` / ``engine.geometry_structure`` so the formal FILL
goblet and the cavity baseline are probed by the same code.

Run inside Blender through a course entry point:

    blender -b <model.blend> --python-exit-code 1 \
        --python courses/goblet/vessel_probe.py -- /tmp/goblet-probe.json
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from engine import geometry_structure as gs
from engine import vessel_geometry as vg

DEFAULT_PROFILE = {
    "object": None,          # mesh object to evaluate; None -> first mesh in the scene
    "control_rings": "z_levels",  # "z_levels": raw pre-modifier height groups; "loops_compat": grouped cage loops
    "radial_scan": False,    # emit the 48-band radial scan used by the cavity baseline
}

RING_GAP_M = 0.01
STEM_Z_WINDOW = (0.25, 0.75)
WALL_THICKNESS_HEIGHTS = (1.15, 1.30, 1.45, 1.60, 1.75, 1.85)


def evaluated_object(name=None):
    obj = bpy.data.objects.get(name) if name else None
    if obj is None or obj.type != "MESH":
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


# ---------------------------------------------------------------- topology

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


def control_loops(obj):
    """Feed the pre-modifier control cage to the shared L2 loop extractor."""
    mw = obj.matrix_world
    verts = [tuple(mw @ v.co) for v in obj.data.vertices]
    edges = [tuple(e.vertices) for e in obj.data.edges]
    return vg.control_cage_loops(verts, edges)


def control_rings(obj):
    """Legacy view: control-cage vertex rings grouped by height."""
    mw = obj.matrix_world
    pts = sorted((mw @ v.co for v in obj.data.vertices), key=lambda p: p.z)
    groups, cur = [], [pts[0]]
    for p in pts[1:]:
        if p.z - cur[-1].z > RING_GAP_M:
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


def rings_from_loops(loops_info):
    """Compatibility view: z-level groups (r_min/r_max merged at the rim)."""
    levels = {}
    for lp in loops_info["loops"]:
        key = round(lp["z"], 2)
        cur = levels.setdefault(key, {"z": lp["z"], "r_min": lp["r_min"],
                                      "r_max": lp["r_max"], "vertices": 0, "loops": 0})
        cur["r_min"] = min(cur["r_min"], lp["r_min"])
        cur["r_max"] = max(cur["r_max"], lp["r_max"])
        cur["vertices"] += lp["vertices"]
        cur["loops"] += 1
    return [levels[k] for k in sorted(levels)]


# ------------------------------------------------------------------- probe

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
            continue
        bad.add((min(a, b), max(a, b)))
    sample = []
    for a, b in sorted(bad)[:5]:
        ca = bm.faces[a].calc_center_median()
        sample.append([[round(c, 4) for c in ca], [round(c, 4) for c in bm.faces[b].calc_center_median()]])
    return len(bad), sample


def hit(bvh, origin, direction, dist=10.0):
    loc, _n, index, _d = bvh.ray_cast(Vector(origin), Vector(direction), dist)
    return None if loc is None else (loc.x, loc.y, loc.z, index)


def rays(bvh, zmin, zmax, rmax):
    """Axis / offset ray hits plus normalised-radius probes."""
    ztop = zmax + (zmax - zmin) + 0.5
    out = {"top_center": hit(bvh, (0, 0, ztop), (0, 0, -1)),
           "bottom_center": hit(bvh, (0, 0, zmin - 0.5), (0, 0, 1)),
           "top_r0.30": hit(bvh, (0.30, 0, ztop), (0, 0, -1)),
           "bottom_r0.30": hit(bvh, (0.30, 0, zmin - 0.5), (0, 0, 1)),
           "top_r0.05": hit(bvh, (0.05, 0, ztop), (0, 0, -1)),
           "top_nx0.30": hit(bvh, (-0.30, 0, ztop), (0, 0, -1)),
           "top_ny0.30": hit(bvh, (0, -0.30, ztop), (0, 0, -1))}
    norm = {}
    for pct in (0.10, 0.25, 0.50):
        r = pct * rmax
        norm[f"top_r{int(pct * 100)}pct"] = hit(bvh, (r, 0, ztop), (0, 0, -1))
        norm[f"bottom_r{int(pct * 100)}pct"] = hit(bvh, (r, 0, zmin - 0.5), (0, 0, 1))
    r = 0.50 * rmax
    norm["top_nx50pct"] = hit(bvh, (-r, 0, ztop), (0, 0, -1))
    norm["top_ny50pct"] = hit(bvh, (0, -r, ztop), (0, 0, -1))
    clean = lambda v: (None if v is None else
                       {"x": round(v[0], 5), "y": round(v[1], 5), "z": round(v[2], 5)})
    return {k: clean(v) for k, v in out.items()}, {k: clean(v) for k, v in norm.items()}


def bottom_profile(bvh, radii, zmin):
    profile = []
    for r in radii:
        h = hit(bvh, (r, 0, zmin - 0.5), (0, 0, 1))
        profile.append({"r": round(r, 4), "z": None if h is None else round(h[2], 5)})
    return profile


def radial_scan_rows(rs, zs, zmin, height, nscan=48):
    scan = []
    for k in range(nscan):
        z0, z1 = height * k / nscan + zmin, height * (k + 1) / nscan + zmin
        band = [(r, z) for r, z in zip(rs, zs) if z0 <= z <= z1 and r > 0.005]
        scan.append({"z0": round(z0, 4), "z1": round(z1, 4),
                     "r_min": None if not band else round(min(r for r, _ in band), 5),
                     "r_max": None if not band else round(max(r for r, _ in band), 5)})
    return scan


def build_evidence(obj, bm, profile):
    """Measure the evaluated mesh in ``bm`` and return the schema-2 evidence dict."""
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    bvh = BVHTree.FromBMesh(bm, epsilon=0.0)
    coords = [tuple(v.co) for v in bm.verts]
    faces = [[v.index for v in f.verts] for f in bm.faces]
    zs = [c[2] for c in coords]
    rs = [math.hypot(c[0], c[1]) for c in coords]
    zmin, zmax, rmax = min(zs), max(zs), max(rs)
    height = zmax - zmin

    topo = topology(bm)
    nself, self_sample = self_intersections(bm)
    ray_hits, rays_norm = rays(bvh, zmin, zmax, rmax)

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
    profile_rows = bottom_profile(bvh, radii, zmin)
    zc = profile_rows[0]["z"]
    flat = {}
    for tol in (0.001, 0.002, 0.005, 0.01, 0.015):
        ok = [p["r"] for p in profile_rows if p["z"] is not None and zc is not None and p["z"] <= zc + tol]
        flat[f"{tol * 1000:g}mm"] = max(ok) if ok else None

    scan = radial_scan_rows(rs, zs, zmin, height) if profile.get("radial_scan") else None

    lo_z, hi_z = STEM_Z_WINDOW
    stem = [(r, z) for r, z in zip(rs, zs) if lo_z <= z <= hi_z and r > 0.005]
    if stem:
        stem_min = min(stem, key=lambda p: p[0])
        stem_waist = {"min_r": round(stem_min[0], 5), "at_z": round(stem_min[1], 5),
                      "ratio_to_max_r": round(stem_min[0] / rmax, 5) if rmax else None}
    else:
        stem_waist = {"min_r": None, "at_z": None, "ratio_to_max_r": None}

    # Unified geometry partition: top-centre ray seed, then flood the interior.
    part = vg.classify_vessel(coords, faces,
                              mouth_dir=(0.0, 0.0, 1.0),
                              ray_origin=(0.0, 0.0, zmax + height + 0.5))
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
    if inner_ids:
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
        coords, faces, inner_ids, outer_ids, list(WALL_THICKNESS_HEIGHTS), x_start=3.0)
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

    loops_info = control_loops(obj)
    rings_mode = profile.get("control_rings", "z_levels")
    if rings_mode == "loops_compat":
        rings = rings_from_loops(loops_info)
    elif rings_mode == "z_levels":
        rings = control_rings(obj)
    else:
        raise ValueError(f"unknown control_rings mode: {rings_mode!r}")

    evidence = {
        "object": profile.get("object") or obj.name,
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
                    "bottom_profile": profile_rows, "flat_contact_radius": flat},
        "wall_thickness": wall["radial_wall_at_heights"],
    }
    if scan is not None:
        evidence["radial_scan"] = scan
    evidence["stem_waist"] = stem_waist
    evidence["rim_top_band_vertices"] = len([z for z in zs if z >= zmax - 0.005])
    return evidence


def main(profile=None):
    profile = dict(DEFAULT_PROFILE, **(profile or {}))
    obj, bm = evaluated_object(profile.get("object"))
    evidence = build_evidence(obj, bm, profile)
    bm.free()
    text = json.dumps(evidence, ensure_ascii=False, indent=1)
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if args:
        Path(args[0]).write_text(text + "\n", encoding="utf-8")
    print("===VESSEL_PROBE===")
    print(text)
    print("===END_VESSEL_PROBE===")