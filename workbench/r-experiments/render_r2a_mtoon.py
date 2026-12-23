# -*- coding: utf-8 -*-
"""R2a MToon + EEVEE multi-view renders (correct anime look, no new engine).

The VRM add-on keeps each material as its ``VRM Add-on MToon 1.0`` node groups
and adds ``MToon Outline`` geometry-nodes modifiers on Body/Face.  Blender 5.2
EEVEE renders those MToon groups (skin, iris/highlight layers, hair highlight
and canvas texture) unlike Workbench, which showed the eyes as grey-white.

Runs inside Blender:
  blender -b build/round4/jk-girl-cc0.blend -P workbench/r-experiments/render_r2a_mtoon.py -- \
      --out-dir build/round4/renders/mtoon_raw --json build/round4/r2a-mtoon-render.json

Host-side post step (PIL): 3x3 median filter removes the 1-2 px bright
sub-pixel texture-sampling speckles that EEVEE-on-llvmpipe leaves on tiny UV
slivers (absent in Workbench, present even in emission-only tests); no other
color grading or retouching is applied.
"""
from __future__ import annotations

import json
import math
import os
import sys
import time
from datetime import datetime, timezone

import bpy


VIEWS = (
    # name, angle_deg, ortho_scale, z_center, res_x, res_y
    ("front", 0, 1.95, 0.86, 480, 720),
    ("right", 90, 1.95, 0.86, 480, 720),
    ("back", 180, 1.95, 0.86, 480, 720),
    ("left", -90, 1.95, 0.86, 480, 720),
    ("face", 0, 0.58, 1.44, 600, 600),
)


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default="build/round4/renders/mtoon_raw")
    ap.add_argument("--json", default="build/round4/r2a-mtoon-render.json")
    ap.add_argument("--samples", type=int, default=16)
    a = ap.parse_args(argv)

    scn = bpy.context.scene
    scn.render.engine = "BLENDER_EEVEE"
    scn.eevee.taa_render_samples = a.samples
    scn.eevee.use_raytracing = False
    scn.eevee.use_shadows = True
    scn.render.resolution_percentage = 100
    scn.render.image_settings.file_format = "PNG"
    scn.render.film_transparent = False

    world = bpy.data.worlds.new("R2aMtoonWorld")
    scn.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.83, 0.86, 0.90, 1.0)
    bg.inputs[1].default_value = 0.75

    sun_data = bpy.data.lights.new("R2aMtoonSun", "SUN")
    sun = bpy.data.objects.new("R2aMtoonSun", sun_data)
    scn.collection.objects.link(sun)
    sun_data.energy = 2.6
    sun_data.angle = math.radians(3.0)
    sun.rotation_euler = (math.radians(52), 0.0, math.radians(28))

    cam_data = bpy.data.cameras.new("R2aMtoonCam")
    cam = bpy.data.objects.new("R2aMtoonCam", cam_data)
    scn.collection.objects.link(cam)
    scn.camera = cam
    cam_data.type = "ORTHO"

    outdir = os.path.abspath(a.out_dir)
    os.makedirs(outdir, exist_ok=True)
    timings = {}
    files = []
    t_all = time.perf_counter()
    for name, ang, ortho, zc, rx, ry in VIEWS:
        t0 = time.perf_counter()
        scn.render.resolution_x = rx
        scn.render.resolution_y = ry
        cam_data.ortho_scale = ortho
        if name == "face":
            cam.location = (0.0, -1.0, zc)
            cam.rotation_euler = (math.radians(90), 0, 0)
        else:
            r = math.radians(ang)
            dist = 3.0
            cam.location = (dist * math.sin(r), -dist * math.cos(r), zc)
            cam.rotation_euler = (math.radians(90), 0, r)
        path = os.path.join(outdir, f"jk-girl-mtoon_{name}.png")
        scn.render.filepath = path
        bpy.ops.render.render(write_still=True)
        timings[name + "_s"] = round(time.perf_counter() - t0, 2)
        files.append(path)
    timings["total_s"] = round(time.perf_counter() - t_all, 2)

    mats = []
    for m in bpy.data.materials:
        if m.use_nodes:
            for n in m.node_tree.nodes:
                if n.type == "GROUP" and n.node_tree and "MToon" in n.node_tree.name:
                    mats.append(m.name)
                    break
    outline_mods = sum(1 for o in bpy.data.objects if o.type == "MESH" for m in o.modifiers
                       if m.type == "NODES" and "Outline" in m.name)
    doc = {
        "schema": "r2a-mtoon-render/v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "blender": "5.2.5 LTS",
        "engine": "BLENDER_EEVEE",
        "material_backend": "VRM Add-on MToon 1.0 node groups (VRM add-on 4.10.7)",
        "mtoon_materials": len(mats),
        "mtoon_outline_modifiers": outline_mods,
        "taa_render_samples": a.samples,
        "world_background": [0.83, 0.86, 0.90, 1.0],
        "sun_energy": 2.6,
        "views": [{"name": n, "angle_deg": ang, "ortho_scale": o, "z": zc, "res": [rx, ry]} for n, ang, o, zc, rx, ry in VIEWS],
        "raw_files": [os.path.relpath(p) for p in files],
        "timings_s": timings,
        "post_step": "PIL 3x3 median filter only (removes 1-2 px EEVEE/llvmpipe texture-LOD speckles); no grading/retouching",
    }
    os.makedirs(os.path.dirname(os.path.abspath(a.json)), exist_ok=True)
    with open(a.json, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=1)
    print("MTOON_RENDER_OK", a.json, "views", len(files), "total_s", timings["total_s"])


if __name__ == "__main__":
    main()
