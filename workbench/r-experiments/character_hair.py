# -*- coding: utf-8 -*-
"""Shared hair/material/render helpers for the character probes (R10 bob, R11 long).

Everything here is geometry + MToon + Cycles plumbing; per-character looks live in the
presets of the calling probe. Kept import-only: no main(), no side effects on import.
"""
from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

# ------------------------------------------------------------------ head frame
HEAD_C = Vector((0.0, 0.004, 1.472))
RX, RY, RZ = 0.1090, 0.1180, 0.1315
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
    return (0.022 + (0.112 - 0.022) * (t ** 0.7) + 0.009 * math.sin(math.radians(a_deg * 3.0))
            + 0.005 * math.sin(math.radians(a_deg * 7.0 + 40.0)))


# ------------------------------------------------------------------ geometry
def shell_mesh(name="HairShell", a_res=144, v_res=30, f=1.03, split=0.52,
               drop_scale=1.0, hairline_bias=0.0, hairline_fn=None, drop_fn=None):
    hairline_fn = hairline_fn or hairline_phi
    drop_fn = drop_fn or drop_len
    verts, faces = [], []
    for i in range(v_res):
        s = i / (v_res - 1)
        for j in range(a_res + 1):
            a = 360.0 * j / a_res
            phi_h = hairline_fn(a) + hairline_bias
            if s <= split:
                t = s / split
                t = t * t * (3 - 2 * t)
                p = ellip(a, 7.0 + (phi_h - 7.0) * t, f)
            else:
                u = (s - split) / (1 - split)
                H = ellip(a, phi_h, f)
                rad = Vector((H.x - HEAD_C.x, H.y - HEAD_C.y, 0.0))
                grow = 1.0 + 0.022 * math.sin(math.pi * u) - 0.075 * u * u
                p = Vector((HEAD_C.x + rad.x * grow, HEAD_C.y + rad.y * grow,
                            H.z - drop_fn(a) * drop_scale * (u ** 0.95)))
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
                uv_shift=0.0, lift=1.0, split=0.45, hairline_fn=None):
    """A pointed lock riding on top of the shell (cross-section = bowed lens)."""
    r0 = ellip(a0, phi0, 1.03 * lift)
    r1 = ellip(a1, (hairline_fn or hairline_phi)(a1), 1.03 * lift)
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
        if s > tip_start:
            th *= max(0.12, (1 - (s - tip_start) / (1 - tip_start)) ** 0.8)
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



def catmull(pts, n):
    """Sample a Catmull-Rom spline through `pts` (Vector list) with n points."""
    pts = [pts[0] - (pts[1] - pts[0])] + list(pts) + [pts[-1] + (pts[-1] - pts[-2])]
    out = []
    for i in range(n):
        t = i / (n - 1) * (len(pts) - 3)
        k = min(int(t), len(pts) - 4)
        u = t - k
        p0, p1, p2, p3 = pts[k], pts[k + 1], pts[k + 2], pts[k + 3]
        out.append(0.5 * ((2 * p1) + (-p0 + p2) * u
                          + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u
                          + (-p0 + 3 * p1 - 3 * p2 + p3) * u * u * u))
    return out


def tube_mesh(name, pts, width, thick=0.009, segs=26, nring=6, tip_start=0.55,
              tip_sharp=0.12, root_taper=0.0, uv_shift=0.0, up=Vector((0.0, 0.0, 1.0))):
    """Sweep a lens cross-section along an arbitrary centreline (a tail, a lock, an ahoge).

    strand_mesh can only follow the scalp; this one takes the points, so a ponytail or a
    flying strand can leave the head.
    """
    centers = catmull([Vector(p) for p in pts], segs)
    verts, faces = [], []
    for i, p in enumerate(centers):
        s = i / (segs - 1)
        t = (centers[min(i + 1, segs - 1)] - centers[max(i - 1, 0)])
        t = t.normalized() if t.length > 1e-9 else Vector((0, 0, -1))
        b = t.cross(up)
        b = b.normalized() if b.length > 1e-6 else Vector((1, 0, 0))
        n = b.cross(t).normalized()
        w = width * (1.0 - root_taper * (1.0 - s))
        if s > tip_start:
            w *= max(tip_sharp, (1 - (s - tip_start) / (1 - tip_start)) ** 0.9)
        th = thick * (1.0 - 0.7 * max(0.0, (s - tip_start) / (1 - tip_start)) ** 0.8)
        ring = []
        for k in range(nring):
            u = k / (nring - 1) * 2 - 1
            ring.append(p + b * (u * w * 0.5) + n * (w * 0.20 * (1 - u * u) + th * 0.5))
        for k in range(nring):
            u = 1 - k / (nring - 1) * 2
            ring.append(p + b * (u * w * 0.5) + n * (w * 0.20 * (1 - u * u) - th * 0.5))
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


def hair_texture(name="HairPinkTex", base=(0.99, 0.66, 0.75), w=256, h=512):
    img = bpy.data.images.new(name, w, h, alpha=True)
    v = np.linspace(0, 1, h)[:, None]
    u = np.linspace(0, 1, w)[None, :]
    centre = 0.46 + 0.02 * np.sin(u * math.pi * 4) + 0.012 * np.sin(u * math.pi * 11 + 0.7)
    band = 0.05 + 0.30 * np.exp(-((v - centre) ** 2) / (2 * 0.045 ** 2))
    ramp = 0.44 + 0.28 * np.sin(np.pi * np.clip(v * 1.05, 0, 1)) ** 0.8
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
def _action_fcurves(action):
    """Blender 5 slotted actions have no .fcurves; walk layers/strips/channelbags instead."""
    fcurves = list(getattr(action, "fcurves", []) or [])
    for layer in getattr(action, "layers", []):
        for strip in getattr(layer, "strips", []):
            for bag in getattr(strip, "channelbags", []):
                fcurves.extend(bag.fcurves)
    return fcurves


def hair_clip(name="HairClip", side=-1.0, a_deg=46.0, phi=80.0):
    """A small pearl clip lying flat on the temple: two thin slabs, the only new non-hair geometry."""
    import bmesh
    surf = ellip(a_deg * side, phi, 1.03)
    n = Vector(((surf.x - HEAD_C.x) / RX ** 2, (surf.y - HEAD_C.y) / RY ** 2,
                (surf.z - HEAD_C.z) / RZ ** 2)).normalized()
    up = Vector((0.0, 0.0, 1.0))
    x_ax = up.cross(n).normalized()
    z_ax = n.cross(x_ax).normalized()
    basis = Matrix((x_ax, n, z_ax)).transposed().to_4x4()
    place = Matrix.Translation(surf + n * 0.008) @ basis @ Matrix.Rotation(math.radians(14.0), 4, "Y")

    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    for i, (w, h, d, tilt) in enumerate(((0.032, 0.0075, 0.0055, 10.0), (0.028, 0.0065, 0.0050, -8.0))):
        res = bmesh.ops.create_cube(bm, size=1.0)
        for v in res["verts"]:
            v.co.x *= w
            v.co.y *= d
            v.co.z *= h
        rot = Matrix.Rotation(math.radians(tilt), 4, "X")
        for v in res["verts"]:
            v.co = rot @ (v.co + Vector((0.0, 0.0, (i - 0.5) * 0.0075)))
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=1, use_grid_fill=True)
    bmesh.ops.transform(bm, matrix=place, verts=bm.verts)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    sub = ob.modifiers.new("Subsurf", "SUBSURF")
    sub.levels = 2
    sub.render_levels = 2
    return ob


def idle_animation(arm, keys=((1, 0.0, 0.0, 0.0), (7, 7.0, 1.0, 1.4), (13, 0.0, -0.6, 0.0),
                              (19, -5.0, 0.8, -1.0), (25, 0.0, 0.0, 0.0))):
    """A 2-second idle: head yaw/roll plus a little arm sway, keyed on top of the stance."""
    head = arm.pose.bones[HEAD_BONE]
    base_head = head.matrix_basis.copy()
    arms = {b: arm.pose.bones[b].matrix_basis.copy()
            for b in ("J_Bip_L_UpperArm", "J_Bip_R_UpperArm")}
    sc = bpy.context.scene
    sc.render.fps = 12
    sc.frame_start, sc.frame_end = 1, 25
    for f, yaw, roll, sway in keys:
        sc.frame_set(f)
        head.matrix_basis = base_head
        for b, m in arms.items():
            arm.pose.bones[b].matrix_basis = m
        bpy.context.view_layer.update()
        if yaw:
            rotate_bone(arm, HEAD_BONE, "Z", yaw)
        if roll:
            rotate_bone(arm, HEAD_BONE, "Y", roll)
        if sway:
            rotate_bone(arm, "J_Bip_L_UpperArm", "X", sway)
            rotate_bone(arm, "J_Bip_R_UpperArm", "X", -sway)
        head.keyframe_insert("rotation_euler", frame=f)
        for b in arms:
            arm.pose.bones[b].keyframe_insert("rotation_quaternion", frame=f)
    for fc in _action_fcurves(arm.animation_data.action):
        for kp in fc.keyframe_points:
            kp.interpolation = "BEZIER"
    return {"keys": [k[0] for k in keys], "fps": 12,
            "yaw_peak_deg": max(abs(k[1]) for k in keys)}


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



def compose_sheets(renders, evidence, prev_renders=None, name="r10",
                   prev_names=("SweetOval", "SweetOval_face_front")):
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
                     evidence / f"{name}-views.png", [list(body[0])], (300, 470)))
    heads = ["head_front", "head_three_quarter", "head_side", "head_back"]
    out.append(sheet([[load(renders / f"{k}.png", (320, 380)) for k in heads]],
                     evidence / f"{name}-head.png", [heads], (320, 380)))
    if prev_renders:
        pairs = [[load(prev_renders / f"{prev_names[0]}_front.png", (300, 470)),
                  load(prev_renders / f"{prev_names[1]}.png", (300, 470)),
                  load(renders / "front.png", (300, 470)),
                  load(renders / "head_front.png", (300, 470))]]
        out.append(sheet(pairs, evidence / f"{name}-before-after.png",
                         [["R9 front", "R9 head", "now front", "now head"]], (300, 470)))
    out.append(sheet([[load(renders / "face_closeup.png", (520, 520))]],
                     evidence / f"{name}-closeup.png", [["face close-up"]], (520, 520)))
    det = [k for k in ("hair_back_detail", "hair_side_detail") if (renders / f"{k}.png").exists()]
    if det:
        out.append(sheet([[load(renders / f"{k}.png", (480, 480)) for k in det]],
                         evidence / f"{name}-hair-detail.png", [det], (480, 480)))
    return out
