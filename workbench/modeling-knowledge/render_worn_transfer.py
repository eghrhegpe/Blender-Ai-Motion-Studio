# -*- coding: utf-8 -*-
"""Render worn assets on the unified JK character and knowledge-transfer pieces.

Run:
  blender -b -P workbench/modeling-knowledge/render_worn_transfer.py -- \
      --build-dir build/modeling-knowledge
Outputs PNGs + render_worn_transfer_report.json into <build-dir>/renders.
"""
from __future__ import annotations
import argparse, json, math, os, sys, time
from datetime import datetime, timezone
import bpy
import numpy as np
from mathutils import Vector


def setup_stage(scn):
    scn.render.engine = "BLENDER_EEVEE"
    scn.eevee.taa_render_samples = 16
    scn.eevee.use_raytracing = False
    scn.eevee.use_shadows = True
    scn.render.resolution_percentage = 100
    scn.render.image_settings.file_format = "PNG"
    scn.render.film_transparent = False
    try:
        scn.view_settings.view_transform = "Standard"
        scn.view_settings.look = "None"
    except Exception:
        pass
    w = bpy.data.worlds.new("MK_StageWorld")
    scn.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.16, 0.18, 0.21, 1.0)
    bg.inputs[1].default_value = 0.85
    for name, energy, rot in (("MK_Key", 3.2, (52, 0, 28)), ("MK_Fill", 1.6, (60, 0, -120)),
                              ("MK_Rim", 2.0, (38, 0, 160))):
        sd = bpy.data.lights.new(name, "SUN"); so = bpy.data.objects.new(name, sd)
        scn.collection.objects.link(so); sd.energy = energy
        sd.angle = math.radians(8.0); so.rotation_euler = tuple(math.radians(v) for v in rot)
    cd = bpy.data.cameras.new("MK_StageCam"); cam = bpy.data.objects.new("MK_StageCam", cd)
    scn.collection.objects.link(cam); scn.camera = cam; cd.type = "ORTHO"
    return cam, cd


def bbox_objs(objs):
    pts = []
    for o in objs:
        if o.type != "MESH": continue
        for c in o.bound_box:
            pts.append(o.matrix_world @ Vector(c))
    a = np.asarray([[p.x, p.y, p.z] for p in pts]); return a.min(0), a.max(0)


def place_cam(cam, cd, mn, mx, az, el, margin, rx, ry):
    ctr = 0.5 * (mn + mx); diag = float(np.linalg.norm(mx - mn))
    az, el = math.radians(az), math.radians(el)
    d = np.array([math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)])
    cam.location = Vector(ctr + d * (diag * 2.6 + 0.08))
    cam.rotation_euler = (Vector(ctr) - cam.location).to_track_quat("-Z", "Y").to_euler()
    cd.ortho_scale = max(float(mx[0]-mn[0]), float(mx[1]-mn[1]), float(mx[2]-mn[2])*rx/max(ry,1)) * margin * (rx/min(rx,ry) if rx > ry else 1.0)
    cd.clip_start = 0.001; cd.clip_end = 100.0


def collect_meshes(pred):
    out = []
    for o in bpy.context.scene.objects:
        if o.type == "MESH" and pred(o): out.append(o)
    return out


def hide_except(visible_names):
    for o in bpy.context.scene.objects:
        if o.type == "MESH":
            o.hide_render = o.name not in visible_names
        elif o.type == 'ARMATURE':
            o.hide_render = True


ONLY = None

def shot(scn, cam, cd, name, objs, bb, az, el, margin, rx, ry, out_dir, rec):
    if ONLY and name not in ONLY:
        return
    mn, mx = bb
    scn.render.resolution_x, scn.render.resolution_y = rx, ry
    place_cam(cam, cd, mn, mx, az, el, margin, rx, ry)
    path = os.path.join(out_dir, name + ".png"); scn.render.filepath = path
    t0 = time.perf_counter(); bpy.ops.render.render(write_still=True)
    rec.append({"name": name, "file": os.path.basename(path), "az_deg": az, "el_deg": el,
                "res": [rx, ry], "seconds": round(time.perf_counter() - t0, 2)})
    print("[render]", name, rec[-1]["seconds"], "s", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build-dir", default="/home/user/motion-studio-sockboots/build/modeling-knowledge")
    ap.add_argument("--only", default="")
    a = ap.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else sys.argv[1:])
    global ONLY
    ONLY = set(x.strip() for x in a.only.split(",") if x.strip()) if a.only else None
    out_dir = os.path.join(a.build_dir, "renders"); os.makedirs(out_dir, exist_ok=True)
    rec = []; t0 = time.perf_counter()

    # ---- Part 1: worn on character ----
    bpy.ops.wm.open_mainfile(filepath=os.path.join(a.build_dir, "modeling-knowledge-worn.blend"))
    scn = bpy.context.scene; cam, cd = setup_stage(scn)
    wear_names = [o.name for o in bpy.data.collections["MK_Wearable_On_Character"].objects if o.type == "MESH"]
    char_meshes = [o for o in scn.objects if o.type == "MESH" and o.name not in wear_names and o.name != "Part_Shoes"
                   and not o.name.startswith("J_Bip_") and not any(c.name.startswith("Colliders") for c in o.users_collection)]
    char_names = [o.name for o in char_meshes]
    hide_except(set(char_names) | set(wear_names))
    bpy.context.view_layer.update()
    # full character rest
    scn.frame_set(1); bpy.context.view_layer.update()
    bb_all = bbox_objs(char_meshes)
    shot(scn, cam, cd, "12_worn_character_front", char_meshes, bb_all, 18, 4, 1.12, 850, 1150, out_dir, rec)
    # thigh closeup rest
    thigh_names = [n for n in wear_names if n.startswith(("LeatherGarter", "BuckledGarter"))]
    thigh_objs = [bpy.data.objects[n] for n in thigh_names]
    bb_t = bbox_objs(thigh_objs)
    bb_t2 = (bb_t[0] - np.array([0.03, 0.03, 0.045]), bb_t[1] + np.array([0.03, 0.03, 0.045]))
    shot(scn, cam, cd, "13_worn_thigh_garters_rest", thigh_objs, bb_t2, 35, 10, 1.0, 950, 850, out_dir, rec)
    # hair clip closeup rest
    star_names = [n for n in wear_names if n.startswith("Star_")]
    star_objs = [bpy.data.objects[n] for n in star_names]
    bb_s = bbox_objs(star_objs)
    shot(scn, cam, cd, "14_worn_hairclip_rest", star_objs, bb_s, 12, 6, 3.5, 900, 800, out_dir, rec)
    # walk frame 25 full + thigh
    scn.frame_set(25); bpy.context.view_layer.update()
    shot(scn, cam, cd, "15_worn_walk25_front", char_meshes, bb_all, 22, 4, 1.12, 850, 1150, out_dir, rec)
    shot(scn, cam, cd, "16_worn_walk25_thigh", thigh_objs, bb_t2, 35, 8, 1.0, 950, 850, out_dir, rec)

    # ---- Part 2: transfer pieces ----
    bpy.ops.wm.open_mainfile(filepath=os.path.join(a.build_dir, "modeling-knowledge-transfer.blend"))
    scn = bpy.context.scene; cam, cd = setup_stage(scn)
    for ob in bpy.data.objects:
        if ob.type == "ARMATURE":
            ob.data.pose_position = "REST"
    scn.frame_set(1); bpy.context.view_layer.update()
    tr_colls = ["MK_Transfer_Bracelet", "MK_Transfer_Choker", "MK_Transfer_Belt"]
    tr_names = {c: [o.name for o in bpy.data.collections[c].objects if o.type == "MESH"] for c in tr_colls}
    all_tr = set(sum(tr_names.values(), []))
    char_meshes = [o for o in scn.objects if o.type == "MESH" and o.name not in all_tr and o.name != "Part_Shoes"
                   and not o.name.startswith("J_Bip_") and not any(c.name.startswith("Colliders") for c in o.users_collection)]
    char_names = [o.name for o in char_meshes]
    # bracelet visible on left forearm medium shot
    br = [bpy.data.objects[n] for n in tr_names["MK_Transfer_Bracelet"]]
    bb = bbox_objs(br); pad = np.array([0.16, 0.16, 0.12]); bb_med = (bb[0]-pad, bb[1]+pad)
    hide_except(set(char_names) | set(tr_names["MK_Transfer_Bracelet"])); bpy.context.view_layer.update()
    shot(scn, cam, cd, "08_transfer_bracelet", br, bb_med, 20, 14, 1.0, 950, 800, out_dir, rec)
    shot(scn, cam, cd, "08b_transfer_bracelet_close", br, bb, 20, 18, 2.4, 900, 800, out_dir, rec)
    # choker
    ck = [bpy.data.objects[n] for n in tr_names["MK_Transfer_Choker"]]
    bb = bbox_objs(ck); pad = np.array([0.10, 0.08, 0.12]); bb_med = (bb[0]-pad, bb[1]+pad)
    hide_except(set(char_names) | set(tr_names["MK_Transfer_Choker"])); bpy.context.view_layer.update()
    shot(scn, cam, cd, "09_transfer_choker", ck, bb_med, 14, 6, 1.0, 900, 900, out_dir, rec)
    # belt
    bl = [bpy.data.objects[n] for n in tr_names["MK_Transfer_Belt"]]
    bb = bbox_objs(bl); pad = np.array([0.10, 0.08, 0.14]); bb_med = (bb[0]-pad, bb[1]+pad)
    hide_except(set(char_names) | set(tr_names["MK_Transfer_Belt"])); bpy.context.view_layer.update()
    shot(scn, cam, cd, "10_transfer_belt", bl, bb_med, 0, 5, 1.0, 900, 900, out_dir, rec)
    shot(scn, cam, cd, "11_transfer_belt_34", bl, bb_med, 36, 14, 1.0, 950, 850, out_dir, rec)

    report_path = os.path.join(out_dir, "render_worn_transfer_report.json")
    if ONLY and os.path.exists(report_path):
        prev = json.load(open(report_path))
        by = {r["name"]: r for r in prev.get("shots", [])}
        for r in rec:
            by[r["name"]] = r
        order = [r["name"] for r in prev.get("shots", [])] + [r["name"] for r in rec if r["name"] not in {x["name"] for x in prev.get("shots", [])}]
        rec = [by[n] for n in order if n in by]
        t0 = time.perf_counter() - sum(r.get("seconds", 0.0) for r in prev.get("shots", []) if r.get("name") not in ONLY)
    doc = {"schema": "modeling-knowledge-worn-transfer-renders/v1",
           "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "engine": "BLENDER_EEVEE", "taa_render_samples": 16, "shots": rec,
           "total_seconds": round(time.perf_counter() - t0, 2)}
    with open(os.path.join(out_dir, "render_worn_transfer_report.json"), "w") as f:
        json.dump(doc, f, indent=2, ensure_ascii=False)
    print("MK_RENDER_WT_OK", len(rec), doc["total_seconds"], flush=True)


if __name__ == "__main__":
    main()
