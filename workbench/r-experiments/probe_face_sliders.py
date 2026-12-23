# -*- coding: utf-8 -*-
"""Face sliders + eye-shape controls on the CC0 VRM template (Blender native shape keys only).

Run (no --factory-startup; VRM add-on must be enabled):
  /home/user/bin/blender -b build/round4/jk-girl-cc0.blend -t 2 --python-exit-code 1 \
    -P workbench/r-experiments/probe_face_sliders.py -- \
    --vrm build/round4/jk-girl-cc0.blend \
    --workdir build/round6/face-sliders \
    --evidence-dir docs/media/evidence/face-sliders \
    --out build/round6/face-sliders/face-sliders.json

Outputs: independent Face (7) + Eye (4) shape keys, face presets as key-value combos,
eye presets, face x expression (Joy/Surprised/Blink) visual combos, blend/glb/vrm
export + reimport shape-key checks. No new engine/DSL/Web editor.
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

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import probe_face_shaping as F  # noqa: E402

Z_AXIS = np.array([0.0, 0.0, 1.0])
FACE_KEY_UNITS = {
    "FaceJawWidth": ("x", 0.10, "jaw"),
    "FaceChinWidth": ("x", 0.10, "chin"),
    "FaceCheekOut": ("lat", 0.010, "cheek"),
    "FaceCheekForward": ("y", -0.010, "cheek"),
    "FaceHeight": ("zh", 0.10, "height"),
    "FaceTempleWidth": ("x", 0.10, "temple"),
    "FaceChinForward": ("y", -0.010, "chin"),
}
FACE_PRESETS = {
    "Oval": {"FaceJawWidth": -1.0, "FaceChinWidth": -0.65, "FaceCheekOut": 0.4, "FaceCheekForward": 0.4,
             "FaceHeight": 0.05, "FaceTempleWidth": -0.12, "FaceChinForward": 0.1},
    "SharpV": {"FaceJawWidth": -1.6, "FaceChinWidth": -1.2, "FaceCheekOut": 0.0, "FaceCheekForward": 0.1,
               "FaceHeight": 0.35, "FaceTempleWidth": -0.15, "FaceChinForward": 0.4},
    "RoundYouth": {"FaceJawWidth": 0.6, "FaceChinWidth": 0.3, "FaceCheekOut": 0.2, "FaceCheekForward": 0.8,
                   "FaceHeight": -0.40, "FaceTempleWidth": 0.06, "FaceChinForward": -0.2},
}
EYE_KEY_UNITS = {"EyeWidth": 0.10, "EyeHeight": 0.10, "EyeSpacing": 0.002, "EyeTilt": 10.0}
EYE_PRESETS = {
    "BigRound": {"EyeWidth": 1.2, "EyeHeight": 1.5, "EyeSpacing": 0.3, "EyeTilt": 0.0},
    "SharpCat": {"EyeWidth": 0.7, "EyeHeight": -0.8, "EyeSpacing": -0.2, "EyeTilt": 0.8},
    "WideDroop": {"EyeWidth": -0.3, "EyeHeight": 0.5, "EyeSpacing": 1.2, "EyeTilt": -0.7},
}
EXPRESSIONS = {
    "Neutral": {},
    "Joy": {"Face.M_F00_000_00_Fcl_ALL_Joy": 0.8},
    "Surprised": {"Face.M_F00_000_00_Fcl_ALL_Surprised": 0.8},
    "Blink": {"Face.M_F00_000_00_Fcl_EYE_Close": 1.0},
}
EYE_MAT_TAGS = ("EyeWhite", "FaceEyeline", "FaceEyelash", "EyeIris", "EyeHighlight", "EyeExtra")


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--vrm", type=Path, default=Path("build/round4/jk-girl-cc0.blend"))
    p.add_argument("--workdir", type=Path, default=Path("build/round6/face-sliders"))
    p.add_argument("--evidence-dir", type=Path, default=Path("docs/media/evidence/face-sliders"))
    p.add_argument("--out", type=Path, default=Path("build/round6/face-sliders/face-sliders.json"))
    return p.parse_args(argv)


def world_verts(obj):
    mw = obj.matrix_world
    return np.array([tuple(mw @ v.co) for v in obj.data.vertices], dtype=np.float64)


def vertex_slots(me):
    v2s = [set() for _ in range(len(me.vertices))]
    for p in me.polygons:
        for vi in p.vertices:
            v2s[vi].add(p.material_index)
    return v2s


def slider_bounds(name):
    # Include every authored preset and a neutral/positive unit endpoint.
    vals = [p.get(name, 0.0) for p in (*FACE_PRESETS.values(), *EYE_PRESETS.values())]
    return min(0.0, *vals), max(1.0, *vals)


def set_key_values(face, values):
    keys = face.data.shape_keys.key_blocks
    missing = set(values) - {k.name for k in keys if k.name != "Basis"}
    if missing:
        raise ValueError(f"Unknown shape key(s): {sorted(missing)}")
    for k in keys:
        if k.name != "Basis":
            requested = float(values.get(k.name, 0.0))
            if not math.isfinite(requested):
                raise ValueError(f"Non-finite shape key value: {k.name}")
            k.value = requested
            # Blender clamps assignments to the slider range. Never report a
            # NumPy preset if the native scene received a different value.
            if abs(k.value - requested) > 1e-6:
                raise ValueError(f"{k.name}: requested {requested}, Blender retained {k.value}")


def evaluated_world_verts(face):
    bpy.context.view_layer.update()
    evaluated = face.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        return np.array([tuple(evaluated.matrix_world @ v.co) for v in mesh.vertices], dtype=np.float64)
    finally:
        evaluated.to_mesh_clear()


def check_native_preset(face, values, expected, tolerance_mm=0.005):
    set_key_values(face, values)
    actual = evaluated_world_verts(face)
    if actual.shape != expected.shape:
        raise ValueError(f"Evaluated vertex identity/count changed: {actual.shape} vs {expected.shape}")
    error_mm = float(np.linalg.norm(actual - expected, axis=1).max() * 1000.0)
    if not math.isfinite(error_mm) or error_mm > tolerance_mm:
        raise ValueError(f"Native preset differs from intended geometry: {error_mm:.6f} mm")
    return actual, error_mm


def add_key(face, name, W_new):
    mwi = face.matrix_world.inverted()
    if name in face.data.shape_keys.key_blocks:
        raise ValueError(f"Shape key already exists: {name}")
    key = face.shape_key_add(name=name, from_mix=False)
    key.slider_min, key.slider_max = slider_bounds(name)
    for vi in range(len(W_new)):
        key.data[vi].co = mwi @ Vector(W_new[vi].tolist())
    key.value = 0.0
    return key


def make_face_key_deltas(face, W0, masks):
    """Unit semantic deltas (value=+1) for 7 independent face keys, skin-only."""
    sids = masks["skin_ids"]
    x, y, z = W0[sids, 0], W0[sids, 1], W0[sids, 2]
    eye_z = masks["eye_z"]
    fields = {
        "x": x, "y": y, "zh": (z - eye_z),
        "lat": np.sign(x),
    }
    mask_by = {"jaw": masks["jaw_mask"], "chin": masks["chin_mask"], "cheek": masks["cheek_mask"],
               "height": masks["height_mask"], "temple": masks["temple_mask"]}
    deltas = {}
    for name, (kind, unit, mk) in FACE_KEY_UNITS.items():
        d = np.zeros_like(W0)
        m = mask_by[mk]
        if kind == "x":
            d[sids, 0] = fields["x"] * unit * m
        elif kind == "y":
            d[sids, 1] = unit * m
        elif kind == "lat":
            d[sids, 0] = fields["lat"] * unit * m
        elif kind == "zh":
            d[sids, 2] = fields["zh"] * unit * m
        deltas[name] = d
    return deltas


def build_eye_groups(face, W0, lm):
    me = face.data
    mats = [s.material.name if s.material else "" for s in face.material_slots]
    v2s = vertex_slots(me)
    eye_slots = {i for i, m in enumerate(mats) if any(t in m for t in EYE_MAT_TAGS)}
    white_slots = {i for i, m in enumerate(mats) if "EyeWhite" in m}
    brow_slots = {i for i, m in enumerate(mats) if "FaceBrow" in m}
    mouth_slots = {i for i, m in enumerate(mats) if "FaceMouth" in m}
    skin_ids = set(lm["skin_ids"])
    eye_ids = [i for i, s in enumerate(v2s) if s & eye_slots]
    eye_left = [i for i in eye_ids if W0[i, 0] < 0]
    eye_right = [i for i in eye_ids if W0[i, 0] >= 0]
    white_ids = [i for i, s in enumerate(v2s) if s & white_slots]
    shared_eye_skin = [i for i, s in enumerate(v2s) if (s & eye_slots) and (s & {lm["skin_slots"][0]})]
    brow_ids = sorted({v for p in me.polygons if p.material_index in brow_slots for v in p.vertices})
    mouth_ids = sorted({v for p in me.polygons if p.material_index in mouth_slots for v in p.vertices})
    iris = lm["eye_center"]
    centers = {}
    for side, ids in (("left", eye_left), ("right", eye_right)):
        pts = W0[[i for i in ids if any("EyeIris" in mats[s] for s in v2s[i])]] if ids else W0[ids]
        iris_ids = [i for i in ids if any("EyeIris" in mats[s] for s in v2s[i])]
        P = W0[iris_ids] if iris_ids else W0[ids]
        centers[side] = {"cx": float(P[:, 0].mean()), "cz": float(P[:, 2].mean()), "iris_center": P.mean(0)}
    # KD distances from each side's eye complex to all vertices
    wL = np.zeros(len(W0)); wR = np.zeros(len(W0))
    for side, ids, warr in (("left", eye_left, wL), ("right", eye_right, wR)):
        kd = kdtree.KDTree(len(ids))
        for j, vi in enumerate(ids):
            kd.insert(Vector(W0[vi].tolist()), j)
        kd.balance()
        for vi in range(len(W0)):
            if vi in eye_ids:
                # eye complex belongs strictly to its side (left/right by x)
                if (vi in eye_left) if side == "left" else (vi in eye_right):
                    warr[vi] = 1.0
            elif vi in skin_ids:
                d = kd.find(Vector(W0[vi].tolist()))[2]
                warr[vi] = float(1.0 - F.smoothstep(0.002, 0.018, d))
    return {
        "mats": mats, "eye_ids": np.array(eye_ids), "eye_left": eye_left, "eye_right": eye_right,
        "white_ids": np.array(white_ids), "brow_ids": np.array(brow_ids), "mouth_ids": np.array(mouth_ids),
        "shared_eye_skin": shared_eye_skin, "centers": centers, "wL": wL, "wR": wR,
    }


def make_eye_key_deltas(W0, eg):
    wL, wR = eg["wL"], eg["wR"]; CL, CR = eg["centers"]["left"], eg["centers"]["right"]
    deltas = {}
    for name in EYE_KEY_UNITS:
        d = np.zeros_like(W0)
        for side, w, C in (("left", wL, CL), ("right", wR, CR)):
            cx, cz = C["cx"], C["cz"]; sign = -1.0 if cx < 0 else 1.0
            x, z = W0[:, 0], W0[:, 2]
            if name == "EyeWidth":
                d[:, 0] += (x - cx) * EYE_KEY_UNITS[name] * w
            elif name == "EyeHeight":
                d[:, 2] += (z - cz) * EYE_KEY_UNITS[name] * w
            elif name == "EyeSpacing":
                d[:, 0] += sign * EYE_KEY_UNITS[name] * w
            elif name == "EyeTilt":
                d[:, 2] += math.tan(math.radians(EYE_KEY_UNITS[name])) * (x - cx) * sign * w
        deltas[name] = d
    return deltas


def eye_metrics(W, eg):
    eye_ids = eg["eye_ids"]; white_ids = eg["white_ids"]
    out = {}
    for side, ids in (("left", eg["eye_left"]), ("right", eg["eye_right"])):
        P = W[ids]; out[f"{side}_eye_bbox_w_mm"] = round(float(P[:, 0].max() - P[:, 0].min()) * 1000.0, 2)
        out[f"{side}_eye_bbox_h_mm"] = round(float(P[:, 2].max() - P[:, 2].min()) * 1000.0, 2)
    WL = W[[i for i in eg["eye_left"]]]; WR = W[[i for i in eg["eye_right"]]]
    out["inner_gap_mm"] = round(float(WR[:, 0].min() - WL[:, 0].max()) * 1000.0, 2)
    # eye opening proxies from EyeWhite+eyeline vertices bbox
    Ww = W[white_ids]
    out["eye_white_total_w_mm"] = round(float(Ww[:, 0].max() - Ww[:, 0].min()) * 1000.0, 2)
    out["eye_white_total_h_mm"] = round(float(Ww[:, 2].max() - Ww[:, 2].min()) * 1000.0, 2)
    return out


def render_closeup(cam, path: Path, target_z=1.44, ortho=0.23):
    sc = bpy.context.scene
    cam.location = Vector((0.0, -2.0, target_z))
    cam.rotation_euler = (Vector((0.0, 0.0, target_z)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.ortho_scale = ortho
    sc.render.resolution_x = 480; sc.render.resolution_y = 480
    sc.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    return path


def render_single_front(cam, path: Path, target_z=1.46, ortho=0.36):
    sc = bpy.context.scene
    cam.location = Vector((0.0, -2.0, target_z))
    cam.rotation_euler = (Vector((0.0, 0.0, target_z)) - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.ortho_scale = ortho
    sc.render.resolution_x = 480; sc.render.resolution_y = 480
    sc.render.filepath = str(path)
    bpy.ops.render.render(write_still=True)
    return path


def enable_vrm():
    if hasattr(bpy.ops.import_scene, "vrm") and hasattr(bpy.ops.export_scene, "vrm"):
        return
    import addon_utils
    addon_utils.enable("bl_ext.user_default.vrm", default_set=True, persistent=True)


def reimport_shape_keys(kind: str, path: Path):
    t0 = time.perf_counter()
    bpy.ops.wm.read_homefile(use_empty=True)
    if kind == "vrm":
        enable_vrm()
        bpy.ops.import_scene.vrm(filepath=str(path))
    else:
        bpy.ops.import_scene.gltf(filepath=str(path))
    meshes = [o for o in bpy.data.objects if o.type == "MESH" and o.data.shape_keys]
    if not meshes:
        return {"kind": kind, "ok": False, "error": "no shape-key mesh after import", "seconds": round(time.perf_counter() - t0, 2)}
    mesh = max(meshes, key=lambda o: len(o.data.shape_keys.key_blocks))
    names = [k.name for k in mesh.data.shape_keys.key_blocks]
    wanted = list(FACE_KEY_UNITS) + list(EYE_KEY_UNITS)
    present = {n: (n in names) for n in wanted}
    return {
        "kind": kind, "ok": True, "seconds": round(time.perf_counter() - t0, 2),
        "mesh": mesh.name, "shape_key_count_including_basis": len(names),
        "wanted_present": present, "all_wanted_present": all(present.values()),
        "missing_original_expressions_sample": {
            n: (n in names) for n in ("Face.M_F00_000_00_Fcl_ALL_Joy", "Face.M_F00_000_00_Fcl_ALL_Surprised",
                                      "Face.M_F00_000_00_Fcl_EYE_Close")
        },
        "names_tail": names[-20:],
    }


def main():
    a = args()
    a.workdir.mkdir(parents=True, exist_ok=True)
    a.evidence_dir.mkdir(parents=True, exist_ok=True)
    t_start = time.perf_counter(); timings = {}
    t0 = time.perf_counter(); bpy.ops.wm.open_mainfile(filepath=str(a.vrm)); timings["open_vrm_s"] = round(time.perf_counter() - t0, 3)
    import rig_semantics as RIG  # local module; a renamed template still resolves
    RIG.neutralise_pose([o for o in bpy.data.objects if o.type == "ARMATURE"])
    bpy.context.view_layer.update()
    face = bpy.data.objects[RIG.resolve_bpy(bpy.data.objects, need_hair=False)["face"]]
    RIG.mute_deformers(face)
    me = face.data; mwi = face.matrix_world.inverted()
    set_key_values(face, {})
    W0 = world_verts(face)
    # This study uses a neutral rest mesh. Fail if pose/modifiers alter it.
    _, neutral_error = check_native_preset(face, {}, W0)
    lm = F.face_landmarks(face)
    masks = F.build_face_masks(face, lm)
    eg = build_eye_groups(face, W0, lm)
    eye_z = float(lm["eye_center"][2])
    orig_keys = [k.name for k in me.shape_keys.key_blocks]
    orig_vcount, orig_pcount = len(me.vertices), len(me.polygons)
    orig_edge_hash = hashlib.sha256(np.array([tuple(e.vertices) for e in me.edges], dtype=np.int32).tobytes()).hexdigest()
    orig_mats = [s.material.name if s.material else "" for s in face.material_slots]
    orig_images = sorted(i.name for i in bpy.data.images)
    skin_ids = np.array(masks["skin_ids"])
    non_skin_ids = np.array([i for i in range(len(W0)) if i not in set(skin_ids.tolist())])

    # ---------- build 7 face + 4 eye independent keys
    fdel = make_face_key_deltas(face, W0, masks)
    edel = make_eye_key_deltas(W0, eg)
    for name, d in fdel.items():
        add_key(face, name, W0 + d)
    for name, d in edel.items():
        add_key(face, name, W0 + d)
    all_delta = {**fdel, **edel}
    key_checks = {}
    for name, d in all_delta.items():
        key_checks[name] = {
            "unit": (FACE_KEY_UNITS.get(name) or (None, EYE_KEY_UNITS[name], None))[1],
            "max_displacement_mm_at_value_1": round(float(np.linalg.norm(d, axis=1).max() * 1000.0), 2),
            "max_on_face_silhouette_mm": round(float(np.linalg.norm(d[non_skin_ids], axis=1).max() * 1000.0), 6) if name in fdel else 0.0,
        }
    # non-skin (mouth/brow) zero for face keys
    for name in fdel:
        d = fdel[name]
        key_checks[name]["mouth_max_mm"] = round(float(np.linalg.norm(d[eg["mouth_ids"]], axis=1).max() * 1000.0), 6)
        key_checks[name]["brow_max_mm"] = round(float(np.linalg.norm(d[eg["brow_ids"]], axis=1).max() * 1000.0), 6)

    # ---------- preset combo vs direct formula (linearity proof)
    base_metrics = F.face_metrics(W0, masks["skin_ids"], eye_z)
    face_preset_results, face_preset_W = {}, {}
    for pname, pvals in FACE_PRESETS.items():
        W_combo = W0.copy()
        for name, val in pvals.items():
            W_combo += val * fdel[name]
        params = {
            "jaw_scale": pvals["FaceJawWidth"] * FACE_KEY_UNITS["FaceJawWidth"][1],
            "chin_scale": pvals["FaceChinWidth"] * FACE_KEY_UNITS["FaceChinWidth"][1],
            "cheek_out_m": pvals["FaceCheekOut"] * FACE_KEY_UNITS["FaceCheekOut"][1],
            "cheek_forward_m": pvals["FaceCheekForward"] * abs(FACE_KEY_UNITS["FaceCheekForward"][1]),
            "height_delta": pvals["FaceHeight"] * FACE_KEY_UNITS["FaceHeight"][1],
            "temple_scale": pvals["FaceTempleWidth"] * FACE_KEY_UNITS["FaceTempleWidth"][1],
            "chin_forward_m": pvals["FaceChinForward"] * abs(FACE_KEY_UNITS["FaceChinForward"][1]),
        }
        W_direct = F.apply_vrm_preset(W0, masks, params)
        W_native, native_error = check_native_preset(face, pvals, W_combo)
        lin_diff = float(np.abs(W_combo - W_direct).max() * 1000.0)
        face_preset_W[pname] = W_combo
        d = np.linalg.norm(W_combo - W0, axis=1)
        face_preset_results[pname] = {
            "shape_key_values": pvals, "params_equivalent": params,
            "moved_vertices": int((d > 1e-7).sum()),
            "max_displacement_mm": round(float(d.max() * 1000.0), 2),
            "linear_vs_direct_preset_max_diff_mm": round(lin_diff, 6),
            "native_evaluated_max_diff_mm": round(native_error, 6),
            "metrics": F.face_metrics(W_native, masks["skin_ids"], eye_z),
        }

    # eye presets metrics
    eye_preset_results = {}
    far_skin_ids = skin_ids[(eg["wL"][skin_ids] == 0.0) & (eg["wR"][skin_ids] == 0.0)]
    for pname, pvals in EYE_PRESETS.items():
        We = W0.copy()
        for name, val in pvals.items():
            We += val * edel[name]
        W_native, native_error = check_native_preset(face, pvals, We)
        d = np.linalg.norm(We - W0, axis=1)
        eye_preset_results[pname] = {
            "shape_key_values": pvals,
            "moved_vertices": int((d > 1e-7).sum()),
            "max_displacement_mm": round(float(d.max() * 1000.0), 2),
            "mouth_brow_max_displacement_mm": round(float(d[np.concatenate([eg["mouth_ids"], eg["brow_ids"]])].max() * 1000.0), 6),
            "far_skin_max_displacement_mm": round(float(d[far_skin_ids].max() * 1000.0), 6) if len(far_skin_ids) else 0.0,
            "native_evaluated_max_diff_mm": round(native_error, 6),
            "metrics": eye_metrics(W_native, eg),
        }

    # ---------- render setup
    cam = F.setup_render(target_z=1.46, ortho=0.36)
    bpy.context.scene.cycles.samples = 6
    renders = a.workdir / "renders"; renders.mkdir(parents=True, exist_ok=True)

    # face presets: Before + 3 combos
    set_key_values(face, {})
    bpy.context.view_layer.update()
    t0 = time.perf_counter()
    face_paths = {"Before": F.render_face_views(cam, renders, "face_before", 1.46, 0.36)}
    for pname, pvals in FACE_PRESETS.items():
        set_key_values(face, pvals); bpy.context.view_layer.update()
        face_paths[pname] = F.render_face_views(cam, renders, f"face_{pname}", 1.46, 0.36)
    timings["render_face_presets_s"] = round(time.perf_counter() - t0, 3)
    face_sheet = a.evidence_dir / "face-sliders-presets.png"
    F.compose_face_sheet(
        [("Before", face_paths["Before"]), ("Oval", face_paths["Oval"]),
         ("SharpV", face_paths["SharpV"]), ("RoundYouth", face_paths["RoundYouth"])],
        [("front", "front"), ("three_quarter", "3/4"), ("side", "side")], face_sheet)

    # eye presets: Before + 3 combos; add closeup row
    set_key_values(face, {})
    eye_paths = {"Before": F.render_face_views(cam, renders, "eye_before", 1.46, 0.36)}
    eye_paths["Before"]["closeup"] = render_closeup(cam, renders / "eye_before_closeup.png")
    for pname, pvals in EYE_PRESETS.items():
        set_key_values(face, pvals); bpy.context.view_layer.update()
        eye_paths[pname] = F.render_face_views(cam, renders, f"eye_{pname}", 1.46, 0.36)
        eye_paths[pname]["closeup"] = render_closeup(cam, renders / f"eye_{pname}_closeup.png")
    eye_sheet = a.evidence_dir / "eye-shape-presets.png"
    F.compose_face_sheet(
        [("Before", eye_paths["Before"]), ("BigRound", eye_paths["BigRound"]),
         ("SharpCat", eye_paths["SharpCat"]), ("WideDroop", eye_paths["WideDroop"])],
        [("front", "front"), ("three_quarter", "3/4"), ("side", "side"), ("closeup", "eye closeup")], eye_sheet)

    # expression combos: face presets (Before/SharpV/RoundYouth) x (Neutral/Joy/Surprised/Blink)
    expr_cols = {"Before": {}, "SharpV": FACE_PRESETS["SharpV"], "RoundYouth": FACE_PRESETS["RoundYouth"]}
    expr_paths = {}
    for cname, fvals in expr_cols.items():
        expr_paths[cname] = {}
        for ename, evals in EXPRESSIONS.items():
            vals = {**fvals}
            # reset all expression keys to 0 then set selected expression keys
            for k in me.shape_keys.key_blocks:
                if k.name.startswith("Face.M_F00_000_00_Fcl_") or k.name.startswith("EyeExtra"):
                    vals[k.name] = 0.0
            vals.update(evals)
            set_key_values(face, vals); bpy.context.view_layer.update()
            expr_paths[cname][ename] = render_single_front(cam, renders / f"expr_{cname}_{ename}.png")
    expr_sheet = a.evidence_dir / "face-expression-combos.png"
    F.compose_face_sheet(
        [("Before", expr_paths["Before"]), ("SharpV", expr_paths["SharpV"]), ("RoundYouth", expr_paths["RoundYouth"])],
        [("Neutral", "Neutral"), ("Joy", "Joy 0.8"), ("Surprised", "Surprised 0.8"), ("Blink", "Blink 1.0")], expr_sheet)

    set_key_values(face, {}); bpy.context.view_layer.update()

    # invariants measured before reopening scenes
    final_keys = [k.name for k in me.shape_keys.key_blocks]
    invariants = {
        "neutral_evaluated_max_diff_mm": round(neutral_error, 6),
        "native_slider_ranges": {name: [float(me.shape_keys.key_blocks[name].slider_min),
                                         float(me.shape_keys.key_blocks[name].slider_max)]
                                  for name in all_delta},
        "orig_shape_key_count_including_basis": len(orig_keys),
        "new_shape_key_count_including_basis": len(final_keys),
        "added_keys": list(FACE_KEY_UNITS) + list(EYE_KEY_UNITS),
        "orig_keys_preserved": all(n in final_keys for n in orig_keys),
        "face_keys_non_skin_max_displacement_mm": round(float(max(np.linalg.norm(d[non_skin_ids], axis=1).max() for d in fdel.values()) * 1000.0), 6),
        "eye_keys_mouth_brow_max_displacement_mm": round(float(max(np.linalg.norm(d[np.concatenate([eg["mouth_ids"], eg["brow_ids"]])], axis=1).max() for d in edel.values()) * 1000.0), 6),
        "materials_unchanged": [s.material.name if s.material else "" for s in face.material_slots] == orig_mats,
        "images_unchanged": sorted(i.name for i in bpy.data.images) == orig_images,
        "topology_unchanged": (len(me.vertices) == orig_vcount and len(me.polygons) == orig_pcount
                               and hashlib.sha256(np.array([tuple(e.vertices) for e in me.edges], dtype=np.int32).tobytes()).hexdigest() == orig_edge_hash),
        "exclusive_skin_vertices": int(len(skin_ids)),
        "skin_vertices_shared_with_other_materials_excluded": len(lm.get("shared_boundary_ids", [])),
        "eye_component_vertices": int(len(eg["eye_ids"])),
        "eye_skin_shared_vertices": len(eg["shared_eye_skin"]),
        "brow_vertices": int(len(eg["brow_ids"])), "mouth_vertices": int(len(eg["mouth_ids"])),
    }

    # ---------- export + reimport checks
    blend = a.workdir / "face-sliders.blend"; glb = a.workdir / "face-sliders.glb"; vrm = a.workdir / "face-sliders.vrm"
    t0 = time.perf_counter(); bpy.ops.wm.save_as_mainfile(filepath=str(blend)); timings["save_blend_s"] = round(time.perf_counter() - t0, 3)
    t0 = time.perf_counter(); bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB"); timings["export_glb_s"] = round(time.perf_counter() - t0, 3)
    vrm_ok, vrm_err = False, None
    try:
        t0 = time.perf_counter(); bpy.ops.export_scene.vrm(filepath=str(vrm)); timings["export_vrm_s"] = round(time.perf_counter() - t0, 3)
        vrm_ok = vrm.exists() and vrm.stat().st_size > 100000
    except Exception as exc:  # noqa: BLE001
        vrm_err = f"{type(exc).__name__}: {exc}"

    reimport = {"glb": reimport_shape_keys("glb", glb)}
    if vrm_ok:
        reimport["vrm"] = reimport_shape_keys("vrm", vrm)
    else:
        reimport["vrm"] = {"ok": False, "error": vrm_err}

    outputs = {}
    for p in (blend, glb, vrm):
        if p.exists():
            outputs[p.name] = {"bytes": p.stat().st_size, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
    timings["total_s"] = round(time.perf_counter() - t_start, 3)
    doc = {
        "schema": "face-sliders/v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "route": "L2-L3-face-sliders-and-eye-shape",
        "source": {"blend": str(a.vrm), "sha256": hashlib.sha256(a.vrm.read_bytes()).hexdigest()},
        "landmarks_world_m": {"eye_center": lm["eye_center"].round(4).tolist(), "mouth_center": lm["mouth_center"].round(4).tolist(),
                              "chin_z": round(lm["chin_z"], 4), "eye_z": round(eye_z, 4),
                              "eye_centers": {k: [round(v["cx"], 4), round(v["cz"], 4)] for k, v in eg["centers"].items()}},
        "key_checks": key_checks,
        "face_presets": face_preset_results,
        "eye_presets": eye_preset_results,
        "base_metrics": {"face": base_metrics, "eye": eye_metrics(W0, eg)},
        "invariants": invariants,
        "reimport": reimport,
        "contact_sheets": {"face": str(face_sheet), "eye": str(eye_sheet), "expressions": str(expr_sheet)},
        "outputs": outputs,
        "timings_s": timings,
        "tool": {"blender": bpy.app.version_string, "vrm_addon": "4.10.7", "api_cost_usd": 0.0, "man_interventions": 0},
        "limitations": [
            "Face/eye sliders are additive Blender shape keys on this CC0 VRM template; presets are key-value combos, not baked separate assets.",
            "Eye controls move eye complex (white/eyeline/lash/iris/highlight/extra) + nearby skin with a 18 mm euclidean falloff; brows stay fixed; no curved-surface Dijkstra/manual vertex groups yet.",
            "Face x expression combos are evaluated visually and via additive key data; no corrective shape keys were authored.",
            "No runtime/game-engine test; GLB/VRM reimport checks cover shape-key names/count only, not driver/expression bindings.",
            "Eye and face silhouettes remain stylized 2D-anime proportions on the original template; no nose/eyebrow/lip sliders in this round.",
        ],
    }
    a.out.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print("FACE_SLIDERS_OK", json.dumps({
        "face_keys": list(FACE_KEY_UNITS), "eye_keys": list(EYE_KEY_UNITS),
        "face_presets": {k: {"max_mm": v["max_displacement_mm"], "linear_diff_mm": v["linear_vs_direct_preset_max_diff_mm"], "jaw": v["metrics"]["jaw_width_mm"]} for k, v in face_preset_results.items()},
        "eye_presets": {k: {"max_mm": v["max_displacement_mm"], "metrics": v["metrics"]} for k, v in eye_preset_results.items()},
        "invariants": invariants,
        "reimport": {k: {kk: v.get(kk) for kk in ("ok", "shape_key_count_including_basis", "all_wanted_present", "missing_original_expressions_sample", "seconds")} for k, v in reimport.items()},
        "timings": timings,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
