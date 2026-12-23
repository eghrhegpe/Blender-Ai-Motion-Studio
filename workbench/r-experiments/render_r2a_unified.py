# -*- coding: utf-8 -*-
"""MToon + EEVEE renders of the unified R2a+V02 character (static + CC0 walk).

Run:
  blender -b build/round5/jk-girl-unified.blend -P workbench/r-experiments/render_r2a_unified.py -- \
    --out-dir build/round5/renders/unified_raw --json build/round5/r2a-unified-render.json
Host post-step: PIL 3x3 median filter only.
"""
from __future__ import annotations
import argparse, json, math, os, sys, time
from datetime import datetime, timezone
import bpy

STATIC = [
    ("unified_front", 0, 1.95, 0.86, 480, 720),
    ("unified_right", 90, 1.95, 0.86, 480, 720),
    ("unified_back", 180, 1.95, 0.86, 480, 720),
    ("unified_left", -90, 1.95, 0.86, 480, 720),
    ("unified_face", 0, 0.58, 1.44, 560, 560),
    ("unified_boots", 35, 0.62, 0.17, 640, 480),
]
WALK = [
    ("walk_m2m_f01_right", 1, 90, 1.95, 0.86, 360, 540),
    ("walk_m2m_f06_right", 6, 90, 1.95, 0.86, 360, 540),
    ("walk_m2m_f12_right", 12, 90, 1.95, 0.86, 360, 540),
    ("walk_m2m_f18_right", 18, 90, 1.95, 0.86, 360, 540),
    ("walk_m2m_f24_right", 24, 90, 1.95, 0.86, 360, 540),
    ("walk_m2m_f30_right", 30, 90, 1.95, 0.86, 360, 540),
]


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default="build/round5/renders/unified_raw")
    ap.add_argument("--json", default="build/round5/r2a-unified-render.json")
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
    w = bpy.data.worlds.new("UnifiedMtoonWorld"); scn.world = w; w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.83, 0.86, 0.90, 1.0); bg.inputs[1].default_value = 0.75
    sd = bpy.data.lights.new("UnifiedMtoonSun", "SUN"); so = bpy.data.objects.new("UnifiedMtoonSun", sd)
    scn.collection.objects.link(so); sd.energy = 2.6; sd.angle = math.radians(3.0)
    so.rotation_euler = (math.radians(52), 0.0, math.radians(28))
    cd = bpy.data.cameras.new("UnifiedMtoonCam"); cam = bpy.data.objects.new("UnifiedMtoonCam", cd)
    scn.collection.objects.link(cam); scn.camera = cam; cd.type = "ORTHO"
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    walk = bpy.data.actions.get("Walk_M2M_Female_CC0") or bpy.data.actions.get("Walk_12f")
    outdir = os.path.abspath(a.out_dir); os.makedirs(outdir, exist_ok=True)
    timings = {}; files = []; t_all = time.perf_counter()

    def shot(name, frame, ang, ortho, zc, rx, ry):
        t0 = time.perf_counter()
        scn.frame_set(frame)
        scn.render.resolution_x, scn.render.resolution_y = rx, ry
        cd.ortho_scale = ortho
        r = math.radians(ang); dist = 3.0
        cam.location = (dist * math.sin(r), -dist * math.cos(r), zc)
        cam.rotation_euler = (math.radians(90), 0, r)
        path = os.path.join(outdir, name + ".png")
        scn.render.filepath = path
        bpy.ops.render.render(write_still=True)
        timings[name + "_s"] = round(time.perf_counter() - t0, 2); files.append(path)

    # static rest-pose views: clear action and reset pose
    saved_action = arm.animation_data.action if arm.animation_data else None
    arm.animation_data_clear()
    for p in arm.pose.bones:
        p.rotation_mode = "QUATERNION"; p.rotation_quaternion = (1, 0, 0, 0); p.location = (0, 0, 0)
    bpy.context.view_layer.update()
    for name, ang, ortho, zc, rx, ry in STATIC:
        shot(name, 1, ang, ortho, zc, rx, ry)
    # walk frames
    if walk:
        arm.animation_data_create().action = walk
        bpy.context.view_layer.update()
        for name, frame, ang, ortho, zc, rx, ry in WALK:
            shot(name, frame, ang, ortho, zc, rx, ry)
    timings["total_s"] = round(time.perf_counter() - t_all, 2)
    doc = {
        "schema": "r2a-mtoon-render/v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source_blend": "build/round5/jk-girl-unified.blend",
        "blender": bpy.app.version_string, "engine": "BLENDER_EEVEE",
        "action": walk.name if walk else None,
        "taa_render_samples": a.samples,
        "static_shots": [n for n, *_ in STATIC], "walk_shots": [n for n, *_ in WALK],
        "raw_files": [os.path.relpath(p) for p in files],
        "timings_s": timings, "post_step": "PIL 3x3 median filter only",
    }
    with open(a.json, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=1)
    print("UNIFIED_RENDER_OK", a.json, len(files), "total_s", timings["total_s"])


if __name__ == "__main__":
    main()