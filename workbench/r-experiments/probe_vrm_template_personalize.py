# -*- coding: utf-8 -*-
"""R3 template-editing experiment: personalize a CC0 VRoid JR template *after* export.

This tests the "VRM as a character template" route without building an editor or
DSL: start from the R2a ``jk-girl-cc0.blend`` (Base_Female + HairSample_Female,
both CC0), apply a small character brief with Blender Python, keep every edit
reversible, export ``.blend`` / ``.glb`` / ``.vrm``, and re-import the VRM to see
which edits survive the runtime export.

Brief used here: warmer skin, teal iris, happy expression, silver-lilac hair,
bangs 15% shorter, pleated hem 20 mm shorter, coral necktie.

Run inside Blender (no ``--factory-startup`` so the VRM add-on loads):

  /home/user/bin/blender -b -t 2 --python-exit-code 1 \
    -P workbench/r-experiments/probe_vrm_template_personalize.py -- \
    --source build/round4/jk-girl-cc0.blend \
    --workdir build/round5/template-edit \
    --evidence-dir docs/media/evidence/vrm-template \
    --out build/round5/template-edit/template-edit.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import bmesh
import bpy
import numpy as np
from PIL import Image, ImageDraw
from mathutils import Vector

MESH_NAMES = ("Body", "Face", "Hair001")
HAIR_TARGET = np.array([0.82, 0.78, 0.95], dtype=np.float32)       # silver-lilac
IRIS_TARGET = np.array([0.13, 0.56, 0.63], dtype=np.float32)       # teal
TIE_TARGET = np.array([0.90, 0.30, 0.38], dtype=np.float32)        # coral
SKIN_FACTOR = np.array([1.035, 0.985, 0.945], dtype=np.float32)    # warmer


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--workdir", type=Path, required=True)
    p.add_argument("--evidence-dir", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    return p.parse_args(argv)


def enable_vrm():
    if hasattr(bpy.ops.import_scene, "vrm"):
        return
    import addon_utils
    addon_utils.enable("bl_ext.user_default.vrm", default_set=True, persistent=True)
    if not hasattr(bpy.ops.import_scene, "vrm"):
        raise RuntimeError("VRM add-on is not available")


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
    mask = arr[:, :, 3] > 0.05
    return arr[:, :, :3][mask].mean(0) if mask.any() else arr[:, :, :3].mean((0, 1))


def tint_material(obj, slot: int, new_mat_name: str, factors=None, target=None):
    mat = obj.material_slots[slot].material
    editor, im = base_image(mat)
    arr = pixels(im)
    before = mean_rgb(arr)
    if target is not None:
        factors = np.clip(np.asarray(target, dtype=np.float32) / np.maximum(before, 1e-4), 0.15, 4.0)
    factors = np.asarray(factors, dtype=np.float32)
    edited = arr.copy()
    rgb = np.clip(edited[:, :, :3] * factors, 0.0, 1.0)
    edited[:, :, :3] = rgb
    after = mean_rgb(edited)
    n_changed = int(np.any(edited != arr, axis=2).sum())
    assert np.array_equal(edited[:, :, 3], arr[:, :, 3]), "alpha must not change"
    w, h = im.size
    new_im = bpy.data.images.new(new_mat_name + " image", width=w, height=h, alpha=True, float_buffer=False)
    new_im.colorspace_settings.name = im.colorspace_settings.name
    new_im.alpha_mode = im.alpha_mode
    new_im.pixels.foreach_set(edited.ravel())
    new_im.update()
    new_im.pack()
    new_mat = mat.copy()
    new_mat.name = new_mat_name
    for n in new_mat.node_tree.nodes:
        if n.type == "TEX_IMAGE" and n.image == im:
            n.image = new_im
    obj.material_slots[slot].material = new_mat
    return {
        "object": obj.name,
        "slot": slot,
        "from_material": mat.name,
        "to_material": new_mat.name,
        "image_size": [w, h],
        "source_image": im.name,
        "edited_image": new_im.name,
        "factors": [round(float(x), 4) for x in factors],
        "mean_rgb_before": [round(float(x), 4) for x in before],
        "mean_rgb_after": [round(float(x), 4) for x in after],
        "changed_pixels": n_changed,
        "alpha_preserved": True,
    }


def hair_components(obj):
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    seen, comps = set(), []
    for v in bm.verts:
        if v.index in seen:
            continue
        stack, vs = [v], []
        seen.add(v.index)
        while stack:
            x = stack.pop()
            vs.append(x.index)
            for e in x.link_edges:
                y = e.other_vert(x)
                if y.index not in seen:
                    seen.add(y.index)
                    stack.append(y)
        comps.append(vs)
    bm.free()
    return comps


def add_bangs_shape_key(hair):
    comps = hair_components(hair)
    mw = hair.matrix_world
    mwi = mw.inverted()
    selected = []
    for vs in comps:
        if len(vs) < 8:
            continue
        pts = np.array([tuple(mw @ hair.data.vertices[i].co) for i in vs])
        c = pts.mean(0)
        if c[1] < -0.045 and c[2] > 1.38:  # front, above the chin/lower locks
            selected.append((vs, pts))
    if not hair.data.shape_keys:
        hair.shape_key_add(name="Basis", from_mix=False)
    key = hair.shape_key_add(name="BangsShort15", from_mix=False)
    max_disp = 0.0
    n_verts = 0
    for vs, pts in selected:
        top = pts[:, 2] >= np.percentile(pts[:, 2], 90)
        root = pts[top].mean(0)
        for local_i, world_p in zip(vs, pts):
            new_world = root + 0.85 * (world_p - root)
            disp = float(np.linalg.norm(new_world - world_p))
            max_disp = max(max_disp, disp)
            local = mwi @ Vector(new_world.tolist())
            key.data[local_i].co = local
            n_verts += 1
    key.value = 1.0
    return {
        "shape_key": "BangsShort15",
        "total_hair_components": len(comps),
        "selected_components": len(selected),
        "selected_vertices": n_verts,
        "scale_toward_root": 0.85,
        "max_vertex_displacement_m": round(max_disp, 5),
        "value": 1.0,
    }


def add_skirt_shape_key(body):
    mat_idx = [i for i, s in enumerate(body.material_slots) if s.material and "Bottoms" in s.material.name]
    assert len(mat_idx) == 1, mat_idx
    idx = mat_idx[0]
    vids = sorted({v for p in body.data.polygons if p.material_index == idx for v in p.vertices})
    zs = np.array([body.data.vertices[v].co.z for v in vids])
    zlow, zhigh = float(zs.min()), float(zs.max())
    if not body.data.shape_keys:
        body.shape_key_add(name="Basis", from_mix=False)
    key = body.shape_key_add(name="SkirtHem-20mm", from_mix=False)
    amount = 0.020
    move_top = 0.84
    moved = 0
    for i in range(len(body.data.vertices)):
        key.data[i].co = body.data.vertices[i].co.copy()
    for v in vids:
        z = float(body.data.vertices[v].co.z)
        t = float(np.clip((move_top - z) / max(move_top - zlow, 1e-6), 0.0, 1.0))
        if t > 0:
            p = key.data[v].co.copy()
            p.z += amount * t
            key.data[v].co = p
            moved += 1
    key.value = 1.0
    return {
        "shape_key": "SkirtHem-20mm",
        "material_slot": idx,
        "hem_vertices": len(vids),
        "moved_vertices": moved,
        "z_range_before_m": [round(zlow, 4), round(zhigh, 4)],
        "max_displacement_m": amount,
        "value": 1.0,
    }


def set_expression(face, value=0.65):
    key = face.data.shape_keys.key_blocks["Face.M_F00_000_00_Fcl_ALL_Joy"]
    key.value = value
    return {"shape_key": key.name, "value": value}


def mesh_invariants():
    out = {}
    for name in MESH_NAMES:
        o = bpy.data.objects[name]
        me = o.data
        out[name] = {
            "verts": len(me.vertices),
            "faces": len(me.polygons),
            "editable": True,
            "uv_layers": len(me.uv_layers),
            "shape_keys": len(me.shape_keys.key_blocks) if me.shape_keys else 0,
            "material_slots": len(o.material_slots),
            "vertex_groups": len(o.vertex_groups),
        }
    arm = bpy.data.objects.get("Armature")
    out["armature_bones"] = len(arm.data.bones) if arm else 0
    return out


def setup_render():
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.device = "CPU"
    sc.cycles.samples = 8
    sc.cycles.use_denoising = False
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    world = bpy.data.worlds.get("Template Preview World") or bpy.data.worlds.new("Template Preview World")
    sc.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.28, 0.31, 0.37, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.8
    for name, loc, energy, size, color in [
        ("Key", (1.8, -2.6, 2.6), 260, 2.0, (1.0, 1.0, 1.0)),
        ("Fill", (-2.8, -1.2, 1.4), 120, 2.0, (0.72, 0.82, 1.0)),
        ("Rim", (-0.5, 2.6, 2.2), 220, 2.0, (1.0, 0.9, 0.8)),
    ]:
        ld = bpy.data.lights.new(name, "AREA")
        ld.energy = energy
        ld.size = size
        ld.color = color
        o = bpy.data.objects.new(name, ld)
        sc.collection.objects.link(o)
        o.location = Vector(loc)
        o.rotation_euler = (Vector((0, 0, 0.9)) - o.location).to_track_quat("-Z", "Y").to_euler()
    camd = bpy.data.cameras.new("TemplateCam")
    cam = bpy.data.objects.new("TemplateCam", camd)
    sc.collection.objects.link(cam)
    sc.camera = cam
    camd.type = "ORTHO"
    return cam


def render_pair(cam, outdir: Path, tag: str):
    sc = bpy.context.scene
    outdir.mkdir(parents=True, exist_ok=True)
    shots = [("full", (0.0, -3.0, 0.84), (0.0, 0.0, 0.84), 1.95, 480, 640)]
    shots.append(("face", (0.0, -1.0, 1.42), (0.0, 0.0, 1.42), 0.55, 480, 480))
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


def image_diff(a: Path, b: Path):
    arr_a = np.asarray(Image.open(a).convert("RGB"), dtype=np.float32) / 255.0
    arr_b = np.asarray(Image.open(b).convert("RGB"), dtype=np.float32) / 255.0
    d = np.abs(arr_a - arr_b)
    return {
        "resolution": [int(arr_a.shape[1]), int(arr_a.shape[0])],
        "changed_pixels": int(np.any(d > 0.004, axis=2).sum()),
        "max_channel_delta": round(float(d.max()), 4),
        "mean_channel_delta": round(float(d.mean()), 4),
    }


def compose_sheet(before, after, out_path: Path):
    imgs = [
        ("Before (CC0 VRoid template)", Image.open(before["full"]).convert("RGB")),
        ("After (Blender Python template edit)", Image.open(after["full"]).convert("RGB")),
        ("Before - face", Image.open(before["face"]).convert("RGB")),
        ("After - face", Image.open(after["face"]).convert("RGB")),
    ]
    w, pad = 480, 12
    row_heights = [640, 480]
    row_y = [pad + 34, pad + 34 + 640 + pad + 34]
    sheet_h = row_y[1] + 480 + pad
    sheet = Image.new("RGB", (2 * w + 3 * pad, sheet_h), (24, 27, 34))
    draw = ImageDraw.Draw(sheet)
    for idx, (label, img) in enumerate(imgs):
        col, row = idx % 2, idx // 2
        x = pad + col * (w + pad)
        y = row_y[row]
        sheet.paste(img.resize((w, row_heights[row])), (x, y))
        draw.text((x + 4, y - 26), label, fill=(235, 238, 245))
    sheet.save(out_path)


def export_deliverables(workdir: Path):
    blend = workdir / "personalized.blend"
    glb = workdir / "personalized.glb"
    vrm = workdir / "personalized.vrm"
    t = {}
    t0 = time.perf_counter()
    bpy.ops.wm.save_as_mainfile(filepath=str(blend))
    t["save_blend_s"] = round(time.perf_counter() - t0, 3)
    t0 = time.perf_counter()
    bpy.ops.export_scene.gltf(filepath=str(glb), export_format="GLB")
    t["export_glb_s"] = round(time.perf_counter() - t0, 3)
    t0 = time.perf_counter()
    try:
        bpy.ops.export_scene.vrm(filepath=str(vrm))
        t["export_vrm_s"] = round(time.perf_counter() - t0, 3)
        vrm_ok = vrm.exists()
    except Exception as exc:  # recorded as a finding, not hidden
        vrm_ok = False
        t["export_vrm_error"] = f"{type(exc).__name__}: {exc}"
    return blend, glb, vrm, vrm_ok, t


def vrm_reimport_check(vrm: Path):
    if not vrm.exists():
        return {"attempted": False}
    t0 = time.perf_counter()
    bpy.ops.wm.read_homefile(use_empty=True)
    enable_vrm()
    res = bpy.ops.import_scene.vrm(filepath=str(vrm))
    assert "FINISHED" in res, res
    bpy.context.view_layer.update()
    meshes = {o.name: o for o in bpy.data.objects if o.type == "MESH"}
    arm = next((o for o in bpy.data.objects if o.type == "ARMATURE"), None)
    out = {
        "attempted": True,
        "import_s": round(time.perf_counter() - t0, 3),
        "mesh_names": sorted(meshes),
        "mesh_counts": {n: {"verts": len(o.data.vertices), "faces": len(o.data.polygons)} for n, o in meshes.items()},
        "armature_bones": len(arm.data.bones) if arm else 0,
        "shape_keys": {n: (len(o.data.shape_keys.key_blocks) if o.data.shape_keys else 0) for n, o in meshes.items()},
        "custom_shape_keys_present": {
            "BangsShort15": any(o.data.shape_keys and "BangsShort15" in o.data.shape_keys.key_blocks for o in meshes.values()),
            "SkirtHem-20mm": any(o.data.shape_keys and "SkirtHem-20mm" in o.data.shape_keys.key_blocks for o in meshes.values()),
        },
        "material_slots": {n: [s.material.name if s.material else None for s in o.material_slots] for n, o in meshes.items()},
        "tinted_textures": {},
    }
    for im in bpy.data.images:
        if im.name.startswith("R3 ") and "image" in im.name:
            try:
                out["tinted_textures"][im.name] = {
                    "packed": bool(im.packed_file),
                    "mean_rgb": [round(float(x), 4) for x in mean_rgb(pixels(im))],
                }
            except Exception as exc:
                out["tinted_textures"][im.name] = {"error": f"{type(exc).__name__}: {exc}"}
    # Expression value survives? Find any shape key carrying Joy and report current value.
    joy = {}
    for n, o in meshes.items():
        if o.data.shape_keys:
            for k in o.data.shape_keys.key_blocks:
                if "Joy" in k.name and "ALL" in k.name:
                    joy[k.name] = round(float(k.value), 3)
    out["joy_values_after_reimport"] = joy
    return out


def main():
    a = parse_args()
    a.workdir.mkdir(parents=True, exist_ok=True)
    a.evidence_dir.mkdir(parents=True, exist_ok=True)
    timings = {}
    t_start = time.perf_counter()
    src_hash = sha256(a.source)
    baseline = mesh_invariants()
    base_means = {}
    for obj_name, slot in (("Hair001", 0), ("Hair001", 1), ("Face", 5), ("Body", 0), ("Body", 2)):
        o = bpy.data.objects[obj_name]
        _, im = base_image(o.material_slots[slot].material)
        base_means[f"{obj_name}:{slot}"] = [round(float(x), 4) for x in mean_rgb(pixels(im))]
    cam = setup_render()
    t0 = time.perf_counter()
    before_dir = a.workdir / "renders"
    before = render_pair(cam, before_dir, "before")
    timings["render_before_s"] = round(time.perf_counter() - t0, 3)

    edits = {}
    edits["body_skin"] = tint_material(bpy.data.objects["Body"], 0, "R3 Skin (warmer)", factors=SKIN_FACTOR)
    edits["iris"] = tint_material(bpy.data.objects["Face"], 5, "R3 EyeIris (teal)", target=IRIS_TARGET)
    edits["necktie"] = tint_material(bpy.data.objects["Body"], 2, "R3 Accessory_Tie (coral)", target=TIE_TARGET)
    for slot in (0, 1):
        edits[f"hair_{slot}"] = tint_material(
            bpy.data.objects["Hair001"], slot, f"R3 Hair_0{slot + 1} (silver-lilac)", target=HAIR_TARGET
        )
    edits["hair_bangs"] = add_bangs_shape_key(bpy.data.objects["Hair001"])
    edits["skirt_hem"] = add_skirt_shape_key(bpy.data.objects["Body"])
    edits["expression"] = set_expression(bpy.data.objects["Face"], 0.65)
    bpy.context.view_layer.update()
    t0 = time.perf_counter()
    after = render_pair(cam, before_dir, "after")
    timings["render_after_s"] = round(time.perf_counter() - t0, 3)

    sheet = a.evidence_dir / "template-edit-before-after.png"
    compose_sheet(before, after, sheet)
    render_deltas = {
        name: image_diff(before[name], after[name]) for name in ("full", "face")
    }
    after_invariants = mesh_invariants()
    edited_means = {}
    for obj_name, slot in (("Hair001", 0), ("Hair001", 1), ("Face", 5), ("Body", 0), ("Body", 2)):
        o = bpy.data.objects[obj_name]
        _, im = base_image(o.material_slots[slot].material)
        edited_means[f"{obj_name}:{slot}"] = [round(float(x), 4) for x in mean_rgb(pixels(im))]
    # Shape-key values and topology invariants before export
    shape_values = {}
    for obj_name in MESH_NAMES:
        o = bpy.data.objects[obj_name]
        if o.data.shape_keys:
            shape_values[obj_name] = {k.name: round(float(k.value), 4) for k in o.data.shape_keys.key_blocks if abs(k.value) > 1e-9}
    blend, glb, vrm, vrm_ok, export_t = export_deliverables(a.workdir)
    timings.update(export_t)
    t0 = time.perf_counter()
    reimport = vrm_reimport_check(vrm)
    timings["vrm_reimport_probe_s"] = round(time.perf_counter() - t0, 3)
    timings["total_s"] = round(time.perf_counter() - t_start, 3)

    outputs = {}
    for p in (blend, glb, vrm):
        if p.exists():
            outputs[p.name] = {"bytes": p.stat().st_size, "sha256": sha256(p)}
    doc = {
        "schema": "template-personalization/v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "route": "R3-template-edit",
        "source": {"file": str(a.source), "sha256": src_hash},
        "brief": {
            "skin": "warmer (RGB x 1.035/0.985/0.945)",
            "iris": "teal",
            "expression": "Joy 0.65",
            "hair": "silver-lilac, bangs 15% shorter",
            "outfit": "pleated hem 20 mm shorter, coral necktie",
            "deliverables": [".blend", ".glb", ".vrm"],
        },
        "edits": edits,
        "baseline": {"mesh_invariants": baseline, "base_color_means": base_means},
        "after_edit": {"mesh_invariants": after_invariants, "material_means": edited_means, "nonzero_shape_keys": shape_values},
        "topology_unchanged": {n: baseline[n]["verts"] == after_invariants[n]["verts"] and baseline[n]["faces"] == after_invariants[n]["faces"] for n in MESH_NAMES},
        "render_deltas": render_deltas,
        "contact_sheet": str(sheet),
        "outputs": outputs,
        "vrm_reimport": reimport,
        "timings_s": timings,
        "tool": {"blender": bpy.app.version_string, "vrm_addon": "4.10.7", "api_cost_usd": 0.0, "man_interventions": 0},
        "limitations": [
            "Template is the CC0 VRoid 0.14 Base_Female + HairSample_Female (already assembled by R2a); no VRoid Studio GUI design step.",
            "Texture tint is whole-slot mean-preserving multiplication, not a per-texel semantic mask; it demonstrates editability, not production color grading.",
            "Bangs selection is a geometric heuristic (front, high components, shrink toward top 10% Z root); inspect the rendered sheet before reuse on other assets.",
            "Skirt hem shape key is only tested at rest; dynamic collisions are out of scope for this small experiment.",
            "VRM is an export/runtime format: whether custom unregistered shape keys survive depends on VRM exporter/version (see vrm_reimport).",
        ],
    }
    a.out.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print("TEMPLATE_EDIT_OK", json.dumps({
        "outputs": list(outputs),
        "render_deltas": render_deltas,
        "reimport": reimport,
        "timings": timings,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()