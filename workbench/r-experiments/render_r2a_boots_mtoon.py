# -*- coding: utf-8 -*-
"""MToon + EEVEE renders of the R2a edited character with V02 short boots.

Run:
  blender -b build/round4/jk-girl-edited-boots.blend -P workbench/r-experiments/render_r2a_boots_mtoon.py -- \
    --out-dir build/round4/renders/boots/mtoon_raw --json build/round4/r2a-boots-mtoon.json
Host post-step: 3x3 median filter (same as render_r2a_edited_mtoon.py).
"""
from __future__ import annotations
import argparse, json, math, os, sys, time
from datetime import datetime, timezone
import bpy

SHOTS = [
    # name, frame, angle, ortho, zc, rx, ry
    ("boots_front", 1, 0, 0.56, 0.17, 560, 560),
    ("boots_34", 1, 35, 0.56, 0.17, 560, 560),
    ("boots_side", 1, 90, 0.56, 0.17, 560, 560),
    ("boots_back", 1, 180, 0.56, 0.17, 560, 560),
    ("walk_f04_boots", 4, 90, 0.60, 0.17, 560, 560),
    ("walk_f07_boots", 7, 90, 0.60, 0.17, 560, 560),
    ("edited_full_front", 1, 0, 1.95, 0.86, 480, 720),
    ("edited_full_34", 1, 35, 1.95, 0.86, 480, 720),
]


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default="build/round4/renders/boots/mtoon_raw")
    ap.add_argument("--json", default="build/round4/r2a-boots-mtoon.json")
    ap.add_argument("--samples", type=int, default=12)
    a = ap.parse_args(argv)
    scn = bpy.context.scene
    scn.render.engine = "BLENDER_EEVEE"
    scn.eevee.taa_render_samples = a.samples
    scn.eevee.use_raytracing = False
    scn.eevee.use_shadows = True
    scn.render.resolution_percentage = 100
    scn.render.image_settings.file_format = "PNG"
    scn.render.film_transparent = False
    w = bpy.data.worlds.new("BootsMtoonWorld")
    scn.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.83, 0.86, 0.90, 1.0)
    bg.inputs[1].default_value = 0.75
    sd = bpy.data.lights.new("BootsMtoonSun", "SUN")
    so = bpy.data.objects.new("BootsMtoonSun", sd)
    scn.collection.objects.link(so)
    sd.energy = 2.6
    sd.angle = math.radians(3.0)
    so.rotation_euler = (math.radians(52), 0.0, math.radians(28))
    cd = bpy.data.cameras.new("BootsMtoonCam")
    cam = bpy.data.objects.new("BootsMtoonCam", cd)
    scn.collection.objects.link(cam)
    scn.camera = cam
    cd.type = "ORTHO"
    outdir = os.path.abspath(a.out_dir)
    os.makedirs(outdir, exist_ok=True)
    timings = {}
    files = []
    t_all = time.perf_counter()
    for name, frame, ang, ortho, zc, rx, ry in SHOTS:
        t0 = time.perf_counter()
        scn.frame_set(frame)
        scn.render.resolution_x, scn.render.resolution_y = rx, ry
        cd.ortho_scale = ortho
        r = math.radians(ang)
        dist = 3.0
        cam.location = (dist * math.sin(r), -dist * math.cos(r), zc)
        cam.rotation_euler = (math.radians(90), 0, r)
        path = os.path.join(outdir, name + ".png")
        scn.render.filepath = path
        bpy.ops.render.render(write_still=True)
        timings[name + "_s"] = round(time.perf_counter() - t0, 2)
        files.append(path)
    timings["total_s"] = round(time.perf_counter() - t_all, 2)
    doc = {
        "schema": "r2a-boots-mtoon-render/v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source_blend": "build/round4/jk-girl-edited-boots.blend",
        "blender": "5.2.5 LTS",
        "engine": "BLENDER_EEVEE",
        "taa_render_samples": a.samples,
        "shots": [{"name": n, "frame": f, "angle_deg": ang, "ortho_scale": o, "res": [rx, ry]}
                  for n, f, ang, o, zc, rx, ry in SHOTS],
        "raw_files": [os.path.relpath(p) for p in files],
        "timings_s": timings,
        "post_step": "PIL 3x3 median filter only",
    }
    with open(a.json, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=1)
    print("BOOTS_MTOON_OK", a.json, len(files), "total_s", timings["total_s"])


if __name__ == "__main__":
    main()
