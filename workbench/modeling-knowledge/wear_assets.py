# -*- coding: utf-8 -*-
"""Append modeling-knowledge assets onto the unified JK character, bind skin
weights (transfer for leather / rigid bone groups for metal + hair clip), and
validate rest + Walk_M2M_Female_CC0 frames with exact triangle intersections.

Run (Blender 5.2 LTS):
  blender -b -P workbench/modeling-knowledge/wear_assets.py -- \
      --character /home/user/motion-studio-sockboots/build/round5/jk-girl-unified.blend \
      --assets /home/user/motion-studio-sockboots/build/modeling-knowledge/modeling-knowledge-assets.blend \
      --out-dir /home/user/motion-studio-sockboots/build/modeling-knowledge
"""
from __future__ import annotations
import argparse, json, math, os, sys, time
from datetime import datetime, timezone
import bpy
import numpy as np
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import mk_lib as mk

STAR_PARTS = ["Star_Body", "Star_EnamelInlay", "Star_CenterStud",
              "Star_ClipBladeUpper", "Star_ClipBladeLower", "Star_ClipHinge", "Star_MountPad"]
GARTER_PARTS = ["LeatherGarter_Band", "LeatherGarter_Stitch"]
BUCKLED_PARTS = ["BuckledGarter_Band", "BuckledGarter_BandStitch", "BuckledGarter_Frame",
                 "BuckledGarter_Hinge", "BuckledGarter_Prong", "BuckledGarter_Tail"]
ALL_APPEND = STAR_PARTS + GARTER_PARTS + BUCKLED_PARTS


def append_objects(path, names, coll):
    with bpy.data.libraries.load(path, link=False) as (data_from, data_to):
        missing = [n for n in names if n not in data_from.objects]
        if missing:
            raise RuntimeError(f"missing in assets blend: {missing}")
        data_to.objects = names
    out = {}
    for o in data_to.objects:
        coll.objects.link(o)
        out[o.name] = o
    return out


def apply_transform(o):
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    o.select_set(False)


def exact_vs_eval(a_obj, b_obj, b_geom=None):
    av, at = mk.evaluated_geometry(a_obj)
    bv, bt = mk.evaluated_geometry(b_obj) if b_geom is None else b_geom
    ba = mk.bvh_from(av, at)
    bb = mk.bvh_from(bv, bt)
    cnt = 0
    examples = []
    from engine.geometry_math import triangles_intersect
    for i, j in ba.overlap(bb):
        if triangles_intersect(av[at[i]], bv[bt[j]]):
            cnt += 1
            if len(examples) < 5:
                examples.append([int(i), int(j)])
            if cnt >= 20:
                return 20, examples
    return cnt, examples


def min_dist_vs_eval(a_obj, b_obj, b_geom=None):
    av, at = mk.evaluated_geometry(a_obj)
    bv, bt = mk.evaluated_geometry(b_obj) if b_geom is None else b_geom
    bb = mk.bvh_from(bv, bt)
    ds = []
    for p in av:
        loc, nrm, idx, dist = bb.find_nearest(Vector(p))
        ds.append(float(dist))
    return {"min_mm": round(float(np.min(ds) * 1000), 3),
            "mean_mm": round(float(np.mean(ds) * 1000), 3),
            "max_mm": round(float(np.max(ds) * 1000), 3),
            "sampled_points": len(ds)}


def place_star_on_hair(parts, hair, rig):
    hv, ht = mk.raw_world_triangles(hair)
    tree = mk.bvh_from(hv, ht)
    # Left-front temple spot on the hair surface (character faces -Y, left=+X).
    target = Vector((0.085, -0.070, 1.535))
    loc, nrm, idx, dist = tree.find_nearest(target)
    n = np.array(nrm, dtype=float)
    n /= max(np.linalg.norm(n), 1e-12)
    # ensure the hair normal points away from the head centre
    head_c = np.array([0.0, 0.0, 1.50])
    if np.dot(n, np.array(loc) - head_c) < 0:
        n = -n
    up = np.array([0.0, 0.0, 1.0])
    y = up - np.dot(up, n) * n
    y /= max(np.linalg.norm(y), 1e-12)
    x = np.cross(y, n)
    x /= max(np.linalg.norm(x), 1e-12)
    # deepest clip vertex is at local z=-2.27mm; keep 1.2mm off the hair surface
    clearance = 0.0032
    zmin = min(min((p.matrix_world @ Vector(c)).z for c in p.bound_box) for p in parts)
    # all star parts currently sit at world origin with identity matrix, their
    # local z minimum across the collection is the back of the lower clip blade.
    local_zmin = min(c[2] for p in parts for c in p.bound_box)
    base = np.array(loc) + n * (-local_zmin + clearance)
    M = Matrix((
        (x[0], y[0], n[0], base[0]),
        (x[1], y[1], n[1], base[1]),
        (x[2], y[2], n[2], base[2]),
        (0.0, 0.0, 0.0, 1.0),
    ))
    for p in parts:
        p.matrix_world = M @ p.matrix_world
        apply_transform(p)
    info = {
        "surface_point_mm": [round(float(v) * 1000, 2) for v in loc],
        "outward_normal": [round(float(v), 4) for v in n],
        "surface_hit_distance_mm": round(float(dist) * 1000, 3),
        "clip_back_clearance_mm": round(clearance * 1000, 2),
        "local_zmin_mm": round(float(local_zmin) * 1000, 3),
        "placed_origin_mm": [round(float(v) * 1000, 2) for v in base],
    }
    return info


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--character", default="/home/user/motion-studio-sockboots/build/round5/jk-girl-unified.blend")
    ap.add_argument("--assets", default="/home/user/motion-studio-sockboots/build/modeling-knowledge/modeling-knowledge-assets.blend")
    ap.add_argument("--out-dir", default="/home/user/motion-studio-sockboots/build/modeling-knowledge")
    a = ap.parse_args(argv)
    t_all = time.perf_counter()
    bpy.ops.wm.open_mainfile(filepath=a.character)
    scn = bpy.context.scene
    rig = bpy.data.objects["Armature"]
    rig.data.pose_position = "REST"
    scn.frame_set(1)
    body = bpy.data.objects["Body"]
    hair = bpy.data.objects["Hair"]
    coll = mk.ensure_collection("MK_Wearable_On_Character")
    objs = append_objects(a.assets, ALL_APPEND, coll)

    # put all appended assets under identity transform before weight operations
    for o in objs.values():
        apply_transform(o)

    # ---- bind garter/band/tail leather to skin-deforming weights ----
    binding = {}
    for name in ["LeatherGarter_Band", "LeatherGarter_Stitch",
                 "BuckledGarter_Band", "BuckledGarter_BandStitch", "BuckledGarter_Tail"]:
        mk.transfer_weights(objs[name], body, rig, max_groups=4)
        binding[name] = "transfer_body_nearest_triangle"

    # rigid metal group: fixed weight dict from the thigh at the buckle centre
    frame = objs["BuckledGarter_Frame"]
    fv, ft = mk.evaluated_geometry(frame)
    buckle_center = fv.mean(axis=0)
    rigid_w = mk.dominant_weights_at(body, buckle_center, rig, max_groups=4)
    for name in ["BuckledGarter_Frame", "BuckledGarter_Hinge", "BuckledGarter_Prong"]:
        mk.bind_rigid(objs[name], rig, rigid_w)
        binding[name] = {"rigid": rigid_w}

    # ---- place star clip on left temple hair and bind rigidly to head ----
    star_parts = [objs[n] for n in STAR_PARTS]
    star_info = place_star_on_hair(star_parts, hair, rig)
    for p in star_parts:
        mk.bind_rigid(p, rig, {"J_Bip_C_Head": 1.0})
        binding[p.name] = {"rigid": {"J_Bip_C_Head": 1.0}}

    # parent for tidy Outliner (keeps world transform; armature modifier drives deform)
    for o in objs.values():
        o.parent = rig
        o.matrix_parent_inverse = rig.matrix_world.inverted()

    # ---- evaluate rest + walk ----
    rig.data.pose_position = "POSE"
    action = rig.animation_data.action if rig.animation_data else None
    action_name = action.name if action else None
    action_range = [int(action.frame_range[0]), int(action.frame_range[1])] if action else None
    f0, f1 = int(scn.frame_start), int(scn.frame_end)
    frames = sorted(set([1] + list(range(1, f1 + 1, max(1, (f1 - 1) // 8)))[1:] + [f1]))
    if action_range:
        frames = [f for f in frames if action_range[0] <= f <= action_range[1]]
    # include rest reference frame 1 pose explicitly (Walk frame 1 is near rest)
    records = []
    # baseline object counts/names for preservation
    rest_checks = {
        "body_triangles_raw": int(len(mk.raw_world_triangles(body)[1])),
        "hair_triangles_raw": int(len(mk.raw_world_triangles(hair)[1])),
        "rig_bones": len(rig.data.bones),
        "action_name": action_name, "action_frame_range": action_range,
        "scene_range_fps": [f0, f1, scn.render.fps],
        "tested_frames": frames,
    }
    # rigid tracking: centroid distances inside metal group must stay constant
    metal_names = ["BuckledGarter_Frame", "BuckledGarter_Hinge", "BuckledGarter_Prong"]
    metal_rest_centroids = None
    for fi, f in enumerate(frames):
        scn.frame_set(f)
        bpy.context.view_layer.update()
        body_geom = mk.evaluated_geometry(body)
        hair_geom = mk.evaluated_geometry(hair)
        row = {"frame": f, "parts": {}, "garter_vs_body_exact": {}, "star_vs_hair_exact": {},
               "star_vs_body_exact": {}, "cross_part_exact": {}}
        # garter parts vs body
        for name in GARTER_PARTS + BUCKLED_PARTS:
            c, ex = exact_vs_eval(objs[name], body, body_geom)
            row["garter_vs_body_exact"][name] = c
            if fi == 0:
                row["parts"][name] = {"body_min_distance": min_dist_vs_eval(objs[name], body, body_geom)}
        # star vs hair/body
        for name in STAR_PARTS:
            c1, _ = exact_vs_eval(objs[name], hair, hair_geom)
            c2, _ = exact_vs_eval(objs[name], body, body_geom)
            row["star_vs_hair_exact"][name] = c1
            row["star_vs_body_exact"][name] = c2
            if fi == 0:
                row["parts"].setdefault(name, {})["hair_min_distance"] = min_dist_vs_eval(objs[name], hair, hair_geom)
        # key cross-part pairs that matter for the assembly
        pairs = [("BuckledGarter_Band", "BuckledGarter_Frame"),
                 ("BuckledGarter_Band", "BuckledGarter_Tail"),
                 ("BuckledGarter_Band", "BuckledGarter_BandStitch"),
                 ("BuckledGarter_BandStitch", "BuckledGarter_Tail"),
                 ("BuckledGarter_Frame", "BuckledGarter_Tail"),
                 ("BuckledGarter_Hinge", "BuckledGarter_Prong"),
                 ("BuckledGarter_Frame", "BuckledGarter_Prong")]
        for n1, n2 in pairs:
            c, _ = exact_vs_eval(objs[n1], objs[n2])
            row["cross_part_exact"][f"{n1}__VS__{n2}"] = c
        # metal group rigidity
        cents = []
        for nm in metal_names:
            v, _ = mk.evaluated_geometry(objs[nm])
            cents.append(v.mean(axis=0))
        cents = np.asarray(cents)
        if metal_rest_centroids is None:
            metal_rest_centroids = cents
        dmat = np.linalg.norm(cents[:, None, :] - cents[None, :, :], axis=2)
        d0 = np.linalg.norm(metal_rest_centroids[:, None, :] - metal_rest_centroids[None, :, :], axis=2)
        row["metal_group_max_pair_distance_drift_mm"] = round(float(np.max(np.abs(dmat - d0)) * 1000), 5)
        records.append(row)
        print(f"[wear] frame {f}: body-exact {sum(row['garter_vs_body_exact'].values())}, "
              f"star/hair {sum(row['star_vs_hair_exact'].values())}, "
              f"cross {sum(row['cross_part_exact'].values())}")

    # restore frame 1, save
    scn.frame_set(1)
    out_blend = os.path.join(a.out_dir, "modeling-knowledge-worn.blend")
    bpy.ops.wm.save_as_mainfile(filepath=out_blend)
    doc = {
        "schema": "modeling-knowledge-wear/v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source_character": a.character, "assets_blend": a.assets,
        "output": {"blend": out_blend, "collection": coll.name,
                   "objects": sorted([o.name for o in coll.objects])},
        "binding": binding, "star_placement": star_info,
        "preservation": rest_checks,
        "walk": records,
        "rest_reference": records[0] if records else None,
        "total_seconds": round(time.perf_counter() - t_all, 2),
    }
    json_path = os.path.join(a.out_dir, "wear_metrics.json")
    with open(json_path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=1)
    print("MK_WEAR_OK", json_path, out_blend, "frames", len(records), "total_s", doc["total_seconds"])


if __name__ == "__main__":
    main()
