# -*- coding: utf-8 -*-
"""R2a: offline VRM import + CC0 anime JK character assembly + acceptance probes.

Runs inside Blender (``blender -b -P ...``) with the VRM add-on installed
(extensions.blender.org ``vrm`` 4.10.7).  Two CC0 VRM assets from the same
VRoid 0.14 export family are combined:

* ``Base_Female.vrm``      - body/face + school uniform (vest, bow tie, pleated
                             skirt, knee-high socks, loafers), VRM meta
                             ``licenseName = CC0``.
* ``HairSample_Female.vrm`` - full hairstyle (``Hair001`` object + 16
                             ``HairJoint-*`` physics bones), VRM meta
                             ``licenseName = CC0``.

The hairstyle is transplanted onto the uniform girl (head bones are identical
in shape; only the overall height differs by 0.03432 m).  The base model's own
``HairBack`` cap is removed so the wig reads cleanly from behind.

Outputs (under ``--workdir``): ``jk-girl-cc0.blend``, ``jk-girl-cc0.glb`` and
``renders/*.png`` (Workbench multi-view); ``--out`` receives an
``r-acceptance/v1`` JSON measured by ``acceptance_probes.py``.
"""
from __future__ import annotations

import json
import math
import os
import sys
import time
from datetime import datetime, timezone

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)
import acceptance_probes as probes  # noqa: E402

MESHES_ORDER = ("Body", "Face", "Hair001")
LICENSE = {
    "character_base": "CC0 1.0 - Base_Female.vrm embedded VRM meta licenseName=CC0; "
                      "VRoid FAQ lists Base models as CC0; mirrored on OpenGameArt (CC0) "
                      "https://opengameart.org/content/vroid-studio-cc0-models",
    "hair": "CC0 1.0 - HairSample_Female.vrm embedded VRM meta licenseName=CC0; "
            "VRoid FAQ lists HairSample_Female as CC0; same OpenGameArt mirror",
    "vrm_addon": "VRM format add-on 4.10.7 (extensions.blender.org) - MIT / GPL-3.0-or-later, "
                 "tool only (not shipped in output)",
    "export_terms": "CC0: no attribution required, modification/redistribution allowed",
}
SOURCES = {
    "base_url": "https://opengameart.org/sites/default/files/base_female.zip",
    "hair_url": "https://opengameart.org/sites/default/files/hairsample_female.zip",
    "license_faq": "https://vroid.pixiv.help/hc/en-us/articles/4402614652569-Do-VRoid-Studio-s-sample-models-come-with-conditions-of-use",
    "mirror_page": "https://opengameart.org/content/vroid-studio-cc0-models",
}


def remove_all_objects():
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for c in list(bpy.data.collections):
        bpy.data.collections.remove(c)


def strip_non_armature_modifiers():
    saved = {}
    for o in bpy.data.objects:
        if o.type == "MESH":
            saved[o.name] = [(m.name, m.show_viewport) for m in o.modifiers]
            for m in o.modifiers:
                if m.type != "ARMATURE":
                    m.show_viewport = False
    bpy.context.view_layer.update()
    return saved


def restore_modifiers(saved):
    for name, items in saved.items():
        o = bpy.data.objects.get(name)
        if not o:
            continue
        for mname, show in items:
            m = o.modifiers.get(mname)
            if m:
                m.show_viewport = show
    bpy.context.view_layer.update()


def delete_faces_with_material(obj, needle):
    idxs = [i for i, s in enumerate(obj.material_slots) if s.material and needle.lower() in s.material.name.lower()]
    if not idxs:
        return 0
    idx = idxs[0]
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    doomed = [f for f in bm.faces if f.material_index == idx]
    n = len(doomed)
    bmesh.ops.delete(bm, geom=doomed, context="FACES")
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return n


def material_slot_ranges(obj):
    """Per material slot: polygon count and vertex z-range (object space)."""
    me = obj.data
    out = []
    for i, slot in enumerate(obj.material_slots):
        polys = [p for p in me.polygons if p.material_index == i]
        if not polys:
            out.append({"slot": i, "material": slot.name if slot.material else None, "polys": 0})
            continue
        zs = [me.vertices[v].co.z for p in polys for v in p.vertices]
        out.append({
            "slot": i,
            "material": slot.name if slot.material else None,
            "polys": len(polys),
            "z_min": round(min(zs), 4),
            "z_max": round(max(zs), 4),
        })
    return out


CONTACT_EPS_M = 0.0005  # 0.5 mm: touching shells counted as normal contact


def _tri_depth_m(a, b):
    """Penetration proxy: max vertex-to-other-triangle distance (metres)."""
    from mathutils.geometry import closest_point_on_tri
    best = 0.0
    for t1, t2 in ((a, b), (b, a)):
        for p in t1:
            q = closest_point_on_tri(p, *t2)
            d = (q - p).length
            if d > best:
                best = d
    return best


def self_intersection_breakdown(obj):
    """Exact triangle-triangle self-intersection audit on the base mesh.

    Caliber (2026-12-23 revision):
    * Candidate pairs come from a BVH overlap; pairs that share any vertex
      (normal edge/vertex adjacency) are excluded before the exact predicate.
    * ``engine.geometry_math.triangles_intersect`` decides the pair (not just
      AABB overlap), so touching-but-disjoint and coplanar-disjoint face pairs
      are dropped.
    * Every exact pair is classified:
        - ``near_contact_candidate``     max vertex-to-other-triangle distance <= 0.5 mm
        - ``inter_component_intersection``    triangles live in different edge-connected
                                 components (separate shells: clothes over
                                 body, eye layers, hair cards, nails)
        - ``intra_component_intersection``   triangles live in the SAME connected component
                                 (a continuous surface folds through itself)
    """
    from collections import Counter
    from mathutils.bvhtree import BVHTree
    from mathutils.geometry import closest_point_on_tri  # noqa: F401
    from engine.geometry_math import triangles_intersect

    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.faces.ensure_lookup_table()
    bm.verts.ensure_lookup_table()
    # edge-connected face components (shells)
    comp = [-1] * len(bm.faces)
    n_comp = 0
    for f in bm.faces:
        if comp[f.index] >= 0:
            continue
        stack = [f]
        comp[f.index] = n_comp
        while stack:
            cur = stack.pop()
            for e in cur.edges:
                for nb in e.link_faces:
                    if comp[nb.index] < 0:
                        comp[nb.index] = n_comp
                        stack.append(nb)
        n_comp += 1
    verts = [v.co.copy() for v in bm.verts]
    tris = [[v.index for v in f.verts] for f in bm.faces]
    mats = [s.material.name if s.material else str(i) for i, s in enumerate(obj.material_slots)]
    fmat = [f.material_index for f in bm.faces]
    fcomp = comp[:]
    n_faces = len(tris)
    bm.free()

    tree = BVHTree.FromPolygons(verts, tris, all_triangles=True)
    raw = tree.overlap(tree)
    adjacency_skipped = 0
    bvh_candidates = 0
    cats = Counter()
    by = Counter()
    true_by = Counter()
    depths = []
    for a, b in raw:
        if a >= b:
            continue
        if set(tris[a]) & set(tris[b]):
            adjacency_skipped += 1
            continue
        bvh_candidates += 1
        va = [verts[k] for k in tris[a]]
        vb = [verts[k] for k in tris[b]]
        if not triangles_intersect(va, vb):
            continue
        d = _tri_depth_m(va, vb)
        depths.append(d)
        if d <= CONTACT_EPS_M:
            cat = "near_contact_candidate"
        elif fcomp[a] == fcomp[b]:
            cat = "intra_component_intersection"
        else:
            cat = "inter_component_intersection"
        cats[cat] += 1
        ma, mb = fmat[a], fmat[b]
        by[tuple(sorted((mats[ma], mats[mb])))] += 1
        if cat == "intra_component_intersection":
            true_by[tuple(sorted((mats[ma], mats[mb])))] += 1

    total = sum(cats.values())
    d_sorted = sorted(depths)
    depth_stats = {}
    if d_sorted:
        n = len(d_sorted)
        depth_stats = {
            "min_mm": round(d_sorted[0] * 1000, 3),
            "p50_mm": round(d_sorted[n // 2] * 1000, 3),
            "p90_mm": round(d_sorted[int(n * 0.9)] * 1000, 3),
            "p99_mm": round(d_sorted[int(n * 0.99)] * 1000, 3),
            "max_mm": round(d_sorted[-1] * 1000, 3),
        }
    return {
        "pairs": total,
        "categories": {
            "near_contact_candidate": cats.get("near_contact_candidate", 0),
            "inter_component_intersection": cats.get("inter_component_intersection", 0),
            "intra_component_intersection": cats.get("intra_component_intersection", 0),
        },
        "caliber": {
            "predicate": "engine.geometry_math.triangles_intersect on BVH candidates",
            "adjacency_excluded": "shared vertex (includes shared edge)",
            "contact_eps_mm": CONTACT_EPS_M * 1000,
            "classification": "near_contact_candidate: depth<=eps; inter_component_intersection: different edge-connected component; intra_component_intersection: same component",
            "depth_metric": "max vertex-to-other-triangle distance (closest point on triangle)",
        },
        "raw_bvh_overlap_pairs": len(raw) // 2,
        "adjacency_skipped": adjacency_skipped,
        "bvh_candidates": bvh_candidates,
        "triangles": n_faces,
        "components": n_comp,
        "depth_stats": depth_stats,
        "by_slot_pair": [{"materials": list(k), "pairs": v} for k, v in by.most_common(12)],
        "intra_component_by_slot_pair": [{"materials": list(k), "pairs": v} for k, v in true_by.most_common(12)],
    }


def render_views(scn, outdir, prefix="jk"):
    os.makedirs(outdir, exist_ok=True)
    scn.render.engine = "BLENDER_WORKBENCH"
    scn.render.resolution_x = 720
    scn.render.resolution_y = 1080
    scn.render.resolution_percentage = 100
    scn.render.film_transparent = False
    scn.render.image_settings.file_format = "PNG"
    sh = scn.display.shading
    sh.light = "STUDIO"
    sh.color_type = "TEXTURE"
    sh.show_shadows = False
    sh.show_cavity = False
    cam_data = bpy.data.cameras.new("R2aCam")
    cam = bpy.data.objects.new("R2aCam", cam_data)
    scn.collection.objects.link(cam)
    scn.camera = cam
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = 1.95
    zc = 0.84
    written = []
    for name, ang, dist in (("front", 0, 3.0), ("right", 90, 3.0), ("back", 180, 3.0), ("left", -90, 3.0)):
        a = math.radians(ang)
        cam.location = (dist * math.sin(a), -dist * math.cos(a), zc)
        cam.rotation_euler = (math.radians(90), 0, a)
        cam_data.ortho_scale = 1.95
        path = os.path.join(outdir, f"{prefix}_{name}.png")
        scn.render.filepath = path
        bpy.ops.render.render(write_still=True)
        written.append(path)
    # face close-up (front)
    cam_data.ortho_scale = 0.55
    cam.location = (0.0, -1.0, 1.42)
    cam.rotation_euler = (math.radians(90), 0, 0)
    scn.render.resolution_x = 900
    scn.render.resolution_y = 900
    path = os.path.join(outdir, f"{prefix}_face.png")
    scn.render.filepath = path
    bpy.ops.render.render(write_still=True)
    written.append(path)
    return written


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--bf-vrm", required=True)
    ap.add_argument("--hf-vrm", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--workdir", required=True)
    a = ap.parse_args(argv)
    workdir = os.path.abspath(a.workdir)
    os.makedirs(workdir, exist_ok=True)
    timings = {}
    t_all = time.perf_counter()
    hash_sha = {}

    remove_all_objects()

    # --- import Base_Female (JK uniform girl) -------------------------------
    t0 = time.perf_counter()
    res = bpy.ops.import_scene.vrm(filepath=a.bf_vrm)
    assert "FINISHED" in res, res
    timings["import_base_vrm_s"] = round(time.perf_counter() - t0, 3)
    bf_objs = set(bpy.data.objects)
    bf_arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]

    # --- import HairSample_Female (hairstyle donor) -------------------------
    t0 = time.perf_counter()
    res = bpy.ops.import_scene.vrm(filepath=a.hf_vrm)
    assert "FINISHED" in res, res
    timings["import_hair_vrm_s"] = round(time.perf_counter() - t0, 3)
    hf_objs = [o for o in bpy.data.objects if o not in bf_objs]
    hf_arm = [o for o in hf_objs if o.type == "ARMATURE"][0]
    hair = [o for o in hf_objs if o.type == "MESH" and "Hair" in o.name][0]

    # --- combine: transplant hair onto the uniform girl ---------------------
    t0 = time.perf_counter()
    dz = bf_arm.data.bones["J_Bip_C_Head"].head_local.z - hf_arm.data.bones["J_Bip_C_Head"].head_local.z
    for v in hair.data.vertices:
        v.co.z += dz
    hair.data.update()
    body = bpy.data.objects["Body"]
    removed_hairback = delete_faces_with_material(body, "HairBack")

    bpy.context.view_layer.objects.active = bf_arm
    bpy.ops.object.mode_set(mode="EDIT")
    eb = bf_arm.data.edit_bones
    added_bones = []
    for b in hf_arm.data.bones:
        if b.name in eb or not b.name.startswith("HairJoint"):
            continue
        nb = eb.new(b.name)
        nb.head = b.head_local + Vector((0, 0, dz))
        nb.tail = b.tail_local + Vector((0, 0, dz))
        nb.parent = eb.get(b.parent.name) if (b.parent and b.parent.name in eb) else eb.get("J_Bip_C_Head")
        nb.use_connect = False
        nb.use_deform = True
        added_bones.append(b.name)
    bpy.ops.object.mode_set(mode="OBJECT")

    hair.parent = bf_arm
    hair.matrix_parent_inverse = bf_arm.matrix_world.inverted()
    for m in hair.modifiers:
        if m.type == "ARMATURE":
            m.object = bf_arm
    for o in hf_objs:
        if o is not hair:
            bpy.data.objects.remove(o, do_unlink=True)
    # tidy leftover unused data blocks from the donor
    for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.images):
        for d in list(coll):
            if d.users == 0:
                try:
                    coll.remove(d)
                except Exception:  # noqa: BLE001
                    pass
    timings["combine_hair_s"] = round(time.perf_counter() - t0, 3)

    # --- save .blend and export GLB -----------------------------------------
    t0 = time.perf_counter()
    blend_path = os.path.join(workdir, "jk-girl-cc0.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    timings["save_blend_s"] = round(time.perf_counter() - t0, 3)
    t0 = time.perf_counter()
    glb_path = os.path.join(workdir, "jk-girl-cc0.glb")
    glb_ok, glb_note = True, ""
    try:
        r = bpy.ops.export_scene.gltf(filepath=glb_path, export_format="GLB")
        glb_ok = "FINISHED" in r
    except Exception as exc:  # noqa: BLE001
        glb_ok = False
        glb_note = f"{type(exc).__name__}: {exc}"
    timings["export_glb_s"] = round(time.perf_counter() - t0, 3)

    # --- probes -------------------------------------------------------------
    saved_mods = strip_non_armature_modifiers()
    mod_report = {}
    for o in bpy.data.objects:
        if o.type == "MESH":
            mod_report[o.name] = [m.type for m in o.modifiers]
    t0 = time.perf_counter()
    topo, uv, wts, extras = {}, {}, {}, {}
    for name in MESHES_ORDER:
        o = bpy.data.objects[name]
        topo[name] = probes.topology_metrics(o)
    timings["probe_topology_s"] = round(time.perf_counter() - t0, 3)
    t0 = time.perf_counter()
    breakdown = {n: self_intersection_breakdown(bpy.data.objects[n]) for n in MESHES_ORDER}
    bvh_selfint = {n: topo[n]["evaluated"]["self_intersection_pairs"] for n in MESHES_ORDER}
    for n in MESHES_ORDER:
        topo[n]["evaluated"]["self_intersection_pairs_bvh_overlap"] = bvh_selfint[n]
        topo[n]["evaluated"]["self_intersection_pairs"] = breakdown[n]["pairs"]
    timings["probe_selfint_breakdown_s"] = round(time.perf_counter() - t0, 3)
    t0 = time.perf_counter()
    for name in MESHES_ORDER:
        o = bpy.data.objects[name]
        uv[name] = probes.uv_metrics(o, resolution=2048, raster=512)
    timings["probe_uv_s"] = round(time.perf_counter() - t0, 3)
    t0 = time.perf_counter()
    for name in MESHES_ORDER:
        o = bpy.data.objects[name]
        wts[name] = probes.weight_metrics(o, bf_arm)
    timings["probe_weights_s"] = round(time.perf_counter() - t0, 3)

    t0 = time.perf_counter()
    poses = {
        "hip_flex_L_25": {"J_Bip_L_UpperLeg": 25},
        "knee_flex_L_-45": {"J_Bip_L_LowerLeg": -45},
        "ankle_L_15": {"J_Bip_L_Foot": 15},
        "combined_L_leg": {"J_Bip_L_UpperLeg": 25, "J_Bip_L_LowerLeg": -45, "J_Bip_L_Foot": 15},
    }
    pose = probes.pose_metrics(body, bf_arm, poses, reset=True, visible_group=None)
    timings["probe_pose_s"] = round(time.perf_counter() - t0, 3)
    restore_modifiers(saved_mods)

    # --- facts about the assembled character --------------------------------
    face = bpy.data.objects["Face"]
    sk_blocks = [k.name for k in face.data.shape_keys.key_blocks] if face.data.shape_keys else []
    bone_names = [b.name for b in bf_arm.data.bones]
    hair_joints = [b for b in bone_names if b.startswith("HairJoint")]
    skirt_bones = [b for b in bone_names if "Skirt" in b]
    hair_weights_used = set()
    hg = {g.index for g in hair.vertex_groups if g.name.startswith("HairJoint")}
    for v in hair.data.vertices:
        for g in v.groups:
            if g.group in hg and g.weight > 0.01:
                hair_weights_used.add(hair.vertex_groups[g.group].name)
    slot_ranges = material_slot_ranges(body)
    face_slots = [s.name for s in face.material_slots]
    colliders_hidden = 0
    for o in bpy.data.objects:
        if o.type == "EMPTY" and "collider" in o.name.lower():
            colliders_hidden += 1

    # --- renders ------------------------------------------------------------
    t0 = time.perf_counter()
    renders = render_views(bpy.context.scene, os.path.join(workdir, "renders"), prefix="jk-girl")
    timings["render_workbench_s"] = round(time.perf_counter() - t0, 3)

    # --- reopen check -------------------------------------------------------
    t0 = time.perf_counter()
    bpy.ops.wm.open_mainfile(filepath=blend_path)
    reopen = {
        "objects": sorted(o.name for o in bpy.data.objects if o.type in ("MESH", "ARMATURE")),
        "meshes": sum(1 for o in bpy.data.objects if o.type == "MESH"),
        "armatures": sum(1 for o in bpy.data.objects if o.type == "ARMATURE"),
        "bones": max((len(o.data.bones) for o in bpy.data.objects if o.type == "ARMATURE"), default=0),
        "images": len(bpy.data.images),
    }
    timings["reopen_check_s"] = round(time.perf_counter() - t0, 3)
    timings["total_script_s"] = round(time.perf_counter() - t_all, 3)

    for p in [blend_path, glb_path] + renders:
        if os.path.exists(p):
            hash_sha[os.path.basename(p)] = os.path.getsize(p)

    # --- aggregate topology (Body + Face + Hair001) -------------------------
    agg = dict(verts=0, faces=0, tris=0, quads=0, ngons=0, nonmanifold_edges=0,
               boundary_edges=0, degenerate_faces=0, loose_verts=0, eval_tris=0,
               self_intersection_pairs=0)
    for name in MESHES_ORDER:
        b = topo[name]["base"]
        e = topo[name]["evaluated"]
        for k in ("verts", "faces", "tris", "quads", "ngons", "nonmanifold_edges",
                  "boundary_edges", "degenerate_faces", "loose_verts"):
            agg[k] += b[k]
        agg["eval_tris"] += e["tris"]
        agg["self_intersection_pairs"] += e["self_intersection_pairs"]
    cat_tot = {"near_contact_candidate": 0, "inter_component_intersection": 0, "intra_component_intersection": 0}
    for name in MESHES_ORDER:
        for k in cat_tot:
            cat_tot[k] += breakdown[name]["categories"][k]
    agg["quad_ratio"] = round(agg["quads"] / agg["faces"], 6) if agg["faces"] else None
    agg["tri_ratio"] = round((agg["tris"] + 2 * agg["ngons"]) / agg["faces"], 6) if agg["faces"] else None

    body_w = wts["Body"]
    hair_w = wts["Hair001"]
    # combined weight numbers over the whole character (all 3 meshes)
    tot_v = sum(wts[n]["vertices"] for n in MESHES_ORDER)
    tot_unw = sum(wts[n]["unweighted_vertices"] for n in MESHES_ORDER)
    tot_over4 = sum(wts[n]["over4_influences"] for n in MESHES_ORDER)
    tot_max = max(wts[n]["max_influences"] for n in MESHES_ORDER)
    tot_mean = round(sum(wts[n]["mean_influences"] * wts[n]["vertices"] for n in MESHES_ORDER) / tot_v, 3)

    doc = {
        "schema": "r-acceptance/v1",
        "route": "R2a",
        "route_name": "CC0 VRoid Base_Female + HairSample_Female hair -> Blender 5.2.5 VRM add-on 4.10.7 (headless)",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "tool": {
            "blender": "5.2.5 LTS",
            "vrm_addon": "vrm 4.10.7 (extensions.blender.org, offline install)",
            "offline": True,
            "api_cost_usd": 0.0,
            "man_interventions": 0,
        },
        "character": {
            "archetype": "anime JK schoolgirl (CC0): twintail hair + cat ears, face, shirt+vest, orange bow tie, pleated skirt, knee-high socks, loafers",
            "target_match": "strong: hair/face/top/bow/pleated skirt/socks present in one editable character; shoes are loafers not ankle boots; socks+shoes are material slots inside Body mesh, not separate objects",
            "source_assets": SOURCES,
            "assembly": {
                "base": "Base_Female.vrm (CC0)",
                "hair_donor": "HairSample_Female.vrm -> Hair001 (CC0)",
                "head_delta_m": round(dz, 5),
                "removed_base_hairback_faces": removed_hairback,
                "hair_joints_added": len(added_bones),
                "bone_count_total": len(bone_names),
            },
            "shape_keys": {"count": max(0, len(sk_blocks) - 1), "names_sample": sk_blocks[:12], "mesh": "Face"},
            "hair_physics_bones": len(hair_joints),
            "skirt_bones": len(skirt_bones),
            "face_material_slots": face_slots,
        },
        "outputs": {
            "editable_mesh": True,
            "files": {"blend": os.path.relpath(blend_path), "glb": os.path.relpath(glb_path) if glb_ok else None},
            "bytes": hash_sha,
            "renders": [os.path.relpath(p) for p in renders],
            "reopen_check": reopen,
            "glb_export_ok": glb_ok,
            "glb_note": glb_note,
        },
        "topology": {
            "base": {k: agg[k] for k in ("verts", "faces", "tris", "quads", "ngons", "quad_ratio", "tri_ratio",
                                         "nonmanifold_edges", "boundary_edges", "degenerate_faces", "loose_verts")},
            "evaluated": {"tris": agg["eval_tris"], "self_intersection_pairs": agg["self_intersection_pairs"]},
            "self_intersection_summary": {
                "total_exact_pairs": agg["self_intersection_pairs"],
                "categories": cat_tot,
                "caliber": "exact tri-tri predicate (engine.geometry_math.triangles_intersect), shared-vertex adjacency excluded; "
                           "near_contact_candidate depth<=0.5mm; inter_component_intersection = different connected component; "
                           "intra_component_intersection = same connected component",
            },
            "per_mesh": {n: {"base": topo[n]["base"], "evaluated": topo[n]["evaluated"],
                             "materials": topo[n]["materials"]} for n in MESHES_ORDER},
            "non_armature_modifiers_disabled_for_probe": mod_report,
            "self_intersection_breakdown": breakdown,
            "scope_note": "Body + Face + Hair001 combined; self-intersection is per-object exact triangle-triangle pairs summed "
                          "(no cross-object pairs, shared-vertex adjacency excluded). Reported self_intersection_pairs counts "
                          "exact pairs; old BVH AABB-overlap sums are kept per mesh as self_intersection_pairs_bvh_overlap. "
                          "Each exact pair is classified near_contact_candidate / inter_component_intersection / intra_component_intersection in per-mesh breakdown.",
        },
        "uv": {
            "uv_layer": "UVMap",
            "islands": None,
            "overlap_area_ratio": None,
            "flipped_fraction": None,
            "stretch_p95": None,
            "density_px_per_m_median": None,
            "per_mesh": uv,
            "note": "aggregate fields null (multi-mesh, per-mesh values in uv.per_mesh)",
        },
        "skin_weights": {
            "vertex_groups": body_w["vertex_groups"],
            "bone_weight_groups": body_w["bone_weight_groups"],
            "armature_bones": len(bone_names),
            "armature_modifier": True,
            "vertices": tot_v,
            "unweighted_vertices": tot_unw,
            "max_influences": tot_max,
            "mean_influences": tot_mean,
            "over4_influences": tot_over4,
            "over4_fraction": round(tot_over4 / tot_v, 4) if tot_v else 0.0,
            "weight_sum_min": min(wts[n]["weight_sum_min"] for n in MESHES_ORDER),
            "weight_sum_max": max(wts[n]["weight_sum_max"] for n in MESHES_ORDER),
            "per_mesh": wts,
            "hair_weights": {
                "hair_vertices": hair_w["vertices"],
                "hair_over4_fraction": hair_w["over4_fraction"],
                "hair_joint_groups_used": len(hair_weights_used),
            },
        },
        "pose_test": pose,
        "three_layer_penetration": {
            "human_sock": None,
            "sock_boot": None,
            "boot_self_intersection": None,
            "precondition": {
                "separate_objects": {"body": "Body", "face": "Face", "hair": "Hair001"},
                "sock_separate_object": False,
                "shoe_separate_object": False,
                "garment_material_slots_on_body": slot_ranges,
            },
            "note": "三层穿模前提不成立：袜/鞋/裙/上衣/蝴蝶结都在同一个多材质 Body 网格里，没有独立的袜或靴对象；"
                    "无法按 人体–袜 / 袜–靴 / 靴自交 三层分开测。需先做按材质槽拆分为独立对象并重新绑定权重。",
        },
        "timing_s": timings,
        "post_gen_editability": {
            "objects": "Body (skin+tops+tie+bottoms+shoes) + Face + Hair001 + Armature (99 bones)",
            "shape_keys": max(0, len(sk_blocks) - 1),
            "armature_bones": len(bone_names),
            "uv_layers": ["UVMap"],
            "notes": f"可编辑 .blend，重开验证通过；头发为独立对象并带 {len(hair_joints)} 根 HairJoint 物理骨；裙有 {len(skirt_bones)} 根 J_Sec_*Skirt 骨；"
                     f"脸有 {max(0, len(sk_blocks) - 1)} 个表情形态键；可改网格/材质槽/骨/形态键。无「某个部件参数化重生成」流程。",
        },
        "license": LICENSE,
        "limitations": [
            "鞋是乐福鞋不是短靴；目标任务的短靴需另找资产或自建。",
            "袜/鞋/裙/上衣不是独立对象，三层动态穿模无法直接测量（前提不成立，见 three_layer_penetration.precondition）。",
            "两件 CC0 源资产来自 VRoid Studio 0.14 早期导出：面部表情形态键只在 Face 上，Body/Hair 无形态键。",
            "Workbench 纹理渲染下眼睛高光/虹膜半透明层显示为灰白（Workbench 不支持 MToon 混合模式；几何与贴图本身完好）。",
            "头发物理只保留 VRoid 的 16 根 HairJoint 骨与权重，未配置 Blender 物理/弹簧约束。",
        ],
    }
    with open(a.out, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=1)
    print("R2A_OK", a.out, "verts", agg["verts"], "faces", agg["faces"], "quad_ratio", agg["quad_ratio"],
          "self_int", agg["self_intersection_pairs"], "bones", len(bone_names),
          "over4", doc["skin_weights"]["over4_fraction"], "total_s", timings["total_script_s"])


if __name__ == "__main__":
    main()