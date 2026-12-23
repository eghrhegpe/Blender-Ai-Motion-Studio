# -*- coding: utf-8 -*-
"""R11 — CoolSharp, long straight hair.

Reuses the shared generator from R10 (`character_hair.py`) instead of copying it: only the
profile (hairline, drop length), the lock table and the colours change. If this probe works,
the bob code was a generator, not a one-off asset.

Run:
  /home/user/bin/blender -b build/round7/r9-characters/CoolSharp/CoolSharp.blend -t 2 \
    --python-exit-code 1 -P workbench/r-experiments/probe_character_r11_coolsharp.py -- \
    --workdir build/round8/r11-coolsharp --evidence-dir docs/media/evidence/r11-coolsharp \
    --out build/round8/r11-coolsharp/r11-coolsharp.json
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from character_hair import (  # noqa: E402
    HEAD_BONE, HEAD_C, RX, RY, RZ, _action_fcurves, base_colour_image, compose_sheets,
    ellip, hair_texture, idle_animation, luma_tint, natural_stance, setup_render,
    shell_mesh, shoot, strand_mesh, style_material,
)


# ------------------------------------------------------------------ long-hair profile
def long_hairline(a_deg):
    """Centre part: high in front, lowest at the nape."""
    x = abs(((a_deg + 180) % 360) - 180)
    if x <= 30:
        return 56.0
    if x >= 140:
        return 102.0
    t = (x - 30) / 110.0
    return 56.0 + 46.0 * t


def long_drop(a_deg):
    """Feet of hair: short fringe above the brow, then a straight fall to mid-back."""
    x = abs(((a_deg + 180) % 360) - 180)
    if x < 30:
        return 0.028 + 0.002 * math.sin(math.radians(a_deg * 5))
    if x < 62:
        t = (x - 30) / 32.0
        return 0.028 + (0.150 - 0.028) * (t ** 0.8)
    t = min(1.0, (x - 62) / 40.0)
    return 0.150 + (0.405 - 0.150) * (t ** 0.65) + 0.008 * math.sin(math.radians(a_deg * 2.0))


# face-framing locks reach the chest, back locks stop at mid-back
LOCKS = [dict(a0=a * 0.94, phi0=34, a1=a, z_tip=z, width=0.050, lift=1.022,
              bulge=0.015, curl=0.03, tip_sharp=0.06, tip_start=0.30)
         for a, z in ((-42, 1.150), (-60, 1.185), (42, 1.150), (60, 1.185))]
LOCKS += [dict(a0=a * 0.9, phi0=40, a1=a, z_tip=z, width=0.070, lift=1.028,
               bulge=0.01, curl=0.03, tip_sharp=0.06, tip_start=0.28)
          for a, z in ((-88, 1.170), (-112, 1.160), (-140, 1.150), (-168, 1.145),
                       (168, 1.145), (140, 1.150), (112, 1.160), (88, 1.170), (180, 1.140))]
FRINGE = [dict(a0=a * 0.7, phi0=34, a1=a + 2, z_tip=1.508, width=0.076, lift=1.018,
               bulge=0.008, curl=0.015, twist=2.0, tip_sharp=0.30, tip_start=0.80)
          for a in (-30, -15, 0, 15, 30)]
FRINGE += [dict(a0=a * 0.72, phi0=38, a1=a + 4, z_tip=tip, width=0.032, lift=1.024,
                bulge=0.02, curl=0.02, twist=5.0, tip_sharp=0.12, tip_start=0.5)
           for a, tip in ((-24, 1.470), (24, 1.470))]
INNER_LOCKS = [dict(a0=a * 0.88, phi0=44, a1=a, z_tip=z, width=0.066, lift=1.008,
                    bulge=0.01, curl=0.03, tip_sharp=0.06, tip_start=0.30)
               for a, z in ((-150, 1.205), (-112, 1.215), (-76, 1.220),
                            (76, 1.220), (112, 1.215), (150, 1.205))]


def build_hair():
    objs = [shell_mesh(hairline_fn=long_hairline, drop_fn=long_drop)]
    inner = shell_mesh(name="HairUnder", f=1.006, drop_scale=0.86, hairline_bias=5.0,
                       hairline_fn=long_hairline, drop_fn=long_drop)
    for i, p in enumerate(LOCKS + FRINGE):
        p = dict(p)
        p["uv_shift"] = ((i * 0.37) % 0.12) - 0.06
        p["hairline_fn"] = long_hairline
        objs.append(strand_mesh(f"Lock{i:02d}", **p))
    for i, p in enumerate(INNER_LOCKS):
        p = dict(p)
        p["uv_shift"] = 0.11
        p["hairline_fn"] = long_hairline
        objs.append(strand_mesh(f"Under{i:02d}", **p))
    return objs, inner


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", type=Path, default=Path("build/round8/r11-coolsharp"))
    ap.add_argument("--evidence-dir", type=Path, default=Path("docs/media/evidence/r11-coolsharp"))
    ap.add_argument("--out", type=Path, default=Path("build/round8/r11-coolsharp/r11-coolsharp.json"))
    ap.add_argument("--skip-anim", action="store_true")
    a = ap.parse_args(argv)
    a.workdir.mkdir(parents=True, exist_ok=True)
    a.evidence_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()

    body = bpy.data.objects["Body"]
    face = bpy.data.objects["Face"]
    arm = bpy.data.objects["Armature"]

    # ---- 1. hair
    old = bpy.data.objects.get("Hair001")
    if old:
        bpy.data.objects.remove(old, do_unlink=True)
    objs, inner_shell = build_hair()
    hair_mat = style_material(bpy.data.materials["F00_000_Hair_00_HAIR_01"], "CoolSharp_Hair",
                              lit=(0.72, 0.78, 0.94), shade=(0.06, 0.08, 0.20),
                              shift=-0.02, toony=0.55,
                              image=hair_texture(name="HairNavyTex", base=(0.11, 0.14, 0.27)),
                              unlink_shade_tex=True)
    under_mat = style_material(bpy.data.materials["F00_000_Hair_00_HAIR_01"], "CoolSharp_HairUnder",
                               lit=(0.46, 0.52, 0.68), shade=(0.05, 0.06, 0.14),
                               shift=-0.12, toony=0.9,
                               image=hair_texture(name="HairNavyUnderTex", base=(0.07, 0.09, 0.18)),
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

    # ---- 2. iris: steel blue, keep pupil/rim/highlight
    iris_src = bpy.data.materials["F00_000_00_EyeIris_00_EYE"]
    iris_tex = luma_tint(base_colour_image(iris_src).image, (86, 122, 172),
                         gamma=1.0, floor=0.30, tag="CoolSharp")
    iris_mat = style_material(iris_src, "CoolSharp_Iris", lit=(1.0, 1.0, 1.0),
                              shade=(0.34, 0.42, 0.58), shift=0.1, toony=0.5,
                              image=iris_tex, unlink_shade_tex=True)
    face.data.materials[5] = iris_mat

    # ---- 3. outfit: charcoal blazer + slate skirt + deep blue tie
    # these template cloth materials are driven by MToon Lit Color (their texture link is not
    # the one that reaches Base Color), so the colour has to live in Lit/Shade, in 0..1
    outfit = {
        "F00_001_01_Tops_01_CLOTH": ("CoolSharp_Tops", (0.58, 0.62, 0.70), (120, 126, 140), (0.30, 0.33, 0.40)),
        "F00_001_01_Bottoms_01_CLOTH": ("CoolSharp_Skirt", (0.44, 0.48, 0.60), (86, 96, 118), (0.22, 0.25, 0.33)),
        # the bow keeps the template's warm red: the only accent against navy
        "F00_001_01_Accessory_Tie_01_CLOTH": ("CoolSharp_Ribbon", (1.0, 1.0, 1.0), (214, 78, 62), (0.6, 0.32, 0.3)),
    }
    for src_name, (new_name, lit, tint, shade) in outfit.items():
        src = bpy.data.materials.get(src_name)
        if not src:
            continue
        base = base_colour_image(src)
        if base is None:  # e.g. the tie: take the first image node that feeds anything
            base = next((n for n in src.node_tree.nodes if n.type == "TEX_IMAGE"), None)
        img = None
        if base is not None:
            img = luma_tint(base.image, tint, gamma=1.0, floor=0.55, tag=new_name)
        mat = style_material(src, new_name, lit=lit, shade=shade,
                             shift=0.1, toony=0.6, image=img, unlink_shade_tex=False)
        for slot in body.data.materials:
            if slot and slot.name == src_name:
                body.data.materials[body.data.materials.find(src_name)] = mat
                break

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
        "head_front": ((0, -2.2, 1.48), (0, 0, 1.46), 0.60),
        "head_three_quarter": ((1.3, -1.8, 1.50), (0, 0, 1.46), 0.60),
        "head_side": ((2.2, 0, 1.48), (0, 0, 1.46), 0.60),
        "head_back": ((0, 2.2, 1.48), (0, 0, 1.46), 0.60),
    }
    head_paths = {k: shoot(cam, out / f"{k}.png", loc, tgt, osc, 520, 620)
                  for k, (loc, tgt, osc) in head_shots.items()}
    close = shoot(cam, out / "face_closeup.png", (0, -1.4, 1.50), (0, 0, 1.495), 0.30, 560, 560)
    detail = {
        "hair_back_detail": ((0.9, 1.9, 1.42), (0, 0.02, 1.30), 0.62),
        "hair_side_detail": ((1.9, 0.3, 1.36), (0.02, 0, 1.28), 0.62),
    }
    detail_paths = {k: shoot(cam, out / f"{k}.png", loc, tgt, osc, 480, 480)
                    for k, (loc, tgt, osc) in detail.items()}

    # ---- 6. assets
    cdir = a.workdir
    blend = cdir / "CoolSharp.blend"
    glb = cdir / "CoolSharp.glb"
    vrm = cdir / "CoolSharp.vrm"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend))
    bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB")
    vrm_ok, vrm_err = True, ""
    try:
        bpy.ops.export_scene.vrm(filepath=str(vrm))
    except Exception as exc:  # noqa: BLE001
        vrm_ok, vrm_err = False, f"{type(exc).__name__}: {exc}"

    # ---- 7. idle
    anim_dir = cdir / "anim"
    anim_dir.mkdir(exist_ok=True)
    anim = {"skipped": True} if a.skip_anim else idle_animation(arm)
    for idx, f in enumerate(([] if a.skip_anim else range(1, 26, 2)), start=1):
        bpy.context.scene.frame_set(f)
        shoot(cam, anim_dir / f"frame-{idx:02d}.png", (0, -3.0, 1.02), (0, 0, 1.02), 1.75, 420, 660)
    mp4 = a.evidence_dir / "r11-idle.mp4"
    if not a.skip_anim:
        import subprocess
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "6",
                        "-i", str(anim_dir / "frame-%02d.png"), "-vf", "scale=420:660",
                        "-pix_fmt", "yuv420p", str(mp4)], check=True)
    bpy.context.scene.frame_set(1)

    hw = np.array([tuple(hair.matrix_world @ v.co) for v in hair.data.vertices])
    doc = {
        "schema": "r11-coolsharp/v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "hair": {
            "style": "long_straight",
            "shell_rings": [144, 30],
            "shells": 2,
            "strands": len(LOCKS + FRINGE + INNER_LOCKS),
            "vertices": len(hair.data.vertices),
            "bbox_m": [hw.min(0).round(4).tolist(), hw.max(0).round(4).tolist()],
            "tip_z_mm": round(float(hw[:, 2].min()) * 1000, 1),
            "material": hair_mat.name,
            "texture": hair_mat.node_tree.nodes["Mtoon1BaseColorTexture.Image"].image.name,
            "modifier": [m.type for m in hair.modifiers],
            "generator": "workbench/r-experiments/character_hair.py",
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
            "Long hair is the same lofted shell + lock generator as R10 with its own profile; no sculpting, no per-strand hair curves.",
            "The straight fall is one shell, so it has no shoulder collision and will intersect the back of the blazer at the collar.",
            "Iris is a low-compression hue shift of the template texture; no new iris art.",
            "Outfit is MToon factors + luminance tints on the template meshes, no new garment geometry.",
            "The idle is keyed on the existing rig and encoded to mp4; it is not inside the exported VRM and no runtime check was run.",
        ],
    }
    prev = Path("build/round7/r9-characters/renders/CoolSharp")
    try:
        doc["sheets"] = compose_sheets(out, a.evidence_dir, prev if prev.exists() else None,
                                       name="r11", prev_names=("CoolSharp", "CoolSharp_face_front"))
    except Exception as exc:  # noqa: BLE001
        doc["sheets_error"] = f"{type(exc).__name__}: {exc}"
    a.out.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print("R11_OK", json.dumps({"hair_verts": doc["hair"]["vertices"],
                                "tip_z_mm": doc["hair"]["tip_z_mm"],
                                "keys": doc["face"]["shape_keys"],
                                "vrm_ok": vrm_ok, "seconds": doc["seconds"]}, ensure_ascii=False))


main()