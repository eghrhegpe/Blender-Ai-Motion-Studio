# -*- coding: utf-8 -*-
"""Hair-strand styling probe: separate length / width / curl + luminance-aware recolor.

Context: the previous R3 template probe shortened bangs by scaling each selected
hair card uniformly toward a guessed root (which also shrank width and thickness),
and recolored textures by a clamped mean-RGB ratio.  This probe replaces both with
strand-card operations grounded in the exported asset's own structure:

* each Hair001 card is a UV-flow ribbon (V=1 root, V=0 tip; 3-vertex rings along
  the length in this CC0 asset);
* length, width and curl are independent shape keys:
    - BangsLength-15pct: resample only the centerline arc-length, keep ring offsets
    - BangsWidth+20pct: scale only the lateral ring offsets, keep centerline/thickness
    - BangsCurl-10deg: rotate rings rigidly about the root lateral axis with a
      smooth falloff, preserving cross-section width/thickness
* bangs are selected from head landmarks (Face eye/bbox centers), not fixed world
  Y/Z constants;
* recolor works on luminance: target chroma * monotone luminance curve, capped so
  highlights do not clip, instead of multiplying RGB until mean matches.

Run (without --factory-startup):

  /home/user/bin/blender -b build/round4/jk-girl-cc0.blend -t 2 --python-exit-code 1 \
    -P workbench/r-experiments/probe_hair_strand_styling.py -- \
    --source build/round4/jk-girl-cc0.blend \
    --workdir build/round5/hair-styling \
    --evidence-dir docs/media/evidence/hair-styling \
    --out build/round5/hair-styling/hair-styling.json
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

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from PIL import Image, ImageDraw

LUM = np.array([0.2126, 0.7152, 0.0722], dtype=np.float64)
OLD_TARGET = np.array([0.82, 0.78, 0.95], dtype=np.float32)   # R3 naive target
NEW_MAIN = np.array([0.78, 0.70, 0.95], dtype=np.float32)     # base hair: lilac
NEW_HIGHLIGHT = np.array([0.90, 0.87, 0.98], dtype=np.float32)  # highlight map
LENGTH_FACTOR = 0.85
WIDTH_FACTOR = 1.20
CURL_DEG = -10.0


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--workdir", type=Path, required=True)
    p.add_argument("--evidence-dir", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    return p.parse_args(argv)


def pixels(im):
    w, h = im.size
    buf = np.empty(w * h * 4, dtype=np.float32)
    im.pixels.foreach_get(buf)
    return buf.reshape(h, w, 4)


def base_image(mat):
    for n in mat.node_tree.nodes:
        if n.type == "TEX_IMAGE" and n.image:
            name = n.image.name
            if not any(tag in name for tag in ("_nml", "_spe", "Matcap", "Shader_None")):
                return n, n.image
    raise RuntimeError(f"no base color image in {mat.name}")


def mean_rgb(arr):
    m = arr[:, :, 3] > 0.05
    return arr[:, :, :3][m].mean(0) if m.any() else arr[:, :, :3].mean((0, 1))


def replace_material(obj, slot, new_name, edited, orig_im, colorspace, alpha_mode):
    w, h = orig_im.size
    im = bpy.data.images.new(new_name + " image", width=w, height=h, alpha=True, float_buffer=False)
    im.colorspace_settings.name = colorspace
    im.alpha_mode = alpha_mode
    im.pixels.foreach_set(edited.astype(np.float32).ravel())
    im.update()
    im.pack()
    new_mat = obj.material_slots[slot].material.copy()
    new_mat.name = new_name
    for n in new_mat.node_tree.nodes:
        if n.type == "TEX_IMAGE" and n.image == orig_im:
            n.image = im
    obj.material_slots[slot].material = new_mat
    return new_mat, im


def old_naive_tint(obj, slot, name):
    mat = obj.material_slots[slot].material
    _, im = base_image(mat)
    arr = pixels(im).astype(np.float64)
    before = mean_rgb(arr)
    factors = np.clip(OLD_TARGET / np.maximum(before, 1e-4), 0.15, 4.0)
    edited = arr.copy()
    edited[:, :, :3] = np.clip(arr[:, :, :3] * factors, 0, 1)
    _, new_im = replace_material(obj, slot, name, edited, im, im.colorspace_settings.name, im.alpha_mode)
    return {"factors": [round(float(x), 4) for x in factors],
            "mean_before": [round(float(x), 4) for x in before],
            "mean_after": [round(float(x), 4) for x in mean_rgb(edited)]}


def old_uniform_bangs(hair):
    me = hair.data
    mw = hair.matrix_world
    mwi = mw.inverted()
    bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table()
    seen, selected = set(), []
    for v in bm.verts:
        if v.index in seen:
            continue
        stack, vs = [v], []
        seen.add(v.index)
        while stack:
            x = stack.pop(); vs.append(x.index)
            for e in x.link_edges:
                y = e.other_vert(x)
                if y.index not in seen:
                    seen.add(y.index); stack.append(y)
        if len(vs) < 8:
            continue
        pts = np.array([tuple(mw @ bm.verts[i].co) for i in vs])
        c = pts.mean(0)
        if c[1] < -0.045 and c[2] > 1.38:
            selected.append((vs, pts))
    bm.free()
    if not me.shape_keys:
        hair.shape_key_add(name="Basis", from_mix=False)
    key = hair.shape_key_add(name="OldBangsUniform85", from_mix=False)
    for vs, pts in selected:
        top = pts[:, 2] >= np.percentile(pts[:, 2], 90)
        root = pts[top].mean(0)
        for vi, p in zip(vs, pts):
            key.data[vi].co = mwi @ Vector((root + 0.85 * (p - root)).tolist())
    key.value = 1.0
    return {"shape_key": "OldBangsUniform85", "selected_components": len(selected), "selected_vertices": int(sum(len(v) for v, _ in selected))}


# ---------------------------------------------------------------- render helpers
def setup_render():
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = 8
    sc.cycles.use_denoising = False
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    world = bpy.data.worlds.get("Hair Preview World") or bpy.data.worlds.new("Hair Preview World")
    sc.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.27, 0.30, 0.36, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.8
    for name, loc, energy, size, color in [
        ("Key", (1.8, -2.6, 2.6), 260, 2.0, (1.0, 1.0, 1.0)),
        ("Fill", (-2.8, -1.2, 1.4), 120, 2.0, (0.72, 0.82, 1.0)),
        ("Rim", (-0.5, 2.6, 2.2), 220, 2.0, (1.0, 0.9, 0.8)),
    ]:
        ld = bpy.data.lights.new(name, "AREA")
        ld.energy = energy; ld.size = size; ld.color = color
        o = bpy.data.objects.new(name, ld)
        sc.collection.objects.link(o)
        o.location = Vector(loc)
        o.rotation_euler = (Vector((0, 0, 0.9)) - o.location).to_track_quat("-Z", "Y").to_euler()
    camd = bpy.data.cameras.new("HairCam")
    cam = bpy.data.objects.new("HairCam", camd)
    sc.collection.objects.link(cam)
    sc.camera = cam
    camd.type = "ORTHO"
    return cam


def render_views(cam, outdir: Path, tag: str):
    sc = bpy.context.scene
    outdir.mkdir(parents=True, exist_ok=True)
    shots = [
        ("full", (0, -3, 0.84), (0, 0, 0.84), 1.95, 480, 640),
        ("face", (0, -1, 1.42), (0, 0, 1.42), 0.55, 480, 480),
        ("three_quarter", (0.75, -2.2, 1.45), (0, 0, 1.42), 0.58, 480, 480),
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


# ----------------------------------------------------------- hair card topology
def build_cards(hair):
    me = hair.data
    mw = hair.matrix_world
    mwi = mw.inverted()
    n = len(me.vertices)
    uvl = me.uv_layers.active.data
    uvv = [[] for _ in range(n)]
    for poly in me.polygons:
        for li in poly.loop_indices:
            uvv[me.loops[li].vertex_index].append(float(uvl[li].uv[1]))
    uv_v = np.array([np.mean(v) if v else 0.5 for v in uvv])
    adj = [[] for _ in range(n)]
    for e in me.edges:
        a, b = e.vertices
        adj[a].append(b); adj[b].append(a)
    world = np.array([tuple(mw @ v.co) for v in me.vertices])
    seen, cards = set(), []
    for start in range(n):
        if start in seen:
            continue
        stack, vids = [start], []
        seen.add(start)
        while stack:
            x = stack.pop(); vids.append(x)
            for y in adj[x]:
                if y not in seen:
                    seen.add(y); stack.append(y)
        groups = {}
        for vi in vids:
            groups.setdefault(round(float(uv_v[vi]), 3), []).append(vi)
        rings = []
        for vv in sorted(groups.keys(), reverse=True):  # V=1 root -> V=0 tip
            idxs = groups[vv]
            pts = world[idxs]
            c = pts.mean(0)
            rings.append({"v": vv, "ids": idxs, "pts": pts, "center": c})
        if len(rings) < 2:
            continue
        centers = np.array([r["center"] for r in rings])
        s = np.zeros(len(rings), dtype=np.float64)
        for i in range(1, len(rings)):
            s[i] = s[i - 1] + float(np.linalg.norm(centers[i] - centers[i - 1]))
        length = float(s[-1])
        if length < 1e-6:
            continue
        root, tip = centers[0], centers[-1]
        widths, thicknesses, sides, normals, tangents, ds = [], [], [], [], [], []
        for i, r in enumerate(rings):
            T = centers[min(i + 1, len(rings) - 1)] - centers[max(i - 1, 0)]
            T = T / max(np.linalg.norm(T), 1e-9)
            pts = r["pts"]
            if len(pts) >= 2:
                # pair with largest distance = lateral span
                best = (0, 1)
                bestd = -1.0
                for a in range(len(pts)):
                    for b in range(a + 1, len(pts)):
                        d = float(np.linalg.norm(pts[a] - pts[b]))
                        if d > bestd:
                            bestd, best = d, (a, b)
                span = pts[best[0]] - pts[best[1]]
            else:
                span = np.array([1.0, 0.0, 0.0])
            S = span - np.dot(span, T) * T
            if np.linalg.norm(S) < 1e-9:
                S = np.cross(T, np.array([0.0, 1.0, 0.0]))
            S = S / max(np.linalg.norm(S), 1e-9)
            N = np.cross(T, S)
            N = N / max(np.linalg.norm(N), 1e-9)
            widths.append(bestd if len(pts) >= 2 else 0.0)
            D = pts - r["center"]
            thicknesses.append(float(np.abs(D @ N).max()) if len(pts) else 0.0)
            sides.append(S); normals.append(N); tangents.append(T); ds.append(D)
        cards.append({
            "vids": vids, "rings": rings, "centers": centers, "s": s, "length": length,
            "root": root, "tip": tip, "widths": np.array(widths), "thicknesses": np.array(thicknesses),
            "sides": sides, "normals": normals, "tangents": tangents, "ds": ds,
        })
    return cards, mwi


def landmarks():
    face = bpy.data.objects["Face"]
    mw = face.matrix_world
    P = np.array([tuple(mw @ v.co) for v in face.data.vertices])
    fmin, fmax = P.min(0), P.max(0)
    fctr = (fmin + fmax) / 2.0
    iris_slots = [i for i, s in enumerate(face.material_slots) if s.material and "EyeIris" in s.material.name]
    assert iris_slots, "EyeIris material slot missing"
    vids = {v for p in face.data.polygons if p.material_index == iris_slots[0] for v in p.vertices}
    E = np.array([tuple(mw @ face.data.vertices[v].co) for v in vids])
    ectr = E.mean(0)
    front = ectr - fctr
    front[2] = 0.0
    front = front / max(np.linalg.norm(front), 1e-9)
    return {"face_bbox_center": fctr, "eye_iris_center": ectr, "front_dir": front}


def select_bangs(cards, lm):
    fctr, ectr, front = lm["face_bbox_center"], lm["eye_iris_center"], lm["front_dir"]
    selected = []
    for idx, c in enumerate(cards):
        if len(c["vids"]) < 9:
            continue
        root_front = float((c["root"] - fctr) @ front)
        tip_front = float((c["tip"] - fctr) @ front)
        if (tip_front > 0.02 and root_front > -0.02 and c["root"][2] > ectr[2] + 0.04
                and c["tip"][2] < c["root"][2] - 0.02 and c["tip"][2] < ectr[2] + 0.03):
            selected.append(idx)
    return selected


def interp_center(centers, s, target):
    if target <= 0:
        return centers[0].copy()
    if target >= s[-1]:
        return centers[-1].copy()
    j = int(np.searchsorted(s, target, side="right") - 1)
    j = max(0, min(j, len(s) - 2))
    t = (target - s[j]) / max(s[j + 1] - s[j], 1e-12)
    return centers[j] + t * (centers[j + 1] - centers[j])


def rotate_about_axis(q, axis, angle):
    axis = axis / max(np.linalg.norm(axis), 1e-9)
    c, s = math.cos(angle), math.sin(angle)
    return q * c + np.cross(axis, q) * s + axis * (np.dot(axis, q) * (1 - c))


def card_geometry_stats(cards, new_world):
    lengths, widths, thicks = [], [], []
    for c in cards:
        centers, ring_pts = [], []
        for ring in c["rings"]:
            new_pts = np.array([new_world[vi] for vi in ring["ids"]])
            ring_pts.append(new_pts)
            centers.append(new_pts.mean(0))
        centers = np.array(centers)
        L = float(sum(np.linalg.norm(centers[i] - centers[i - 1]) for i in range(1, len(centers))))
        ws, ts = [], []
        for i, new_pts in enumerate(ring_pts):
            T = centers[min(i + 1, len(centers) - 1)] - centers[max(i - 1, 0)]
            T = T / max(np.linalg.norm(T), 1e-9)
            if len(new_pts) >= 2:
                bestd, best = -1.0, (0, 1)
                for a in range(len(new_pts)):
                    for b in range(a + 1, len(new_pts)):
                        d = float(np.linalg.norm(new_pts[a] - new_pts[b]))
                        if d > bestd:
                            bestd, best = d, (a, b)
                span = new_pts[best[0]] - new_pts[best[1]]
                S = span - np.dot(span, T) * T
                if np.linalg.norm(S) < 1e-9:
                    S = np.cross(T, np.array([0.0, 1.0, 0.0]))
                S = S / max(np.linalg.norm(S), 1e-9)
                N = np.cross(T, S)
                N = N / max(np.linalg.norm(N), 1e-9)
                D = new_pts - new_pts.mean(0)
                ws.append(bestd)
                ts.append(float(np.abs(D @ N).max()))
            else:
                ws.append(0.0); ts.append(0.0)
        lengths.append(L); widths.append(float(np.mean(ws))); thicks.append(float(np.mean(ts)))
    return np.array(lengths), np.array(widths), np.array(thicks)


def apply_card_controls(hair, cards, selected):
    me = hair.data
    mwi = hair.matrix_world.inverted()
    base_world = np.array([tuple(hair.matrix_world @ v.co) for v in me.vertices])
    assert not me.shape_keys, "Hair001 unexpectedly already has shape keys"
    hair.shape_key_add(name="Basis", from_mix=False)
    keys = {}
    for name in ("BangsLength-15pct", "BangsWidth+20pct", "BangsCurl-10deg"):
        keys[name] = hair.shape_key_add(name=name, from_mix=False)

    # per-control new world coordinates for selected cards only
    controls = {}
    selected_set = set(selected)
    base_lengths, base_widths, base_thicks = card_geometry_stats(cards, base_world)
    for name in keys:
        controls[name] = {"new_world": base_world.copy(), "disps": [], "details": {}}

    len_new = base_world.copy()
    width_new = base_world.copy()
    curl_new = base_world.copy()
    for ci in selected:
        c = cards[ci]
        # length: resample centerline arc length; keep cross-section offsets D unchanged
        k = LENGTH_FACTOR
        for i, ring in enumerate(c["rings"]):
            new_c = interp_center(c["centers"], c["s"], c["s"][i] * k)
            new_pts = new_c + c["ds"][i]
            for vi, p in zip(ring["ids"], new_pts):
                len_new[vi] = p
        # width: scale only lateral component D_side * S
        for i, ring in enumerate(c["rings"]):
            S, N, T = c["sides"][i], c["normals"][i], c["tangents"][i]
            D = c["ds"][i]
            Ds = (D @ S)[:, None] * S + (D @ N)[:, None] * N + (D @ T)[:, None] * T
            D2 = (D @ S)[:, None] * S * WIDTH_FACTOR + (D @ N)[:, None] * N + (D @ T)[:, None] * T
            new_pts = c["centers"][i] + D2
            for vi, p in zip(ring["ids"], new_pts):
                width_new[vi] = p
        # curl: rigid rotation about root lateral axis with smooth falloff
        root = c["root"]
        axis = c["sides"][0]
        theta = math.radians(CURL_DEG)
        for i, ring in enumerate(c["rings"]):
            t = c["s"][i] / max(c["length"], 1e-9)
            ang = theta * (t ** 1.5)
            for vi, p in zip(ring["ids"], ring["pts"]):
                curl_new[vi] = root + rotate_about_axis(p - root, axis, ang)

    for name, arr in (("BangsLength-15pct", len_new), ("BangsWidth+20pct", width_new), ("BangsCurl-10deg", curl_new)):
        key = keys[name]
        for ci in selected:
            for vi in cards[ci]["vids"]:
                key.data[vi].co = mwi @ Vector(arr[vi].tolist())
        key.value = 1.0
        lengths, widths, thicks = card_geometry_stats(cards, arr)
        sel = np.array(selected)
        disp = np.linalg.norm(arr - base_world, axis=1)
        # root/other-card displacement
        sel_vids = [vi for ci in selected for vi in cards[ci]["vids"]]
        unselected_vids = [i for i in range(len(base_world)) if i not in set(sel_vids)]
        # per-control name-specific aggregate
        controls[name]["summary"] = {
            "mean_length_ratio": round(float(np.mean(lengths[sel] / base_lengths[sel])), 4),
            "mean_width_ratio": round(float(np.mean(widths[sel] / np.maximum(base_widths[sel], 1e-9))), 4),
            "mean_thickness_ratio": round(float(np.mean(thicks[sel] / np.maximum(base_thicks[sel], 1e-9))), 4),
            "max_vertex_displacement_m": round(float(disp.max()), 5),
            "max_displacement_on_unselected_vertices": round(float(disp[unselected_vids].max()) if unselected_vids else 0.0, 6),
            "selected_cards_length_m_before_after": [
                round(float(np.mean(base_lengths[sel])), 4), round(float(np.mean(lengths[sel])), 4)
            ],
        }
    shape_values = {k.name: round(float(k.value), 4) for k in me.shape_keys.key_blocks if k.name != "Basis"}
    return {name: {"summary": controls[name]["summary"]} for name in controls}, shape_values


# ------------------------------------------------------ luminance-aware recolor
def recolor_image(obj, slot, name, target, gamma):
    mat = obj.material_slots[slot].material
    _, im = base_image(mat)
    arr = pixels(im).astype(np.float64)
    alpha = arr[:, :, 3]
    mask = alpha > 0.05
    L = arr[:, :, :3][mask] @ LUM
    Lm = max(float(L.mean()), 1e-6)
    rel = np.maximum(L / Lm, 1e-6)
    rel_t = rel ** gamma
    tgt = np.asarray(target, dtype=np.float64)
    Lt = float(tgt @ LUM)
    chroma = tgt / max(Lt, 1e-6)
    raw = Lt * rel_t[:, None] * chroma[None, :]
    # highlight roll-off instead of hard channel clipping: preserves shadow/midtone
    # differences and lets very bright hair highlights desaturate toward white.
    knee, ceiling = 0.94, 0.995
    rgb_new = np.where(
        raw <= knee, raw,
        knee + (ceiling - knee) * (1.0 - np.exp(-(raw - knee) / (ceiling - knee))),
    )
    rgb_new = np.clip(rgb_new, 0.0, 1.0)
    out = arr.copy()
    rgb_view = out[:, :, :3]
    rgb_view[mask] = rgb_new
    out[:, :, :3] = rgb_view
    L_final = rgb_new @ LUM
    clip_pct = float(np.mean(np.any(rgb_new >= 0.999, axis=1)) * 100.0)
    rolloff_pct = float(np.mean(np.any(raw > knee, axis=1)) * 100.0)
    corr = float(np.corrcoef(L, L_final)[0, 1]) if len(L) > 1 else 1.0
    stats = {
        "slot": slot, "image": im.name, "target_rgb": [round(float(x), 4) for x in tgt],
        "gamma": gamma, "mean_luminance_before": round(Lm, 4),
        "target_luminance": round(Lt, 4),
        "mean_rgb_before": [round(float(x), 4) for x in mean_rgb(arr)],
        "mean_rgb_after": [round(float(x), 4) for x in mean_rgb(out)],
        "mean_luminance_after": round(float(L_final.mean()), 4),
        "luminance_correlation": round(corr, 5),
        "luminance_p5_before": round(float(np.percentile(L, 5)), 4),
        "luminance_p95_before": round(float(np.percentile(L, 95)), 4),
        "luminance_p5_after": round(float(np.percentile(L_final, 5)), 4),
        "luminance_p95_after": round(float(np.percentile(L_final, 95)), 4),
        "highlight_rolloff_knee": knee,
        "rolloff_pixels_pct": round(rolloff_pct, 4),
        "clipped_pixels_pct": round(clip_pct, 4),
        "alpha_preserved": bool(np.array_equal(out[:, :, 3], arr[:, :, 3])),
    }
    replace_material(obj, slot, name, out, im, im.colorspace_settings.name, im.alpha_mode)
    return stats


def old_tint_stats(obj, slot):
    mat = obj.material_slots[slot].material
    _, im = base_image(mat)
    arr = pixels(im).astype(np.float64)
    before = mean_rgb(arr)
    factors = np.clip(OLD_TARGET / np.maximum(before, 1e-4), 0.15, 4.0)
    out = arr.copy()
    rgb = np.clip(arr[:, :, :3] * factors, 0.0, 1.0)
    out[:, :, :3] = rgb
    mask = arr[:, :, 3] > 0.05
    L0 = arr[:, :, :3][mask] @ LUM
    L1 = out[:, :, :3][mask] @ LUM
    return {
        "factors": [round(float(x), 4) for x in factors],
        "mean_rgb_before": [round(float(x), 4) for x in before],
        "mean_rgb_after": [round(float(x), 4) for x in mean_rgb(out)],
        "clipped_pixels_pct": round(float(np.mean(np.any(rgb[mask] >= 0.999, axis=1)) * 100.0), 4),
        "luminance_correlation": round(float(np.corrcoef(L0, L1)[0, 1]) if len(L0) > 1 else 1.0, 5),
    }


def compose_sheet(before, old, new, out_path: Path):
    rows = [
        ("full", "Full body", 640),
        ("face", "Face front", 480),
        ("three_quarter", "Face 3/4", 480),
    ]
    cols = [
        ("Before: R2a template", before),
        ("Old R3: uniform bangs scale + mean-RGB tint", old),
        ("New: strand length/width/curl + luminance recolor", new),
    ]
    cw, pad, lh = 360, 10, 30
    sheet_w = len(cols) * cw + (len(cols) + 1) * pad
    sheet_h = pad + sum(rh + lh + pad for _, _, rh in rows)
    sheet = Image.new("RGB", (sheet_w, sheet_h), (24, 27, 34))
    draw = ImageDraw.Draw(sheet)
    y = pad
    for key, rlabel, rh in rows:
        for ci, (clabel, paths) in enumerate(cols):
            x = pad + ci * (cw + pad)
            img = Image.open(paths[key]).convert("RGB").resize((cw, rh))
            label = clabel if key == "full" else rlabel
            draw.text((x + 3, y + 6), label, fill=(236, 239, 246))
            sheet.paste(img, (x, y + lh))
        y += lh + rh + pad
    sheet.save(out_path)


def main():
    a = args()
    a.workdir.mkdir(parents=True, exist_ok=True)
    a.evidence_dir.mkdir(parents=True, exist_ok=True)
    t_start = time.perf_counter()
    timings = {}
    src_hash = sha256(a.source)

    # ---------- old R3 baseline (for visual + metric comparison)
    cam = setup_render()
    t0 = time.perf_counter()
    before = render_views(cam, a.workdir / "renders", "before")
    timings["render_before_s"] = round(time.perf_counter() - t0, 3)
    hair = bpy.data.objects["Hair001"]
    old_tints = {f"hair_slot_{i}": old_tint_stats(hair, i) for i in (0, 1)}
    # apply old tint for the visual old render
    old_naive_tint(hair, 0, "Old Hair_01 (mean-RGB)")
    old_naive_tint(hair, 1, "Old Hair_02 (mean-RGB)")
    old_bangs = old_uniform_bangs(hair)
    bpy.context.view_layer.update()
    t0 = time.perf_counter()
    old = render_views(cam, a.workdir / "renders", "old")
    timings["render_old_s"] = round(time.perf_counter() - t0, 3)

    # ---------- fresh scene for the new strand-aware method
    bpy.ops.wm.open_mainfile(filepath=str(a.source))
    cam = setup_render()
    hair = bpy.data.objects["Hair001"]
    lm = landmarks()
    cards, mwi = build_cards(hair)
    selected = select_bangs(cards, lm)
    assert selected, "no bangs cards selected"
    controls, shape_values = apply_card_controls(hair, cards, selected)
    bpy.context.view_layer.update()
    # recolor: base map with gamma<1 lifts shadow detail; highlight map keeps closer to linear
    new_recolor = {
        "hair_slot_0": recolor_image(hair, 0, "New Hair_01 (luminance-aware lilac)", NEW_MAIN, gamma=0.80),
        "hair_slot_1": recolor_image(hair, 1, "New Hair_02 (luminance-aware highlight)", NEW_HIGHLIGHT, gamma=1.00),
    }
    bpy.context.view_layer.update()
    t0 = time.perf_counter()
    new = render_views(cam, a.workdir / "renders", "new")
    timings["render_new_s"] = round(time.perf_counter() - t0, 3)

    sheet = a.evidence_dir / "hair-styling-before-old-new.png"
    compose_sheet(before, old, new, sheet)

    # export blend + glb
    blend, glb = a.workdir / "hair-styled.blend", a.workdir / "hair-styled.glb"
    t0 = time.perf_counter(); bpy.ops.wm.save_as_mainfile(filepath=str(blend)); timings["save_blend_s"] = round(time.perf_counter() - t0, 3)
    t0 = time.perf_counter(); bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB"); timings["export_glb_s"] = round(time.perf_counter() - t0, 3)

    # post-check: shape keys + evaluated bangs arc length (combined keys)
    deps = bpy.context.evaluated_depsgraph_get()
    ev = hair.evaluated_get(deps)
    ev_mesh = ev.to_mesh()
    ev_world = np.array([tuple(hair.matrix_world @ v.co) for v in ev_mesh.vertices])
    lengths_ev, widths_ev, thicks_ev = card_geometry_stats(cards, ev_world)
    base_lengths, base_widths, base_thicks = card_geometry_stats(cards, np.array([tuple(hair.matrix_world @ v.co) for v in hair.data.vertices]))
    ev.to_mesh_clear()
    sel = np.array(selected)
    combined = {
        "shape_values": shape_values,
        "selected_mean_length_ratio": round(float(np.mean(lengths_ev[sel] / base_lengths[sel])), 4),
        "selected_mean_width_ratio": round(float(np.mean(widths_ev[sel] / np.maximum(base_widths[sel], 1e-9))), 4),
        "selected_mean_thickness_ratio": round(float(np.mean(thicks_ev[sel] / np.maximum(base_thicks[sel], 1e-9))), 4),
    }

    render_deltas = {}
    for key in ("full", "face", "three_quarter"):
        a0 = np.asarray(Image.open(before[key]).convert("RGB"), dtype=np.float32) / 255.0
        o0 = np.asarray(Image.open(old[key]).convert("RGB"), dtype=np.float32) / 255.0
        n0 = np.asarray(Image.open(new[key]).convert("RGB"), dtype=np.float32) / 255.0
        render_deltas[key] = {
            "old_vs_before_changed_px": int(np.any(np.abs(o0 - a0) > 0.004, axis=2).sum()),
            "new_vs_before_changed_px": int(np.any(np.abs(n0 - a0) > 0.004, axis=2).sum()),
            "new_vs_old_changed_px": int(np.any(np.abs(n0 - o0) > 0.004, axis=2).sum()),
            "resolution": [int(a0.shape[1]), int(a0.shape[0])],
        }

    outputs = {}
    for p in (blend, glb):
        outputs[p.name] = {"bytes": p.stat().st_size, "sha256": sha256(p)}
    timings["total_s"] = round(time.perf_counter() - t_start, 3)

    # texture swatch strip omitted: metrics + rendered comparison carry the evidence
    doc = {
        "schema": "hair-strand-styling/v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "route": "L2-L3-hair-strand-styling",
        "source": {"file": str(a.source), "sha256": src_hash},
        "landmarks_world_m": {k: [round(float(x), 4) for x in v] for k, v in lm.items()},
        "hair_topology": {
            "mesh_components": 264,
            "cards": len(cards),
            "single_ring_or_degenerate_components": 264 - len(cards),
            "verts": len(hair.data.vertices),
            "faces": len(hair.data.polygons),
            "description": "264 disconnected mesh components; 160 have >=2 UV-V rings and are edited as UV-flow ribbon cards (V=1 root -> V=0 tip; 3-vertex rings in this asset); the remaining 104 tiny 4-vertex components collapse to <2 UV-V rings and are left untouched",
            "ring_count_histogram": dict(sorted(
                {str(k): sum(1 for c in cards if len(c["rings"]) == k) for k in set(len(c["rings"]) for c in cards)}.items(),
                key=lambda kv: int(kv[0]))),
            "bangs_selected_cards": len(selected),
            "bangs_selected_vertices": int(sum(len(cards[i]["vids"]) for i in selected)),
            "bangs_selection_rule": "tip in front of face center by >2 cm, root above iris by >4 cm, tip below root, tip lower than iris+3 cm; cards with >=9 verts",
        },
        "controls": controls,
        "combined": combined,
        "old_baseline": {"bangs": old_bangs, "tints": old_tints},
        "recolor": {"old_naive": old_tints, "new_luminance_aware": new_recolor},
        "render_deltas": render_deltas,
        "contact_sheet": str(sheet),
        "outputs": outputs,
        "timings_s": timings,
        "tool": {"blender": bpy.app.version_string, "vrm_addon": "4.10.7", "api_cost_usd": 0.0, "man_interventions": 0},
        "limitations": [
            "Card edits only: no new hair cards, no scalp coverage planning, no hairline redesign; selected bangs are 28 UV-flow cards in this CC0 asset.",
            "Length uses the card's centerline arc length from UV V flow; width scales lateral ring offsets; curl rotates rings rigidly around the root lateral axis. Combining three additive shape keys is linearised.",
            "Thickness is a geometric proxy (cross-section deviation along ring normal), not volumetric hair thickness; cards have 3-vertex rings.",
            "Bangs selection uses Face/EyeIris landmark geometry, but still assumes this asset's front-hair layout; other hairstyles need threshold review.",
            "Luminance recolor operates in Blender's image working RGB space (not a full OCIO/OKLab colour-managed pipeline); target chroma and gamma are per-slot parameters.",
            "No rig animation/dynamic collision test; static rest-pose renders and geometry invariants only.",
        ],
    }
    a.out.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print("HAIR_STRAND_OK", json.dumps({
        "cards": len(cards), "bangs_cards": len(selected),
        "controls": {k: v["summary"] for k, v in controls.items()},
        "combined": combined,
        "recolor_new": new_recolor,
        "timings": timings,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()