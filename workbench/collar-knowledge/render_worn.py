# -*- coding: utf-8 -*-
"""Worn renders for L7: the three collar assets on the unified JK, REST + Walk.

Run:
  /home/user/bin/blender -b -P workbench/collar-knowledge/render_worn.py -- \
      --blend /home/user/motion-studio-sockboots/build/collar-knowledge/collar-knowledge-worn.blend \
      --out-dir /home/user/motion-studio-sockboots/build/collar-knowledge/renders/worn
"""
from __future__ import annotations
import argparse, json, math, os, sys, time
from datetime import datetime, timezone

import bpy
import numpy as np
from mathutils import Vector

SHOTS = [
    ("w01_worn_front34", 1, 30, 8, 1.80, 900, 1000),
    ("w02_worn_side", 1, 84, 6, 1.80, 900, 1000),
    ("w03_worn_back34", 1, 152, 14, 1.80, 900, 1000),
    ("w04_walk_f13_front34", 13, 32, 8, 1.80, 900, 1000),
    ("w05_walk_f25_front34", 25, 32, 8, 1.80, 900, 1000),
    ("w06_walk_f13_side", 13, 84, 6, 1.80, 900, 1000),
]
CAM_TARGET = np.array([0.0, 0.0, 0.95])


def setup_stage():
    scn = bpy.context.scene
    scn.render.engine = "BLENDER_EEVEE"
    scn.eevee.taa_render_samples = 24
    scn.eevee.use_raytracing = False
    scn.render.resolution_percentage = 100
    scn.render.image_settings.file_format = "PNG"
    try:
        scn.view_settings.view_transform = "Standard"
        scn.view_settings.look = "None"
    except Exception:
        pass
    w = bpy.data.worlds.new("MK_CollarWornWorld")
    scn.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.13, 0.145, 0.175, 1.0)
    bg.inputs[1].default_value = 0.7
    for name, energy, rot in (("MK_Key", 3.4, (54, 0, 26)), ("MK_Fill", 1.6, (62, 0, -118)),
                              ("MK_Rim", 2.4, (34, 0, 158))):
        sd = bpy.data.lights.new(name, "SUN")
        so = bpy.data.objects.new(name, sd)
        scn.collection.objects.link(so)
        sd.energy = energy
        sd.angle = math.radians(9.0)
        so.rotation_euler = tuple(math.radians(v) for v in rot)
    cd = bpy.data.cameras.new("MK_CollarWornCam")
    cam = bpy.data.objects.new("MK_CollarWornCam", cd)
    scn.collection.objects.link(cam)
    scn.camera = cam
    cd.type = "ORTHO"
    return cam, cd


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", default="/home/user/motion-studio-sockboots/build/collar-knowledge/"
                                        "collar-knowledge-worn.blend")
    ap.add_argument("--out-dir",
                    default="/home/user/motion-studio-sockboots/build/collar-knowledge/renders/worn")
    a = ap.parse_args(argv)
    bpy.ops.wm.open_mainfile(filepath=a.blend)
    scn = bpy.context.scene
    for cname in ("MK_Collar_NegativeControls", "MK_Collar_HumanRoute", "MK_Collar_Profiles"):
        c = bpy.data.collections.get(cname)
        if c is not None:
            c.hide_render = True
            c.hide_viewport = True
    keep = {"Collar_Shirt", "Cuff_Sleeve"}   # one coherent outfit for the worn shots
    ac = bpy.data.collections.get("MK_Collar_Assets")
    if ac is not None:
        for o in ac.objects:
            o.hide_render = o.name not in keep
    cam, cd = setup_stage()
    os.makedirs(a.out_dir, exist_ok=True)
    records = []
    for name, frame, az, el, scale, rx, ry in SHOTS:
        scn.frame_set(frame)
        bpy.context.view_layer.update()
        az_r, el_r = math.radians(az), math.radians(el)
        d = np.array([math.sin(az_r) * math.cos(el_r), -math.cos(az_r) * math.cos(el_r),
                      math.sin(el_r)])
        cam.location = Vector(CAM_TARGET + d * 1.4 + np.array([0, 0, 0.05]))
        look = Vector(CAM_TARGET) - cam.location
        cam.rotation_euler = look.to_track_quat("-Z", "Y").to_euler()
        cd.ortho_scale = scale
        cd.clip_start = 0.001
        cd.clip_end = 100.0
        scn.render.resolution_x, scn.render.resolution_y = rx, ry
        path = os.path.join(a.out_dir, name + ".png")
        scn.render.filepath = path
        t0 = time.perf_counter()
        bpy.ops.render.render(write_still=True)
        records.append({"name": name, "file": os.path.basename(path), "frame": frame,
                        "az_deg": az, "el_deg": el, "res": [rx, ry],
                        "seconds": round(time.perf_counter() - t0, 2)})
        print("[render-worn]", name, records[-1]["seconds"], "s", flush=True)
    report = os.path.join(a.out_dir, "render_report.json")
    doc = {"schema": "collar-knowledge-worn-renders/v1",
           "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "engine": "BLENDER_EEVEE", "taa_render_samples": 24,
           "shots": records, "total_seconds": round(sum(r["seconds"] for r in records), 2)}
    with open(report, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    print("MK_COLLAR_WORN_RENDER_OK", len(records), doc["total_seconds"], report, flush=True)


if __name__ == "__main__":
    main()