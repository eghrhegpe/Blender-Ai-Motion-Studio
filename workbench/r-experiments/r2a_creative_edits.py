# -*- coding: utf-8 -*-
"""R2a creative edits on the separated CC0 anime JK character.

Input : build/round4/jk-girl-parts.blend (Body split into Part_* objects)
Output: build/round4/jk-girl-edited.blend + build/round4/r2a-creative.json
        + before/after + walk renders under build/round4/renders/creative/

Edits (each reversible / inspectable in the .blend):
1. Bangs shortened 15%: shape key "Bangs_Shorten_15pct" on Hair001, operated
   on the front fringe connected components only (z compressed toward each
   component's root by 0.85).
2. Skirt lengthened 5 cm: shape key "Hem_Lengthen_50mm" on Part_Skirt, smooth
   ramp from 0 at z_hem+80 mm to full 50 mm at z_hem+20 mm.
3. Parametric asymmetric bow: Part_Tie deleted, MS_Bow appended from the
   bow_asym variant build (generated from courses/bow/variants/bow_asym.json
   through engine/native_replay.py; new geometry from the parameterised
   skeleton, not a scaled copy of the symmetric bow).
4. 12-frame walk action "Walk_12f" on the armature (24 fps, keyed 1/4/7/10/13,
   scene range 1..12) + dynamic cross-object penetration audit per frame.

Run:
  blender -b -P workbench/r-experiments/r2a_creative_edits.py -- \
      --base build/round4/jk-girl-parts.blend \
      --bow-blend build/round4/r5b-jk-girl-bow-asym.blend \
      --blend-out build/round4/jk-girl-edited.blend \
      --json build/round4/r2a-creative.json \
      --render-dir build/round4/renders/creative
"""
from __future__ import annotations

import json
import math
import os
import sys
import time
from collections import defaultdict
from datetime import datetime, timezone

import bmesh
import bpy
from mathutils import Matrix
from mathutils.bvhtree import BVHTree

_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO = os.path.abspath(os.path.join(_HERE, "..", ".."))
for p in (_HERE, _REPO):
    if p not in sys.path:
        sys.path.insert(0, p)
import acceptance_probes as probes  # noqa: E402
from engine.geometry_math import triangles_intersect  # noqa: E402


# --------------------------------------------------------------------------
def component_map(me):
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    comp = [-1] * len(bm.faces)
    n = 0
    for f in bm.faces:
        if comp[f.index] >= 0:
            continue
        stack = [f]
        comp[f.index] = n
        while stack:
            cur = stack.pop()
            for e in cur.edges:
                for nb in e.link_faces:
                    if comp[nb.index] < 0:
                        comp[nb.index] = n
                        stack.append(nb)
        n += 1
    # vertex -> component (any incident face)
    vcomp = [-1] * len(bm.verts)
    for f in bm.faces:
        for v in f.verts:
            if vcomp[v.index] < 0:
                vcomp[v.index] = comp[f.index]
    bm.free()
    return comp, vcomp, n


def world_bbox(obj):
    pts = [obj.matrix_world @ v.co for v in obj.data.vertices]
    return (
        [min(p[i] for p in pts) for i in range(3)],
        [max(p[i] for p in pts) for i in range(3)],
    )


def ensure_basis(obj):
    me = obj.data
    if not me.shape_keys:
        obj.shape_key_add(name="Basis", from_mix=False)
    return me.shape_keys.key_blocks[0]


# --------------------------------------------------------------------------
def edit_bangs(hair):
    me = hair.data
    comp, vcomp, ncomp = component_map(me)
    mw = hair.matrix_world
    # world bbox per component
    cbb = {}
    for v in me.vertices:
        c = vcomp[v.index]
        p = mw @ v.co
        b = cbb.setdefault(c, [[9e9] * 3, [-9e9] * 3])
        for i in range(3):
            b[0][i] = min(b[0][i], p[i])
            b[1][i] = max(b[1][i], p[i])
    selected = []
    for c, (mn, mx) in cbb.items():
        if mn[1] < -0.075 and mn[2] < 1.47 and mx[2] > 1.55:
            selected.append(c)
    sel = set(selected)
    base = ensure_basis(hair)
    basis_cos = [d.co.copy() for d in base.data]
    kb = hair.shape_key_add(name="Bangs_Shorten_15pct", from_mix=False)
    # world-space vertical compression toward each component's own top
    top_z = {}
    for v in me.vertices:
        c = vcomp[v.index]
        if c in sel:
            top_z[c] = max(top_z.get(c, -9e9), (mw @ v.co).z)
    moved = 0
    max_shift = 0.0
    for v in me.vertices:
        c = vcomp[v.index]
        if c not in sel:
            kb.data[v.index].co = basis_cos[v.index]
            continue
        p = mw @ v.co
        zt = top_z[c]
        z_new = zt - (zt - p.z) * 0.85
        dz = z_new - p.z
        if abs(dz) > 1e-9:
            moved += 1
            max_shift = max(max_shift, abs(dz))
        # Hair001 matrix_world = diag(-1,-1,1): local z == world z
        co = basis_cos[v.index].copy()
        co.z += dz
        kb.data[v.index].co = co
    kb.value = 1.0
    me.update()
    comp_heights = [cbb[c][1][2] - cbb[c][0][2] for c in selected]
    return {
        "shape_key": "Bangs_Shorten_15pct",
        "value": 1.0,
        "hair_components_total": ncomp,
        "fringe_components_selected": len(selected),
        "verts_moved": moved,
        "max_tip_shift_m": round(max_shift, 5),
        "fringe_height_before_m": [round(min(comp_heights), 4), round(max(comp_heights), 4)],
        "rule": "components with world y_min < -0.075, z_min < 1.47, z_max > 1.55 (front fringe, excludes twin tails/side locks); z' = z_top - 0.85*(z_top - z)",
    }


def edit_skirt(skirt):
    me = skirt.data
    mw = skirt.matrix_world
    zs = [(mw @ v.co).z for v in me.vertices]
    zmin, zmax = min(zs), max(zs)
    base = ensure_basis(skirt)
    basis_cos = [d.co.copy() for d in base.data]
    kb = skirt.shape_key_add(name="Hem_Lengthen_50mm", from_mix=False)
    z_full = zmin + 0.02   # full 50 mm below this
    z_zero = zmin + 0.08   # no move above this
    moved = 0
    max_shift = 0.0
    for v in me.vertices:
        p = mw @ v.co
        t = (z_zero - p.z) / (z_zero - z_full)
        t = max(0.0, min(1.0, t))
        w = t * t * (3.0 - 2.0 * t) if 0.0 < t < 1.0 else t
        dz = -0.05 * w
        co = basis_cos[v.index].copy()
        co.z += dz  # Part_Skirt matrix_world diag(-1,-1,1): local z == world z
        kb.data[v.index].co = co
        if abs(dz) > 1e-7:
            moved += 1
            max_shift = max(max_shift, abs(dz))
    kb.value = 1.0
    me.update()
    return {
        "shape_key": "Hem_Lengthen_50mm",
        "value": 1.0,
        "skirt_z_range_before_m": [round(zmin, 4), round(zmax, 4)],
        "skirt_z_min_after_m": round(zmin - 0.05, 4),
        "verts_moved": moved,
        "max_shift_m": round(max_shift, 5),
        "rule": "smooth ramp over z_hem+20mm..z_hem+80mm, full -50 mm at hem; waist untouched",
    }


def bring_asym_bow(arm, bow_blend):
    tie = bpy.data.objects.get("Part_Tie")
    removed = None
    if tie:
        removed = {"object": "Part_Tie", "verts": len(tie.data.vertices), "faces": len(tie.data.polygons)}
        bpy.data.objects.remove(tie, do_unlink=True)
    existing = set(bpy.data.objects)
    with bpy.data.libraries.load(os.path.abspath(bow_blend), link=False) as (src, dst):
        dst.objects = [n for n in src.objects if n == "MS_Bow"]
    bow = dst.objects[0]
    if bow is None:
        raise RuntimeError("MS_Bow not found in " + bow_blend)
    # libraries.load can drag duplicates along with modifiers; keep only bow
    for o in list(bpy.data.objects):
        if o not in existing and o is not bow:
            bpy.data.objects.remove(o, do_unlink=True)
    bpy.context.scene.collection.objects.link(bow)
    bow.name = "Part_Bow_Asym"
    bow.data.name = "Part_Bow_Asym"
    bow.parent = arm
    bow.matrix_parent_inverse = arm.matrix_world.inverted()
    # ensure armature modifier + rigid weight to UpperChest
    if not any(m.type == "ARMATURE" for m in bow.modifiers):
        mod = bow.modifiers.new(name="Armature", type="ARMATURE")
        mod.object = arm
    else:
        for m in bow.modifiers:
            if m.type == "ARMATURE":
                m.object = arm
    if not bow.vertex_groups:
        vg = bow.vertex_groups.new(name="J_Bip_C_UpperChest")
        vg.add(list(range(len(bow.data.vertices))), 1.0, "REPLACE")
    return bow, removed


# --------------------------------------------------------------------------
def eval_tris(obj, deps):
    ev = obj.evaluated_get(deps)
    me = ev.to_mesh()
    me.calc_loop_triangles()
    verts = [ev.matrix_world @ v.co for v in me.vertices]
    tris = [tuple(t.vertices) for t in me.loop_triangles]
    ev.to_mesh_clear()
    tree = BVHTree.FromPolygons(verts, tris, all_triangles=True)
    return verts, tris, tree


def exact_cross_pairs(obj_a, obj_b, deps):
    va, ta, tree_a = eval_tris(obj_a, deps)
    vb, tb, tree_b = eval_tris(obj_b, deps)
    pairs = set()
    for i, j in tree_a.overlap(tree_b):
        A = [va[k] for k in ta[i]]
        B = [vb[k] for k in tb[j]]
        if triangles_intersect(A, B):
            pairs.add((i, j))
    return len(pairs)


PAIRS = [
    ("Part_Body", "Part_Skirt"),
    ("Part_Body", "Part_Tops"),
    ("Part_Body", "Part_Shoes"),
    ("Part_Skirt", "Part_Tops"),
    ("Part_Skirt", "Part_Shoes"),
    ("Part_Bow_Asym", "Part_Tops"),
]


def walk_poses():
    # forward angle (deg) per key frame; helper takes world-X angle where
    # positive moves a downward bone toward +Y (back), so forward = -deg.
    keys = [1, 4, 7, 10, 13]
    # (upper leg L/R, lower leg L/R, upper arm L/R, lower arm L/R, foot L/R)
    table = {
        1:  dict(UL_L=24, UL_R=-18, LL_L=5,  LL_R=22, UA_L=-18, UA_R=16, LA_L=10, LA_R=14, F_L=-6, F_R=12),
        4:  dict(UL_L=0,  UL_R=4,   LL_L=6,  LL_R=42, UA_L=-2,  UA_R=2,  LA_L=10, LA_R=10, F_L=0,  F_R=-8),
        7:  dict(UL_L=-18, UL_R=24, LL_L=22, LL_R=5,  UA_L=16,  UA_R=-18, LA_L=14, LA_R=10, F_L=12, F_R=-6),
        10: dict(UL_L=4,  UL_R=0,   LL_L=42, LL_R=6,  UA_L=2,   UA_R=-2,  LA_L=10, LA_R=10, F_L=-8, F_R=0),
        13: dict(UL_L=24, UL_R=-18, LL_L=5,  LL_R=22, UA_L=-18, UA_R=16, LA_L=10, LA_R=14, F_L=-6, F_R=12),
    }
    bone_map = {
        "UL_L": "J_Bip_L_UpperLeg", "UL_R": "J_Bip_R_UpperLeg",
        "LL_L": "J_Bip_L_LowerLeg", "LL_R": "J_Bip_R_LowerLeg",
        "UA_L": "J_Bip_L_UpperArm", "UA_R": "J_Bip_R_UpperArm",
        "LA_L": "J_Bip_L_LowerArm", "LA_R": "J_Bip_R_LowerArm",
        "F_L": "J_Bip_L_Foot", "F_R": "J_Bip_R_Foot",
    }
    return keys, table, bone_map


def make_walk_action(arm):
    scn = bpy.context.scene
    scn.render.fps = 24
    scn.frame_start = 1
    scn.frame_end = 12
    keys, table, bone_map = walk_poses()
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.select_all(action="DESELECT")
    arm.select_set(True)
    for pb in arm.pose.bones:
        pb.rotation_mode = "QUATERNION"
        pb.matrix_basis = Matrix.Identity(4)
    for f in keys:
        for short, bone_name in bone_map.items():
            pb = arm.pose.bones[bone_name]
            fwd = table[f][short]
            pb.matrix_basis = probes._rotation_about_head(pb.bone, -fwd)
            pb.keyframe_insert(data_path="rotation_quaternion", frame=f)
    act = arm.animation_data.action if arm.animation_data else None
    if act:
        act.name = "Walk_12f"
        try:
            act.use_cyclic = True
        except Exception:
            pass
    return {"action": act.name if act else None, "frames": [1, 4, 7, 10, 13], "frame_range": [1, 12], "fps": 24,
            "keyed_bones": sorted(bone_map.values()),
            "note": "frame 13 == frame 1 closes the loop; scene range is 1..12; legs/arms swing about world X"}


# --------------------------------------------------------------------------
def setup_workbench(scn):
    scn.render.engine = "BLENDER_WORKBENCH"
    scn.render.resolution_percentage = 100
    scn.render.image_settings.file_format = "PNG"
    sh = scn.display.shading
    sh.light = "STUDIO"
    sh.color_type = "TEXTURE"
    sh.show_shadows = False
    sh.show_cavity = False
    cam_data = bpy.data.cameras.new("CreativeCam")
    cam = bpy.data.objects.new("CreativeCam", cam_data)
    scn.collection.objects.link(cam)
    scn.camera = cam
    cam_data.type = "ORTHO"
    return cam


def shot(scn, cam, path, angle_deg=0, ortho=1.95, zc=0.86, res=(480, 720)):
    scn.render.resolution_x, scn.render.resolution_y = res
    cam.data.ortho_scale = ortho
    r = math.radians(angle_deg)
    dist = 3.0
    cam.location = (dist * math.sin(r), -dist * math.cos(r), zc)
    cam.rotation_euler = (math.radians(90), 0, r)
    scn.render.filepath = path
    bpy.ops.render.render(write_still=True)
    return path


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="build/round4/jk-girl-parts.blend")
    ap.add_argument("--bow-blend", default="build/round4/r5b-jk-girl-bow-asym.blend")
    ap.add_argument("--blend-out", default="build/round4/jk-girl-edited.blend")
    ap.add_argument("--json", default="build/round4/r2a-creative.json")
    ap.add_argument("--render-dir", default="build/round4/renders/creative")
    a = ap.parse_args(argv)
    t_all = time.perf_counter()
    timings = {}

    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(a.base))
    scn = bpy.context.scene
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    hair = bpy.data.objects["Hair001"]
    skirt = bpy.data.objects["Part_Skirt"]
    outdir = os.path.abspath(a.render_dir)
    os.makedirs(outdir, exist_ok=True)

    t0 = time.perf_counter()
    bangs = edit_bangs(hair)
    timings["bangs_s"] = round(time.perf_counter() - t0, 3)
    t0 = time.perf_counter()
    skirt_edit = edit_skirt(skirt)
    timings["skirt_s"] = round(time.perf_counter() - t0, 3)
    t0 = time.perf_counter()
    bow, removed_tie = bring_asym_bow(arm, a.bow_blend)
    timings["asym_bow_bind_s"] = round(time.perf_counter() - t0, 3)
    bow_mn, bow_mx = world_bbox(bow)
    bow_info = {
        "object": bow.name,
        "verts": len(bow.data.vertices),
        "faces": len(bow.data.polygons),
        "bbox_world": [[round(x, 4) for x in bow_mn], [round(x, 4) for x in bow_mx]],
        "height_m": round(bow_mx[2] - bow_mn[2], 4),
        "width_m": round(bow_mx[0] - bow_mn[0], 4),
        "vrm_part_tie_removed": removed_tie,
        "rigid_bone": "J_Bip_C_UpperChest",
    }

    # ---- before/after renders (rest pose) ----------------------------------
    t0 = time.perf_counter()
    cam = setup_workbench(scn)
    # bangs before/after: face closeup, toggle shape key
    hk = hair.data.shape_keys.key_blocks["Bangs_Shorten_15pct"]
    sk = skirt.data.shape_keys.key_blocks["Hem_Lengthen_50mm"]
    hk.value = 0.0
    shot(scn, cam, os.path.join(outdir, "face_before.png"), 0, 0.58, 1.44, (560, 560))
    hk.value = 1.0
    shot(scn, cam, os.path.join(outdir, "face_after_bangs.png"), 0, 0.58, 1.44, (560, 560))
    sk.value = 0.0
    shot(scn, cam, os.path.join(outdir, "skirt_before.png"), 0, 1.95, 0.86, (480, 720))
    sk.value = 1.0
    shot(scn, cam, os.path.join(outdir, "skirt_after.png"), 0, 1.95, 0.86, (480, 720))
    shot(scn, cam, os.path.join(outdir, "edited_front.png"), 0, 1.95, 0.86, (480, 720))
    shot(scn, cam, os.path.join(outdir, "edited_bow_closeup.png"), 0, 0.58, 1.30, (640, 640))
    timings["before_after_renders_s"] = round(time.perf_counter() - t0, 3)

    # ---- dynamic penetration audit: rest + 12 walk frames ------------------
    t0 = time.perf_counter()
    deps = bpy.context.evaluated_depsgraph_get()

    def measure_all():
        out = {}
        for na, nb in PAIRS:
            oa, ob = bpy.data.objects.get(na), bpy.data.objects.get(nb)
            out[f"{na}__{nb}"] = exact_cross_pairs(oa, ob, deps) if oa and ob else None
        return out

    rest_pairs = measure_all()
    walk = make_walk_action(arm)
    per_frame = {}
    for f in range(1, 13):
        scn.frame_set(f)
        deps = bpy.context.evaluated_depsgraph_get()
        per_frame[f] = measure_all()
    scn.frame_set(1)
    timings["dynamic_penetration_s"] = round(time.perf_counter() - t0, 3)

    totals = defaultdict(list)
    for f, d in per_frame.items():
        for k, v in d.items():
            if v is not None:
                totals[k].append(v)
    dyn_summary = {k: {"rest": rest_pairs[k], "min_12f": min(v), "max_12f": max(v), "mean_12f": round(sum(v) / len(v), 1)}
                   for k, v in totals.items()}

    # ---- walk renders (Workbench front + right, frames 1/4/7/10) -----------
    t0 = time.perf_counter()
    walk_renders = []
    for f in (1, 4, 7, 10):
        scn.frame_set(f)
        walk_renders.append(shot(scn, cam, os.path.join(outdir, f"walk_f{f:02d}_front.png"), 0, 1.95, 0.86, (480, 720)))
        walk_renders.append(shot(scn, cam, os.path.join(outdir, f"walk_f{f:02d}_right.png"), 90, 1.95, 0.86, (480, 720)))
    timings["walk_renders_s"] = round(time.perf_counter() - t0, 3)

    # cleanup camera object + orphan duplicates before save
    for o in list(bpy.data.objects):
        if o.type == "CAMERA" and o.name.startswith("CreativeCam"):
            bpy.data.objects.remove(o, do_unlink=True)
    try:
        bpy.data.orphans_purge(do_recursive=True)
    except Exception:
        pass
    scn.frame_set(1)

    # ---- save + reopen check ------------------------------------------------
    t0 = time.perf_counter()
    blend_out = os.path.abspath(a.blend_out)
    bpy.ops.wm.save_as_mainfile(filepath=blend_out)
    timings["save_blend_s"] = round(time.perf_counter() - t0, 3)
    bpy.ops.wm.open_mainfile(filepath=blend_out)
    arm2 = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    hair2 = bpy.data.objects["Hair001"]
    skirt2 = bpy.data.objects["Part_Skirt"]
    act2 = arm2.animation_data.action if arm2.animation_data else None
    reopen = {
        "mesh_objects": sorted(o.name for o in bpy.data.objects if o.type == "MESH"),
        "hair_shape_keys": [k.name for k in hair2.data.shape_keys.key_blocks] if hair2.data.shape_keys else [],
        "skirt_shape_keys": [k.name for k in skirt2.data.shape_keys.key_blocks] if skirt2.data.shape_keys else [],
        "bow_object": "Part_Bow_Asym" if "Part_Bow_Asym" in bpy.data.objects else None,
        "tie_object_removed": "Part_Tie" not in bpy.data.objects,
        "action": act2.name if act2 else None,
        "frame_range": [bpy.context.scene.frame_start, bpy.context.scene.frame_end],
        "fps": bpy.context.scene.render.fps,
        "armature_bones": len(arm2.data.bones),
    }
    timings["total_s"] = round(time.perf_counter() - t_all, 3)

    doc = {
        "schema": "r2a-creative/v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "base_blend": a.base,
        "edits": {
            "bangs_shorten_15pct": bangs,
            "skirt_lengthen_50mm": skirt_edit,
            "asymmetric_bow": bow_info,
            "walk_12f": walk,
        },
        "dynamic_penetration": {
            "method": "evaluated depsgraph triangle surfaces; BVH overlap candidates + exact engine.geometry_math.triangles_intersect; ordered (a_idx,b_idx) dedupe",
            "rest": rest_pairs,
            "summary_over_12_frames": dyn_summary,
            "per_frame": {str(f): per_frame[f] for f in per_frame},
        },
        "renders": {
            "dir": os.path.relpath(outdir),
            "before_after": ["face_before.png", "face_after_bangs.png", "skirt_before.png", "skirt_after.png",
                             "edited_front.png", "edited_bow_closeup.png"],
            "walk": [os.path.basename(p) for p in walk_renders],
        },
        "outputs": {"blend": os.path.relpath(blend_out)},
        "reopen_check": reopen,
        "timings_s": timings,
        "limitations": [
            "Bangs/skirt are single shape keys (fully reversible in Blender, no re-rig, no cloth sim).",
            "Asymmetric bow is a new parametric variant (bow_asym.json) rigidly bound to UpperChest; it is not cloth.",
            "Walk is a 12-frame keyed pose cycle (legs/arms about world X only; no root motion, no hip bob, no spring-bone physics on twin tails/skirt).",
            "Socks are baked into the body-skin texture atlas (no independent sock/short-boot mesh on this asset); short-boot/over-knee replacements are NOT done here.",
            "Dynamic penetration counts are exact surface intersections, not a judgement of whether the intersection is visually acceptable.",
        ],
    }
    with open(a.json, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=1)
    print("CREATIVE_OK", a.json, "bangs_moved", bangs["verts_moved"], "skirt_moved", skirt_edit["verts_moved"],
          "bow", bow_info["verts"], "walk_frames", 12, "total_s", timings["total_s"])


if __name__ == "__main__":
    main()
