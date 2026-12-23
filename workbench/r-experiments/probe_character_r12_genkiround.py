# -*- coding: utf-8 -*-
"""R12 — GenkiRound, short cut + side ponytail.

The third character. This one needed a library extension: `drop_fn(a)` can only hang hair
*down the scalp*, and a ponytail leaves the head. `tube_mesh()` sweeps a lens section along
an arbitrary centreline, so the tail (and the ahoge) are just point lists.

Run:
  /home/user/bin/blender -b build/round7/r9-characters/GenkiRound/GenkiRound.blend -t 2 \
    --python-exit-code 1 -P workbench/r-experiments/probe_character_r12_genkiround.py -- \
    --workdir build/round8/r12-genkiround --evidence-dir docs/media/evidence/r12-genkiround \
    --out build/round8/r12-genkiround/r12-genkiround.json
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
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))

from character_hair import (  # noqa: E402
    HEAD_BONE, HEAD_C, RX, RY, RZ, base_colour_image, compose_sheets, ellip,
    hair_texture, idle_animation, luma_tint, natural_stance, setup_render, shell_mesh,
    shoot, strand_mesh, style_material, tube_mesh,
)

SIDE = 1.0  # ponytail on +X (the character's left in the front render)


# ------------------------------------------------------------------ short-cut profile
def short_hairline(a_deg):
    return 58.0 + 42.0 * (1.0 - math.cos(math.radians(a_deg))) / 2.0


def short_drop(a_deg):
    """A short cut: barely past the hairline in front, a little longer at the nape."""
    x = abs(((a_deg + 180) % 360) - 180)
    if x < 40:
        return 0.018 + 0.002 * math.sin(math.radians(a_deg * 6))
    t = min(1.0, (x - 40) / 60.0)
    return 0.018 + (0.070 - 0.018) * (t ** 0.8) + 0.004 * math.sin(math.radians(a_deg * 3.5))


LOCKS = [dict(a0=a * 0.9, phi0=30, a1=a, z_tip=z, width=0.048, lift=1.028,
              bulge=0.03, curl=0.12, tip_sharp=0.10, tip_start=0.40,
              hairline_fn=short_hairline)
         for a, z in ((-152, 1.410), (-124, 1.418), (-124, 1.408),
                      (124, 1.418), (152, 1.410), (176, 1.404))]
FRINGE = [dict(a0=a * 0.7, phi0=40, a1=a + 3, z_tip=tip, width=0.070, lift=1.022,
               bulge=0.02, curl=0.05, twist=5.0, tip_sharp=0.24, tip_start=0.70,
               hairline_fn=short_hairline)
          for a, tip in ((-38, 1.494), (-18, 1.500), (2, 1.492), (22, 1.500), (40, 1.494))]
INNER = [dict(a0=a * 0.88, phi0=46, a1=a, z_tip=z, width=0.050, lift=1.008,
              bulge=0.02, curl=0.06, tip_sharp=0.12, tip_start=0.40,
              hairline_fn=short_hairline)
         for a, z in ((-146, 1.432), (-100, 1.436), (100, 1.436), (146, 1.432))]

GATHER_A, GATHER_PHI = 86.0, 104.0


def gather_point():
    return ellip(GATHER_A * SIDE, GATHER_PHI, 1.035)


TAILS = [
    dict(offs=((0.026, -0.004, -0.020), (0.050, 0.014, -0.090), (0.046, 0.006, -0.170),
               (0.040, -0.018, -0.250)), width=0.115, thick=0.026, tip=1.170),
    dict(offs=((0.018, 0.012, -0.018), (0.058, 0.034, -0.082), (0.054, 0.020, -0.158),
               (0.046, -0.006, -0.232)), width=0.098, thick=0.022, tip=1.196),
    dict(offs=((0.036, 0.002, -0.022), (0.062, 0.006, -0.076), (0.050, -0.004, -0.148),
               (0.042, -0.030, -0.214)), width=0.086, thick=0.019, tip=1.214),
    dict(offs=((0.024, 0.020, -0.016), (0.046, 0.040, -0.070), (0.040, 0.028, -0.140),
               (0.032, 0.006, -0.200)), width=0.078, thick=0.017, tip=1.222),
    dict(offs=((0.032, -0.018, -0.022), (0.054, -0.018, -0.086), (0.046, -0.026, -0.156),
               (0.038, -0.044, -0.226)), width=0.072, thick=0.016, tip=1.182),
]


def build_tail():
    g = gather_point()
    objs = []
    for i, t in enumerate(TAILS):
        pts = [g + Vector((dx * SIDE, dy, dz)) for dx, dy, dz in t["offs"]]
        pts[-1] = Vector((pts[-1].x, pts[-1].y, t["tip"]))
        objs.append(tube_mesh(f"Tail{i}", pts, t["width"], thick=t["thick"], segs=24,
                              tip_start=0.55, tip_sharp=0.10, root_taper=0.35,
                              uv_shift=0.06 * i))
    # the tie: a real torus, axis along the tail, right at the gather point
    axis = Vector((0.030 * SIDE, 0.006, -0.024)).normalized()
    bpy.ops.mesh.primitive_torus_add(major_radius=0.033, minor_radius=0.0085,
                                     major_segments=28, minor_segments=10,
                                     location=g + axis * 0.020)
    tie = bpy.context.object
    tie.name = "HairTie"
    tie.rotation_mode = "QUATERNION"
    tie.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(axis)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    sub = tie.modifiers.new("Subsurf", "SUBSURF")
    sub.levels = 1
    objs.append(tie)
    # ahoge: two control points above the crown
    crown = ellip(SIDE * -18.0, 12.0, 1.02)
    ahoge = [crown, crown + Vector((-0.012 * SIDE, 0.006, 0.055)),
             crown + Vector((0.010 * SIDE, 0.030, 0.086)),
             crown + Vector((0.030 * SIDE, 0.040, 0.078))]
    objs.append(tube_mesh("Ahoge", ahoge, 0.023, thick=0.006, segs=18,
                          tip_start=0.35, tip_sharp=0.05, uv_shift=0.15))
    return objs


def build_hair():
    objs = [shell_mesh(hairline_fn=short_hairline, drop_fn=short_drop)]
    inner = shell_mesh(name="HairUnder", f=1.008, drop_scale=0.9, hairline_bias=5.0,
                       hairline_fn=short_hairline, drop_fn=short_drop)
    for i, p in enumerate(LOCKS + FRINGE):
        p = dict(p)
        p["uv_shift"] = ((i * 0.43) % 0.12) - 0.06
        objs.append(strand_mesh(f"Lock{i:02d}", **p))
    for i, p in enumerate(INNER):
        p = dict(p)
        p["uv_shift"] = 0.1
        objs.append(strand_mesh(f"Under{i:02d}", **p))
    objs += build_tail()
    return objs, inner


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", type=Path, default=Path("build/round8/r12-genkiround"))
    ap.add_argument("--evidence-dir", type=Path, default=Path("docs/media/evidence/r12-genkiround"))
    ap.add_argument("--out", type=Path, default=Path("build/round8/r12-genkiround/r12-genkiround.json"))
    ap.add_argument("--skip-anim", action="store_true")
    a = ap.parse_args(argv)
    a.workdir.mkdir(parents=True, exist_ok=True)
    a.evidence_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()

    body = bpy.data.objects["Body"]
    face = bpy.data.objects["Face"]
    arm = bpy.data.objects["Armature"]

    old = bpy.data.objects.get("Hair001")
    if old:
        bpy.data.objects.remove(old, do_unlink=True)
    objs, inner_shell = build_hair()
    hair_mat = style_material(bpy.data.materials["F00_000_Hair_00_HAIR_01"], "GenkiRound_Hair",
                              lit=(1.0, 0.94, 0.88), shade=(0.40, 0.22, 0.12),
                              shift=0.02, toony=0.62,
                              image=hair_texture(name="HairChestnutTex", base=(0.78, 0.50, 0.31)),
                              unlink_shade_tex=True)
    under_mat = style_material(bpy.data.materials["F00_000_Hair_00_HAIR_01"], "GenkiRound_HairUnder",
                               lit=(0.72, 0.60, 0.50), shade=(0.26, 0.13, 0.06),
                               shift=-0.10, toony=0.9,
                               image=hair_texture(name="HairChestnutUnderTex", base=(0.54, 0.32, 0.19)),
                               unlink_shade_tex=True)
    tie_mat = style_material(bpy.data.materials["F00_001_01_Tops_01_CLOTH"], "GenkiRound_Tie",
                             lit=(1.0, 1.0, 1.0), shade=(0.66, 0.50, 0.14),
                             shift=0.05, toony=0.55,
                             image=hair_texture(name="HairTieTex", base=(1.0, 0.88, 0.30)),
                             unlink_shade_tex=True)

    for o in objs:
        o.data.materials.append(hair_mat)
    inner_shell.data.materials.append(under_mat)
    for o in objs:
        if o.name in {"HairTie"}:
            o.data.materials.clear()
            o.data.materials.append(tie_mat)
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

    # iris: warm green, keep pupil/rim/highlight
    iris_src = bpy.data.materials["F00_000_00_EyeIris_00_EYE"]
    iris_tex = luma_tint(base_colour_image(iris_src).image, (86, 168, 118),
                         gamma=1.0, floor=0.30, tag="GenkiRound")
    iris_mat = style_material(iris_src, "GenkiRound_Iris", lit=(1.0, 1.0, 1.0),
                              shade=(0.30, 0.52, 0.36), shift=0.1, toony=0.5,
                              image=iris_tex, unlink_shade_tex=True)
    face.data.materials[5] = iris_mat

    # outfit: warm cream knit + terracotta skirt, the tie stays warm yellow
    outfit = {
        "F00_001_01_Tops_01_CLOTH": ("GenkiRound_Tops", (1.35, 1.28, 1.05), (250, 238, 210), (0.80, 0.74, 0.62)),
        "F00_001_01_Bottoms_01_CLOTH": ("GenkiRound_Skirt", (1.15, 0.72, 0.58), (198, 124, 98), (0.50, 0.30, 0.24)),
        "F00_001_01_Accessory_Tie_01_CLOTH": ("GenkiRound_Ribbon", (1.0, 1.0, 1.0), (222, 150, 62), (0.62, 0.40, 0.20)),
    }
    for src_name, (new_name, lit, tint, shade) in outfit.items():
        src = bpy.data.materials.get(src_name)
        if not src:
            continue
        base = base_colour_image(src)
        if base is None:
            base = next((n for n in src.node_tree.nodes if n.type == "TEX_IMAGE"), None)
        img = None
        if base is not None:
            img = luma_tint(base.image, tint, gamma=1.0, floor=0.55, tag=new_name)
        mat = style_material(src, new_name, lit=lit, shade=shade, shift=0.1, toony=0.6,
                             image=img, unlink_shade_tex=False)
        for slot in body.data.materials:
            if slot and slot.name == src_name:
                body.data.materials[body.data.materials.find(src_name)] = mat
                break

    natural_stance(arm)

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
        "head_front": ((0, -2.2, 1.50), (0, 0, 1.48), 0.56),
        "head_three_quarter": ((1.3, -1.8, 1.50), (0, 0, 1.48), 0.56),
        "head_side": ((2.2, 0, 1.50), (0, 0, 1.46), 0.60),
        "head_back": ((0, 2.2, 1.50), (0, 0, 1.46), 0.60),
    }
    head_paths = {k: shoot(cam, out / f"{k}.png", loc, tgt, osc, 520, 620)
                  for k, (loc, tgt, osc) in head_shots.items()}
    close = shoot(cam, out / "face_closeup.png", (0, -1.4, 1.50), (0, 0, 1.495), 0.30, 560, 560)
    detail = {
        "tail_detail": ((1.7, 1.1, 1.46), (0.05, 0.03, 1.32), 0.52),
        "tail_side_detail": ((2.0, -0.5, 1.44), (0.06, 0.0, 1.32), 0.52),
    }
    detail_paths = {k: shoot(cam, out / f"{k}.png", loc, tgt, osc, 480, 480)
                    for k, (loc, tgt, osc) in detail.items()}

    cdir = a.workdir
    blend = cdir / "GenkiRound.blend"
    glb = cdir / "GenkiRound.glb"
    vrm = cdir / "GenkiRound.vrm"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend))
    bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB")
    vrm_ok, vrm_err = True, ""
    try:
        bpy.ops.export_scene.vrm(filepath=str(vrm))
    except Exception as exc:  # noqa: BLE001
        vrm_ok, vrm_err = False, f"{type(exc).__name__}: {exc}"

    anim_dir = cdir / "anim"
    anim_dir.mkdir(exist_ok=True)
    anim = {"skipped": True} if a.skip_anim else idle_animation(arm)
    for idx, f in enumerate(([] if a.skip_anim else range(1, 26, 2)), start=1):
        bpy.context.scene.frame_set(f)
        shoot(cam, anim_dir / f"frame-{idx:02d}.png", (0, -3.0, 1.02), (0, 0, 1.02), 1.75, 420, 660)
    mp4 = a.evidence_dir / "r12-idle.mp4"
    if not a.skip_anim:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "6",
                        "-i", str(anim_dir / "frame-%02d.png"), "-vf", "scale=420:660",
                        "-pix_fmt", "yuv420p", str(mp4)], check=True)
    bpy.context.scene.frame_set(1)

    hw = np.array([tuple(hair.matrix_world @ v.co) for v in hair.data.vertices])
    doc = {
        "schema": "r12-genkiround/v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "hair": {
            "style": "side_ponytail",
            "shell_rings": [144, 30],
            "shells": 2,
            "strands": len(LOCKS + FRINGE + INNER),
            "tails": len(TAILS),
            "tie": "HairTie",
            "ahoge": "Ahoge",
            "generator": "workbench/r-experiments/character_hair.py + tube_mesh",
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
        "outfit": {k: {"material": v[0], "lit": list(v[1]), "texture_tint": list(v[2])}
                   for k, v in outfit.items()},
        "stance": {"arms_down_deg": 62.0, "elbow_deg": 8.0, "head_yaw_deg": 4.0, "head_roll_deg": -3.0},
        "renders": {"body": [str(v) for v in body_paths.values()], "head": [str(v) for v in head_paths.values()],
                    "closeup": str(close), "detail": [str(v) for v in detail_paths.values()]},
        "animation": {**anim, "mp4": str(mp4), "frames_dir": str(anim_dir),
                      "mp4_bytes": mp4.stat().st_size if mp4.exists() else 0},
        "outputs": {p.name: p.stat().st_size for p in (blend, glb, vrm) if p.exists()},
        "vrm_ok": vrm_ok, "vrm_error": vrm_err,
        "seconds": round(time.perf_counter() - t0, 2),
        "limitations": [
            "The tail is five swept tubes with a fat ring at the gather point; it has no strands, no twist and no gravity sim.",
            "Tail and ahoge are rigidly bound to the head bone, so they follow head turns but cannot swing.",
            "The short-cut shell is the same lofted curtain as the bob, only with a 70 mm drop; it is a cap, not a cut.",
            "Outfit is MToon factors on the template meshes; no new garment geometry.",
            "Idle is a 2 s head/arm clip encoded to mp4, not inside the VRM, no runtime check.",
        ],
    }
    prev = Path("build/round7/r9-characters/renders/GenkiRound")
    try:
        doc["sheets"] = compose_sheets(out, a.evidence_dir, prev if prev.exists() else None,
                                       name="r12", prev_names=("GenkiRound", "GenkiRound_face_front"))
    except Exception as exc:  # noqa: BLE001
        doc["sheets_error"] = f"{type(exc).__name__}: {exc}"
    a.out.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print("R12_OK", json.dumps({"hair_verts": doc["hair"]["vertices"],
                                "tip_z_mm": doc["hair"]["tip_z_mm"],
                                "keys": doc["face"]["shape_keys"],
                                "vrm_ok": vrm_ok, "seconds": doc["seconds"]}, ensure_ascii=False))


main()