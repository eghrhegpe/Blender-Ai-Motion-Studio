"""R10 — SweetOval art pass: a real pink bob, richer iris, coherent outfit, natural stance.

R9 shipped three standalone assets but the art was weak: the "bob" was the original
twin-tail cards shortened, and the recolour flattened the hair shading. This pass keeps
the R9 identity baking (SweetOval.blend already carries the baked Basis + 57 keys) and
rebuilds only the things that are visually wrong:

* hair: one continuous curtain shell (crown → jaw, per-azimuth drop, inward-curled tips)
  plus pointed accent strands and a six-lock fringe — a bob you could name, not a helmet;
* shading: a purpose-built albedo (root shadow / wavy angel-ring highlight / strand lines)
  instead of compressing the template texture, with a MToon Shade Color factor;
* iris: low-compression tint so the pupil, dark rim and highlight survive;
* outfit: cream blouse / lavender-grey skirt / rose ribbon, all via MToon factors;
* stance: arms down from T-pose, slight elbow bend and head tilt.

Run:
  blender -b build/round7/r9-characters/SweetOval/SweetOval.blend -t 2 --python-exit-code 1 \
    -P workbench/r-experiments/probe_character_r10_sweetoval.py -- \
    --workdir build/round8/r10-sweetoval --evidence-dir docs/media/evidence/r10-sweetoval \
    --out build/round8/r10-sweetoval/r10-sweetoval.json
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))

from character_hair import (  # noqa: E402  (Blender runs this file directly)
    HEAD_BONE, HEAD_C, RX, RY, RZ, _action_fcurves, compose_sheets, ellip,
    base_colour_image, drop_len, hair_clip, hair_texture, hairline_phi, idle_animation,
    luma_tint, mtoon_group,
    natural_stance, rotate_bone, setup_render, shell_mesh, shoot, strand_mesh,
    style_material,
)

# ------------------------------------------------------------------ SweetOval look
DETAIL = [dict(a0=a * 0.9, phi0=26, a1=a, z_tip=1.396, width=0.052, lift=1.03,
               bulge=0.04, curl=0.22, tip_sharp=0.08, tip_start=0.34)
          for a in (-148, -104, -82, 82, 104, 148, 180)]
DETAIL += [dict(a0=a * 0.8, phi0=34, a1=a, z_tip=1.410, width=0.046, lift=1.032,
                bulge=0.0, curl=0.12, tip_sharp=0.08, tip_start=0.34)
           for a in (-72, -60, 60, 72)]
BANGS = [dict(a0=a * 0.72, phi0=44, a1=a + 4, z_tip=tip, width=0.082, lift=1.024,
              bulge=0.02, curl=0.05, twist=6.0, tip_sharp=0.18, tip_start=0.62)
         for a, tip in ((-52, 1.492), (-31, 1.500), (-9, 1.486),
                        (13, 1.498), (35, 1.488), (51, 1.494))]
BANGS += [dict(a0=a * 0.72, phi0=46, a1=a + 6, z_tip=tip, width=0.036, lift=1.028,
               bulge=0.03, curl=0.03, twist=7.0, tip_sharp=0.10, tip_start=0.5)
          for a, tip in ((-21, 1.470), (6, 1.466))]
INNER = [dict(a0=a * 0.86, phi0=44, a1=a, z_tip=z, width=0.058, lift=1.008,
              bulge=0.03, curl=0.10, tip_sharp=0.10, tip_start=0.42)
         for a, z in ((-160, 1.408), (-128, 1.402), (-96, 1.412), (-64, 1.404),
                      (64, 1.406), (96, 1.410), (128, 1.400), (160, 1.406))]


def build_hair():
    objs = [shell_mesh()]
    inner_shell = shell_mesh(name="HairUnder", f=1.008, drop_scale=0.72, hairline_bias=6.0)
    for i, p in enumerate(DETAIL + BANGS):
        p = dict(p)
        p["uv_shift"] = ((i * 0.41) % 0.14) - 0.07
        objs.append(strand_mesh(f"Lock{i:02d}", **p))
    for i, p in enumerate(INNER):
        p = dict(p)
        p["uv_shift"] = 0.12
        objs.append(strand_mesh(f"Under{i:02d}", **p))
    return objs, inner_shell



def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", type=Path, default=Path("build/round8/r10-sweetoval"))
    ap.add_argument("--evidence-dir", type=Path, default=Path("docs/media/evidence/r10-sweetoval"))
    ap.add_argument("--out", type=Path, default=Path("build/round8/r10-sweetoval/r10-sweetoval.json"))
    ap.add_argument("--skip-anim", action="store_true")
    a = ap.parse_args(argv)
    a.workdir.mkdir(parents=True, exist_ok=True)
    a.evidence_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()

    blob = bpy.context.blend_data  # noqa: F841  (kept for parity with the other probes)
    body = bpy.data.objects["Body"]
    face = bpy.data.objects["Face"]
    arm = bpy.data.objects["Armature"]

    # ---- 1. hair: drop the R9 cards, build the bob
    old = bpy.data.objects.get("Hair001")
    if old:
        bpy.data.objects.remove(old, do_unlink=True)
    objs, inner_shell = build_hair()
    hair_mat = style_material(bpy.data.materials["F00_000_Hair_00_HAIR_01"], "SweetOval_Hair",
                              lit=(1.0, 0.95, 0.97), shade=(0.48, 0.16, 0.26),
                              shift=0.02, toony=0.65, image=hair_texture(),
                              unlink_shade_tex=True)
    under_mat = style_material(bpy.data.materials["F00_000_Hair_00_HAIR_01"], "SweetOval_HairUnder",
                               lit=(0.74, 0.62, 0.66), shade=(0.26, 0.07, 0.13),
                               shift=-0.10, toony=0.9,
                               image=hair_texture(name="HairUnderTex", base=(0.70, 0.36, 0.44)),
                               unlink_shade_tex=True)
    for o in objs:
        o.data.materials.append(hair_mat)
    inner_shell.data.materials.append(under_mat)
    objs.append(inner_shell)
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    hair = bpy.context.view_layer.objects.active
    hair.name = "Hair001"
    hair.vertex_groups.new(name=HEAD_BONE).add(range(len(hair.data.vertices)), 1.0, "REPLACE")
    solid = hair.modifiers.new("Solidify", "SOLIDIFY")
    solid.thickness = 0.006
    solid.offset = 0.0
    solid.use_rim = True

    # ---- 2. iris: keep pupil/rim/highlight, only shift hue with little compression
    iris_src = bpy.data.materials["F00_000_00_EyeIris_00_EYE"]
    iris_tex = luma_tint(base_colour_image(iris_src).image, (150, 92, 214),
                         gamma=1.0, floor=0.30, tag="SweetOval")
    iris_mat = style_material(iris_src, "SweetOval_Iris", lit=(1.0, 1.0, 1.0),
                              shade=(0.55, 0.35, 0.75), shift=0.1, toony=0.5,
                              image=iris_tex, unlink_shade_tex=True)
    face.data.materials[5] = iris_mat

    # ---- 3. outfit: cream blouse, lavender-grey skirt, rose ribbon
    outfit = {
        "F00_001_01_Tops_01_CLOTH": ("SweetOval_Tops", (200, 124, 144), (0.18, 1.0), (1.0, 1.0, 1.0)),
        "F00_001_01_Bottoms_01_CLOTH": ("SweetOval_Skirt", (118, 96, 130), (0.20, 0.95), (1.0, 1.0, 1.0)),
        "F00_001_01_Accessory_Tie_01_CLOTH": ("SweetOval_Ribbon", (214, 96, 128), (0.25, 1.0), (1.0, 1.0, 1.0)),
    }
    outfit_images = {}
    for src_name, (new_name, lit, tint, shade) in outfit.items():
        src = bpy.data.materials.get(src_name)
        if not src:
            continue
        base = base_colour_image(src)
        img = None
        if base is not None:
            img = luma_tint(base.image, lit, gamma=tint[1], floor=tint[0], tag=new_name)
            outfit_images[new_name] = img.name
        mat = style_material(src, new_name, lit=lit, shade=shade, shift=0.1, toony=0.6,
                             image=img, unlink_shade_tex=False)
        for slot in body.data.materials:
            if slot and slot.name == src_name:
                body.data.materials[body.data.materials.find(src_name)] = mat
                break

    # ---- 3b. one pearl clip on the temple (the only new non-hair geometry)
    clip = hair_clip()
    clip_mat = style_material(bpy.data.materials["F00_001_01_Tops_01_CLOTH"], "SweetOval_Clip",
                              lit=(1.0, 0.99, 0.97), shade=(0.82, 0.76, 0.78),
                              shift=0.1, toony=0.5, unlink_shade_tex=True)
    clip.data.materials.append(clip_mat)
    clip.vertex_groups.new(name=HEAD_BONE).add(range(len(clip.data.vertices)), 1.0, "REPLACE")
    md = clip.modifiers.new("Armature", "ARMATURE")
    md.object = arm

    # ---- 4. stance
    natural_stance(arm)

    # ---- 5. renders
    cam = setup_render()
    out = a.workdir / "renders"
    out.mkdir(exist_ok=True)
    shots = {
        "front": ((0, -3.0, 0.95), (0, 0, 0.95), 1.75),
        "three_quarter": ((1.7, -2.5, 1.0), (0, 0, 0.95), 1.75),
        "side": ((3.0, 0, 0.95), (0, 0, 0.95), 1.75),
        "back": ((0, 3.0, 0.95), (0, 0, 0.95), 1.75),
    }
    body_paths = {k: shoot(cam, out / f"{k}.png", loc, tgt, osc, 420, 660)
                  for k, (loc, tgt, osc) in shots.items()}
    head_shots = {
        "head_front": ((0, -2.2, 1.50), (0, 0, 1.50), 0.52),
        "head_three_quarter": ((1.3, -1.8, 1.52), (0, 0, 1.50), 0.52),
        "head_side": ((2.2, 0, 1.50), (0, 0, 1.50), 0.52),
        "head_back": ((0, 2.2, 1.50), (0, 0, 1.50), 0.52),
    }
    head_paths = {k: shoot(cam, out / f"{k}.png", loc, tgt, osc, 520, 620)
                  for k, (loc, tgt, osc) in head_shots.items()}
    close = shoot(cam, out / "face_closeup.png", (0, -1.4, 1.50), (0, 0, 1.495), 0.30, 560, 560)
    detail = {
        "hair_back_detail": ((0.9, 1.9, 1.56), (0, 0.02, 1.47), 0.40),
        "hair_side_detail": ((1.9, 0.3, 1.52), (0.02, 0, 1.47), 0.40),
    }
    detail_paths = {k: shoot(cam, out / f"{k}.png", loc, tgt, osc, 480, 480)
                    for k, (loc, tgt, osc) in detail.items()}

    # ---- 6. assets
    cdir = a.workdir
    blend = cdir / "SweetOval.blend"
    glb = cdir / "SweetOval.glb"
    vrm = cdir / "SweetOval.vrm"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend))
    bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB")
    vrm_ok, vrm_err = True, ""
    try:
        bpy.ops.export_scene.vrm(filepath=str(vrm))
    except Exception as exc:  # noqa: BLE001
        vrm_ok, vrm_err = False, f"{type(exc).__name__}: {exc}"

    # ---- 7. idle animation (after the static assets so .blend/.glb/.vrm stay pose-only)
    anim_dir = cdir / "anim"
    anim_dir.mkdir(exist_ok=True)
    anim = {"skipped": True} if a.skip_anim else idle_animation(arm)
    anim_frames = []
    for idx, f in enumerate(([] if a.skip_anim else range(1, 26, 2)), start=1):
        bpy.context.scene.frame_set(f)
        anim_frames.append(str(shoot(cam, anim_dir / f"frame-{idx:02d}.png",
                                     (0, -3.0, 1.02), (0, 0, 1.02), 1.75, 420, 660)))
    mp4 = a.evidence_dir / "r10-idle.mp4"
    if not a.skip_anim:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "6",
                        "-i", str(anim_dir / "frame-%02d.png"), "-vf", "scale=420:660",
                        "-pix_fmt", "yuv420p", str(mp4)], check=True)
    bpy.context.scene.frame_set(1)

    hw = np.array([tuple(hair.matrix_world @ v.co) for v in hair.data.vertices])
    doc = {
        "schema": "r10-sweetoval/v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "hair": {
            "style": "bob",
            "shell_rings": [144, 30],
            "shells": 2,
            "strands": len(DETAIL + BANGS + INNER),
            "clip": "HairClip",
            "vertices": len(hair.data.vertices),
            "bbox_m": [hw.min(0).round(4).tolist(), hw.max(0).round(4).tolist()],
            "tip_z_mm": round(float(hw[:, 2].min()) * 1000, 1),
            "material": hair_mat.name,
            "texture": hair_mat.node_tree.nodes["Mtoon1BaseColorTexture.Image"].image.name,
            "modifier": [m.type for m in hair.modifiers],
        },
        "face": {
            "materials": [m.name for m in face.data.materials],
            "shape_keys": len(face.data.shape_keys.key_blocks),
        },
        "outfit": {k: {"material": v[0], "tint": v[1], "floor_gamma": v[2]} for k, v in outfit.items()},
        "stance": {"arms_down_deg": 62.0, "elbow_deg": 8.0, "head_yaw_deg": 4.0, "head_roll_deg": -3.0},
        "renders": {"body": [str(v) for v in body_paths.values()], "head": [str(v) for v in head_paths.values()],
                    "closeup": str(close), "detail": [str(v) for v in detail_paths.values()]},
        "animation": {**anim, "mp4": str(mp4), "frames_dir": str(anim_dir),
                      "mp4_bytes": mp4.stat().st_size if mp4.exists() else 0},
        "outputs": {p.name: p.stat().st_size for p in (blend, glb, vrm) if p.exists()},
        "vrm_ok": vrm_ok, "vrm_error": vrm_err,
        "seconds": round(time.perf_counter() - t0, 2),
        "limitations": [
            "Hair is generated from one lofted shell plus 13 pointed strands; it is not a sculpted asset and has no per-strand editability beyond the parameters in this script.",
            "Iris keeps the template texture (pupil, rim, highlight) with a hue shift; no new iris art was drawn.",
            "Outfit changes are MToon factors + luminance tints on the template textures, not new garment geometry.",
            "The idle is keyed on the existing rig (head + arms only) and encoded to mp4; it is not inside the exported VRM and no VRM runtime check was run.",
            "One pearl clip is the only new non-hair geometry; the outfit is still texture/factor work on the template meshes.",
        ],
    }
    prev = Path("build/round7/r9-characters/renders/SweetOval")
    try:
        doc["sheets"] = compose_sheets(out, a.evidence_dir, prev if prev.exists() else None)
    except Exception as exc:  # noqa: BLE001
        doc["sheets_error"] = f"{type(exc).__name__}: {exc}"
    a.out.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print("R10_OK", json.dumps({"hair_verts": doc["hair"]["vertices"],
                                "tip_z_mm": doc["hair"]["tip_z_mm"],
                                "keys": doc["face"]["shape_keys"],
                                "vrm_ok": vrm_ok, "seconds": doc["seconds"]}, ensure_ascii=False))


main()