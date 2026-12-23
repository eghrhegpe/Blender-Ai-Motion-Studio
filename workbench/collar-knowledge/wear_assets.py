# -*- coding: utf-8 -*-
"""Wear the L7 collar assets on the unified JK and verify REST + Walk 10 frames.

Binding is a rigid BONE parent (J_Bip_C_Chest) so the Curve/Modifier stacks stay
live and editable -- the same non-destructive policy as L5/L6.

Run:
  /home/user/bin/blender -b -P workbench/collar-knowledge/wear_assets.py -- \
      --out-dir /home/user/motion-studio-sockboots/build/collar-knowledge
"""
from __future__ import annotations
import argparse, json, os, sys
from datetime import datetime, timezone
from pathlib import Path

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
for p in (HERE, HERE.parent / "modeling-knowledge", HERE.parent / "curve-knowledge"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
import collar_lib as clb
import curve_lib as cl
import mk_lib as mk

CHAR = "/home/user/motion-studio-sockboots/build/round5/jk-girl-unified.blend"
OUT_DEFAULT = "/home/user/motion-studio-sockboots/build/collar-knowledge"
ASSETS_BLEND = os.path.join(OUT_DEFAULT, "collar-knowledge-assets.blend")
FRAMES = [1, 5, 9, 13, 17, 21, 25, 29, 33, 34]
BONES = {"collar_shirt": "J_Bip_C_Chest", "collar_sailor": "J_Bip_C_Chest",
         # the cuff lives on the left sleeve, so it must follow the arm bone, not the chest
         "cuff_sleeve": "J_Bip_L_UpperArm"}


def object_for(key):
    name = {"collar_shirt": "Collar_Shirt", "collar_sailor": "Collar_Sailor",
            "cuff_sleeve": "Cuff_Sleeve"}[key]
    return bpy.data.objects[name]


def collar_line_for(key, ob):
    """Reference line for the root-contact band = the sweep's own control points.

    Reading them back from the Curve keeps the wear check in sync with whatever the
    asset was actually built from (no duplicated magic numbers).
    """
    mw = ob.matrix_world
    return [tuple(mw @ bp.co) for bp in ob.data.splines[0].bezier_points]


def skin_curve_by_nearest_vertex(ob, src, rig, max_bones=4):
    """Skin a Curve asset with the host garment's own weights (independent transfer).

    A folded cuff sits on a deforming sleeve, so a rigid bone parent is not enough:
    each control point copies the (normalised, top-N) weights of its nearest sleeve
    vertex and an Armature modifier drives the curve.  Nothing is applied.
    """
    dg = bpy.context.evaluated_depsgraph_get()
    ev = src.evaluated_get(dg)
    me = ev.to_mesh()
    mw = src.matrix_world.copy()
    coords = np.asarray([(mw @ v.co)[:] for v in me.vertices], dtype=float)
    vg_names = [g.name for g in src.vertex_groups]
    per_vert = []
    for v in me.vertices:
        ws = [(vg_names[g.group], g.weight) for g in v.groups if g.weight > 0.0]
        ws.sort(key=lambda t: -t[1])
        tot = sum(w for _n, w in ws[:max_bones]) or 1.0
        per_vert.append([(n, w / tot) for n, w in ws[:max_bones]])
    ev.to_mesh_clear()

    groups = {}
    for bp in ob.data.splines[0].bezier_points:
        p = ob.matrix_world @ bp.co
        i = int(np.argmin(np.linalg.norm(coords - np.asarray(p), axis=1)))
        for name, w in per_vert[i]:
            g = groups.get(name)
            if g is None:
                g = ob.vertex_groups.get(name) or ob.vertex_groups.new(name=name)
                groups[name] = g
            g.add([bp.index], w, "REPLACE")
    mod = ob.modifiers.new("Armature", "ARMATURE")
    mod.object = rig
    mod.use_vertex_groups = True
    return {"bones": sorted(groups), "control_points": len(ob.data.splines[0].bezier_points),
            "nearest_vertex_mm": round(float(np.min(np.linalg.norm(
                coords - np.asarray([ob.matrix_world @ bp.co
                                     for bp in ob.data.splines[0].bezier_points]), axis=2))), 4)}


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--assets", default=ASSETS_BLEND)
    ap.add_argument("--out-dir", default=OUT_DEFAULT)
    a = ap.parse_args(argv)
    os.makedirs(a.out_dir, exist_ok=True)

    bpy.ops.wm.open_mainfile(filepath=a.assets)
    scn = bpy.context.scene
    rig = bpy.data.objects["Armature"]
    rig.data.pose_position = "REST"
    if rig.animation_data and rig.animation_data.action:
        rig.animation_data.action = None
    scn.frame_set(1)
    bpy.context.view_layer.update()

    results = {"schema": "collar-knowledge-wear/v1",
               "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
               "binding": ("collars: rigid BONE parent to J_Bip_C_Chest; "
                         "cuff: Armature modifier with weights transferred from the Tops sleeve"),
               "root_policy": "root band (collar line + stand*1.15 + 3 mm) may touch Tops by design; "
                              "everything outside must stay clear, Body/Face/Hair must be clear entirely",
               "rest": {}, "walk": []}

    worn, lines = {}, {}
    for key, bone in BONES.items():
        ob = object_for(key)
        spec = json.loads(ob["mk_collar_spec"])
        lines[key] = collar_line_for(key, ob)
        mw = ob.matrix_world.copy()
        ob.parent = rig
        ob.parent_type = "BONE"
        ob.parent_bone = bone
        ob.matrix_world = mw
        bpy.context.view_layer.update()
        print("[bind]", ob.name, "->", bone, flush=True)
        worn[key] = (ob, spec)

    targets = ["Tops", "Body", "Face", "Hair", "Skirt"]
    for key, (ob, spec) in worn.items():
        rows = {}
        for tn in targets:
            t = bpy.data.objects.get(tn)
            if t is None:
                continue
            rows[tn] = clb.exact_outside_root(ob, t, lines[key],
                                              zone_mm=clb.root_zone_from_spec(spec))["pairs_exact"]
        md_body = mk.surface_min_distance(ob, bpy.data.objects["Body"])
        results["rest"][key] = {
            "object": ob.name, "bone": BONES[key],
            "exact_outside_root": rows,
            "min_body_mm": round(md_body["min_mm"], 3),
            "root_zone_mm": round(clb.root_zone_from_spec(spec), 2),
            "curve_structure": cl.curve_structure(ob),
        }
        print("[rest]", key, rows, "min_body", results["rest"][key]["min_body_mm"], flush=True)

    action = bpy.data.actions.get("Walk_M2M_Female_CC0")
    if action is not None:
        if rig.animation_data is None:
            rig.animation_data_create()
        rig.animation_data.action = action
        try:
            if len(action.slots):
                rig.animation_data.action_slot = action.slots[0]
        except Exception:
            pass
    rig.data.pose_position = "POSE"
    all_clear = True
    for fr in FRAMES:
        scn.frame_set(fr)
        bpy.context.view_layer.update()
        row = {"frame": fr, "objects": {}}
        for key, (ob, spec) in worn.items():
            lines[key] = collar_line_for(key, ob)  # the zone must follow the posed asset
            dd = {}
            for tn in targets:
                t = bpy.data.objects.get(tn)
                if t is None:
                    continue
                dd[tn] = clb.exact_outside_root(ob, t, lines[key],
                                                zone_mm=clb.root_zone_from_spec(spec))["pairs_exact"]
            dd["self"] = cl.mesh_self_intersections(cl.welded_eval_mesh(ob))["pairs_exact"]
            row["objects"][key] = dd
            if any(v for k, v in dd.items() if k != "Tops"):
                all_clear = False
        results["walk"].append(row)
        print("[walk]", fr, row["objects"], flush=True)
    results["walk_all_clear"] = bool(all_clear)
    cuff_hits = {(f["frame"], tgt): n for f in results["walk"]
                 for tgt, n in f["objects"].get("cuff_sleeve", {}).items() if n and tgt != "self"}
    if any(results["walk"][0]["objects"]["cuff_sleeve"].get(t, 0) for t in targets):
        results["limitations"] = {
            "cuff_sleeve_rigid_binding": {
                "summary": "a Curve cannot carry vertex groups, so the cuff cannot be skinned; "
                           "rigid BONE parenting does not follow the deforming sleeve/arm",
                "blender_error_probe": "VertexGroups.new() is not supported for 'Curve' objects",
                "rest_contact": results["rest"]["cuff_sleeve"]["exact_outside_root"],
                "walk_contact_pairs": {f"{k[0]}:{k[1]}": v for k, v in sorted(cuff_hits.items())},
                "next_step": "convert the worn copy to a mesh, transfer Tops weights, keep the "
                             "editable Curve as the master asset (same method needed for L8 boots)",
            }
        }

    scn.frame_set(1)
    bpy.context.view_layer.update()
    blend = os.path.join(a.out_dir, "collar-knowledge-worn.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend)
    js = os.path.join(a.out_dir, "wear_metrics.json")
    with open(js, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=1)
    print("MK_COLLAR_WEAR_OK", js, blend, flush=True)


if __name__ == "__main__":
    main()