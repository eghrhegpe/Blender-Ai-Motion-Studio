# -*- coding: utf-8 -*-
"""Three distinct editable/animatable anime characters from one CC0 VRM template.

Builds on the face (7) + eye (4) native shape keys from `probe_face_sliders.py`,
adds 2 eyebrow keys, composes 3 character presets, quantifies euclidean vs
skin-geodesic falloff, and proves the result still animates (head turn/tilt +
blink/joy) before exporting blend/glb/vrm.

Run (no --factory-startup; VRM add-on enabled):
  /home/user/bin/blender -b build/round4/jk-girl-cc0.blend -t 2 --python-exit-code 1 \
    -P workbench/r-experiments/probe_face_characters.py -- \
    --vrm build/round4/jk-girl-cc0.blend --workdir build/round6/face-characters \
    --evidence-dir docs/media/evidence/face-characters --out build/round6/face-characters/face-characters.json
"""
from __future__ import annotations

import argparse
import hashlib
import heapq
import json
import math
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import probe_face_shaping as F  # noqa: E402
import probe_face_sliders as S  # noqa: E402

BROW_KEY_UNITS = {"BrowHeight": 0.004, "BrowSpacing": 0.002}
CHARACTERS = {
    "SweetOval": {**S.FACE_PRESETS["Oval"], **S.EYE_PRESETS["BigRound"], "BrowHeight": 0.4, "BrowSpacing": 0.3},
    "CoolSharp": {**S.FACE_PRESETS["SharpV"], **S.EYE_PRESETS["SharpCat"], "BrowHeight": -0.2, "BrowSpacing": -0.3},
    "GenkiRound": {**S.FACE_PRESETS["RoundYouth"], **S.EYE_PRESETS["WideDroop"], "BrowHeight": 0.7, "BrowSpacing": 0.6},
}
POSE_ROWS = [
    ("tpose", "T-pose", {}, "neutral"),
    ("turn_blink", "head turn 18° + blink 0.7", {"Face.M_F00_000_00_Fcl_EYE_Close": 0.7}, "turn"),
    ("tilt_joy", "head tilt 12° + joy 0.6", {"Face.M_F00_000_00_Fcl_ALL_Joy": 0.6}, "tilt"),
]
EXPR_KEYS = ("Face.M_F00_000_00_Fcl_ALL_Joy", "Face.M_F00_000_00_Fcl_ALL_Surprised", "Face.M_F00_000_00_Fcl_EYE_Close")


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--vrm", type=Path, default=Path("build/round4/jk-girl-cc0.blend"))
    p.add_argument("--workdir", type=Path, default=Path("build/round6/face-characters"))
    p.add_argument("--evidence-dir", type=Path, default=Path("docs/media/evidence/face-characters"))
    p.add_argument("--out", type=Path, default=Path("build/round6/face-characters/face-characters.json"))
    return p.parse_args(argv)


def key_bounds(name):
    """Slider range big enough for every authored preset AND every character value."""
    vals = [p.get(name, 0.0) for p in (*S.FACE_PRESETS.values(), *S.EYE_PRESETS.values(), *CHARACTERS.values())]
    return min(0.0, *vals), max(1.0, *vals)


def add_key(face, name, W_new, bounds):
    if name in face.data.shape_keys.key_blocks:
        raise ValueError(f"Shape key already exists: {name}")
    key = face.shape_key_add(name=name, from_mix=False)
    key.slider_min, key.slider_max = bounds
    mwi = face.matrix_world.inverted()
    for vi in range(len(W_new)):
        key.data[vi].co = mwi @ Vector(W_new[vi].tolist())
    key.value = 0.0
    return key


def brow_key_deltas(W0, eg):
    ids = np.array(eg["brow_ids"])
    deltas = {}
    for name, unit in BROW_KEY_UNITS.items():
        d = np.zeros_like(W0)
        if name == "BrowHeight":
            d[ids, 2] = unit
        else:
            d[ids, 0] = np.sign(W0[ids, 0]) * unit
        deltas[name] = d
    return deltas


def brow_metrics(W, eg):
    P = W[np.array(eg["brow_ids"])]
    L, R = P[P[:, 0] < 0], P[P[:, 0] >= 0]
    return {
        "brow_center_z_mm": round(float(P[:, 2].mean()) * 1000.0, 2),
        "brow_inner_gap_mm": round(float(R[:, 0].min() - L[:, 0].max()) * 1000.0, 2),
        "brow_span_mm": round(float(P[:, 0].max() - P[:, 0].min()) * 1000.0, 2),
        "brow_band_h_mm": round(float(P[:, 2].max() - P[:, 2].min()) * 1000.0, 2),
    }


def skin_geodesic(me, W0, skin_ids, seeds, max_d=0.05):
    """Dijkstra over the exclusive-skin edge graph; returns per-vertex distances (inf if unreachable)."""
    idx = {vi: j for j, vi in enumerate(skin_ids)}
    adj = [[] for _ in skin_ids]
    for e in me.edges:
        a, b = e.vertices
        ja, jb = idx.get(a), idx.get(b)
        if ja is None or jb is None:
            continue
        L = float(np.linalg.norm(W0[a] - W0[b]))
        adj[ja].append((jb, L)); adj[jb].append((ja, L))
    dist = np.full(len(skin_ids), np.inf)
    heap = []
    for vi in seeds:
        j = idx.get(vi)
        if j is not None:
            dist[j] = 0.0; heapq.heappush(heap, (0.0, j))
    while heap:
        d, j = heapq.heappop(heap)
        if d > dist[j] or d > max_d:
            continue
        for jb, L in adj[j]:
            nd = d + L
            if nd < dist[jb] and nd <= max_d:
                dist[jb] = nd; heapq.heappush(heap, (nd, jb))
    out = np.full(len(W0), np.inf)
    for vi, j in idx.items():
        out[vi] = dist[j]
    return out


def eye_deltas_with(W0, eg, wL, wR):
    """Eye key deltas using caller-supplied per-vertex weight fields."""
    deltas = {}
    CL, CR = eg["centers"]["left"], eg["centers"]["right"]
    for name in S.EYE_KEY_UNITS:
        d = np.zeros_like(W0)
        for w, C in ((wL, CL), (wR, CR)):
            cx, cz = C["cx"], C["cz"]; sign = -1.0 if cx < 0 else 1.0
            x, z = W0[:, 0], W0[:, 2]
            if name == "EyeWidth":
                d[:, 0] += (x - cx) * S.EYE_KEY_UNITS[name] * w
            elif name == "EyeHeight":
                d[:, 2] += (z - cz) * S.EYE_KEY_UNITS[name] * w
            elif name == "EyeSpacing":
                d[:, 0] += sign * S.EYE_KEY_UNITS[name] * w
            else:
                d[:, 2] += math.tan(math.radians(S.EYE_KEY_UNITS[name])) * (x - cx) * sign * w
        deltas[name] = d
    return deltas


def reimport(kind: str, path: Path, wanted):
    t0 = time.perf_counter()
    bpy.ops.wm.read_homefile(use_empty=True)
    if kind == "vrm":
        S.enable_vrm(); bpy.ops.import_scene.vrm(filepath=str(path))
    else:
        bpy.ops.import_scene.gltf(filepath=str(path))
    meshes = [o for o in bpy.data.objects if o.type == "MESH" and o.data.shape_keys]
    if not meshes:
        return {"kind": kind, "ok": False, "error": "no shape-key mesh", "seconds": round(time.perf_counter() - t0, 2)}
    mesh = max(meshes, key=lambda o: len(o.data.shape_keys.key_blocks))
    kb = mesh.data.shape_keys.key_blocks
    names = [k.name for k in kb]
    present = {n: n in names for n in wanted}
    nonzero = {k.name: round(k.value, 4) for k in kb if k.name != "Basis" and abs(k.value) > 1e-6}
    return {
        "kind": kind, "ok": True, "seconds": round(time.perf_counter() - t0, 2), "mesh": mesh.name,
        "shape_key_count_including_basis": len(names), "wanted_present": present,
        "all_wanted_present": all(present.values()), "nonzero_values_at_import": nonzero,
        "original_expression_sample": {n: n in names for n in EXPR_KEYS},
    }


def pose_head(arm, kind: str):
    pb = arm.pose.bones["J_Bip_C_Head"]
    pb.rotation_mode = "XYZ"
    pb.rotation_euler = {
        "neutral": (0.0, 0.0, 0.0),
        "turn": (0.0, math.radians(18.0), 0.0),
        "tilt": (0.0, 0.0, math.radians(12.0)),
    }[kind]


def main():
    a = args()
    a.workdir.mkdir(parents=True, exist_ok=True); a.evidence_dir.mkdir(parents=True, exist_ok=True)
    t_start = time.perf_counter(); timings = {}
    t0 = time.perf_counter(); bpy.ops.wm.open_mainfile(filepath=str(a.vrm)); timings["open_s"] = round(time.perf_counter() - t0, 3)

    import rig_semantics as RIG  # local module; a renamed template still resolves
    RIG.neutralise_pose([o for o in bpy.data.objects if o.type == "ARMATURE"])
    bpy.context.view_layer.update()
    rig = RIG.resolve_bpy(bpy.data.objects, need_hair=False)
    face = bpy.data.objects[rig["face"]]; arm = bpy.data.objects[rig["armature"]]
    RIG.mute_deformers(face)
    me = face.data
    W0 = S.world_verts(face)
    lm = F.face_landmarks(face)
    masks = F.build_face_masks(face, lm)
    eg = S.build_eye_groups(face, W0, lm)
    eye_z = float(lm["eye_center"][2])
    orig_keys = [k.name for k in me.shape_keys.key_blocks]
    orig_v, orig_p = len(me.vertices), len(me.polygons)
    orig_edge = hashlib.sha256(np.array([tuple(e.vertices) for e in me.edges], dtype=np.int32).tobytes()).hexdigest()
    orig_mats = [s.material.name if s.material else "" for s in face.material_slots]
    orig_imgs = sorted(i.name for i in bpy.data.images)
    skin_ids = np.array(masks["skin_ids"])
    non_skin = np.array([i for i in range(len(W0)) if i not in set(skin_ids.tolist())])
    mouth_brow = np.concatenate([eg["mouth_ids"], eg["brow_ids"]])

    # ---- keys
    fdel = S.make_face_key_deltas(face, W0, masks)
    edel_old = S.make_eye_key_deltas(W0, eg)
    # refined falloff: skin within 6 mm follows the eye rigidly (no lid-hole seam), fades to 0 at 20 mm
    from mathutils import kdtree
    def ew(ids):
        kd = kdtree.KDTree(len(ids))
        for j, vi in enumerate(ids):
            kd.insert(Vector(W0[vi].tolist()), j)
        kd.balance()
        w = np.zeros(len(W0))
        for vi in range(len(W0)):
            if vi in ids:
                w[vi] = 1.0
            elif vi in skin_set:
                w[vi] = float(1.0 - F.smoothstep(0.006, 0.020, kd.find(Vector(W0[vi].tolist()))[2]))
        return w
    skin_set = {int(i) for i in masks["skin_ids"]}
    wL2, wR2 = ew(eg["eye_left"]), ew(eg["eye_right"])
    edel = eye_deltas_with(W0, eg, wL2, wR2)
    bdel = brow_key_deltas(W0, eg)
    bounds = {n: key_bounds(n) for n in list(fdel) + list(edel) + list(bdel)}
    for name, d in {**fdel, **edel, **bdel}.items():
        add_key(face, name, W0 + d, bounds[name])
    added = list(fdel) + list(edel) + list(bdel)

    key_checks = {n: {"max_mm_at_1": round(float(np.linalg.norm(d, axis=1).max() * 1000.0), 2),
                      "mouth_mm": round(float(np.linalg.norm(d[eg["mouth_ids"]], axis=1).max() * 1000.0), 6),
                      "brow_mm": round(float(np.linalg.norm(d[eg["brow_ids"]], axis=1).max() * 1000.0), 6),
                      "non_skin_mm": round(float(np.linalg.norm(d[non_skin], axis=1).max() * 1000.0), 6) if n in fdel else 0.0}
                 for n, d in {**fdel, **edel, **bdel}.items()}

    # ---- 3 character presets
    base = {"face": F.face_metrics(W0, masks["skin_ids"], eye_z), "eye": S.eye_metrics(W0, eg), "brow": brow_metrics(W0, eg)}
    chars = {}
    native_errors = {}
    for cname, vals in CHARACTERS.items():
        d = np.zeros_like(W0)
        for kn, kv in vals.items():
            d += kv * {**fdel, **edel, **bdel}[kn]
        W = W0 + d
        _, native_err = S.check_native_preset(face, vals, W)
        native_errors[cname] = round(native_err, 6)
        dn = np.linalg.norm(d, axis=1)
        chars[cname] = {
            "values": vals,
            "moved_vertices": int((dn > 1e-7).sum()),
            "max_displacement_mm": round(float(dn.max() * 1000.0), 2),
            "mouth_max_mm": round(float(dn[eg["mouth_ids"]].max() * 1000.0), 6),
            "face": F.face_metrics(W, masks["skin_ids"], eye_z),
            "eye": S.eye_metrics(W, eg),
            "brow": brow_metrics(W, eg),
            "native_eval_error_mm": native_errors[cname],
        }

    # ---- falloff study: euclid 2-18 (previous round) vs euclid 6-20 (refined) vs skin geodesic 4-25
    seeds_l = [int(v) for v in skin_ids if eg["wL"][v] > 0.0 and eg["wL"][v] < 0.999]
    seeds_r = [int(v) for v in skin_ids if eg["wR"][v] > 0.0 and eg["wR"][v] < 0.999]
    t0 = time.perf_counter()
    gL = skin_geodesic(me, W0, list(map(int, skin_ids)), seeds_l, max_d=0.030)
    gR = skin_geodesic(me, W0, list(map(int, skin_ids)), seeds_r, max_d=0.030)
    timings["geodesic_s"] = round(time.perf_counter() - t0, 3)
    wgL = np.where(np.isfinite(gL), 1.0 - F.smoothstep(0.004, 0.025, np.where(np.isfinite(gL), gL, 1.0)), 0.0)
    wgR = np.where(np.isfinite(gR), 1.0 - F.smoothstep(0.004, 0.025, np.where(np.isfinite(gR), gR, 1.0)), 0.0)
    for vi in eg["eye_left"]:
        wgL[vi] = 1.0
    for vi in eg["eye_right"]:
        wgR[vi] = 1.0
    wgL[non_skin] = 0.0; wgR[non_skin] = 0.0
    variants = {"euclid_2_18": (eg["wL"], eg["wR"], edel_old), "euclid_6_20": (wL2, wR2, edel),
                "geodesic_4_25": (wgL, wgR, eye_deltas_with(W0, eg, wgL, wgR))}
    sk = skin_ids
    big = S.EYE_PRESETS["BigRound"]
    def biground_delta(dl):
        d = np.zeros_like(W0)
        for kn, kv in big.items():
            d += kv * dl[kn]
        return d
    ref = biground_delta(edel_old)
    base_w = variants["euclid_2_18"][0] + variants["euclid_2_18"][1]
    geo = {"seeds": {"left": len(seeds_l), "right": len(seeds_r)}, "variants": {}}
    for vname, (wa, wb, dl) in variants.items():
        wsum = wa + wb
        d = biground_delta(dl)
        geo["variants"][vname] = {
            "weight_corr_vs_2_18": round(float(np.corrcoef(wsum[sk], base_w[sk])[0, 1]), 4),
            "weight_max_abs_diff": round(float(np.abs(wsum[sk] - base_w[sk]).max()), 4),
            "skin_vertices_weight_diff_gt_0_3": int((np.abs(wsum[sk] - base_w[sk]) > 0.3).sum()),
            "biground_skin_max_disp_diff_vs_2_18_mm": round(float(np.linalg.norm(d - ref, axis=1)[sk].max() * 1000.0), 3),
            "biground_skin_mean_disp_diff_vs_2_18_mm": round(float(np.linalg.norm(d - ref, axis=1)[sk].mean() * 1000.0), 3),
            "biground_mouth_brow_max_mm": round(float(np.linalg.norm(d, axis=1)[mouth_brow].max() * 1000.0), 6),
            "max_weight_on_mouth_skin": round(float(wsum[eg["mouth_ids"]].max()), 4),
        }

    # ---- render: character presets (front / 3-4 / side / closeup)
    cam = F.setup_render(target_z=1.46, ortho=0.36)
    bpy.context.scene.cycles.samples = 6
    renders = a.workdir / "renders"; renders.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    paths = {}
    S.set_key_values(face, {}); bpy.context.view_layer.update()
    paths["Before"] = F.render_face_views(cam, renders, "char_before", 1.46, 0.36)
    paths["Before"]["closeup"] = S.render_closeup(cam, renders / "char_before_closeup.png")
    for cname, vals in CHARACTERS.items():
        S.set_key_values(face, vals); bpy.context.view_layer.update()
        paths[cname] = F.render_face_views(cam, renders, f"char_{cname}", 1.46, 0.36)
        paths[cname]["closeup"] = S.render_closeup(cam, renders / f"char_{cname}_closeup.png")
    sheet_a = a.evidence_dir / "character-presets.png"
    F.compose_face_sheet([(k, paths[k]) for k in ("Before", "SweetOval", "CoolSharp", "GenkiRound")],
                         [("front", "front"), ("three_quarter", "3/4"), ("side", "side"), ("closeup", "eye closeup")], sheet_a)

    # ---- render: characters x animation poses (head turn/tilt + blink/joy)
    anim = {}
    for cname in ("Before", "SweetOval", "CoolSharp", "GenkiRound"):
        anim[cname] = {}
        for rid, rlabel, evals, pose in POSE_ROWS:
            vals = dict(CHARACTERS.get(cname, {}))
            for n in EXPR_KEYS:
                vals[n] = 0.0
            vals.update(evals)
            S.set_key_values(face, vals); pose_head(arm, pose)
            bpy.context.view_layer.update()
            anim[cname][rid] = S.render_single_front(cam, renders / f"anim_{cname}_{rid}.png")
    sheet_b = a.evidence_dir / "character-animation.png"
    F.compose_face_sheet([(k, anim[k]) for k in ("Before", "SweetOval", "CoolSharp", "GenkiRound")],
                         [(rid, rlabel) for rid, rlabel, _, _ in POSE_ROWS], sheet_b)
    timings["render_s"] = round(time.perf_counter() - t0, 3)

    pose_head(arm, "neutral")
    S.set_key_values(face, {})
    bpy.context.view_layer.update()

    final_keys = [k.name for k in me.shape_keys.key_blocks]
    invariants = {
        "orig_shape_key_count_including_basis": len(orig_keys),
        "new_shape_key_count_including_basis": len(final_keys),
        "added_keys": added,
        "orig_keys_preserved": all(n in final_keys for n in orig_keys),
        "new_keys_have_vertex_data": {n: bool(np.abs(np.array([tuple(me.shape_keys.key_blocks[n].data[i].co) for i in range(0, len(me.vertices), 97)]) - np.array([tuple(me.vertices[i].co) for i in range(0, len(me.vertices), 97)])).max() > 0) for n in added},
        "face_keys_non_skin_max_displacement_mm": round(float(max(np.linalg.norm(d[non_skin], axis=1).max() for d in fdel.values()) * 1000.0), 6),
        "eye_keys_mouth_brow_max_displacement_mm": round(float(max(np.linalg.norm(d[mouth_brow], axis=1).max() for d in edel.values()) * 1000.0), 6),
        "brow_keys_eye_mouth_max_displacement_mm": round(float(max(np.linalg.norm(d[np.concatenate([eg["mouth_ids"], eg["eye_ids"]])], axis=1).max() for d in bdel.values()) * 1000.0), 6),
        "materials_unchanged": [s.material.name if s.material else "" for s in face.material_slots] == orig_mats,
        "images_unchanged": sorted(i.name for i in bpy.data.images) == orig_imgs,
        "topology_unchanged": (len(me.vertices) == orig_v and len(me.polygons) == orig_p
                               and hashlib.sha256(np.array([tuple(e.vertices) for e in me.edges], dtype=np.int32).tobytes()).hexdigest() == orig_edge),
        "exclusive_skin_vertices": int(len(skin_ids)),
        "eye_component_vertices": int(len(eg["eye_ids"])),
        "brow_vertices": int(len(eg["brow_ids"])), "mouth_vertices": int(len(eg["mouth_ids"])),
        "armature_bones": len(arm.data.bones),
        "slider_bounds": {k: [round(v[0], 3), round(v[1], 3)] for k, v in bounds.items()},
        "character_values_within_slider_bounds": all(
            bounds[k][0] - 1e-9 <= v <= bounds[k][1] + 1e-9
            for vals in CHARACTERS.values() for k, v in vals.items()),
        "native_preset_max_error_mm": round(max(native_errors.values()), 6),
        "all_new_key_values_zero_at_save": all(abs(k.value) < 1e-9 for k in me.shape_keys.key_blocks if k.name != "Basis"),
    }

    # ---- export + reimport
    blend = a.workdir / "face-characters.blend"; glb = a.workdir / "face-characters.glb"; vrm = a.workdir / "face-characters.vrm"
    t0 = time.perf_counter(); bpy.ops.wm.save_as_mainfile(filepath=str(blend)); timings["save_blend_s"] = round(time.perf_counter() - t0, 3)
    t0 = time.perf_counter(); bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB"); timings["export_glb_s"] = round(time.perf_counter() - t0, 3)
    vrm_ok, vrm_err = False, None
    try:
        t0 = time.perf_counter(); bpy.ops.export_scene.vrm(filepath=str(vrm)); timings["export_vrm_s"] = round(time.perf_counter() - t0, 3)
        vrm_ok = vrm.exists() and vrm.stat().st_size > 100000
    except Exception as exc:  # noqa: BLE001
        vrm_err = f"{type(exc).__name__}: {exc}"
    re_imp = {"glb": reimport("glb", glb, added)}
    re_imp["vrm"] = reimport("vrm", vrm, added) if vrm_ok else {"ok": False, "error": vrm_err}

    outputs = {p.name: {"bytes": p.stat().st_size, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
               for p in (blend, glb, vrm) if p.exists()}
    timings["total_s"] = round(time.perf_counter() - t_start, 3)
    doc = {
        "schema": "face-characters/v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "route": "L2-L3-face-characters-from-sliders",
        "source": {"blend": str(a.vrm), "sha256": hashlib.sha256(a.vrm.read_bytes()).hexdigest()},
        "characters": chars,
        "base": base,
        "key_checks": key_checks,
        "brow_key_units": BROW_KEY_UNITS,
        "euclidean_vs_geodesic": geo,
        "invariants": invariants,
        "reimport": re_imp,
        "contact_sheets": {"characters": str(sheet_a), "animation": str(sheet_b)},
        "outputs": outputs,
        "timings_s": timings,
        "tool": {"blender": bpy.app.version_string, "vrm_addon": "4.10.7", "api_cost_usd": 0.0, "man_interventions": 0},
        "limitations": [
            "Character presets are key-value combinations of 13 native shape keys, not separate baked meshes; eyeball rotation (EyeLook) is untouched.",
            "Eye/brow falloff is distance based; brows translate as rigid cards (no skin-follow), which is standard for anime brow cards but visible at large BrowHeight.",
            "Animation proof is 3 static frames per character (head turn/tilt + blink/joy), not a full VRM animation clip or runtime expression binding test.",
            "EyeWhite/Eyeline are flat cards: eye width beyond ~+0.8 units exposes the white card's straight inner edge as a small white wedge in the eye closeup. Fixing it needs eyeline/white geometry edits, not slider tuning.",
            "No nose/lip sliders; face silhouette still uses the original template proportions.",
        ],
    }
    a.out.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print("FACE_CHARACTERS_OK", json.dumps({
        "characters": {k: {"max_mm": v["max_displacement_mm"], "jaw": v["face"]["jaw_width_mm"], "height": v["face"]["face_height_eye_to_chin_mm"],
                           "eye_w": v["eye"]["left_eye_bbox_w_mm"], "eye_h": v["eye"]["left_eye_bbox_h_mm"],
                           "inner_gap": v["eye"]["inner_gap_mm"], "brow_z": v["brow"]["brow_center_z_mm"]} for k, v in chars.items()},
        "geo": geo, "invariants": invariants,
        "reimport": {k: {kk: v.get(kk) for kk in ("ok", "shape_key_count_including_basis", "all_wanted_present", "seconds")} for k, v in re_imp.items()},
        "timings": timings,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
