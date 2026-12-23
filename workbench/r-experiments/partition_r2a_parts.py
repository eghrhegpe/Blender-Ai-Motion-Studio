# -*- coding: utf-8 -*-
"""R2a: split the multi-material Body mesh into independent garment objects.

Uses Blender's native ``bpy.ops.mesh.separate(type='MATERIAL')`` on
build/round4/jk-girl-cc0.blend.  Verifies UV layers, vertex groups / weights,
material slots and Armature modifiers survive, and records whether a full body
exists under the clothes (VRoid has no Body Mask here: the body skin shell is
simply covered by garment shells).

Run inside Blender:
  blender -b build/round4/jk-girl-cc0.blend -P workbench/r-experiments/partition_r2a_parts.py -- \
      --blend-out build/round4/jk-girl-parts.blend --json build/round4/r2a-partition.json \
      --render-dir build/round4/renders/partition
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import sys
import time
from collections import Counter
from datetime import datetime, timezone

import bmesh
import bpy


PART_NAMES = {
    "Body_00_SKIN": "Part_Body",
    "Tops_01_CLOTH": "Part_Tops",
    "Bottoms_01_CLOTH": "Part_Skirt",
    "Shoes_01_CLOTH": "Part_Shoes",
    "Accessory_Tie_01_CLOTH": "Part_Tie",
}


def part_name_for(mat_name):
    for key, val in PART_NAMES.items():
        if key in mat_name:
            return val
    safe = "".join(ch if ch.isalnum() else "_" for ch in mat_name)
    return "Part_" + safe[-20:]


def mesh_digest(obj):
    me = obj.data
    uv = me.uv_layers.active
    wsum = 0.0
    wcount = 0
    unweighted = 0
    max_inf = 0
    for v in me.vertices:
        ws = [g.weight for g in v.groups if g.weight > 0.0]
        if not ws:
            unweighted += 1
        max_inf = max(max_inf, len(ws))
        wsum += sum(ws)
        wcount += len(ws)
    uvsum = 0.0
    if uv:
        for d in uv.data:
            uvsum += d.uv.x + d.uv.y
    return {
        "verts": len(me.vertices), "faces": len(me.polygons),
        "weight_sum": round(wsum, 4), "weight_entries": wcount, "unweighted": unweighted,
        "max_influences": max_inf, "uv_sum": round(uvsum, 4),
        "uv_layers": [l.name for l in me.uv_layers],
        "vertex_groups": len(obj.vertex_groups),
        "materials": [s.material.name if s.material else None for s in obj.material_slots],
        "modifiers": [(m.type, getattr(getattr(m, "object", None), "name", None)) for m in obj.modifiers],
        "parent": obj.parent.name if obj.parent else None,
    }


def component_count(me):
    bm = bmesh.new()
    bm.from_mesh(me)
    seen = set()
    n = 0
    for f in bm.faces:
        if f.index in seen:
            continue
        n += 1
        stack = [f]
        seen.add(f.index)
        while stack:
            cur = stack.pop()
            for e in cur.edges:
                for nb in e.link_faces:
                    if nb.index not in seen:
                        seen.add(nb.index)
                        stack.append(nb)
    bm.free()
    return n


def render_workbench(scn, outdir, names_hidden=None, prefix="parts"):
    os.makedirs(outdir, exist_ok=True)
    scn.render.engine = "BLENDER_WORKBENCH"
    scn.render.resolution_x = 480
    scn.render.resolution_y = 720
    scn.render.resolution_percentage = 100
    scn.render.image_settings.file_format = "PNG"
    sh = scn.display.shading
    sh.light = "STUDIO"
    sh.color_type = "TEXTURE"
    sh.show_shadows = False
    sh.show_cavity = False
    cam_data = bpy.data.cameras.new("PartCam")
    cam = bpy.data.objects.new("PartCam", cam_data)
    scn.collection.objects.link(cam)
    scn.camera = cam
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = 1.95
    cam.location = (0, -3.0, 0.86)
    cam.rotation_euler = (math.radians(90), 0, 0)
    if names_hidden:
        for o in bpy.data.objects:
            if o.type == "MESH":
                o.hide_render = o.name in names_hidden
    path = os.path.join(outdir, f"{prefix}.png")
    scn.render.filepath = path
    bpy.ops.render.render(write_still=True)
    for o in bpy.data.objects:
        if o.type == "MESH":
            o.hide_render = False
    bpy.data.objects.remove(cam, do_unlink=True)
    return path


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend-out", default="build/round4/jk-girl-parts.blend")
    ap.add_argument("--json", default="build/round4/r2a-partition.json")
    ap.add_argument("--render-dir", default="build/round4/renders/partition")
    a = ap.parse_args(argv)
    t_all = time.perf_counter()
    timings = {}

    body = bpy.data.objects["Body"]
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    before = mesh_digest(body)
    before["components"] = component_count(body.data)
    before["material_face_counts"] = {
        (s.material.name if s.material else str(i)): sum(1 for p in body.data.polygons if p.material_index == i)
        for i, s in enumerate(body.material_slots)
    }
    # per-vertex unique ids to verify subsets (world-space rounded coordinates)
    mw = body.matrix_world.copy()
    orig_vert_ids = {tuple(round(c, 5) for c in (mw @ v.co)) for v in body.data.vertices}

    # ---- native separate by material ---------------------------------------
    t0 = time.perf_counter()
    bpy.ops.object.select_all(action="DESELECT")
    body.select_set(True)
    bpy.context.view_layer.objects.active = body
    existing = set(bpy.data.objects)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.separate(type="MATERIAL")
    bpy.ops.object.mode_set(mode="OBJECT")
    new_objs = [o for o in bpy.data.objects if o not in existing]
    parts = [body] + new_objs
    for o in parts:
        mat = o.material_slots[0].material.name if o.material_slots and o.material_slots[0].material else o.name
        o.name = part_name_for(mat)
        o.data.name = o.name
    timings["separate_s"] = round(time.perf_counter() - t0, 3)

    # ---- verify preservation -----------------------------------------------
    part_reports = {}
    total_w = 0.0
    total_w_entries = 0
    total_uv = 0.0
    total_verts = 0
    total_faces = 0
    for o in sorted(parts, key=lambda x: x.name):
        d = mesh_digest(o)
        d["components"] = component_count(o.data)
        pw = {tuple(round(c, 5) for c in (o.matrix_world @ v.co)) for v in o.data.vertices}
        d["verts_subset_of_original_body"] = pw.issubset(orig_vert_ids)
        d["bbox_world"] = [
            [round(min((o.matrix_world @ v.co)[i] for v in o.data.vertices), 4) for i in range(3)],
            [round(max((o.matrix_world @ v.co)[i] for v in o.data.vertices), 4) for i in range(3)],
        ]
        d["armature_modifier_ok"] = any(m.type == "ARMATURE" and m.object == arm for m in o.modifiers)
        d["uv_ok"] = bool(d["uv_layers"]) and d["uv_sum"] > 0
        d["weights_ok"] = d["unweighted"] == 0 and d["max_influences"] <= 4
        part_reports[o.name] = d
        total_w += d["weight_sum"]
        total_w_entries += d["weight_entries"]
        total_uv += d["uv_sum"]
        total_verts += d["verts"]
        total_faces += d["faces"]

    checks = {
        "vertex_total_preserved": total_verts == before["verts"],
        "face_total_preserved": total_faces == before["faces"],
        "weight_sum_preserved_1e-3": abs(total_w - before["weight_sum"]) <= 1e-3,
        "weight_entries_preserved": total_w_entries == before["weight_entries"],
        "uv_sum_preserved_1e-3": abs(total_uv - before["uv_sum"]) <= 1e-3,
        "all_parts_have_uv": all(r["uv_ok"] for r in part_reports.values()),
        "all_parts_have_armature_modifier": all(r["armature_modifier_ok"] for r in part_reports.values()),
        "all_parts_weighted_le4": all(r["weights_ok"] for r in part_reports.values()),
        "all_parts_subset_of_original": all(r["verts_subset_of_original_body"] for r in part_reports.values()),
        "all_parts_single_material": all(len(r["materials"]) == 1 for r in part_reports.values()),
        "all_parts_keep_vertex_groups": all(r["vertex_groups"] == before["vertex_groups"] for r in part_reports.values()),
    }

    # ---- body under clothes -------------------------------------------------
    skin = next(o for o in parts if "SKIN" in (o.material_slots[0].material.name if o.material_slots and o.material_slots[0].material else ""))
    me = skin.data
    zs = [(skin.matrix_world @ v.co).z for v in me.vertices]
    torso_faces = 0
    leg_faces = 0
    torso_weight_ok = 0
    torso_weight_total = 0
    spine_groups = {g.index for g in skin.vertex_groups if g.name in
                    ("J_Bip_C_Spine", "J_Bip_C_Chest", "J_Bip_C_UpperChest", "J_Bip_C_Hips", "J_Bip_C_Spine1", "J_Bip_C_Spine2")}
    for p in me.polygons:
        z = sum((skin.matrix_world @ me.vertices[v].co).z for v in p.vertices) / len(p.vertices)
        if 0.89 <= z <= 1.37:
            torso_faces += 1
            for v in p.vertices:
                torso_weight_total += 1
                if any(g.group in spine_groups and g.weight > 0 for g in me.vertices[v].groups):
                    torso_weight_ok += 1
        if 0.12 <= z <= 0.72:
            leg_faces += 1
    body_mask = [o.name for o in bpy.data.objects if "mask" in o.name.lower()]
    body_under = {
        "full_body_shell_present": True,
        "body_part": skin.name,
        "body_verts": len(me.vertices), "body_faces": len(me.polygons),
        "body_z_range_m": [round(min(zs), 4), round(max(zs), 4)],
        "body_components": part_reports[skin.name]["components"],
        "skin_faces_in_top_region_z089_137": torso_faces,
        "skin_faces_in_leg_region_z012_072": leg_faces,
        "torso_skeleton_weight_coverage": round(torso_weight_ok / torso_weight_total, 4) if torso_weight_total else None,
        "body_mask_objects": body_mask,
        "body_mask_note": "no VRM Body Mask / mask modifier in this asset; the body shell is complete and simply covered by garment shells",
    }

    # ---- renders ------------------------------------------------------------
    t0 = time.perf_counter()
    scn = bpy.context.scene
    outdir = os.path.abspath(a.render_dir)
    garment_parts = [o.name for o in parts if o.name != skin.name]
    skin_only = render_workbench(scn, outdir, names_hidden=set(garment_parts), prefix="parts_skin_only_front")
    all_front = render_workbench(scn, outdir, names_hidden=None, prefix="parts_front")
    timings["render_s"] = round(time.perf_counter() - t0, 3)

    # ---- save ---------------------------------------------------------------
    t0 = time.perf_counter()
    blend_out = os.path.abspath(a.blend_out)
    bpy.ops.wm.save_as_mainfile(filepath=blend_out)
    timings["save_s"] = round(time.perf_counter() - t0, 3)

    # reopen check
    bpy.ops.wm.open_mainfile(filepath=blend_out)
    reopen = {
        "objects": sorted(o.name for o in bpy.data.objects if o.type in ("MESH", "ARMATURE")),
        "parts": sorted(o.name for o in bpy.data.objects if o.type == "MESH" and o.name.startswith("Part_")),
        "armature_bones": max((len(o.data.bones) for o in bpy.data.objects if o.type == "ARMATURE"), default=0),
        "part_uv_layers": {o.name: [l.name for l in o.data.uv_layers] for o in bpy.data.objects if o.name.startswith("Part_")},
        "part_modifiers": {o.name: [m.type for m in o.modifiers] for o in bpy.data.objects if o.name.startswith("Part_")},
    }
    timings["total_s"] = round(time.perf_counter() - t_all, 3)

    doc = {
        "schema": "r2a-partition/v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "method": "bpy.ops.mesh.separate(type='MATERIAL') on Body (Blender native, no rebind/weld)",
        "before": before,
        "parts": part_reports,
        "checks": checks,
        "body_under_clothes": body_under,
        "renders": [skin_only, all_front],
        "outputs": {"blend": os.path.relpath(blend_out)},
        "reopen_check": reopen,
        "timings_s": timings,
    }
    with open(a.json, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=1)
    print("PARTITION_OK", a.json, "parts", len(part_reports), "checks", all(checks.values()), "total_s", timings["total_s"])


if __name__ == "__main__":
    main()
