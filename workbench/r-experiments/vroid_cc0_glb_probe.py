# -*- coding: utf-8 -*-
"""Blender-side r-acceptance/v1 probe for the R2 CC0 VRoid + lochara GLB.

Run inside Blender 5.2 (factory startup is fine; no extension needed):

  /home/user/bin/blender -b --factory-startup -P workbench/r-experiments/vroid_cc0_glb_probe.py -- \
      --glb <jk-cc0.glb> --out <glb-probe.json>

Measures the *actual* imported GLB with the shared probes in acceptance_probes.py:
topology, evaluated self-intersection, existing UV layers, skin weights, and
four lower-body poses using the Mixamo bone names produced by lochara.
"""
from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import acceptance_probes as probes  # noqa: E402


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = Path("build/round3/r2-vroid-cc0-glb-probe.json")
    glb = None
    pose_glb = None
    i = 0
    while i < len(argv):
        if argv[i] == "--glb":
            glb = Path(argv[i + 1]); i += 2
        elif argv[i] == "--pose-glb":
            pose_glb = Path(argv[i + 1]); i += 2
        elif argv[i] == "--out":
            out = Path(argv[i + 1]); i += 2
        else:
            i += 1
    if glb is None:
        raise SystemExit("--glb is required")
    return glb, pose_glb, out


def _sum_keys(dicts, keys):
    return {k: sum(int(d.get(k) or 0) for d in dicts) for k in keys}


def uv_overlap_by_material(obj, raster=512):
    """UV overlap within each material (VRoid meshes reuse 0..1 across separate textures).

    The shared ``probes.uv_metrics`` rasterises all faces together, so a
    multi-material mesh (e.g. Body: skin + cloth + shoes, each with its own
    texture) looks like 90%+ overlap. That is cross-texture atlas reuse, not a
    UV bug. This helper keeps the same fan/raster census but groups by material.
    """
    me = obj.data
    if not me.uv_layers:
        return {}
    uv = me.uv_layers.active.data
    groups = {}
    for poly in me.polygons:
        mat_name = me.materials[poly.material_index].name if poly.material_index < len(me.materials) and me.materials[poly.material_index] else f"mat{poly.material_index}"
        ls, n = poly.loop_start, poly.loop_total
        p2 = [tuple(uv[ls + k].uv) for k in range(n)]
        groups.setdefault(mat_name, [])
        for k in range(1, n - 1):
            groups[mat_name].append((p2[0], p2[k], p2[k + 1]))
    out = {}
    total_cover = total_overlap = 0
    for mat_name, tris in sorted(groups.items()):
        cover = np.zeros((raster, raster), dtype=np.uint16)
        for a, b, c in tris:
            minx = max(0, int(math.floor(min(a[0], b[0], c[0]) * raster)))
            maxx = min(raster - 1, int(math.floor(max(a[0], b[0], c[0]) * raster)))
            miny = max(0, int(math.floor(min(a[1], b[1], c[1]) * raster)))
            maxy = min(raster - 1, int(math.floor(max(a[1], b[1], c[1]) * raster)))
            if minx > maxx or miny > maxy:
                continue
            xs = (np.arange(minx, maxx + 1) + 0.5) / raster
            ys = (np.arange(miny, maxy + 1) + 0.5) / raster
            gx, gy = np.meshgrid(xs, ys)
            denom = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
            if abs(denom) < 1e-18:
                continue
            w0 = ((b[1] - c[1]) * (gx - c[0]) + (c[0] - b[0]) * (gy - c[1])) / denom
            w1 = ((c[1] - a[1]) * (gx - c[0]) + (a[0] - c[0]) * (gy - c[1])) / denom
            w2 = 1.0 - w0 - w1
            inside = (w0 >= -1e-9) & (w1 >= -1e-9) & (w2 >= -1e-9)
            if inside.any():
                cover[miny:maxy + 1, minx:maxx + 1][inside] += 1
        covered = int((cover >= 1).sum())
        overlap = int((cover >= 2).sum())
        out[mat_name] = {"uv_triangles": len(tris), "covered_pixels": covered,
                         "overlap_pixels": overlap,
                         "overlap_area_ratio": round(overlap / covered, 8) if covered else 0.0}
        total_cover += covered
        total_overlap += overlap
    out["_weighted_overlap_area_ratio"] = round(total_overlap / total_cover, 8) if total_cover else 0.0
    return out


def main():
    glb_path, pose_glb, out_path = parse_args()
    t_all = time.perf_counter()
    phases = {}

    bpy.ops.wm.read_homefile(use_empty=True)
    t0 = time.perf_counter()
    bpy.ops.import_scene.gltf(filepath=str(glb_path))
    bpy.context.view_layer.update()
    phases["import_glb_s"] = round(time.perf_counter() - t0, 3)

    # Blender's glTF importer creates an ``Icosphere`` custom bone-shape helper
    # (42 v / 80 f, no skin weights). It is not part of the GLB (the file has
    # 3 meshes) and lochara's own stage_render excludes it too; drop it here.
    excluded_helpers = sorted(o.name for o in bpy.data.objects if o.type == "MESH" and o.name == "Icosphere")
    meshes = sorted([o for o in bpy.data.objects if o.type == "MESH" and o.name != "Icosphere"], key=lambda o: o.name)
    arms = [o for o in bpy.data.objects if o.type == "ARMATURE"]
    if not meshes or not arms:
        raise SystemExit(f"expected meshes+armature in GLB, got meshes={len(meshes)} arms={len(arms)}")
    arm = max(arms, key=lambda o: len(o.data.bones))

    # ---- topology (per mesh + aggregate)
    t0 = time.perf_counter()
    topo_meshes = {}
    raw = []
    for o in meshes:
        m = probes.topology_metrics(o)
        topo_meshes[o.name] = {
            "base": m["base"], "evaluated": m["evaluated"],
            "modifiers": m["modifiers"], "materials": m["materials"],
        }
        raw.append(m)
    phases["probe_topology_s"] = round(time.perf_counter() - t0, 3)
    base = _sum_keys([m["base"] for m in raw],
                     ("verts", "faces", "tris", "quads", "ngons", "nonmanifold_edges",
                      "boundary_edges", "degenerate_faces", "loose_verts"))
    base["quad_ratio"] = round(base["quads"] / base["faces"], 6) if base["faces"] else None
    base["tri_ratio"] = round((base["tris"] + 2 * base["ngons"]) / base["faces"], 6) if base["faces"] else None
    evs = [m["evaluated"] for m in raw]
    evaluated = {
        "tris": sum(e["tris"] for e in evs),
        "self_intersection_pairs": sum(e["self_intersection_pairs"] for e in evs),
        "bbox_min": [round(min(e["bbox_min"][i] for e in evs), 4) for i in range(3)],
        "bbox_max": [round(max(e["bbox_max"][i] for e in evs), 4) for i in range(3)],
        "volume_m3_sum": round(sum(e.get("volume_m3", 0.0) for e in evs), 8),
        "self_intersection_by_mesh": {o.name: topo_meshes[o.name]["evaluated"]["self_intersection_pairs"] for o in meshes},
    }

    # ---- existing UV layers (no re-unwrap)
    t0 = time.perf_counter()
    uv_meshes = {}
    for o in meshes:
        uv_meshes[o.name] = probes.uv_metrics(o, resolution=2048, raster=512)
        uv_meshes[o.name]["overlap_by_material"] = uv_overlap_by_material(o, raster=512)
    phases["probe_uv_s"] = round(time.perf_counter() - t0, 3)
    uvs = [uv_meshes[o.name] for o in meshes if uv_meshes[o.name].get("uv_layer")]
    total_uv_tris = sum(u.get("uv_triangles", 0) for u in uvs)
    if uvs:
        uv = {
            "uv_layer": ",".join(sorted({u["uv_layer"] for u in uvs})),
            "islands": sum(u.get("islands", 0) for u in uvs),
            "overlap_area_ratio": round(sum(u["overlap_by_material"]["_weighted_overlap_area_ratio"] * u.get("uv_triangles", 0)
                                             for u in uvs) / total_uv_tris, 8) if total_uv_tris else 0.0,
            "overlap_area_ratio_all_materials_raw": max(u.get("overlap_area_ratio", 0.0) for u in uvs),
            "flipped_fraction": round(sum(u.get("flipped_fraction", 0.0) * u.get("uv_triangles", 0) for u in uvs)
                                      / total_uv_tris, 6) if total_uv_tris else None,
            "stretch_p95": max(u.get("stretch_p95", 0.0) for u in uvs),
            "density_px_per_m_median": round(sum(u.get("density_px_per_m_median", 0.0) * u.get("uv_triangles", 0)
                                                 for u in uvs) / total_uv_tris, 1) if total_uv_tris else None,
            "aggregation": "overlap_area_ratio = UV-triangle-weighted per-material overlap (VRoid meshes reuse 0..1 across several separately textured materials, so cross-material overlap is expected); islands summed; stretch_p95 = max over meshes; flipped_fraction & density = UV-triangle-weighted; raw per-mesh + per-material tables below",
            "per_mesh": uv_meshes,
        }
    else:
        uv = {"uv_layer": None, "islands": None, "overlap_area_ratio": None,
              "flipped_fraction": None, "stretch_p95": None,
              "density_px_per_m_median": None, "per_mesh": uv_meshes}

    # ---- skin weights (bone-named vertex groups only)
    t0 = time.perf_counter()
    wm = {}
    for o in meshes:
        wm[o.name] = probes.weight_metrics(o, arm)
    phases["probe_weights_s"] = round(time.perf_counter() - t0, 3)
    wv = [w for w in wm.values()]
    weighted_n = sum(w["vertices"] - w["unweighted_vertices"] for w in wv)
    weights = {
        "armature_bones": len(arm.data.bones),
        "vertices": sum(w["vertices"] for w in wv),
        "unweighted_vertices": sum(w["unweighted_vertices"] for w in wv),
        "max_influences": max(w["max_influences"] for w in wv),
        "mean_influences": round(sum(w["mean_influences"] * (w["vertices"] - w["unweighted_vertices"])
                                     for w in wv) / weighted_n, 3) if weighted_n else 0.0,
        "over4_fraction": round(sum(w["over4_fraction"] * w["vertices"] for w in wv)
                                / max(1, sum(w["vertices"] for w in wv)), 4),
        "weight_sum_min": min(w["weight_sum_min"] for w in wv),
        "weight_sum_max": max(w["weight_sum_max"] for w in wv),
        "per_mesh": wm,
        "note": "only vertex groups whose name matches an armature bone are counted; 156 armature bones include VRoid secondary/skirt helper bones",
    }

    # ---- post-generation editability on the delivered GLB
    sk_names = {}
    for o in meshes:
        if o.data.shape_keys:
            sk_names[o.name] = [k.name for k in o.data.shape_keys.key_blocks]
    editability = {
        "objects": len(meshes) + len(arms),
        "mesh_objects": [o.name for o in meshes],
        "shape_keys": sum(max(0, len(v) - 1) for v in sk_names.values()),
        "shape_key_names": {k: v[1:] for k, v in sk_names.items()},
        "armature_bones": len(arm.data.bones),
        "uv_layers": {o.name: [u.name for u in o.data.uv_layers] for o in meshes},
        "materials": {o.name: [s.name if s else None for s in o.material_slots] for o in meshes},
        "image_count": len(bpy.data.images),
        "bone_names_sample": [b.name for b in arm.data.bones if "Skirt" in b.name or b.name in
                              ("Hips", "LeftUpLeg", "LeftLeg", "LeftFoot", "Head", "LeftHandIndex1", "RightHand")][:30],
        "note": "GLB carries 2 named face morphs (blink/happy) after the lochara keep filter; 39 other source-VRM morphs were removed by the recipe. VRM-only spring data is not carried through lochara (documented in character-format.md).",
    }


    # ---- lower-body pose test on the Mixamo-named skeleton
    # KHR_mesh_quantization in the optimised GLB can leave Blender's imported
    # armature rest heads in the skin's bind space (e.g. LeftUpLeg head z=-7.87
    # while evaluated mesh z=0..1.41). The shared probe rotates about rest bone
    # heads, so for pose metrics we use the unoptimised raw GLB (same armature,
    # weights and mesh; bone heads align with the mesh). Topology/UV/weights
    # above are measured on the delivered optimised GLB.
    poses = {
        "hip_flex_L_25": {"LeftUpLeg": 25},
        "knee_flex_L_-45": {"LeftLeg": -45},
        "ankle_L_15": {"LeftFoot": 15},
        "combined_walk_L": {"LeftUpLeg": 25, "LeftLeg": -45, "LeftFoot": 15},
    }
    t0 = time.perf_counter()
    rest_bone_head_z = round(float(arm.data.bones["LeftUpLeg"].head_local.z), 3) if arm.data.bones.get("LeftUpLeg") else None
    mesh_z0, mesh_z1 = evaluated["bbox_min"][2], evaluated["bbox_max"][2]
    rest_space_mismatch = (rest_bone_head_z is not None
                           and not (mesh_z0 - 0.5 <= rest_bone_head_z <= mesh_z1 + 0.5))
    pose_source = "optimized_glb"
    pose_arm, pose_meshes = arm, meshes
    if rest_space_mismatch:
        if pose_glb is None or not pose_glb.is_file():
            raise SystemExit(
                "optimized GLB has armature rest heads outside mesh bbox (quantized bind space); "
                "pass --pose-glb <unoptimized raw GLB> so the shared pose probe is geometrically valid")
        bpy.ops.wm.read_homefile(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(pose_glb))
        bpy.context.view_layer.update()
        pose_meshes = sorted([o for o in bpy.data.objects
                              if o.type == "MESH" and o.name != "Icosphere"], key=lambda o: o.name)
        pose_arm = max([o for o in bpy.data.objects if o.type == "ARMATURE"], key=lambda o: len(o.data.bones))
        pose_source = str(pose_glb)
        rest_bone_head_z_raw = round(float(pose_arm.data.bones["LeftUpLeg"].head_local.z), 3)
    else:
        rest_bone_head_z_raw = rest_bone_head_z
    per_pose = {}
    rest_self_raw = {}
    for pose_name in poses:
        per_mesh_pose = {}
        for o in pose_meshes:
            r = probes.pose_metrics(o, pose_arm, {pose_name: poses[pose_name]}, reset=True)
            per_mesh_pose[o.name] = r[pose_name]
        # rest self-intersection comes from the same probe's per-pose call (rest is not directly
        # returned); measure once explicitly below
        per_pose[pose_name] = {
            "bones_deg": poses[pose_name],
            "edge_stretch_max": max(v["edge_stretch_max"] for v in per_mesh_pose.values()),
            "edge_stretch_p99": max(v["edge_stretch_p99"] for v in per_mesh_pose.values()),
            "edge_stretch_min": min(v["edge_stretch_min"] for v in per_mesh_pose.values()),
            "self_intersection_pairs": sum(v["self_intersection_pairs"] for v in per_mesh_pose.values()),
            "self_intersection_by_mesh": {k: v["self_intersection_pairs"] for k, v in per_mesh_pose.items()},
            "max_vertex_displacement_m": round(max(v["max_vertex_displacement_m"] for v in per_mesh_pose.values()), 4),
            "moved_vertex_fraction_any_mesh": round(max(v["moved_vertex_fraction"] for v in per_mesh_pose.values()), 4),
            "per_mesh": per_mesh_pose,
        }
    # one rest measurement per pose mesh on the same source
    for o in pose_meshes:
        rr = probes.pose_metrics(o, pose_arm, {"rest": {}}, reset=True)["rest"]
        rest_self_raw[o.name] = rr["self_intersection_pairs"]
    phases["probe_pose_s"] = round(time.perf_counter() - t0, 3)
    pose_test = {
        "source_glb": pose_source,
        "pose_source": pose_source,
        "optimized_glb_rest_bone_head_z": rest_bone_head_z,
        "optimized_glb_mesh_bbox_z": [round(mesh_z0, 4), round(mesh_z1, 4)],
        "raw_glb_rest_bone_head_z": rest_bone_head_z_raw,
        "rest_space_mismatch_in_optimized_glb": bool(rest_space_mismatch),
        "rest": {"self_intersection_pairs": sum(rest_self_raw.values()), "by_mesh": rest_self_raw},
        "poses": per_pose,
        "note": "each pose rotates named bones about world X at the bone head with ARMATURE-only deformation; edge_ratio = deformed/rest edge length; self-intersection is per-mesh BVH overlap (face/body/hair are not tested against each other here). If the optimised GLB is quantised into bind space, pose numbers come from the unoptimised raw GLB (same skeleton/weights) and rest_space_mismatch_in_optimized_glb is true.",
    }

    phases["total_probe_s"] = round(time.perf_counter() - t_all, 3)
    doc = {
        "schema": "r-acceptance/v1-partial/glb-probe/v1",
        "source_glb": str(glb_path),
        "source_glb_bytes": glb_path.stat().st_size,
        "blender_version": bpy.app.version_string,
        "topology": {"base": base, "evaluated": evaluated, "per_mesh": topo_meshes},
        "uv": uv,
        "skin_weights": weights,
        "pose_test": pose_test,
        "post_gen_editability": editability,
        "import_helpers_excluded": excluded_helpers,
        "timing_s": phases,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("R2_GLB_PROBE_OK", out_path, json.dumps({"tris": base["tris"], "verts": base["verts"],
                                                    "bones": len(pose_arm.data.bones), "phases": phases}))


if __name__ == "__main__":
    main()