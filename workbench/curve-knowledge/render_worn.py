# -*- coding: utf-8 -*-
"""Render worn L5 ribbon + L6 S hair lock on unified JK (rest + Walk frame 25).

Run:
  /home/user/bin/blender -b -P workbench/curve-knowledge/render_worn.py -- \
      --blend /home/user/motion-studio-sockboots/build/curve-knowledge/curve-knowledge-worn.blend \
      --out-dir /home/user/motion-studio-sockboots/build/curve-knowledge/renders
"""
from __future__ import annotations
import argparse, json, math, os, sys, time
from datetime import datetime, timezone
import bpy
import numpy as np
from mathutils import Vector


def setup_stage():
    scn = bpy.context.scene
    scn.render.engine = "BLENDER_EEVEE"
    scn.eevee.taa_render_samples = 16
    scn.eevee.use_raytracing = False
    scn.eevee.use_shadows = True
    scn.render.resolution_percentage = 100
    scn.render.image_settings.file_format = "PNG"
    scn.render.film_transparent = False
    try:
        scn.view_settings.view_transform = "Standard"; scn.view_settings.look = "None"
    except Exception:
        pass
    w = bpy.data.worlds.new("MK_CurveWornWorld"); scn.world = w; w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.14, 0.16, 0.19, 1.0); bg.inputs[1].default_value = 0.72
    for name, energy, rot in (("MKW_Key", 3.2, (52, 0, 28)), ("MKW_Fill", 1.5, (60, 0, -120)),
                              ("MKW_Rim", 2.1, (38, 0, 160))):
        sd = bpy.data.lights.new(name, "SUN"); so = bpy.data.objects.new(name, sd)
        scn.collection.objects.link(so); sd.energy = energy; sd.angle = math.radians(8.0)
        so.rotation_euler = tuple(math.radians(v) for v in rot)
    cd = bpy.data.cameras.new("MK_CurveWornCam"); cam = bpy.data.objects.new("MK_CurveWornCam", cd)
    scn.collection.objects.link(cam); scn.camera = cam; cd.type = "ORTHO"
    return cam, cd


def place_camera(cam, cd, mn, mx, az_deg, el_deg, margin, rx, ry):
    center = 0.5 * (mn + mx); diag = float(np.linalg.norm(mx - mn))
    az, el = math.radians(az_deg), math.radians(el_deg)
    d = np.array([math.sin(az) * math.cos(el), -math.cos(az) * math.cos(el), math.sin(el)])
    cam.location = Vector(center + d * (diag * 2.6 + 0.05))
    look = Vector(center) - cam.location
    cam.rotation_euler = look.to_track_quat("-Z", "Y").to_euler()
    w, h = float(mx[0] - mn[0]), float(mx[2] - mn[2])
    if rx >= ry:
        scale = max(w, float(mx[1] - mn[1]), h * rx / ry)
    else:
        scale = max(h, w * ry / rx)
    cd.ortho_scale = scale * margin
    cd.clip_start = 0.001; cd.clip_end = 100.0


def bbox_objs(objs):
    dg = bpy.context.evaluated_depsgraph_get(); pts = []
    for o in objs:
        if o.type not in ("MESH", "CURVE"):
            continue
        ev = o.evaluated_get(dg); me = ev.to_mesh()
        try:
            for v in me.vertices:
                p = ev.matrix_world @ v.co
                pts.append((p.x, p.y, p.z))
        finally:
            ev.to_mesh_clear()
    arr = np.asarray(pts)
    return arr.min(0), arr.max(0)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", default="/home/user/motion-studio-sockboots/build/curve-knowledge/curve-knowledge-worn.blend")
    ap.add_argument("--out-dir", default="/home/user/motion-studio-sockboots/build/curve-knowledge/renders")
    a = ap.parse_args(argv)
    bpy.ops.wm.open_mainfile(filepath=a.blend)
    scn = bpy.context.scene
    rig = bpy.data.objects["Armature"]; rig.data.pose_position = "POSE"
    if (rig.animation_data is None or rig.animation_data.action is None):
        action = bpy.data.actions.get("Walk_M2M_Female_CC0")
        if action:
            if rig.animation_data is None: rig.animation_data_create()
            rig.animation_data.action = action
    cam, cd = setup_stage(); os.makedirs(a.out_dir, exist_ok=True)
    worn_coll = bpy.data.collections["MK_Curve_Worn"]
    worn = [o for o in worn_coll.objects if o.type in ("CURVE", "MESH")]
    worn_names = {o.name for o in worn}
    char = [o for o in scn.objects if o.type == "MESH" and o.name not in worn_names
            and o.name != "Part_Shoes" and not o.name.startswith("J_Bip_")
            and not any(c.name.startswith("Colliders") for c in o.users_collection)
            and not any(c.name.startswith("MK_Curve") for c in o.users_collection)]
    hair = bpy.data.objects.get("Hair")
    ahoge = bpy.data.objects.get("HairLock_Worn_S_Worn_Strand")
    ribbon = bpy.data.objects.get("Ribbon_Worn_Streamer")
    records = []; t_all = time.perf_counter()

    def render(name, mn, mx, az, el, margin, rx, ry):
        scn.render.resolution_x, scn.render.resolution_y = rx, ry
        place_camera(cam, cd, mn, mx, az, el, margin, rx, ry)
        path = os.path.join(a.out_dir, name + ".png"); scn.render.filepath = path
        t0 = time.perf_counter(); bpy.ops.render.render(write_still=True)
        records.append({"name": name, "file": os.path.basename(path), "az_deg": az, "el_deg": el,
                        "res": [rx, ry], "seconds": round(time.perf_counter() - t0, 2)})
        print("[render-worn]", name, records[-1]["seconds"], "s", flush=True)

    scn.frame_set(1); bpy.context.view_layer.update()
    bb_all = bbox_objs(char + worn)
    render("12_worn_curve_front", bb_all[0], bb_all[1], 22, 5, 1.10, 850, 1150)

    # close head view: hair + ahoge, custom framing slightly above head center
    bb_head = bbox_objs([hair, ahoge])
    pad = np.array([0.02, 0.02, 0.015])
    mn = np.minimum(bb_head[0], np.array([-0.20, -0.16, 1.42])) - pad
    mx = np.maximum(bb_head[1], np.array([0.26, 0.18, 1.86])) + pad
    render("13_worn_head_s_ahoge", mn, mx, 18, 6, 1.06, 950, 950)
    render("14_worn_head_side", mn, mx, 72, 6, 1.06, 950, 950)

    # back 3/4 view showing ribbon streaming off the crown
    bb_rib = bbox_objs([ribbon] + [o for o in [hair, bpy.data.objects.get("Tops")] if o is not None])
    pad2 = np.array([0.04, 0.04, 0.03])
    render("15_worn_ribbon_back34", bb_rib[0] - pad2, bb_rib[1] + pad2, 148, 12, 1.08, 1050, 900)

    scn.frame_set(25); bpy.context.view_layer.update()
    bb_walk = bbox_objs(char + worn)
    render("16_worn_walk25_curve", bb_walk[0], bb_walk[1], 24, 5, 1.10, 850, 1150)

    doc = {"schema": "curve-knowledge-worn-renders/v1",
           "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "engine": "BLENDER_EEVEE", "taa_render_samples": 16,
           "shots": records, "total_seconds": round(time.perf_counter() - t_all, 2)}
    path = os.path.join(a.out_dir, "render_worn_report.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    print("MK_CURVE_WORN_RENDER_OK", len(records), doc["total_seconds"], path, flush=True)


if __name__ == "__main__":
    main()
