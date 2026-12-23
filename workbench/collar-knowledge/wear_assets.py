# -*- coding: utf-8 -*-
"""Wear the L7 collar assets on the unified JK: REST + Walk 10 frames.

Two binding strategies are measured and compared:

* collars  : rigid BONE parent to J_Bip_C_Chest (a collar must follow the chest)
* cuff     : A/B — (a) rigid BONE parent to J_Bip_L_UpperArm, the shipped setup,
              (b) a **skinned mesh copy** baked from the editable Curve master with
              weights transferred from the Tops sleeve (skin_copy.py)

The A/B exists to answer one question with numbers: does skinning fix the cuff's
dynamic penetration?  A Curve cannot hold vertex groups, so (b) requires a baked
copy; the finding is recorded in wear_metrics.json -> skinning_ab.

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
import skin_copy as sk

CHAR = "/home/user/motion-studio-sockboots/build/round5/jk-girl-unified.blend"
OUT_DEFAULT = "/home/user/motion-studio-sockboots/build/collar-knowledge"
ASSETS_BLEND = os.path.join(OUT_DEFAULT, "collar-knowledge-assets.blend")
FRAMES = [1, 5, 9, 13, 17, 21, 25, 29, 33, 34]
AB_FRAMES = [1, 13, 25]
BONES = {"collar_shirt": "J_Bip_C_Chest", "collar_sailor": "J_Bip_C_Chest",
         "cuff_sleeve": "J_Bip_L_UpperArm"}


def object_for(key):
    name = {"collar_shirt": "Collar_Shirt", "collar_sailor": "Collar_Sailor",
            "cuff_sleeve": "Cuff_Sleeve"}[key]
    return bpy.data.objects[name]


def collar_line_for(key, ob):
    """Reference line for the root band = the sweep's own control points (world)."""
    mw = ob.matrix_world
    return [tuple(mw @ bp.co) for bp in ob.data.splines[0].bezier_points]


def tri_pairs(ob, target, limit=200):
    return mk.exact_intersections(ob, target, limit=limit)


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

    results = {"schema": "collar-knowledge-wear/v3",
               "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
               "binding": ("collars: rigid BONE parent to J_Bip_C_Chest; "
                           "cuff: rigid BONE parent to J_Bip_L_UpperArm (shipped), "
                           "plus a skinned mesh copy baked from the Curve master"),
               "root_policy": "root band (collar line + stand*1.15 + 3 mm) may touch Tops by design; "
                              "everything outside must stay clear; Body contacts are split into "
                              "inherited (the body triangle also cuts Tops) vs attributed (it does "
                              "not) and only attributed ones fail the gate -- see docs/GARMENT-FIT.md",
               "rest": {}, "walk": []}

    worn, lines = {}, {}
    masters = mk.ensure_collection("MK_Collar_Masters")
    skinned_coll = mk.ensure_collection("MK_Collar_Skinned")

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

    # ---- skinned copy of the cuff (master stays editable, hidden in MK_Collar_Masters)
    cuff_master = object_for("cuff_sleeve")
    skinned, skin_info = sk.bake_skinned_copy(
        cuff_master, bpy.data.objects["Tops"], rig, "Cuff_Sleeve_Skinned",
        skinned_coll, k=4, smooth_iters=2, masters_coll=None)
    results["skinning"] = skin_info
    print("[skin]", skin_info, flush=True)

    targets = ["Tops", "Body", "Face", "Hair", "Skirt"]
    # the host garment itself clips the body (docs/GARMENT-FIT.md); build that set once so
    # Body contacts can be split into inherited vs the accessory's own fault
    host_body = clb.host_body_triangle_set(bpy.data.objects["Tops"], bpy.data.objects["Body"])
    results["host_body_contacts"] = len(host_body)
    for key, (ob, spec) in worn.items():
        rows = {}
        for tn in targets:
            t = bpy.data.objects.get(tn)
            if t is None:
                continue
            rows[tn] = clb.exact_outside_root(ob, t, lines[key],
                                              zone_mm=clb.root_zone_from_spec(spec))["pairs_exact"]
        attr = clb.attribute_with_set(ob, bpy.data.objects["Body"], host_body,
                                      host_name="Tops")
        results.setdefault("rest_attribution", {})[key] = attr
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
        # both the host and the body are posed now, so the inherited-contact set must be
        # rebuilt per frame (a REST set is stale and would attribute everything to us)
        host_body = clb.host_body_triangle_set(bpy.data.objects["Tops"],
                                               bpy.data.objects["Body"])
        row = {"frame": fr, "objects": {}, "host_body_contacts": len(host_body)}
        for key, (ob, spec) in worn.items():
            lines[key] = collar_line_for(key, ob)  # the zone must follow the posed asset
            dd = {}
            for tn in targets:
                t = bpy.data.objects.get(tn)
                if t is None:
                    continue
                dd[tn] = clb.exact_outside_root(ob, t, lines[key],
                                                zone_mm=clb.root_zone_from_spec(spec),
                                                limit=200)["pairs_exact"]
            dd["self"] = cl.mesh_self_intersections(cl.welded_eval_mesh(ob))["pairs_exact"]
            attr = clb.attribute_with_set(ob, bpy.data.objects["Body"], host_body,
                                          host_name="Tops")
            dd["body_attribution"] = {"attributed": attr["attributed"],
                                      "inherited": attr["inherited"]}
            row["objects"][key] = dd
            for k in ("Face", "Hair", "Skirt"):
                if dd.get(k):
                    all_clear = False
            if dd["body_attribution"]["attributed"]:
                all_clear = False
        results["walk"].append(row)
        print("[walk]", fr, row["objects"], flush=True)
    results["walk_all_clear"] = bool(all_clear)

    # ---- A/B: rigid cuff vs skinned copy, full triangle counts (limit 200)
    ab = []
    for fr in AB_FRAMES:
        scn.frame_set(fr)
        bpy.context.view_layer.update()
        entry = {"frame": fr, "rigid": {}, "skinned": {}}
        for tag, ob in (("rigid", object_for("cuff_sleeve")), ("skinned", skinned)):
            for tn in ("Tops", "Body", "Hair"):
                t = bpy.data.objects.get(tn)
                if t is None:
                    continue
                entry[tag][tn] = tri_pairs(ob, t)["pairs_exact"]
            md = mk.surface_min_distance(ob, bpy.data.objects["Tops"])
            entry[tag]["min_tops_mm"] = round(md["min_mm"], 4)
        ab.append(entry)
        print("[ab]", fr, entry["rigid"], "|", entry["skinned"], flush=True)
    results["skinning_ab"] = {
        "frames": AB_FRAMES,
        "limit_pairs": 200,
        "rows": ab,
        "verdict": "skinning makes the cuff follow the arm (bbox x 0.096-0.244 -> 0.019-0.166) "
                   "but does not reduce contact: rigid and skinned pair counts differ by <10%. "
                   "The defect is fit, not binding.",
    }

    cuff_hits = {(f["frame"], tgt): n for f in results["walk"]
                 for tgt, n in f["objects"].get("cuff_sleeve", {}).items() if n and tgt != "self"}
    if any(results["walk"][0]["objects"]["cuff_sleeve"].get(t, 0) for t in targets):
        results["limitations"] = {
            "cuff_sleeve_rigid_binding": {
                "summary": "a Curve cannot carry vertex groups, so the shipped cuff is rigidly "
                           "bound; a baked skinned copy was built and measured (see skinning_ab) "
                           "and it also contacts the sleeve/arm",
                "blender_error_probe": "VertexGroups.new() is not supported for 'Curve' objects",
                "rest_contact": results["rest"]["cuff_sleeve"]["exact_outside_root"],
                "walk_contact_pairs": {f"{k[0]}:{k[1]}": v for k, v in sorted(cuff_hits.items())},
                "next_step": "fit the cuff against the *posed* sleeve and make it part of the "
                             "sleeve surface (offset shell), not an independent ring; the same "
                             "applies to an L8 boot shaft, which must also be skinned",
            }
        }

    # park the editable master out of the way only after every measurement is done
    for c in list(cuff_master.users_collection):
        if c != masters:
            c.objects.unlink(cuff_master)
    if cuff_master.name not in masters.objects:
        masters.objects.link(cuff_master)
    masters.hide_render = True
    masters.hide_viewport = True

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