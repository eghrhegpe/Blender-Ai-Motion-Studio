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

# ------------------------------------------------------------------ head frame
HEAD_C = Vector((0.0, 0.004, 1.472))
RX, RY, RZ = 0.1100, 0.1220, 0.1320
HEAD_BONE = "J_Bip_C_Head"


def ellip(a_deg, phi_deg, f=1.0):
    a = math.radians(a_deg)
    p = math.radians(phi_deg)
    return Vector((RX * f * math.sin(p) * math.sin(a),
                   HEAD_C.y - RY * f * math.sin(p) * math.cos(a),
                   HEAD_C.z + RZ * f * math.cos(p)))


def hairline_phi(a_deg):
    """Lower edge of the scalp: high on the forehead, low at the nape."""
    return 60.0 + 40.0 * (1.0 - math.cos(math.radians(a_deg))) / 2.0


def drop_len(a_deg):
    """How far the curtain hangs below the hairline (metres) — short in front, long at the back."""
    x = abs(((a_deg + 180) % 360) - 180)
    if x < 45:
        return 0.022 + 0.002 * math.sin(math.radians(a_deg * 4))
    t = min(1.0, (x - 45) / 40.0)
    return 0.022 + (0.112 - 0.022) * (t ** 0.7) + 0.006 * math.sin(math.radians(a_deg * 3.0))


# ------------------------------------------------------------------ geometry
def shell_mesh(name="HairShell", a_res=144, v_res=30, f=1.03, split=0.52):
    verts, faces = [], []
    for i in range(v_res):
        s = i / (v_res - 1)
        for j in range(a_res + 1):
            a = 360.0 * j / a_res
            phi_h = hairline_phi(a)
            if s <= split:
                t = s / split
                t = t * t * (3 - 2 * t)
                p = ellip(a, 7.0 + (phi_h - 7.0) * t, f)
            else:
                u = (s - split) / (1 - split)
                H = ellip(a, phi_h, f)
                rad = Vector((H.x - HEAD_C.x, H.y - HEAD_C.y, 0.0))
                grow = 1.0 + 0.05 * math.sin(math.pi * u) - 0.09 * u * u
                p = Vector((HEAD_C.x + rad.x * grow, HEAD_C.y + rad.y * grow,
                            H.z - drop_len(a) * (u ** 0.95)))
            verts.append(tuple(p))
    for i in range(v_res - 1):
        for j in range(a_res):
            a0 = i * (a_res + 1)
            b0 = (i + 1) * (a_res + 1)
            faces.append((a0 + j, a0 + j + 1, b0 + j + 1, b0 + j))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    uv = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        for li in poly.loop_indices:
            vi = me.loops[li].vertex_index
            uv.data[li].uv = ((vi % (a_res + 1)) / a_res, (vi // (a_res + 1)) / (v_res - 1))
        poly.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def strand_mesh(name, a0, phi0, a1, z_tip, width, bulge=0.05, curl=0.16, thick=0.008,
                segs=18, twist=0.0, nring=5, tip_start=0.45, tip_sharp=0.16,
                uv_shift=0.0, lift=1.0, split=0.45):
    """A pointed lock riding on top of the shell (cross-section = bowed lens)."""
    r0 = ellip(a0, phi0, 1.03 * lift)
    r1 = ellip(a1, hairline_phi(a1), 1.03 * lift)
    rings = []
    for i in range(segs):
        s = i / (segs - 1)
        if s <= split:
            t = s / split
            t = t * t * (3 - 2 * t)
            p = r0.lerp(r1, t)
            d = p - HEAD_C
            k = math.sqrt((d.x / RX) ** 2 + (d.y / RY) ** 2 + (d.z / RZ) ** 2)
            if k > 1e-6:
                p = HEAD_C + d * (1.03 * lift / k)
        else:
            u = (s - split) / (1 - split)
            rad = Vector((r1.x - HEAD_C.x, r1.y - HEAD_C.y, 0.0))
            grow = 1.0 + bulge * math.sin(math.pi * min(u * 1.1, 1.0)) - curl * u ** 1.6
            z = r1.z + (z_tip - r1.z) * (u ** 1.1)
            p = Vector((HEAD_C.x + rad.x * grow, HEAD_C.y + rad.y * grow, z))
        rings.append(p)
    for _ in range(2):
        for i in range(1, len(rings) - 1):
            rings[i] = (rings[i - 1] + rings[i] * 2 + rings[i + 1]) / 4

    verts, faces = [], []
    for i, p in enumerate(rings):
        s = i / (segs - 1)
        t = (rings[min(i + 1, segs - 1)] - rings[max(i - 1, 0)]).normalized()
        radial = Vector((p.x - HEAD_C.x, p.y - HEAD_C.y, 0.0))
        n = radial.normalized() if radial.length > 1e-6 else Vector((0, -1, 0))
        b = t.cross(n).normalized()
        w = width * (0.72 + 0.28 * math.sin(math.pi * min(s * 1.2, 1.0)) ** 0.5)
        if s > tip_start:
            w *= max(tip_sharp, (1 - (s - tip_start) / (1 - tip_start)) ** 0.9)
        th = thick * (0.6 + 0.4 * math.sin(math.pi * min(s * 1.05, 1.0)))
        ring = []
        for k in range(nring):
            u = k / (nring - 1) * 2 - 1
            ring.append(p + b * (u * w * 0.5) + n * (w * 0.22 * (1 - u * u) + th * 0.5))
        for k in range(nring):
            u = 1 - k / (nring - 1) * 2
            ring.append(p + b * (u * w * 0.5) + n * (w * 0.22 * (1 - u * u) - th * 0.5))
        verts.extend(ring)
        base = len(verts) - 2 * nring
        if i:
            prev = base - 2 * nring
            for k in range(2 * nring):
                k2 = (k + 1) % (2 * nring)
                faces.append((prev + k, prev + k2, base + k2, base + k))
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.update()
    uv = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        for li in poly.loop_indices:
            vi = me.loops[li].vertex_index
            j = vi % (2 * nring)
            uu = (j / (nring - 1)) if j < nring else 1 - (j - nring) / (nring - 1)
            vv = (vi // (2 * nring)) / (segs - 1)
            uv.data[li].uv = (uu, min(0.999, vv * 0.9 + uv_shift))
        poly.use_smooth = True
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


DETAIL = [dict(a0=a * 0.9, phi0=26, a1=a, z_tip=1.396, width=0.052, lift=1.03,
               bulge=0.04, curl=0.22, tip_sharp=0.08, tip_start=0.34)
          for a in (-148, -104, -82, 82, 104, 148, 180)]
DETAIL += [dict(a0=a * 0.8, phi0=34, a1=a, z_tip=1.410, width=0.046, lift=1.032,
                bulge=0.0, curl=0.12, tip_sharp=0.08, tip_start=0.34)
           for a in (-72, -60, 60, 72)]
BANGS = [dict(a0=a * 0.72, phi0=36, a1=a + 4, z_tip=tip, width=0.078, lift=1.05,
              bulge=0.02, curl=0.05, twist=6.0, tip_sharp=0.30, tip_start=0.70)
         for a, tip in ((-52, 1.514), (-31, 1.522), (-9, 1.508),
                        (13, 1.520), (35, 1.510), (51, 1.516))]
BANGS += [dict(a0=a * 0.72, phi0=38, a1=a + 6, z_tip=tip, width=0.034, lift=1.06,
               bulge=0.03, curl=0.03, twist=7.0, tip_sharp=0.14, tip_start=0.5)
          for a, tip in ((-21, 1.494), (6, 1.490))]


def build_hair():
    objs = [shell_mesh()]
    for i, p in enumerate(DETAIL + BANGS):
        p = dict(p)
        p["uv_shift"] = ((i * 0.41) % 0.14) - 0.07
        objs.append(strand_mesh(f"Lock{i:02d}", **p))
    return objs


# ------------------------------------------------------------------ textures
def hair_texture(name="HairPinkTex", base=(0.95, 0.58, 0.69), w=256, h=512):
    img = bpy.data.images.new(name, w, h, alpha=True)
    v = np.linspace(0, 1, h)[:, None]
    u = np.linspace(0, 1, w)[None, :]
    centre = 0.46 + 0.02 * np.sin(u * math.pi * 4) + 0.012 * np.sin(u * math.pi * 11 + 0.7)
    band = 0.05 + 0.30 * np.exp(-((v - centre) ** 2) / (2 * 0.045 ** 2))
    ramp = 0.40 + 0.26 * np.sin(np.pi * np.clip(v * 1.05, 0, 1)) ** 0.8
    root = -0.10 * np.clip(1 - v / 0.18, 0, 1)
    streak = (1 + 0.055 * np.sin(u * math.pi * 46) + 0.035 * np.sin(u * math.pi * 103 + 1.1)
              + 0.02 * np.sin(u * math.pi * 211 + 2.3))
    shade = np.clip((ramp + band + root) * streak, 0, 1.4)
    px = np.zeros((h, w, 4), dtype=np.float32)
    for c in range(3):
        px[:, :, c] = np.clip(base[c] * shade, 0, 1)
    px[:, :, 3] = 1.0
    img.pixels.foreach_set(px.reshape(-1))
    img.update()
    img.pack()
    return img


def luma_tint(img, target_srgb, gamma=0.85, floor=0.55, tag=""):
    """Keep the texture's own detail, replace its colour and level."""
    px = np.array(img.pixels[:], dtype=np.float32).reshape(-1, 4)
    v = px[:, :3].max(-1)
    vmax = float(np.percentile(v, 99.5)) or 1.0
    shade = np.clip(v / vmax, 0.0, 1.0) ** gamma
    tgt = np.array([(c / 255.0) ** 2.2 for c in target_srgb], dtype=np.float32)
    out = np.empty_like(px)
    out[:, :3] = (tgt[None, :] * (floor + (1.0 - floor) * shade)[:, None]).clip(0, 1)
    out[:, 3] = px[:, 3]
    new = img.copy()
    new.name = f"{img.name}_{tag}"
    new.pixels.foreach_set(out.reshape(-1))
    new.update()
    new.pack()
    return new


def base_colour_image(mat):
    nt = mat.node_tree
    for l in nt.links:
        if l.to_socket.name in {"Base Color", "Lit Color Texture Color"} and l.from_node.type == "TEX_IMAGE":
            return l.from_node
    return next((n for n in nt.nodes if n.type == "TEX_IMAGE" and "BaseColor" in n.name), None)


def mtoon_group(mat):
    return next((n for n in mat.node_tree.nodes
                 if n.type == "GROUP" and n.name.endswith("Mtoon1Output")), None)


def style_material(mat, name, lit=None, shade=None, shift=None, toony=None,
                   image=None, unlink_shade_tex=False):
    mat = mat.copy()
    mat.name = name
    nt = mat.node_tree
    grp = mtoon_group(mat)
    if image is not None:
        tex = base_colour_image(mat)
        if tex:
            tex.image = image
    if unlink_shade_tex and grp:
        for l in list(nt.links):
            if l.to_node == grp and l.to_socket.name == "Shade Color Texture":
                nt.links.remove(l)
        grp.inputs["Shade Color Texture"].default_value = (1, 1, 1, 1)
    if grp:
        if lit:
            grp.inputs["Lit Color"].default_value = (*lit, 1.0)
        if shade:
            grp.inputs["Shade Color"].default_value = (*shade, 1.0)
        if shift is not None:
            grp.inputs["Shading Shift"].default_value = shift
        if toony is not None:
            grp.inputs["Shading Toony"].default_value = toony
    return mat


# ------------------------------------------------------------------ stance
def rotate_bone(arm, bone, axis, degrees, pivot_shift=None):
    pb = arm.pose.bones[bone]
    bpy.context.view_layer.update()
    pivot = pb.head.copy()
    R = Matrix.Rotation(math.radians(degrees), 4, axis)
    pb.matrix = (Matrix.Translation(pivot) @ R @ Matrix.Translation(-pivot) @ pb.matrix)
    bpy.context.view_layer.update()


def natural_stance(arm):
    rotate_bone(arm, "J_Bip_L_UpperArm", "Y", 62.0)
    rotate_bone(arm, "J_Bip_R_UpperArm", "Y", -62.0)
    rotate_bone(arm, "J_Bip_L_LowerArm", "Y", 8.0)
    rotate_bone(arm, "J_Bip_R_LowerArm", "Y", -8.0)
    rotate_bone(arm, "J_Bip_L_Hand", "Y", 4.0)
    rotate_bone(arm, "J_Bip_R_Hand", "Y", -4.0)
    rotate_bone(arm, HEAD_BONE, "Y", 4.0)
    rotate_bone(arm, HEAD_BONE, "Z", -3.0)


# ------------------------------------------------------------------ render
def setup_render(res=(520, 700), samples=24):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.film_transparent = False
    if not sc.world:
        sc.world = bpy.data.worlds.new("W")
    sc.world.use_nodes = True
    bg = sc.world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.42, 0.45, 0.52, 1)
    bg.inputs[1].default_value = 1.15
    for nm, loc, energy, size in (("Key", (1.3, -1.7, 2.25), 160, 1.4),
                                  ("Fill", (-1.7, -1.3, 1.95), 55, 2.4),
                                  ("Rim", (0.4, 2.2, 2.1), 70, 1.6)):
        lt = bpy.data.lights.new(nm, "AREA")
        lt.energy = energy
        lt.size = size
        ob = bpy.data.objects.new(nm, lt)
        sc.collection.objects.link(ob)
        ob.location = loc
        ob.rotation_euler = (Vector((0, 0, 1.52)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    cd = bpy.data.cameras.new("Cam")
    cd.type = "ORTHO"
    cam = bpy.data.objects.new("Cam", cd)
    sc.collection.objects.link(cam)
    sc.camera = cam
    return cam


def shoot(cam, path, loc, target, ortho, w=520, h=700):
    sc = bpy.context.scene
    cam.data.ortho_scale = ortho
    cam.location = loc
    cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    sc.render.resolution_x, sc.render.resolution_y = w, h
    sc.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    return path



def compose_sheets(renders, evidence, prev_renders=None):
    """Contact sheets for the report: 4 body views, 4 head views, before/after, closeup."""
    from PIL import Image, ImageDraw

    def load(p, size):
        return Image.open(p).convert("RGB").resize(size, Image.LANCZOS)

    def sheet(rows, path, labels, cell, pad=6, bar=20, bg=(20, 22, 28), fg=(235, 235, 235)):
        cols = max(len(r) for r in rows)
        W, H = cell[0] + pad, cell[1] + bar + pad
        img = Image.new("RGB", (cols * W + pad, len(rows) * H + pad), bg)
        d = ImageDraw.Draw(img)
        for r, row in enumerate(rows):
            for c, item in enumerate(row):
                img.paste(item, (pad + c * W, pad + r * H + bar - 4))
                d.text((pad + c * W, 2 + r * H), labels[r][c], fill=fg)
        img.save(path)
        return str(path)

    out = []
    body = [("front", "three_quarter", "side", "back")]
    out.append(sheet([[load(renders / f"{k}.png", (300, 470)) for k in body[0]]],
                     evidence / "r10-views.png", [list(body[0])], (300, 470)))
    heads = ["head_front", "head_three_quarter", "head_side", "head_back"]
    out.append(sheet([[load(renders / f"{k}.png", (320, 380)) for k in heads]],
                     evidence / "r10-head.png", [heads], (320, 380)))
    if prev_renders:
        pairs = [[load(prev_renders / "SweetOval_front.png", (300, 470)),
                  load(prev_renders / "SweetOval_face_front.png", (300, 470)),
                  load(renders / "front.png", (300, 470)),
                  load(renders / "head_front.png", (300, 470))]]
        out.append(sheet(pairs, evidence / "r10-before-after.png",
                         [["R9 front", "R9 head", "R10 front", "R10 head"]], (300, 470)))
    out.append(sheet([[load(renders / "face_closeup.png", (520, 520))]],
                     evidence / "r10-closeup.png", [["face close-up"]], (520, 520)))
    return out


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--workdir", type=Path, default=Path("build/round8/r10-sweetoval"))
    ap.add_argument("--evidence-dir", type=Path, default=Path("docs/media/evidence/r10-sweetoval"))
    ap.add_argument("--out", type=Path, default=Path("build/round8/r10-sweetoval/r10-sweetoval.json"))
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
    objs = build_hair()
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    hair = bpy.context.view_layer.objects.active
    hair.name = "Hair001"
    hair.data.materials.clear()
    hair_mat = style_material(bpy.data.materials["F00_000_Hair_00_HAIR_01"], "SweetOval_Hair",
                              lit=(1.0, 0.95, 0.97), shade=(0.48, 0.16, 0.26),
                              shift=0.02, toony=0.65, image=hair_texture(),
                              unlink_shade_tex=True)
    hair.data.materials.append(hair_mat)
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

    hw = np.array([tuple(hair.matrix_world @ v.co) for v in hair.data.vertices])
    doc = {
        "schema": "r10-sweetoval/v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "hair": {
            "style": "bob",
            "shell_rings": [144, 30],
            "strands": len(DETAIL + BANGS),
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
                    "closeup": str(close)},
        "outputs": {p.name: p.stat().st_size for p in (blend, glb, vrm) if p.exists()},
        "vrm_ok": vrm_ok, "vrm_error": vrm_err,
        "seconds": round(time.perf_counter() - t0, 2),
        "limitations": [
            "Hair is generated from one lofted shell plus 13 pointed strands; it is not a sculpted asset and has no per-strand editability beyond the parameters in this script.",
            "Iris keeps the template texture (pupil, rim, highlight) with a hue shift; no new iris art was drawn.",
            "Outfit changes are MToon factors + luminance tints on the template textures, not new garment geometry.",
            "Stance is a static pose on the existing rig; no animation and no VRM runtime check.",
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