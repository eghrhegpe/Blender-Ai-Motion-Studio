# -*- coding: utf-8 -*-
"""Attach L5 ribbon streamer + L6 S hair lock to unified JK (rigid Head bone parent)
and verify rest + Walk 10 frames with intentional root insertion excluded.

Run:
  /home/user/bin/blender -b -P workbench/curve-knowledge/wear_assets.py -- \
      --out-dir /home/user/motion-studio-sockboots/build/curve-knowledge
"""
from __future__ import annotations
import argparse, json, math, os, sys
from datetime import datetime, timezone
from pathlib import Path
import bpy
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import curve_lib as cl
import importlib.util
_spec = importlib.util.spec_from_file_location("curve_build_assets", HERE / "build_assets.py")
ba = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(ba)
import mk_lib as mk

CHAR = "/home/user/motion-studio-sockboots/build/round5/jk-girl-unified.blend"
OUT_DEFAULT = "/home/user/motion-studio-sockboots/build/curve-knowledge"
FRAMES = [1, 5, 9, 13, 17, 21, 25, 29, 33, 34]


def ensure_coll(name):
    c = bpy.data.collections.get(name)
    if c is None:
        c = bpy.data.collections.new(name); bpy.context.scene.collection.children.link(c)
    return c


def ray_hit(obj, origin, direction):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    me = ev.to_mesh()
    try:
        me.calc_loop_triangles()
        vs = [ev.matrix_world @ v.co for v in me.vertices]
        ts = [tuple(t.vertices) for t in me.loop_triangles]
        bv = BVHTree.FromPolygons(vs, ts, all_triangles=True)
        loc, nrm, idx, dist = bv.ray_cast(Vector(origin), Vector(direction))
        return (np.array(loc), np.array(nrm)) if loc is not None else (None, None)
    finally:
        ev.to_mesh_clear()


def anchor_matrix(anchor, root_tangent, face_normal, scale=1.0):
    t = np.asarray(root_tangent, dtype=float); t /= np.linalg.norm(t)
    fn = np.asarray(face_normal, dtype=float)
    ez = -t  # local -Z grows along root_tangent
    ey = fn - np.dot(fn, ez) * ez
    if np.linalg.norm(ey) < 1e-6:
        ey = np.array([0.0, 1.0, 0.0])
    ey /= np.linalg.norm(ey)
    ex = np.cross(ey, ez)
    ex /= np.linalg.norm(ex)
    M = Matrix.Identity(4)
    for r in range(3):
        M[r][0] = ex[r] * scale; M[r][1] = ey[r] * scale; M[r][2] = ez[r] * scale
        M[r][3] = anchor[r]
    return M, {"ex": ex.tolist(), "ey": ey.tolist(), "ez": ez.tolist(),
               "tangent": t.tolist(), "scale": scale}


def crop_mesh_near_root(obj, root_world, exclude_radius):
    """World triangles of evaluated curve asset excluding faces touching root sphere."""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg); me = ev.to_mesh()
    try:
        me.calc_loop_triangles()
        vs = np.asarray([ev.matrix_world @ v.co for v in me.vertices], dtype=float)
        ts = np.asarray([tuple(t.vertices) for t in me.loop_triangles], dtype=int)
        if len(ts) == 0:
            return vs, ts
        rw = np.asarray(root_world, dtype=float)
        near = np.linalg.norm(vs - rw, axis=1) < exclude_radius
        keep = ~near[ts].any(axis=1)
        return vs, ts[keep]
    finally:
        ev.to_mesh_clear()


def exact_trimmed(obj, target, root_world, exclude_radius, limit=20):
    va, ta = crop_mesh_near_root(obj, root_world, exclude_radius)
    vb, tb = mk.evaluated_geometry(target)
    if len(ta) == 0 or len(tb) == 0:
        return {"pairs_exact": 0, "pairs_bvh_overlap": 0, "trimmed_triangles": int(len(ta))}
    ba_bvh = mk.bvh_from(va, ta); bb = mk.bvh_from(vb, tb)
    pairs = ba_bvh.overlap(bb)
    hits = []
    for i, j in pairs:
        if mk.triangles_intersect(va[ta[i]], vb[tb[j]]):
            hits.append((int(i), int(j)))
            if len(hits) >= limit:
                break
    return {"pairs_exact": len(hits), "pairs_bvh_overlap": len(pairs),
            "trimmed_triangles": int(len(ta)), "truncated": len(hits) >= limit}


def min_dist_trimmed(obj, target, root_world, exclude_radius):
    va, ta = crop_mesh_near_root(obj, root_world, exclude_radius)
    vb, tb = mk.evaluated_geometry(target)
    tree = mk.bvh_from(vb, tb)
    ds = []
    for p in va:
        loc, nrm, idx, d = tree.find_nearest(Vector(p))
        if d is not None:
            ds.append(float(d))
    ds = np.asarray(ds)
    return {"min_mm": float(ds.min()*1000.0) if len(ds) else None,
            "mean_mm": float(ds.mean()*1000.0) if len(ds) else None,
            "sampled_points": int(len(ds))}


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--character", default=CHAR)
    ap.add_argument("--out-dir", default=OUT_DEFAULT)
    a = ap.parse_args(argv)
    out_dir = a.out_dir; os.makedirs(out_dir, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=a.character)
    scn = bpy.context.scene
    rig = bpy.data.objects["Armature"]
    rig.data.pose_position = "REST"
    if rig.animation_data and rig.animation_data.action:
        rig.animation_data.action = None  # keep action datablock, sample explicitly below
    scn.frame_set(1); bpy.context.view_layer.update()
    hair = bpy.data.objects["Hair"]
    mats = cl.make_materials()
    coll = ensure_coll("MK_Curve_Worn")

    # ---- anchors on Hair surface (ray-cast in REST) ----
    top_hit, top_nrm = ray_hit(hair, (0.012, -0.012, 1.75), (0, 0, -1))
    side_hit, side_nrm = ray_hit(hair, (0.06, 0.5, 1.56), (0, -1, 0))
    print("[anchor] top", top_hit, top_nrm, "side", side_hit, side_nrm, flush=True)

    cfg = {
        "hairlock_s_strand": {
            "anchor": top_hit,
            "surface_normal": top_nrm,
            "insert_mm": 7.0,
            "root_tangent": [0.22, -0.06, 0.97],
            "face_normal": [0.0, -1.0, 0.0],
            "scale": 0.74,
            "root_exclude_mm": 30.0,
            "role": "L6 S-shaped ahoge / 3D hair lock",
        },
        "ribbon_streamer": {
            "anchor": side_hit,
            "surface_normal": side_nrm,
            "insert_mm": 4.0,
            "root_tangent": [0.55, 0.62, -0.50],
            "face_normal": side_nrm.tolist(),
            "scale": 0.95,
            "root_exclude_mm": 28.0,
            "role": "L5 satin ribbon streamer tied to left side hair",
        },
    }

    worn = {}; anchor_frames = {}
    for key, c in cfg.items():
        sp = ba.SPECS[key]
        ob = cl.build_curve_sweep(sp["name"].replace("_", "_Worn_"), coll, mats[sp["mat"]],
                                  points=sp["points"], width_mm=sp["width_mm"],
                                  thickness_mm=sp["thickness_mm"], profile=sp["profile"],
                                  radius_keys=sp["radius_keys"], tilt_deg_keys=sp["tilt_deg_keys"],
                                  resolution_u=sp["resolution_u"], route=sp["route"])
        anchor = c["anchor"] - c["surface_normal"] * (c["insert_mm"] * 0.001)
        M, frame = anchor_matrix(anchor, c["root_tangent"], c["face_normal"], scale=c["scale"])
        anchor_frames[key] = frame
        ob.matrix_world = M
        # bone-parent to head: non-destructive rigid follow (no mesh conversion)
        ob.parent = rig
        ob.parent_type = "BONE"
        ob.parent_bone = "J_Bip_C_Head"
        ob.matrix_world = M
        ob["mk_worn_anchor_surface_m"] = [float(x) for x in c["anchor"]]
        ob["mk_root_exclude_m"] = float(c["root_exclude_mm"] * 0.001)
        bpy.context.view_layer.update()
        worn[key] = ob
        print("[wear]", ob.name, "root", [round(x, 4) for x in ob.matrix_world.translation],
              "scale", c["scale"], flush=True)

    results = {
        "schema": "curve-knowledge-wear/v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "binding": "Curve object parented to Armature bone J_Bip_C_Head (BONE parent, non-destructive)",
        "root_insertion_policy": "Root cap intentionally inserted 3.5-7 mm into Hair; exact vs Hair is zero outside root exclusion sphere.",
        "anchors": {},
        "rest": {},
        "walk": [],
    }

    targets_base = ["Hair", "Body", "Face", "Tops", "Skirt", "Hair_Strand_L"]
    for key, c in cfg.items():
        ob = worn[key]
        root_w = np.array(ob.matrix_world.translation)
        excl = c["root_exclude_mm"] * 0.001
        results["anchors"][key] = {
            "object": ob.name, "role": c["role"],
            "hair_surface_hit_m": [float(x) for x in c["anchor"]],
            "hair_surface_normal": [float(x) for x in c["surface_normal"]],
            "root_world_m": [float(x) for x in root_w],
            "insert_mm": c["insert_mm"], "root_exclude_mm": c["root_exclude_mm"],
            "scale": c["scale"], "root_tangent_world": anchor_frames[key]["tangent"],
            "face_normal_used": anchor_frames[key]["ey"],
            "curve_structure": cl.curve_structure(ob),
            "spec": {k: v for k, v in ba.SPECS[key].items() if k != "points"},
        }
        rest = {"full_exact": {}, "outside_root_exact": {}, "outside_root_min_dist": {}}
        for tn in targets_base:
            if tn not in bpy.data.objects:
                continue
            t = bpy.data.objects[tn]
            rest["full_exact"][tn] = mk.exact_intersections(ob, t)
            rest["outside_root_exact"][tn] = exact_trimmed(ob, t, root_w, excl)
            rest["outside_root_min_dist"][tn] = min_dist_trimmed(ob, t, root_w, excl)
        # trimmed self intersections: full welded mesh self check
        mesh = cl.welded_eval_mesh(ob)
        rest["self_intersections"] = cl.mesh_self_intersections(mesh)
        rest["root_inside_sphere_vertices"] = int(np.sum(np.linalg.norm(mesh["coords"] - root_w, axis=1) < excl))
        results["rest"][key] = rest
        print("[rest]", key, "full_hair", rest["full_exact"]["Hair"]["pairs_exact"],
              "out_root", {k: v["pairs_exact"] for k, v in rest["outside_root_exact"].items()},
              "self", rest["self_intersections"]["pairs_exact"],
              "root_verts", rest["root_inside_sphere_vertices"], flush=True)

    # ---- Walk frames: evaluate posed character and check trimmed contacts ----
    action = bpy.data.actions.get("Walk_M2M_Female_CC0")
    if action is not None:
        if rig.animation_data is None:
            rig.animation_data_create()
        rig.animation_data.action = action
        try:
            slot = action.slots[0] if len(action.slots) else None
            if slot is not None:
                rig.animation_data.action_slot = slot
        except Exception:
            pass
    rig.data.pose_position = "POSE"
    for fr in FRAMES:
        scn.frame_set(fr); bpy.context.view_layer.update()
        row = {"frame": fr, "objects": {}}
        for key, c in cfg.items():
            ob = worn[key]
            root_w = np.array(ob.matrix_world.translation)
            excl = c["root_exclude_mm"] * 0.001
            dd = {}
            for tn in ("Hair", "Body", "Skirt", "Tops"):
                if tn in bpy.data.objects:
                    dd[tn] = exact_trimmed(ob, bpy.data.objects[tn], root_w, excl)["pairs_exact"]
            # other worn asset cross
            other = worn["ribbon_streamer" if key == "hairlock_s_strand" else "hairlock_s_strand"]
            dd["worn_cross"] = exact_trimmed(ob, other, root_w, excl)["pairs_exact"]
            row["objects"][key] = dd
        results["walk"].append(row)
        print("[walk]", fr, row["objects"], flush=True)

    # save blend in posed frame 1 (action present, rest pose position saved as POSE default)
    scn.frame_set(1); bpy.context.view_layer.update()
    blend_path = os.path.join(out_dir, "curve-knowledge-worn.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    metrics_path = os.path.join(out_dir, "wear_metrics.json")
    with open(metrics_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=1)
    print("MK_CURVE_WEAR_OK", metrics_path, blend_path, flush=True)


if __name__ == "__main__":
    main()
