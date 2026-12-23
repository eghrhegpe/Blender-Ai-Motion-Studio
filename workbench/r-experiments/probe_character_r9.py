# -*- coding: utf-8 -*-
"""R9: three independent anime characters from one CC0 VRM template.

Per character: hairstyle reassembly (bob / long / single side tail) on the 264
existing hair cards (+ one curve-authored strand for GenkiRound), texture-level
hue/value recolour (hair, iris, cloth) that survives VRM export, and the 13 face
keys from `probe_face_characters.py` baked into a new Basis so the identity is
permanent while the 57 original expression keys keep working.

Run (no --factory-startup):
  /home/user/bin/blender -b build/round4/jk-girl-cc0.blend -t 2 --python-exit-code 1 \
    -P workbench/r-experiments/probe_character_r9.py -- \
    --vrm build/round4/jk-girl-cc0.blend --workdir build/round7/r9-characters \
    --evidence-dir docs/media/evidence/r9-characters --out build/round7/r9-characters/r9-characters.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import bpy
import bmesh
import numpy as np
from mathutils import Vector
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import probe_face_shaping as F  # noqa: E402
import probe_face_sliders as S  # noqa: E402
import probe_face_characters as C  # noqa: E402
import rig_semantics as R  # noqa: E402

CHARACTERS = {
    # face/eye/brow values come from the validated R6 presets
    "SweetOval": {"face": "Oval", "eye": "BigRound", "brow": {"BrowHeight": 0.4, "BrowSpacing": 0.3},
                  "hair": "bob", "hair_target": (242, 198, 216), "hair_hue": 105.0, "hair_sat": 0.75, "hair_val": 2.4,
                  "iris_target": (150, 92, 214), "iris_hue": 255.0, "cloth_hue": 0.0, "cloth_val": 1.0, "tie_hue": 315.0},
    "CoolSharp": {"face": "SharpV", "eye": "SharpCat", "brow": {"BrowHeight": -0.2, "BrowSpacing": -0.3},
                  "hair": "long", "hair_target": (58, 62, 104), "hair_hue": 12.0, "hair_sat": 1.1, "hair_val": 0.9,
                  "iris_target": (120, 158, 190), "iris_hue": 185.0, "cloth_hue": 0.0, "cloth_val": 0.85, "tie_hue": 0.0},
    "GenkiRound": {"face": "RoundYouth", "eye": "WideDroop", "brow": {"BrowHeight": 0.7, "BrowSpacing": 0.6},
                   "hair": "side", "hair_target": (166, 116, 70), "hair_hue": 155.0, "hair_sat": 1.3, "hair_val": 1.7,
                   "iris_target": (74, 168, 108), "iris_hue": 95.0, "cloth_hue": 0.0, "cloth_val": 1.0, "tie_hue": -60.0},
}
EXPR = {"Joy": ("Face.M_F00_000_00_Fcl_ALL_Joy", 0.8),
        "Surprised": ("Face.M_F00_000_00_Fcl_ALL_Surprised", 0.8),
        "Blink": ("Face.M_F00_000_00_Fcl_EYE_Close", 1.0)}
ANIM = {1: ("neutral", 0.0, 0.0), 5: ("turn", 15.0, 0.0), 8: ("blink", 15.0, 1.0), 11: ("blink_open", 15.0, 0.0),
        15: ("smile", 5.0, 0.0), 19: ("smile_nod", 0.0, 0.0), 24: ("neutral", 0.0, 0.0)}


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--vrm", type=Path, default=Path("build/round4/jk-girl-cc0.blend"))
    p.add_argument("--workdir", type=Path, default=Path("build/round7/r9-characters"))
    p.add_argument("--evidence-dir", type=Path, default=Path("docs/media/evidence/r9-characters"))
    p.add_argument("--out", type=Path, default=Path("build/round7/r9-characters/r9-characters.json"))
    p.add_argument("--only", action="append", default=None,
                   help="build only these characters (repeatable); default: all three")
    p.add_argument("--skip-evidence", action="store_true",
                   help="skip renders/contact sheets/performance clip (fast portability check)")
    return p.parse_args(argv)


# ---------------------------------------------------------------- colour
def srgb_to_hsv(rgb):
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    mx = rgb.max(-1); mn = rgb.min(-1); d = mx - mn
    h = np.zeros_like(mx)
    m = d > 1e-8
    rm = m & (mx == r); gm = m & (mx == g) & ~rm; bm = m & (mx == b) & ~rm & ~gm
    h[rm] = ((g[rm] - b[rm]) / d[rm]) % 6.0
    h[gm] = (b[gm] - r[gm]) / d[gm] + 2.0
    h[bm] = (r[bm] - g[bm]) / d[bm] + 4.0
    h = h / 6.0
    s = np.where(mx > 1e-8, d / np.maximum(mx, 1e-8), 0.0)
    return h, s, mx


def hsv_to_rgb(h, s, v):
    i = np.floor(h * 6.0); f = h * 6.0 - i
    p = v * (1.0 - s); q = v * (1.0 - f * s); t = v * (1.0 - (1.0 - f) * s)
    i = (i % 6).astype(int)
    r = np.choose(i, [v, q, p, p, t, v]); g = np.choose(i, [t, v, v, q, p, p]); b = np.choose(i, [p, p, t, v, v, q])
    return np.stack([r, g, b], -1)


def recolour_image(img, hue_deg=0.0, sat=1.0, val=1.0, tag=""):
    """Pixel-level HSV recolour: keeps texture detail, exports cleanly to VRM."""
    px = np.array(img.pixels[:], dtype=np.float32).reshape(-1, 4)
    h, s, v = srgb_to_hsv(px[:, :3])
    h = (h + hue_deg / 360.0) % 1.0
    s = np.clip(s * sat, 0.0, 1.0)
    v = np.clip(v * val, 0.0, 1.0)
    out = np.empty_like(px)
    out[:, :3] = hsv_to_rgb(h, s, v)
    out[:, 3] = px[:, 3]
    new = img.copy()
    new.name = f"{img.name}_{tag}"
    new.pixels.foreach_set(out.reshape(-1))
    new.update()
    new.pack()
    return new


def luma_tint(img, target_srgb, gamma=0.85, floor=0.55, tag=""):
    """Luminance-preserving tint: keeps the shaded texture detail, replaces hue/level."""
    px = np.array(img.pixels[:], dtype=np.float32).reshape(-1, 4)
    v = px[:, :3].max(-1)
    vmax = float(np.percentile(v, 99.5)) or 1.0
    shade = np.clip(v / vmax, 0.0, 1.0) ** gamma
    tgt = np.array([(c / 255.0) ** 2.2 for c in target_srgb], dtype=np.float32)
    out = np.empty_like(px)
    out[:, :3] = (tgt[None, :] * (floor + (1.0 - floor) * shade)[:, None]).clip(0, 1)
    out[:, 3] = px[:, 3]
    new = img.copy(); new.name = f"{img.name}_{tag}"
    new.pixels.foreach_set(out.reshape(-1)); new.update(); new.pack()
    return new


def tint_material(mat, target_srgb, tag, floor=0.62, gamma=0.5, shade=0.55, shift=-0.05, toony=0.85):
    """Replace hair/iris色 with a target hue while keeping texture shading detail.

    MToon multiplies Base Color by a *Shade Color Texture*; on this asset that texture is
    near-black, so pixel tinting alone only shifts hue (measured: pink target -> plum).
    Therefore: (1) rebuild the base image as luminance-tinted target colour,
    (2) drop the shade-multiply texture and set the Shade Color factor instead,
    (3) raise Shading Shift so the lit band covers most of the silhouette.
    All three are plain MToon material factors, so the VRM exporter writes them out.
    """
    nt = mat.node_tree
    tex = None
    for l in nt.links:
        if l.to_node.type in {"BSDF_PRINCIPLED", "GROUP"} and l.to_socket.name == "Base Color":
            pass
    tex = None
    for l in nt.links:
        if l.to_socket.name in {"Base Color", "Lit Color Texture Color"} and l.from_node.type == "TEX_IMAGE":
            tex = l.from_node; break
    if tex is None:
        tex = next((n for n in nt.nodes if n.type == "TEX_IMAGE" and "BaseColor" in n.name), None)
    if tex is None:
        return None
    tex.image = luma_tint(tex.image, target_srgb, gamma=gamma, floor=floor, tag=tag)
    grp = next((n for n in nt.nodes if n.type == "GROUP" and n.name.endswith("Mtoon1Output")), None)
    if grp:
        for l in list(nt.links):
            if l.to_node == grp and l.to_socket.name == "Shade Color Texture":
                nt.links.remove(l)
        if "Shade Color Texture" in grp.inputs:
            grp.inputs["Shade Color Texture"].default_value = (1, 1, 1, 1)
        lin = [((c / 255.0) ** 2.2) * shade for c in target_srgb]
        grp.inputs["Shade Color"].default_value = (*lin, 1.0)
        grp.inputs["Shading Shift"].default_value = shift
        grp.inputs["Shading Toony"].default_value = toony
    return tex.image.name


def recolour_material(mat, hue_deg, sat, val, tag, target=None):
    """Swap the base-colour image for a recoloured copy (node graph stays MToon-canonical)."""
    if not mat or not mat.use_nodes:
        return None
    bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    tex = None
    if bsdf is not None:
        for l in mat.node_tree.links:
            if l.to_node == bsdf and l.to_socket.name == "Base Color" and l.from_node.type == "TEX_IMAGE":
                tex = l.from_node; break
    if tex is None:
        tex = next((n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE" and "BaseColor" in n.name), None)
    if tex is None:
        return None
    tex.image = luma_tint(tex.image, target, tag=tag) if target else recolour_image(tex.image, hue_deg, sat, val, tag)
    return tex.image.name


# ---------------------------------------------------------------- hair
def hair_islands(obj):
    me = obj.data
    bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table()
    seen = set(); comps = []
    for v in bm.verts:
        if v.index in seen:
            continue
        stack = [v]; seen.add(v.index); comp = []
        while stack:
            x = stack.pop(); comp.append(x.index)
            for e in x.link_edges:
                o = e.other_vert(x)
                if o.index not in seen:
                    seen.add(o.index); stack.append(o)
        comps.append(np.array(comp))
    bm.free()
    W = np.array([tuple(obj.matrix_world @ v.co) for v in me.vertices], dtype=np.float64)
    out = []
    for c in comps:
        P = W[c]
        out.append({"ids": c, "zmin": float(P[:, 2].min()), "xmax": float(P[:, 0].max()),
                    "xmin": float(P[:, 0].min()), "ymin": float(P[:, 1].min())})
    return out, W


def write_world(obj, W):
    mwi = obj.matrix_world.inverted()
    for i in range(len(W)):
        obj.data.vertices[i].co = mwi @ Vector(W[i].tolist())
    obj.data.update()


def delete_verts(obj, ids):
    bm = bmesh.new(); bm.from_mesh(obj.data); bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.verts[i] for i in ids], context="VERTS")
    bm.to_mesh(obj.data); bm.free(); obj.data.update()


def add_curve_strand(name, points, radii, material, head_bone, bevel=0.012):
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"; cu.resolution_u = 8
    sp = cu.splines.new("BEZIER"); sp.bezier_points.add(len(points) - 1)
    for bp, p, r in zip(sp.bezier_points, points, radii):
        bp.co = Vector(p); bp.handle_left_type = bp.handle_right_type = "AUTO"; bp.radius = r
    cu.bevel_depth = bevel; cu.bevel_resolution = 2; cu.use_fill_caps = True
    ob = bpy.data.objects.new(name, cu); bpy.context.scene.collection.objects.link(ob)
    ob.data.materials.append(material)
    bpy.context.view_layer.objects.active = ob; ob.select_set(True)
    bpy.ops.object.convert(target="MESH"); ob = bpy.context.view_layer.objects.active
    ob.vertex_groups.new(name=head_bone).add(range(len(ob.data.vertices)), 1.0, "REPLACE")
    ob.select_set(False)
    return ob


def join_into(target, extra):
    bpy.ops.object.select_all(action="DESELECT")
    target.select_set(True); extra.select_set(True)
    bpy.context.view_layer.objects.active = target
    bpy.ops.object.join()
    return target


def apply_hair_style(hair, style):
    comps, W0 = hair_islands(hair)
    tail = [g for g in comps if g["zmin"] < 1.40]
    V = W0.copy()
    deleted = 0
    for g in comps:
        ids = g["ids"]; P = V[ids]; root = P[:, 2].max(); t = root - P[:, 2]
        front = g["ymin"] < -0.02
        if style == "bob":
            if g["zmin"] < 1.40 and not front:
                continue
            if g["zmin"] < 1.40 and front:
                P[:, 2] = root - t * 0.72
                P[:, 0] *= 0.92
        elif style == "long":
            if g["zmin"] < 1.45:
                k = 1.15 if front else 1.55
                P[:, 2] = root - t * k
                P[:, 0] = P[:, 0].mean() + (P[:, 0] - P[:, 0].mean()) * (0.9 if front else 0.5)
                if not front:
                    P[:, 1] = P[:, 1].mean() + (P[:, 1] - P[:, 1].mean()) * 0.85 + 0.075 * (t / max(t.max(), 1e-6))
        elif style == "side":
            if g["zmin"] < 1.42 and not front:
                P[:, 2] = root - t * 1.45
                P[:, 0] = P[:, 0].mean() + (P[:, 0] - P[:, 0].mean()) * 0.72
        V[ids] = P
    write_world(hair, V)
    if style == "bob":
        ids = np.concatenate([g["ids"] for g in tail if g["ymin"] >= -0.02])
        deleted = len(ids); delete_verts(hair, ids)
    elif style == "side":
        ids = [g["ids"] for g in tail if g["ymin"] >= -0.02 and g["xmax"] < 0]
        if ids:
            flat = np.concatenate(ids); deleted = len(flat); delete_verts(hair, flat)
    return {"deleted_vertices": deleted}


# ---------------------------------------------------------------- bake
def eye_weight_field(W0, eg, ids, inner=0.006, outer=0.020):
    from mathutils import kdtree
    kd = kdtree.KDTree(len(ids))
    for j, vi in enumerate(ids):
        kd.insert(Vector(W0[vi].tolist()), j)
    kd.balance()
    skin = {int(i) for i in eg["_skin_ids"]}
    w = np.zeros(len(W0))
    for vi in range(len(W0)):
        if vi in set(ids):
            w[vi] = 1.0
        elif vi in skin:
            w[vi] = float(1.0 - F.smoothstep(inner, outer, kd.find(Vector(W0[vi].tolist()))[2]))
    return w


def build_identity(face, W0, masks, eg, vals):
    eg = dict(eg); eg["_skin_ids"] = masks["skin_ids"]
    fdel = S.make_face_key_deltas(face, W0, masks)
    edel = C.eye_deltas_with(W0, eg, *[eye_weight_field(W0, eg, ids) for ids in (eg["eye_left"], eg["eye_right"])])
    bdel = C.brow_key_deltas(W0, eg)
    allm = {**fdel, **edel, **bdel}
    D = np.zeros_like(W0)
    for k, v in vals.items():
        D += v * allm[k]
    return D, allm


def bake_delta_into_basis(face, D):
    """Move Basis and every other key by the same world delta -> deltas unchanged."""
    me = face.data; mwi = face.matrix_world.inverted()
    kb = me.shape_keys.key_blocks
    for k in kb:
        for i in range(len(me.vertices)):
            world = face.matrix_world @ k.data[i].co + Vector(D[i].tolist())
            k.data[i].co = mwi @ world


def evaluated_world(face):
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    ev = face.evaluated_get(dg); mesh = ev.to_mesh()
    try:
        return np.array([tuple(ev.matrix_world @ v.co) for v in mesh.vertices], dtype=np.float64)
    finally:
        ev.to_mesh_clear()


def set_values(face, values):
    for k in face.data.shape_keys.key_blocks:
        if k.name != "Basis":
            k.value = float(values.get(k.name, 0.0))


# ---------------------------------------------------------------- render
def setup_camera(ortho=1.95, z=0.85):
    cam = F.setup_render(target_z=z, ortho=ortho)
    bpy.context.scene.cycles.samples = 6
    return cam


def shoot(cam, path, loc, target, scale, w=480, h=640):
    sc = bpy.context.scene
    cam.location = Vector(loc)
    cam.rotation_euler = (Vector(target) - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.ortho_scale = scale
    sc.render.resolution_x, sc.render.resolution_y = w, h
    sc.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    return path


def body_views(cam, outdir, tag, z=0.85, ortho=1.95):
    out = {}
    for nm, loc in (("front", (0.0, -4.0, z)), ("three_quarter", (2.0, -3.4, z)), ("side", (4.0, 0.0, z))):
        out[nm] = shoot(cam, outdir / f"{tag}_{nm}.png", loc, (0.0, 0.0, z), ortho)
    return out


def silhouette_views(cam, outdir, tag):
    sc = bpy.context.scene
    sc.render.film_transparent = True
    sc.render.image_settings.color_mode = "RGBA"
    saved = {}
    grey = bpy.data.materials.get("SilhouetteGrey") or bpy.data.materials.new("SilhouetteGrey")
    grey.use_nodes = True
    bsdf = grey.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.55, 0.57, 0.62, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.9
    for ob in bpy.data.objects:
        if ob.type == "MESH":
            saved[ob.name] = [s.material for s in ob.material_slots] or [None]
            if not ob.material_slots:
                ob.data.materials.append(grey)
            for s in ob.material_slots:
                s.material = grey
    out = body_views(cam, outdir, tag, z=0.85, ortho=1.95)
    for ob in bpy.data.objects:
        if ob.type == "MESH" and ob.name in saved:
            for s, m in zip(ob.material_slots, saved[ob.name]):
                s.material = m
    sc.render.film_transparent = False
    sc.render.image_settings.color_mode = "RGB"
    return out


def mask_of(path):
    im = Image.open(path).convert("RGBA")
    a = np.array(im)[..., 3]
    return a > 128


# ---------------------------------------------------------------- main
def main():
    a = args()
    a.workdir.mkdir(parents=True, exist_ok=True); a.evidence_dir.mkdir(parents=True, exist_ok=True)
    t_start = time.perf_counter(); timings = {}
    results = {}; reimports = {}
    masks_by_char = {}
    previews = {}
    rig_report = {}
    names = a.only or list(CHARACTERS)
    unknown = [n for n in names if n not in CHARACTERS]
    if unknown:
        raise SystemExit(f"unknown character(s) {unknown}; known: {list(CHARACTERS)}")

    for cname in names:
        cfg = CHARACTERS[cname]
        t_char = time.perf_counter()
        bpy.ops.wm.open_mainfile(filepath=str(a.vrm))
        # resolve by structure, not by literal name: the same rig family ships both
        # `Hair001` (round4 template) and `Hair` + `Hair_Strand_L` (unified template).
        rig = R.resolve(R.describe_objects(bpy.data.objects))
        print("RIG", cname, json.dumps({k: rig[k] for k in ("face", "hair", "body", "armature")}))
        ob = bpy.data.objects
        face = ob[rig["face"]]; hair = ob[rig["hair"]]
        body = ob[rig["body"]]; arm = ob[rig["armature"]]
        rig_report[cname] = {k: rig[k] for k in ("face", "hair", "body", "armature", "confidence")}
        rig_report[cname]["notes"] = rig["notes"]
        # some templates are saved mid-pose (the unified one is): clear it, or every
        # evaluated vertex carries the armature's leftover rotation and the identity check
        # reports a constant offset that has nothing to do with the face edit.
        for armo in [o for o in bpy.data.objects if o.type == "ARMATURE"]:
            armo.animation_data_clear()
            for pbone in armo.pose.bones:
                pbone.matrix_basis.identity()
        bpy.context.view_layer.update()
        # measure the mesh we actually edit: a template may sit behind a Geometry-Nodes
        # deformer (the unified template's Face does), which would otherwise show up as a
        # phantom "identity error" between raw vertices and the evaluated mesh.
        muted = []
        for mod in list(face.modifiers):
            if mod.type != "ARMATURE" and mod.show_viewport:
                mod.show_viewport = False; muted.append(mod.name)
        rig_report[cname]["muted_modifiers"] = muted
        rig_report[cname]["materials"] = {k: v for k, v in R.materials_by_role(R.describe_objects(bpy.data.objects), rig).items() if k != "all"}
        W0 = S.world_verts(face)
        lm = F.face_landmarks(face); masks = F.build_face_masks(face, lm)
        eg = S.build_eye_groups(face, W0, lm)
        vals = {**S.FACE_PRESETS[cfg["face"]], **S.EYE_PRESETS[cfg["eye"]], **cfg["brow"]}

        # --- hair + colour
        hair_info = apply_hair_style(hair, cfg["hair"])
        hair_mat = bpy.data.materials.get("F00_000_Hair_00_HAIR_01")
        hair_back = bpy.data.materials.get("F00_000_Hair_00_HAIR_02")
        recoloured = {}
        for m, hue, sat, val, tgt in ((hair_mat, cfg["hair_hue"], cfg["hair_sat"], cfg["hair_val"], cfg.get("hair_target")),
                                      (hair_back, cfg["hair_hue"], cfg["hair_sat"], cfg["hair_val"], cfg.get("hair_target")),
                                      (bpy.data.materials.get("F00_000_00_EyeIris_00_EYE"), cfg["iris_hue"], 1.1, 1.0, cfg.get("iris_target")),
                                      (bpy.data.materials.get("F00_001_01_Tops_01_CLOTH"), cfg["cloth_hue"], 1.0, cfg["cloth_val"], None),
                                      (bpy.data.materials.get("F00_000_HairBack_00_HAIR"), cfg["hair_hue"], cfg["hair_sat"], cfg["hair_val"], cfg.get("hair_target")),
                                      (bpy.data.materials.get("F00_001_01_Accessory_Tie_01_CLOTH"), cfg["tie_hue"], 1.15, 1.1, None)):
            if m and tgt:
                name = tint_material(m, tgt, cname)
            elif m:
                name = recolour_material(m, hue, sat, val, cname)
            else:
                name = None
            if name:
                recoloured[m.name] = name
        if cfg["hair"] == "side":
            strand = add_curve_strand(f"Ahoge_{cname}", [(-0.01, 0.03, 1.60), (0.03, 0.055, 1.655), (0.075, 0.045, 1.645)],
                                      [1.0, 0.6, 0.15], hair_mat, "J_Bip_C_Head")
            join_into(hair, strand)

        # --- identity: build 13 keys, bake into Basis, drop the redundant keys
        pre = {k.name: np.array([tuple(face.matrix_world @ k.data[i].co) for i in range(len(W0))])
               for k in face.data.shape_keys.key_blocks if k.name == "Basis" or k.name in [v[0] for v in EXPR.values()]}
        D, allm = build_identity(face, W0, masks, eg, vals)
        bounds = {n: C.key_bounds(n) for n in allm}
        for n, d in allm.items():
            key = face.shape_key_add(name=n, from_mix=False)
            key.slider_min, key.slider_max = bounds[n]
            mwi = face.matrix_world.inverted()
            for i in range(len(W0)):
                key.data[i].co = mwi @ Vector((W0[i] + d[i]).tolist())
            key.value = 0.0
        bake_delta_into_basis(face, D)
        for n in list(allm):
            face.shape_key_remove(face.data.shape_keys.key_blocks[n])
        set_values(face, {})
        bpy.context.view_layer.update()

        # --- verify: baked identity + expressions == (old rest + identity delta) + expression delta
        W_char = evaluated_world(face)
        ident_err = float(np.linalg.norm(W_char - (W0 + D), axis=1).max() * 1000.0)
        expr_err = {}
        for ename, (kname, val) in EXPR.items():
            set_values(face, {kname: val})
            got = evaluated_world(face)
            exp = W0 + D + val * (pre[kname] - pre["Basis"])
            expr_err[ename] = round(float(np.linalg.norm(got - exp, axis=1).max() * 1000.0), 6)
        set_values(face, {})

        # --- metrics
        skin_ids = masks["skin_ids"]
        fm = F.face_metrics(W0 + D, skin_ids, float(lm["eye_center"][2]))
        em = S.eye_metrics(W0 + D, eg)
        bm_ = C.brow_metrics(W0 + D, eg)
        hW = np.array([tuple(hair.matrix_world @ v.co) for v in hair.data.vertices])
        comps, _ = hair_islands(hair)
        hair_metrics = {"vertices": len(hair.data.vertices), "components": len(comps),
                        "tip_z_mm": round(float(hW[:, 2].min()) * 1000.0, 1),
                        "bbox_m": [hW.min(0).round(4).tolist(), hW.max(0).round(4).tolist()]}

        # --- renders
        if a.skip_evidence:
            cam = None
        else:
            cam = setup_camera()
        outdir = a.workdir / "renders" / cname; outdir.mkdir(parents=True, exist_ok=True)
        if a.skip_evidence:
            face_paths, body_paths, sil_paths = {}, {}, {}
            masks_by_char[cname] = {}
        else:
            face_paths = F.render_face_views(cam, outdir, f"{cname}_face", 1.46, 0.36)
            face_paths["closeup"] = S.render_closeup(cam, outdir / f"{cname}_face_closeup.png")
            body_paths = body_views(cam, outdir, cname)
            sil_paths = silhouette_views(cam, outdir, f"{cname}_sil")
            masks_by_char[cname] = {k: mask_of(v) for k, v in sil_paths.items()}

        # --- animation (facial performance + head turn)
        arm.animation_data_create()
        head = arm.pose.bones["J_Bip_C_Head"]; head.rotation_mode = "XYZ"
        keys = face.data.shape_keys.key_blocks
        blink = keys[EXPR["Blink"][0]]; joy = keys[EXPR["Joy"][0]]
        for fr, (label, yaw, bl) in ({} if a.skip_evidence else ANIM).items():
            head.rotation_euler = (0.0, math.radians(yaw), 0.0)
            blink.value = bl
            joy.value = 0.7 if label.startswith("smile") else 0.0
            head.keyframe_insert("rotation_euler", frame=fr)
            blink.keyframe_insert("value", frame=fr)
            joy.keyframe_insert("value", frame=fr)
        sc = bpy.context.scene; sc.frame_start, sc.frame_end = 1, 24
        anim_dir = outdir / "anim"; anim_dir.mkdir(exist_ok=True)
        if not a.skip_evidence:
            cam.location = Vector((0.0, -4.0, 0.95)); cam.data.ortho_scale = 1.25
            cam.rotation_euler = (Vector((0.0, 0.0, 0.95)) - cam.location).to_track_quat("-Z", "Y").to_euler()
        for fr in range(1, 25) if not a.skip_evidence else ():
            sc.frame_set(fr)
            shoot(cam, anim_dir / f"{cname}_f{fr:02d}.png", (0.0, -4.0, 0.95), (0.0, 0.0, 0.95), 1.25, 300, 400)
        sc.frame_set(1)
        mp4 = a.evidence_dir / f"{cname}-performance.mp4"
        if not a.skip_evidence:
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "12",
                            "-i", str(anim_dir / f"{cname}_f%02d.png"),
                            "-vf", "scale=300:400", "-pix_fmt", "yuv420p", str(mp4)], check=True)
        previews[cname] = {"face": face_paths, "body": body_paths}

        # --- save assets
        cdir = a.workdir / cname; cdir.mkdir(exist_ok=True)
        blend = cdir / f"{cname}.blend"; glb = cdir / f"{cname}.glb"; vrm = cdir / f"{cname}.vrm"
        arm.animation_data_clear()
        if face.data.shape_keys.animation_data:
            face.data.shape_keys.animation_data_clear()
        set_values(face, {})
        bpy.context.scene.frame_set(1)
        bpy.ops.wm.save_as_mainfile(filepath=str(blend))
        bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB")
        vrm_ok = True
        try:
            bpy.ops.export_scene.vrm(filepath=str(vrm))
        except Exception as exc:  # noqa: BLE001
            vrm_ok = False; vrm_err = f"{type(exc).__name__}: {exc}"

        results[cname] = {
            "values": vals, "hair_style": cfg["hair"], "hair": hair_info, "hair_metrics": hair_metrics,
            "recoloured_materials": recoloured, "face": fm, "eye": em, "brow": bm_,
            "identity_basis_error_mm": round(ident_err, 6), "expression_error_mm": expr_err,
            "shape_key_count_including_basis": len(face.data.shape_keys.key_blocks),
            "outputs": {p.name: p.stat().st_size for p in (blend, glb, vrm) if p.exists()},
            "vrm_ok": vrm_ok, "rig": rig_report[cname], "seconds": round(time.perf_counter() - t_char, 2),
        }
        reimports[cname] = {"glb": reimport(glb, W_char), "vrm": reimport(vrm, W_char) if vrm_ok else {"ok": False}}

    timings["total_s"] = round(time.perf_counter() - t_start, 3)
    # silhouette comparison
    sil = {}
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            for view in ("front", "side"):
                A = masks_by_char[names[i]][view]; B = masks_by_char[names[j]][view]
                inter = (A & B).sum(); union = (A | B).sum()
                sil[f"{names[i]}_vs_{names[j]}_{view}"] = {"iou": round(float(inter / union), 4),
                                                            "diff_px": int((A ^ B).sum())}
    doc = {
        "schema": "r9-characters/v1",
        "template": str(a.vrm), "characters_built": names,
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "characters": results, "silhouette": sil, "reimport": reimports, "timings_s": timings,
        "tool": {"blender": bpy.app.version_string, "vrm_addon": "4.10.7", "api_cost_usd": 0.0},
        "limitations": [
            "Hairstyles are reassembled from the existing 264 hair cards (delete/extend/narrow) plus one curve strand; they are not hand-sculpted professional hair.",
            "Hair/iris colour is a luminance-preserving tint of the base-colour texture plus a MToon Shade Color factor; the asset's near-black Shade Color Texture is unlinked, so hair reads flatter than the untouched template.",
            "Performance clip is 24 frames of blink/smile/head-turn driven by existing shape keys and the head bone; no limb animation or retargeted mocap.",
        ],
    }
    try:
        if a.skip_evidence:
            raise RuntimeError("evidence skipped")
        doc["sheets"] = compose_sheets(a.workdir / "renders", a.evidence_dir, names)
    except Exception as exc:  # noqa: BLE001
        doc["sheets_error"] = f"{type(exc).__name__}: {exc}"
    a.out.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print("R9_CHARACTERS_OK", json.dumps({
        "characters": {k: {"keys": v["shape_key_count_including_basis"], "identity_err": v["identity_basis_error_mm"],
                           "expr_err": v["expression_error_mm"], "jaw": v["face"]["jaw_width_mm"],
                           "hair": v["hair_style"], "hair_verts": v["hair_metrics"]["vertices"],
                           "seconds": v["seconds"]} for k, v in results.items()},
        "rig": {k: {s: v[s] for s in ("face", "hair", "body", "armature")} for k, v in rig_report.items()},
        "silhouette": sil, "reimport": reimports, "timings": timings}, ensure_ascii=False))


def compose_sheets(renders, evidence, chars):
    """Compose the four contact sheets the report links, straight from the renders."""
    from PIL import Image, ImageDraw

    def load(path, size):
        return Image.open(path).convert("RGB").resize(size, Image.LANCZOS)

    def sheet(rows, path, labels, cell, pad=6, bar=22, bg=(22, 25, 31), fg=(235, 235, 235)):
        cols = max(len(r) for r in rows)
        W, H = cell[0] + pad, cell[1] + bar + pad
        img = Image.new("RGB", (cols * W + pad, len(rows) * H + pad), bg)
        d = ImageDraw.Draw(img)
        for r, row in enumerate(rows):
            for c, item in enumerate(row):
                img.paste(item, (pad + c * W, pad + r * H + bar - 4))
                d.text((pad + c * W, 2 + r * H), labels[r][c], fill=fg)
        img.save(path)
        return path

    views = ("front", "three_quarter", "side")
    body = [[load(renders / ch / f"{ch}_{v}.png", (260, 420)) for v in views] for ch in chars]
    out = [sheet(body, evidence / "r9-lineup.png", [[ch] * 3 for ch in chars], (260, 420))]

    faces = [[load(renders / ch / f"{ch}_face_front.png", (300, 380)),
              load(renders / ch / f"{ch}_face_closeup.png", (300, 380))] for ch in chars]
    out.append(sheet(faces, evidence / "r9-faces.png", [[ch, "closeup"] for ch in chars], (300, 380)))

    # silhouette overlay: three tints sharing one alpha mask view (front + side)
    tints = {"SweetOval": (255, 120, 180), "CoolSharp": (90, 140, 255), "GenkiRound": (120, 220, 130)}
    from PIL import ImageFilter

    panels = []
    for view in ("front", "side"):
        base = Image.new("RGB", (260, 420), (16, 18, 24))
        for ch in chars:
            im = Image.open(renders / ch / f"{ch}_sil_{view}.png").convert("RGBA").resize((260, 420), Image.LANCZOS)
            mask = im.split()[3].point(lambda a: 255 if a > 40 else 0)
            fill = Image.new("RGB", im.size, (150, 156, 168))
            base.paste(fill, (0, 0), mask.point(lambda a: 90 if a else 0))
            inner = mask.filter(ImageFilter.MinFilter(7))
            edge = Image.eval(mask, lambda a: a)  # placeholder to keep same size
            edge = Image.new("L", im.size, 0)
            edge.paste(mask)
            edge = Image.fromarray(
                (np.array(mask) > 0) & (np.array(inner) == 0)
            ).convert("L").point(lambda a: 255 if a else 0)
            base.paste(Image.new("RGB", im.size, tints[ch]), (0, 0), edge)
        panels.append(base)
    out.append(sheet([panels], evidence / "r9-silhouette.png",
                     [["front — pink SweetOval / blue CoolSharp / green GenkiRound", "side — same coding"]], (260, 420)))

    frames = (1, 5, 9, 13, 17, 21)
    strips = [[load(renders / ch / "anim" / f"{ch}_f{f:02d}.png", (150, 200)) for f in frames] for ch in chars]
    out.append(sheet(strips, evidence / "r9-performance.png",
                     [[f"{ch} f{f:02d}" for f in frames] for ch in chars], (150, 200)))
    return [str(p) for p in out]


def reimport(path, W_char):
    t0 = time.perf_counter()
    bpy.ops.wm.read_homefile(use_empty=True)
    kind = "vrm" if path.suffix == ".vrm" else "glb"
    if kind == "vrm":
        S.enable_vrm(); bpy.ops.import_scene.vrm(filepath=str(path))
    else:
        bpy.ops.import_scene.gltf(filepath=str(path))
    meshes = [o for o in bpy.data.objects if o.type == "MESH" and o.data.shape_keys]
    if not meshes:
        return {"ok": False, "error": "no shape-key mesh"}
    mesh = max(meshes, key=lambda o: len(o.data.shape_keys.key_blocks))
    names = [k.name for k in mesh.data.shape_keys.key_blocks]
    # compare imported rest face bbox with the character's baked bbox
    face = bpy.data.objects.get("Face") or mesh
    W = np.array([tuple(face.matrix_world @ v.co) for v in face.data.vertices])
    target = W_char
    return {"ok": True, "kind": kind, "shape_key_count_including_basis": len(names),
            "expressions_present": {n: (n in names) for n in (v[0] for v in EXPR.values())},
            "rest_bbox_delta_mm": round(float(np.abs(W.min(0) - target.min(0)).max() * 1000.0), 3),
            "seconds": round(time.perf_counter() - t0, 2)}


if __name__ == "__main__":
    main()
