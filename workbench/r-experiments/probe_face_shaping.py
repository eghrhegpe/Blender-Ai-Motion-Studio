# -*- coding: utf-8 -*-
"""Face-shaping probe: run MPFB CC0 face targets (F1) and build 3 VRM face presets (F2).

Run (no --factory-startup; VRM add-on must be enabled):
  /home/user/bin/blender -b build/round4/jk-girl-cc0.blend -t 2 --python-exit-code 1 \
    -P workbench/r-experiments/probe_face_shaping.py -- \
    --vrm build/round4/jk-girl-cc0.blend \
    --workdir build/round6/face-shaping \
    --evidence-dir docs/media/evidence/face-shaping \
    --out build/round6/face-shaping/face-shaping.json

F1: load MPFB 2.0.18 CC0 targets (head/cheek/chin/forehead) on a fresh MPFB human,
measure what each semantic target moves, and render 3 MPFB presets.
F2: on the CC0 JK VRM template, add 3 additive shape keys on Face skin vertices only
(eyes, eyelids, lips, brows and all 57 expression keys stay untouched), using
MPFB-inspired semantic proportions: Oval / Sharp V / Round Youth. Render front,
three-quarter and side views + export blend/glb.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector, kdtree

MPFB_ROOT = Path("/home/user/.config/blender/5.2/extensions/user_default/mpfb")
MPFB_TARGETS = MPFB_ROOT / "data/targets"
VRM_TARGETS_SPEC = {
    "Oval": {"jaw_scale": -0.10, "chin_scale": -0.065, "cheek_out_m": 0.004, "cheek_forward_m": 0.004,
             "height_delta": 0.005, "temple_scale": -0.012, "chin_forward_m": 0.001},
    "SharpV": {"jaw_scale": -0.16, "chin_scale": -0.12, "cheek_out_m": 0.000, "cheek_forward_m": 0.001,
               "height_delta": 0.035, "temple_scale": -0.015, "chin_forward_m": 0.004},
    "RoundYouth": {"jaw_scale": 0.060, "chin_scale": 0.030, "cheek_out_m": 0.002, "cheek_forward_m": 0.008,
                   "height_delta": -0.040, "temple_scale": 0.006, "chin_forward_m": -0.002},
}
MPFB_PRESETS = {
    "Oval": [("head/head-oval", 1.0), ("chin/chin-width-decr", 0.5),
             ("cheek/l-cheek-volume-incr", 0.3), ("cheek/r-cheek-volume-incr", 0.3)],
    "SharpV": [("head/head-diamond", 1.0), ("chin/chin-width-decr", 1.0),
               ("cheek/l-cheek-bones-incr", 0.6), ("cheek/r-cheek-bones-incr", 0.6),
               ("chin/chin-prominent-incr", 0.4)],
    "RoundYouth": [("head/head-round", 1.0), ("cheek/l-cheek-volume-incr", 0.8),
                   ("cheek/r-cheek-volume-incr", 0.8), ("chin/chin-height-decr", 0.5)],
}
MPFB_ANALYZED_TARGETS = [
    "head/head-oval", "head/head-round", "head/head-diamond", "head/head-square",
    "cheek/l-cheek-volume-incr", "cheek/l-cheek-volume-decr", "cheek/l-cheek-bones-incr",
    "chin/chin-width-incr", "chin/chin-width-decr", "chin/chin-height-incr",
    "chin/chin-height-decr", "chin/chin-prominent-incr", "chin/chin-prominent-decr",
    "forehead/forehead-temple-incr", "forehead/forehead-temple-decr",
]
LUM = np.array([0.2126, 0.7152, 0.0722], dtype=np.float64)


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--vrm", type=Path, default=Path("build/round4/jk-girl-cc0.blend"))
    p.add_argument("--workdir", type=Path, default=Path("build/round6/face-shaping"))
    p.add_argument("--evidence-dir", type=Path, default=Path("docs/media/evidence/face-shaping"))
    p.add_argument("--out", type=Path, default=Path("build/round6/face-shaping/face-shaping.json"))
    return p.parse_args(argv)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def smoothstep(a, b, x):
    x = np.asarray(x, dtype=np.float64)
    if a == b:
        return (x >= b).astype(np.float64)
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def gauss(x, mu, sigma):
    return np.exp(-0.5 * ((x - mu) / sigma) ** 2)


def setup_render(target_z=1.45, ortho=0.36):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = 8
    sc.cycles.use_denoising = False
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    world = bpy.data.worlds.get("Face Preview World") or bpy.data.worlds.new("Face Preview World")
    sc.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.27, 0.30, 0.36, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.8
    for name, loc, energy, size, color in [
        ("FaceKey", (1.4, -2.0, target_z + 1.1), 220, 1.6, (1.0, 1.0, 1.0)),
        ("FaceFill", (-2.0, -1.0, target_z + 0.1), 110, 1.6, (0.75, 0.84, 1.0)),
        ("FaceRim", (-0.4, 1.8, target_z + 0.8), 180, 1.6, (1.0, 0.9, 0.8)),
    ]:
        existing = bpy.data.objects.get(name)
        if existing:
            bpy.data.objects.remove(existing, do_unlink=True)
        ld = bpy.data.lights.new(name, "AREA")
        ld.energy = energy; ld.size = size; ld.color = color
        o = bpy.data.objects.new(name, ld)
        sc.collection.objects.link(o)
        o.location = Vector(loc)
        o.rotation_euler = (Vector((0, 0, target_z)) - o.location).to_track_quat("-Z", "Y").to_euler()
    camd = bpy.data.cameras.new("FaceCam")
    cam = bpy.data.objects.new("FaceCam", camd)
    sc.collection.objects.link(cam)
    sc.camera = cam
    camd.type = "ORTHO"
    return cam


def render_face_views(cam, outdir: Path, tag: str, target_z=1.45, ortho=0.36):
    sc = bpy.context.scene
    outdir.mkdir(parents=True, exist_ok=True)
    shots = [
        ("front", (0.0, -2.0, target_z), (0.0, 0.0, target_z), ortho, 480, 480),
        ("three_quarter", (0.95, -1.75, target_z + 0.03), (0.0, 0.0, target_z), ortho, 480, 480),
        ("side", (2.0, 0.0, target_z), (0.0, 0.0, target_z), ortho, 480, 480),
    ]
    paths = {}
    for name, loc, target, scale, w, h in shots:
        cam.location = Vector(loc)
        cam.rotation_euler = (Vector(target) - cam.location).to_track_quat("-Z", "Y").to_euler()
        cam.data.ortho_scale = scale
        sc.render.resolution_x, sc.render.resolution_y = w, h
        p = outdir / f"{tag}_{name}.png"
        sc.render.filepath = str(p)
        bpy.ops.render.render(write_still=True)
        paths[name] = p
    return paths


def compose_face_sheet(cols, rows, out_path: Path, cell=360):
    from PIL import Image, ImageDraw
    pad, lh = 10, 30
    sheet_w = len(cols) * cell + (len(cols) + 1) * pad
    sheet_h = pad + len(rows) * (cell + lh + pad)
    sheet = Image.new("RGB", (sheet_w, sheet_h), (24, 27, 34))
    draw = ImageDraw.Draw(sheet)
    y = pad
    for key, rlabel in rows:
        for ci, (clabel, paths) in enumerate(cols):
            x = pad + ci * (cell + pad)
            img = Image.open(paths[key]).convert("RGB").resize((cell, cell))
            draw.text((x + 3, y + 6), clabel if key == "front" else f"{clabel} · {rlabel}", fill=(236, 239, 246))
            sheet.paste(img, (x, y + lh))
        y += lh + cell + pad
    sheet.save(out_path)


# ------------------------------------------------------------------ F1 MPFB
def run_mpfb_part(workdir: Path, evidence_dir: Path, t_start: float, timings: dict):
    bpy.ops.wm.read_homefile(use_empty=True)
    t0 = time.perf_counter()
    res = bpy.ops.mpfb.create_human()
    assert "FINISHED" in res, res
    human = bpy.data.objects["Human"]
    timings["mpfb_create_human_s"] = round(time.perf_counter() - t0, 3)
    from bl_ext.user_default.mpfb.services.targetservice import TargetService

    base_local = np.array([tuple(v.co) for v in human.data.vertices], dtype=np.float64)
    base_world = np.array([tuple(human.matrix_world @ v.co) for v in human.data.vertices], dtype=np.float64)
    base_bbox = [base_world.min(0).round(4).tolist(), base_world.max(0).round(4).tolist()]

    # 1) primitive target measurements
    prim = {}
    for rel in MPFB_ANALYZED_TARGETS:
        p = MPFB_TARGETS / f"{rel}.target.gz"
        if not p.exists():
            prim[rel] = {"missing": True}
            continue
        key = TargetService.load_target(human, str(p), weight=1.0, name="probe_" + rel.replace("/", "_"))
        arr = np.array([tuple(d.co) for d in key.data], dtype=np.float64)
        d = np.linalg.norm(arr - base_local, axis=1)
        moved = d > 1e-7
        bb0, bb1 = base_world[moved].min(0), base_world[moved].max(0)
        prim[rel] = {
            "moved_vertices": int(moved.sum()),
            "max_displacement_mm": round(float(d.max() * 1000.0), 2),
            "mean_displacement_moved_mm": round(float(d[moved].mean() * 1000.0), 2),
            "moved_bbox_delta_mm_min": [round(float(x * 1000.0), 2) for x in (bb0 - base_world.min(0))],
            "moved_bbox_delta_mm_max": [round(float(x * 1000.0), 2) for x in (bb1 - base_world.max(0))],
        }
        human.shape_key_remove(key)

    # 2) preset renders
    cam = setup_render(target_z=1.55, ortho=0.43)
    human.data.materials.clear()
    mat = bpy.data.materials.new("MPFB Clay")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (0.72, 0.62, 0.55, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.55
    human.data.materials.append(mat)
    t0 = time.perf_counter()
    base_paths = render_face_views(cam, workdir / "renders-mpfb", "mpfb_before", 1.55, 0.43)
    timings["mpfb_render_before_s"] = round(time.perf_counter() - t0, 3)
    mpfb_presets = {}
    preset_paths = {"Before": base_paths}
    all_preset_keys = {}
    for pname, specs in MPFB_PRESETS.items():
        all_preset_keys[pname] = []
        for rel, w in specs:
            k = TargetService.load_target(human, str(MPFB_TARGETS / f"{rel}.target.gz"), weight=0.0,
                                          name=f"preset_{pname}_{rel.replace('/', '_')}")
            all_preset_keys[pname].append((k, w))
    for pname, specs in MPFB_PRESETS.items():
        for other, entries in all_preset_keys.items():
            for k, w in entries:
                k.value = w if other == pname else 0.0
        bpy.context.view_layer.update()
        t0 = time.perf_counter()
        paths = render_face_views(cam, workdir / "renders-mpfb", f"mpfb_{pname}", 1.55, 0.43)
        timings[f"mpfb_render_{pname}_s"] = round(time.perf_counter() - t0, 3)
        preset_paths[pname] = paths
        arr_local = base_local.copy()
        for k, w in all_preset_keys[pname]:
            karr = np.array([tuple(d.co) for d in k.data], dtype=np.float64)
            arr_local += float(k.value) * (karr - base_local)
        d = np.linalg.norm(arr_local - base_local, axis=1)
        moved = d > 1e-7
        mpfb_presets[pname] = {
            "targets": [{"target": rel, "weight": w} for rel, w in specs],
            "saved_shape_keys": [k.name for k, _ in all_preset_keys[pname]],
            "moved_vertices": int(moved.sum()),
            "max_displacement_mm": round(float(d.max() * 1000.0), 2),
            "mean_displacement_moved_mm": round(float(d[moved].mean() * 1000.0), 2) if moved.any() else 0.0,
            "bbox_min_m": arr_local.min(0).round(4).tolist(),
            "bbox_max_m": arr_local.max(0).round(4).tolist(),
        }
    for entries in all_preset_keys.values():
        for k, _ in entries:
            k.value = 0.0
    bpy.context.view_layer.update()
    # snapshot keys present in the saved MPFB asset
    mpfb_saved_shape_keys = [k.name for k in human.data.shape_keys.key_blocks]

    sheet = evidence_dir / "mpfb-face-targets-presets.png"
    compose_face_sheet(
        [("MPFB before", preset_paths["Before"]), ("MPFB Oval", preset_paths["Oval"]),
         ("MPFB SharpV", preset_paths["SharpV"]), ("MPFB RoundYouth", preset_paths["RoundYouth"])],
        [("front", "front"), ("three_quarter", "3/4"), ("side", "side")],
        sheet,
    )
    blend = workdir / "mpfb-face-presets.blend"
    glb = workdir / "mpfb-face-presets.glb"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend))
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB")
    return {
        "human_vertices": len(human.data.vertices), "human_faces": len(human.data.polygons),
        "base_bbox_m": base_bbox,
        "primitive_targets": prim,
        "presets": mpfb_presets,
        "contact_sheet": str(sheet),
        "saved_shape_key_names": mpfb_saved_shape_keys,
        "outputs": {p.name: {"bytes": p.stat().st_size, "sha256": sha256(p)} for p in (blend, glb)},
        "license": "MPFB code GPL-3.0-or-later; core targets/assets CC0 (LICENSE.ASSETS.md)",
    }


# ------------------------------------------------------------------- F2 VRM
def vrm_material_slots(face):
    return [s.material.name if s.material else "" for s in face.material_slots]


def slot_vertex_ids(me, slot):
    return sorted({v for p in me.polygons if p.material_index == slot for v in p.vertices})


def face_landmarks(face):
    me = face.data
    mw = face.matrix_world
    W = np.array([tuple(mw @ v.co) for v in me.vertices], dtype=np.float64)
    iris_slots = [i for i, s in enumerate(face.material_slots) if s.material and "EyeIris" in s.material.name]
    mouth_slots = [i for i, s in enumerate(face.material_slots) if s.material and "FaceMouth" in s.material.name]
    skin_slots = [i for i, s in enumerate(face.material_slots) if s.material and s.material.name.endswith("_SKIN")]
    assert iris_slots and mouth_slots and skin_slots
    iris = W[slot_vertex_ids(me, iris_slots[0])]
    mouth = W[slot_vertex_ids(me, mouth_slots[0])]
    # Exclusive skin vertices: a vertex touching any non-skin polygon is NOT editable.
    v2slots = [set() for _ in range(len(me.vertices))]
    for poly in me.polygons:
        for vi in poly.vertices:
            v2slots[vi].add(poly.material_index)
    skin_slot = skin_slots[0]
    skin_ids = [vi for vi, slots in enumerate(v2slots) if slots == {skin_slot}]
    shared_boundary_ids = [vi for vi, slots in enumerate(v2slots) if skin_slot in slots and len(slots) > 1]
    skin = W[skin_ids]
    eye_c = iris.mean(0); mouth_c = mouth.mean(0)
    return {"W": W, "skin_ids": skin_ids, "skin_slots": skin_slots,
            "shared_boundary_ids": shared_boundary_ids,
            "eye_center": eye_c, "mouth_center": mouth_c,
            "chin_z": float(skin[:, 2].min()), "skin_bbox": [skin.min(0), skin.max(0)]}


def face_metrics(W, skin_ids, eye_z):
    S = W[skin_ids]
    front = S[:, 1] < -0.02
    z = S[:, 2]
    chin_z = float(z.min())
    h = eye_z - chin_z

    def width_at(t0, half=0.10):
        m = front & (np.abs((eye_z - z) / h - t0) < half)
        if not m.any():
            return 0.0
        return float(S[m, 0].max() - S[m, 0].min())

    return {
        "skin_bbox_m": [S.min(0).round(4).tolist(), S.max(0).round(4).tolist()],
        "face_height_eye_to_chin_mm": round((eye_z - chin_z) * 1000.0, 2),
        "upper_cheek_width_mm": round(width_at(0.28) * 1000.0, 2),
        "jaw_width_mm": round(width_at(0.70) * 1000.0, 2),
        "lower_chin_width_mm": round(width_at(0.88, 0.08) * 1000.0, 2),
    }


def build_face_masks(face, lm):
    W, skin_ids, eye_c = lm["W"], lm["skin_ids"], lm["eye_center"]
    me = face.data
    skin_set = set(skin_ids)
    non_skin_ids = [i for i in range(len(W)) if i not in skin_set]
    kd = kdtree.KDTree(len(non_skin_ids))
    for j, vi in enumerate(non_skin_ids):
        kd.insert(Vector(W[vi].tolist()), j)
    kd.balance()
    skin = W[skin_ids]
    dist_to_feats = np.array([kd.find(Vector(p.tolist()))[2] for p in skin])
    protect = smoothstep(0.0015, 0.009, dist_to_feats)
    frontness = np.clip((-skin[:, 1] - 0.005) / 0.025, 0.0, 1.0)
    base_w = protect * frontness
    eye_z = float(eye_c[2]); chin_z = lm["chin_z"]; h = eye_z - chin_z
    x, y, z = skin[:, 0], skin[:, 1], skin[:, 2]
    lat = np.abs(x) / 0.085
    t = (eye_z - z) / h
    lower_w = smoothstep(0.02, 0.40, t)
    jaw_mask = base_w * lower_w * smoothstep(0.15, 0.65, lat)
    chin_mask = base_w * smoothstep(0.50, 0.95, t) * (1.0 - smoothstep(0.05, 0.55, lat))
    cheek_mask = base_w * gauss(t, 0.30, 0.25) * gauss(lat, 0.62, 0.22)
    height_mask = base_w * smoothstep(0.05, 0.55, t)
    temple_mask = base_w * smoothstep(-0.65, -0.20, t) * (1.0 - smoothstep(-0.05, 0.15, t)) * smoothstep(0.55, 0.95, lat)
    return {
        "skin_ids": skin_ids, "protect": protect, "base_w": base_w, "jaw_mask": jaw_mask,
        "chin_mask": chin_mask, "cheek_mask": cheek_mask, "height_mask": height_mask,
        "temple_mask": temple_mask, "eye_z": eye_z,
    }


def apply_vrm_preset(W, masks, params):
    skin_ids = masks["skin_ids"]
    x = W[skin_ids, 0].copy(); y = W[skin_ids, 1].copy(); z = W[skin_ids, 2].copy()
    eye_z = masks["eye_z"]
    jaw = masks["jaw_mask"]; chin = masks["chin_mask"]; cheek = masks["cheek_mask"]
    height = masks["height_mask"]; temple = masks["temple_mask"]
    x = x * (1.0 + params["jaw_scale"] * jaw + params["chin_scale"] * chin + params["temple_scale"] * temple)
    x = x + np.sign(x) * params["cheek_out_m"] * cheek
    y = y - params["cheek_forward_m"] * cheek - params["chin_forward_m"] * chin
    z = z + (z - eye_z) * params["height_delta"] * height
    out = W.copy()
    out[skin_ids, 0], out[skin_ids, 1], out[skin_ids, 2] = x, y, z
    return out


def run_vrm_part(a, workdir: Path, evidence_dir: Path, t_start: float, timings: dict):
    bpy.ops.wm.open_mainfile(filepath=str(a.vrm))
    import rig_semantics as RIG  # local module; resolves slots by structure, not by name
    RIG.neutralise_pose([o for o in bpy.data.objects if o.type == "ARMATURE"])
    bpy.context.view_layer.update()
    cam = setup_render(target_z=1.46, ortho=0.36)
    face = bpy.data.objects[RIG.resolve_bpy(bpy.data.objects, need_hair=False)["face"]]
    RIG.mute_deformers(face)
    me = face.data
    mwi = face.matrix_world.inverted()
    lm = face_landmarks(face)
    W0 = lm["W"]
    masks = build_face_masks(face, lm)
    orig_materials = vrm_material_slots(face)
    orig_image_names = sorted(i.name for i in bpy.data.images)
    orig_keys = [k.name for k in me.shape_keys.key_blocks] if me.shape_keys else ["Basis"]
    orig_vcount, orig_pcount = len(me.vertices), len(me.polygons)
    orig_edge_hash = hashlib.sha256(np.array([tuple(e.vertices) for e in me.edges], dtype=np.int32).tobytes()).hexdigest()
    orig_expr_snapshot = {}
    if me.shape_keys:
        for k in me.shape_keys.key_blocks:
            if k.name in ("Basis", "Face.M_F00_000_00_Fcl_ALL_Joy", "Face.M_F00_000_00_Fcl_ALL_Surprised"):
                arr = np.array([tuple(d.co) for d in k.data], dtype=np.float32)
                orig_expr_snapshot[k.name] = hashlib.sha256(arr.tobytes()).hexdigest()
    eye_z = float(lm["eye_center"][2])
    base_metrics = face_metrics(W0, masks["skin_ids"], eye_z)
    non_skin_ids = [i for i in range(len(W0)) if i not in set(masks["skin_ids"])]
    assert not face.data.shape_keys or face.data.shape_keys.key_blocks[0].name == "Basis"

    presets, preset_W = {}, {}
    for pname, params in VRM_TARGETS_SPEC.items():
        key = face.shape_key_add(name=f"FacePreset_{pname}", from_mix=False)
        Wp = apply_vrm_preset(W0, masks, params)
        preset_W[pname] = Wp
        for vi in range(len(W0)):
            key.data[vi].co = mwi @ Vector(Wp[vi].tolist())
        key.value = 0.0
        d = np.linalg.norm(Wp - W0, axis=1)
        moved = d > 1e-7
        presets[pname] = {
            "shape_key": f"FacePreset_{pname}",
            "params": params,
            "moved_vertices": int(moved.sum()),
            "max_displacement_mm": round(float(d.max() * 1000.0), 2),
            "max_displacement_non_skin_mm": round(float(d[non_skin_ids].max() * 1000.0), 6),
            "max_displacement_near_features_mm": round(float(d[masks["skin_ids"]][masks["protect"] < 0.01].max() * 1000.0), 4),
            "metrics": face_metrics(Wp, masks["skin_ids"], eye_z),
        }

    # renders: before + 3 presets (set only active key to 1)
    bpy.context.view_layer.update()
    t0 = time.perf_counter()
    base_paths = render_face_views(cam, workdir / "renders", "before", 1.46, 0.36)
    timings["vrm_render_before_s"] = round(time.perf_counter() - t0, 3)
    paths = {"Before": base_paths}
    for pname in VRM_TARGETS_SPEC:
        for k in me.shape_keys.key_blocks:
            if k.name.startswith("FacePreset_"):
                k.value = 1.0 if k.name == f"FacePreset_{pname}" else 0.0
        bpy.context.view_layer.update()
        t0 = time.perf_counter()
        paths[pname] = render_face_views(cam, workdir / "renders", f"preset_{pname}", 1.46, 0.36)
        timings[f"vrm_render_{pname}_s"] = round(time.perf_counter() - t0, 3)
    for k in me.shape_keys.key_blocks:
        if k.name.startswith("FacePreset_"):
            k.value = 0.0
    bpy.context.view_layer.update()

    sheet = evidence_dir / "face-shaping-before-presets.png"
    compose_face_sheet(
        [("Before", paths["Before"]), ("Oval", paths["Oval"]),
         ("SharpV", paths["SharpV"]), ("RoundYouth", paths["RoundYouth"])],
        [("front", "front"), ("three_quarter", "3/4"), ("side", "side")],
        sheet,
    )

    # invariant checks
    final_keys = [k.name for k in me.shape_keys.key_blocks]
    expr_intact = {}
    for name, h0 in orig_expr_snapshot.items():
        k = me.shape_keys.key_blocks.get(name)
        arr = np.array([tuple(d.co) for d in k.data], dtype=np.float32) if k else None
        expr_intact[name] = bool(arr is not None and hashlib.sha256(arr.tobytes()).hexdigest() == h0)
    invariants = {
        "orig_shape_key_count_including_basis": len(orig_keys),
        "new_shape_key_count_including_basis": len(final_keys),
        "orig_keys_preserved": all(k in final_keys for k in orig_keys),
        "existing_expression_keys_intact": expr_intact,
        "materials_unchanged": vrm_material_slots(face) == orig_materials,
        "images_unchanged": sorted(i.name for i in bpy.data.images) == orig_image_names,
        "non_skin_max_displacement_mm": max(p["max_displacement_non_skin_mm"] for p in presets.values()),
        "topology_unchanged": (len(me.vertices) == orig_vcount and len(me.polygons) == orig_pcount
                               and hashlib.sha256(np.array([tuple(e.vertices) for e in me.edges], dtype=np.int32).tobytes()).hexdigest() == orig_edge_hash),
        "edge_topology_hash_unchanged": hashlib.sha256(np.array([tuple(e.vertices) for e in me.edges], dtype=np.int32).tobytes()).hexdigest() == orig_edge_hash,
        "shared_material_boundary_vertices_excluded": len(lm["shared_boundary_ids"]),
        "exclusive_skin_vertices": len(masks["skin_ids"]),
    }

    # render pixel deltas
    from PIL import Image
    a0 = np.asarray(Image.open(base_paths["front"]).convert("RGB"), dtype=np.float32) / 255.0
    deltas = {}
    for pname in VRM_TARGETS_SPEC:
        n0 = np.asarray(Image.open(paths[pname]["front"]).convert("RGB"), dtype=np.float32) / 255.0
        d = np.abs(n0 - a0)
        deltas[pname] = {"front_changed_px_gt_0_004": int(np.any(d > 0.004, axis=2).sum()),
                         "front_mean_abs_diff": round(float(d.mean()), 5)}

    blend, glb = workdir / "face-presets.blend", workdir / "face-presets.glb"
    t0 = time.perf_counter(); bpy.ops.wm.save_as_mainfile(filepath=str(blend)); timings["vrm_save_blend_s"] = round(time.perf_counter() - t0, 3)
    t0 = time.perf_counter(); bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB"); timings["vrm_export_glb_s"] = round(time.perf_counter() - t0, 3)

    return {
        "landmarks_world_m": {"eye_center": lm["eye_center"].round(4).tolist(), "mouth_center": lm["mouth_center"].round(4).tolist(),
                              "chin_z": round(lm["chin_z"], 4), "eye_z": round(eye_z, 4)},
        "mask_stats": {"exclusive_skin_vertices": len(masks["skin_ids"]), "shared_material_boundary_vertices_excluded": len(lm["shared_boundary_ids"]), "protected_weight_lt_0_1": int((masks["protect"] < 0.1).sum()),
                       "front_skin_weight_gt_0_5": int((masks["base_w"] > 0.5).sum())},
        "base_metrics": base_metrics,
        "presets": presets,
        "invariants": invariants,
        "render_deltas": deltas,
        "contact_sheet": str(sheet),
        "outputs": {p.name: {"bytes": p.stat().st_size, "sha256": sha256(p)} for p in (blend, glb)},
    }


def main():
    a = args()
    a.workdir.mkdir(parents=True, exist_ok=True)
    a.evidence_dir.mkdir(parents=True, exist_ok=True)
    t_start = time.perf_counter()
    timings = {}
    vrm_hash = sha256(a.vrm)
    mpfb = run_mpfb_part(a.workdir, a.evidence_dir, t_start, timings)
    vrm = run_vrm_part(a, a.workdir, a.evidence_dir, t_start, timings)
    timings["total_s"] = round(time.perf_counter() - t_start, 3)
    doc = {
        "schema": "face-shaping/v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "route": "L1-L3-face-shaping",
        "source": {"vrm_blend": str(a.vrm), "sha256": vrm_hash},
        "mpfb_f1": mpfb,
        "vrm_f2": vrm,
        "timings_s": timings,
        "tool": {"blender": bpy.app.version_string, "mpfb": "2.0.18", "vrm_addon": "4.10.7", "api_cost_usd": 0.0, "man_interventions": 0},
        "limitations": [
            "F1 MPFB targets are MakeHuman's own topology and cannot be copied as vertex deltas to VRM (different topology/art proportions); they are used as semantic knowledge + numeric reference.",
            "F2 edits only Face skin vertices; eyes, eyelids, lashes, brows, lips, mouth, EyeIris/Highlight/EyeExtra and all 57 existing expression morphs are frozen (edge-adjacent skin fades via proportional mask).",
            "F2 presets are not wired to VRoid facial sliders and no new face-generation model; they are 3 additive Blender shape keys on this CC0 template.",
            "Metrics are rest-pose geometric proxies in m; no expression blend test, no head-turn/wind, no VRM round-trip reimport in this run.",
            "MPFB renders are clay untextured; they show target effects on MakeHuman topology, not final anime art quality.",
        ],
    }
    a.out.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print("FACE_SHAPING_OK", json.dumps({
        "vrm_presets": {k: {"moved": v["moved_vertices"], "max_mm": v["max_displacement_mm"], "metrics": v["metrics"]} for k, v in vrm["presets"].items()},
        "invariants": vrm["invariants"],
        "mpfb_presets": {k: {"moved": v["moved_vertices"], "max_mm": v["max_displacement_mm"]} for k, v in mpfb["presets"].items()},
        "timings": timings,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
