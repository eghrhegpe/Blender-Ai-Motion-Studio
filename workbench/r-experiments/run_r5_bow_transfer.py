# -*- coding: utf-8 -*-
"""R5 minimal: transplant a Motion Studio course-made bow onto the CC0 VRM girl.

Task under test (R5): can knowledge produced by Motion Studio's own courses
replace a garment part on a *mature* external anime character?  We use the
``bow`` course artifact (build/bow/preview/output/bow/model.blend: 束带 +
蝴蝶结 + 飘带, 78 步) as the incoming part, drop it onto the VRM girl's chest
(removing her original bow-tie material faces from the Body mesh), bind it
rigidly to the same bone her tie uses (``J_Bip_C_UpperChest``) and report:

* scale / placement (how much manual fitting was needed),
* topology of the incoming part (after its BEVEL/SUBSURF/MIRROR/SOLIDIFY),
* cross-object intersection pairs against Body at rest and under a spine pose,
* rigid-follow check (does the bow move with the chest, edge stretch 1.0),
* the engine gap: Motion Studio's command catalog has zero import/export
  verbs, so this glue lives in workbench code, not in engine/.

Run inside Blender:
  blender -b -P workbench/r-experiments/run_r5_bow_transfer.py -- \
    --base build/round4/jk-girl-cc0.blend \
    --bow build/bow/preview/output/bow/model.blend \
    --blend-out build/round4/r5-jk-girl-ms-bow.blend \
    --json-out build/round4/r5-bow-transfer.json \
    --render-dir build/round4/renders
"""
from __future__ import annotations

import json
import math
import os
import sys
import time
from collections import Counter
from datetime import datetime, timezone

import bmesh
import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import acceptance_probes as probes  # noqa: E402


def world_bbox(obj):
    me = obj.data
    mw = obj.matrix_world
    cos = [mw @ v.co for v in me.vertices]
    mn = Vector((min(c.x for c in cos), min(c.y for c in cos), min(c.z for c in cos)))
    mx = Vector((max(c.x for c in cos), max(c.y for c in cos), max(c.z for c in cos)))
    return mn, mx


def delete_material_faces(obj, needle):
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


def triangulated_tree(obj):
    deps = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(deps)
    me = ev.to_mesh()
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.transform(obj.matrix_world)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    tree = BVHTree.FromBMesh(bm)
    bm.free()
    ev.to_mesh_clear()
    return tree


def cross_pairs(a, b):
    """Unique cross-object intersect pairs.

    Indices of ``a`` and ``b`` are separate namespaces: keep the ordered
    ``(idx_a, idx_b)`` tuple.  (An earlier revision collapsed them through
    ``(min, max)`` which could merge distinct pairs, e.g. (5, 9) with (9, 5).)
    """
    ta, tb = triangulated_tree(a), triangulated_tree(b)
    return len({(x, y) for x, y in ta.overlap(tb)})


def render(scn, outdir, prefix):
    os.makedirs(outdir, exist_ok=True)
    scn.render.engine = "BLENDER_WORKBENCH"
    scn.render.resolution_percentage = 100
    scn.render.image_settings.file_format = "PNG"
    sh = scn.display.shading
    sh.light = "STUDIO"
    sh.color_type = "TEXTURE"
    sh.show_shadows = False
    sh.show_cavity = False
    cam_data = bpy.data.cameras.new("R5Cam")
    cam = bpy.data.objects.new("R5Cam", cam_data)
    scn.collection.objects.link(cam)
    scn.camera = cam
    cam_data.type = "ORTHO"
    written = []
    for name, ang, ortho, cx, cy, cz, rx, ry in (
        ("front", 0, 1.95, 0, -3.0, 0.84, 720, 1080),
        ("right", 90, 1.95, 3.0, 0.0, 0.84, 720, 1080),
        ("threequarter", 35, 1.95, 1.72, -2.46, 0.84, 720, 1080),
        ("bow_closeup", 0, 0.55, 0, -1.0, 1.28, 900, 900),
    ):
        scn.render.resolution_x = rx
        scn.render.resolution_y = ry
        if ang in (0, 180):
            cam.location = (cx, cy, cz)
            cam.rotation_euler = (math.radians(90), 0, 0)
        else:
            a = math.radians(ang)
            cam.location = (3.0 * math.sin(a), -3.0 * math.cos(a), cz)
            cam.rotation_euler = (math.radians(90), 0, a)
        cam_data.ortho_scale = ortho
        path = os.path.join(outdir, f"{prefix}_{name}.png")
        scn.render.filepath = path
        bpy.ops.render.render(write_still=True)
        written.append(path)
    return written


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--bow", required=True)
    ap.add_argument("--blend-out", required=True)
    ap.add_argument("--json-out", required=True)
    ap.add_argument("--render-dir", required=True)
    ap.add_argument("--bow-label", default="courses/bow/bow.json (78 steps, 5 chapters)")
    ap.add_argument("--bow-artifact-label", default="build/bow/preview/output/bow/model.blend (via `python3 studio.py preview bow`)")
    a = ap.parse_args(argv)
    timings = {}
    t_all = time.perf_counter()
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(a.base))
    body = bpy.data.objects["Body"]
    arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]

    # --- measure the VRM's own bow-tie region -------------------------------
    tie_idx = [i for i, s in enumerate(body.material_slots) if s.material and "Accessory_Tie" in s.material.name][0]
    tie_vs = set()
    for p in body.data.polygons:
        if p.material_index == tie_idx:
            tie_vs.update(p.vertices)
    mw = body.matrix_world
    tie_cos = [mw @ body.data.vertices[v].co for v in tie_vs]
    tx = [c.x for c in tie_cos]
    ty = [c.y for c in tie_cos]
    tz = [c.z for c in tie_cos]
    tie = {
        "polys": sum(1 for p in body.data.polygons if p.material_index == tie_idx),
        "verts": len(tie_vs),
        "width_m": round(max(tx) - min(tx), 4),
        "height_m": round(max(tz) - min(tz), 4),
        "x_center": round((max(tx) + min(tx)) / 2, 4),
        "y_front": round(min(ty), 4),
        "y_center": round((max(ty) + min(ty)) / 2, 4),
        "z_center": round((max(tz) + min(tz)) / 2, 4),
    }
    # which bone drives the VRM tie (weights > 0.1)
    gsum = Counter()
    for v in tie_vs:
        for g in body.data.vertices[v].groups:
            if g.weight > 0.1:
                gsum[body.vertex_groups[g.group].name] += g.weight
    tie_bone = gsum.most_common(1)[0][0]
    tie["dominant_bone"] = tie_bone

    # --- append + flatten the Motion Studio bow course artifact -------------
    t0 = time.perf_counter()
    with bpy.data.libraries.load(os.path.abspath(a.bow), link=False) as (src, dst):
        dst.objects = [n for n in src.objects]
    bow_objs = []
    for o in dst.objects:
        if o is not None and o.type == "MESH":
            bpy.context.scene.collection.objects.link(o)
            bow_objs.append(o)
    parts = []
    for o in bow_objs:
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.convert(target="MESH")  # applies BEVEL / SUBSURF / MIRROR / SOLIDIFY
        parts.append({"name": o.name, "verts": len(o.data.vertices), "faces": len(o.data.polygons),
                      "modifiers_baked": True})
    bpy.ops.object.select_all(action="DESELECT")
    for o in bow_objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = bow_objs[0]
    bpy.ops.object.join()
    bow = bpy.context.view_layer.objects.active
    bow.name = "MS_Bow"
    bow.data.name = "MS_Bow"
    timings["append_and_bake_bow_s"] = round(time.perf_counter() - t0, 3)

    # --- fit: uniform scale to the VRM tie width, centre on tie -------------
    mn, mx = world_bbox(bow)
    w = mx.x - mn.x
    h = mx.z - mn.z
    s = tie["width_m"] / w
    cx0, cz0 = (mn.x + mx.x) / 2, (mn.z + mx.z) / 2
    cy0 = (mn.y + mx.y) / 2
    target = Vector((tie["x_center"], tie["y_center"] - 0.004, tie["z_center"] + 0.006))
    M = (Matrix.Translation(target)
         @ Matrix.Diagonal((s, s, s, 1.0))
         @ Matrix.Translation(Vector((-cx0, -cy0, -cz0))))
    bow.data.transform(M)
    bow.matrix_world = Matrix.Identity(4)
    bow.data.update()
    bmn, bmx = world_bbox(bow)
    fit = {
        "course_bbox_m": {"min": [round(x, 4) for x in mn], "max": [round(x, 4) for x in mx], "width": round(w, 4), "height": round(h, 4)},
        "uniform_scale": round(s, 5),
        "translation": [round(x, 4) for x in target],
        "placed_bbox_m": {"min": [round(x, 4) for x in bmn], "max": [round(x, 4) for x in bmx]},
        "manual_parameters": ["uniform_scale", "x/y/z_translation"],
        "manual_fit_steps": 1,
        "fit_method": "uniform scale to VRM tie width (width match, aspect kept), centre on tie bbox centre, 4 mm forward, 6 mm up",
    }

    # --- replace: drop the VRM's original tie faces, bind the new bow -------
    removed = delete_material_faces(body, "Accessory_Tie")
    bow.parent = arm
    bow.matrix_parent_inverse = arm.matrix_world.inverted()
    vg = bow.vertex_groups.new(name=tie_bone)
    vg.add(list(range(len(bow.data.vertices))), 1.0, "REPLACE")
    mod = bow.modifiers.new(name="Armature", type="ARMATURE")
    mod.object = arm

    # --- measurements --------------------------------------------------------
    t0 = time.perf_counter()
    bow_topo = probes.topology_metrics(bow)
    timings["probe_bow_topology_s"] = round(time.perf_counter() - t0, 3)
    t0 = time.perf_counter()
    bow_w = probes.weight_metrics(bow, arm)
    # geometric asymmetry of the placed bow: compare left/right half silhouettes
    lv = [bow.matrix_world @ v.co for v in bow.data.vertices if (bow.matrix_world @ v.co).x < 0]
    rv = [bow.matrix_world @ v.co for v in bow.data.vertices if (bow.matrix_world @ v.co).x >= 0]
    asym = {
        "left_verts": len(lv), "right_verts": len(rv),
        "left_z_height_m": round(max(p.z for p in lv) - min(p.z for p in lv), 4) if lv else None,
        "right_z_height_m": round(max(p.z for p in rv) - min(p.z for p in rv), 4) if rv else None,
        "left_x_span_m": round(max(p.x for p in lv) - min(p.x for p in lv), 4) if lv else None,
        "right_x_span_m": round(max(p.x for p in rv) - min(p.x for p in rv), 4) if rv else None,
    }
    asym["height_delta_m"] = round(abs((asym["left_z_height_m"] or 0) - (asym["right_z_height_m"] or 0)), 4)
    timings["probe_bow_weights_s"] = round(time.perf_counter() - t0, 3)
    t0 = time.perf_counter()
    rest_cross = cross_pairs(bow, body)
    timings["probe_cross_bvh_s"] = round(time.perf_counter() - t0, 3)

    # rigid follow: rotate spine 15 deg about world X through its head, check bow moves and keeps shape
    rest_bow = [bow.matrix_world @ v.co for v in bow.data.vertices]
    pb = arm.pose.bones[tie_bone]
    pb.matrix_basis = probes._rotation_about_head(pb.bone, 15.0)
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    ev = bow.evaluated_get(deps)
    me_ev = ev.to_mesh()
    posed_bow = [ev.matrix_world @ v.co for v in me_ev.vertices]
    disp = [(p - r).length for p, r in zip(posed_bow, rest_bow)]
    # edge-length ratio on the bow mesh
    edges = [(e.vertices[0], e.vertices[1]) for e in me_ev.edges]
    ratios = []
    for i, j in edges:
        l0 = (rest_bow[i] - rest_bow[j]).length
        l1 = (posed_bow[i] - posed_bow[j]).length
        if l0 > 1e-9:
            ratios.append(l1 / l0)
    ev.to_mesh_clear()
    pose_cross = cross_pairs(bow, body)
    pb.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()
    rigid = {
        "pose": f"{tie_bone} +15 deg about world X",
        "max_bow_displacement_m": round(max(disp), 4),
        "moved_vertex_fraction": round(sum(1 for d in disp if d > 1e-5) / len(disp), 4),
        "edge_stretch_min": round(min(ratios), 5),
        "edge_stretch_max": round(max(ratios), 5),
        "cross_intersection_pairs_posed": pose_cross,
    }

    # --- renders + save ------------------------------------------------------
    t0 = time.perf_counter()
    renders = render(bpy.context.scene, os.path.abspath(a.render_dir), prefix="r5-ms-bow")
    timings["render_workbench_s"] = round(time.perf_counter() - t0, 3)
    t0 = time.perf_counter()
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(a.blend_out))
    timings["save_blend_s"] = round(time.perf_counter() - t0, 3)

    t0 = time.perf_counter()
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(a.blend_out))
    reopen = {
        "objects": sorted(o.name for o in bpy.data.objects if o.type in ("MESH", "ARMATURE")),
        "bow_verts": len(bpy.data.objects["MS_Bow"].data.vertices),
        "bow_parent": bpy.data.objects["MS_Bow"].parent.name if bpy.data.objects["MS_Bow"].parent else None,
        "bow_bone": tie_bone,
    }
    timings["reopen_check_s"] = round(time.perf_counter() - t0, 3)
    timings["total_script_s"] = round(time.perf_counter() - t_all, 3)

    doc = {
        "schema": "r5-transfer/v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "task": "R5 minimal - replace the VRM girl's bow tie with Motion Studio bow course artifact",
        "base_character": "build/round4/jk-girl-cc0.blend (R2a CC0 anime JK girl)",
        "incoming_part": {
            "course": a.bow_label,
            "artifact": a.bow_artifact_label,
            "objects_before_join": parts,
        },
        "vrm_tie_replaced": {**tie, "removed_body_polys": removed},
        "fit": fit,
        "bow_topology": bow_topo,
        "bow_asymmetry": asym,
        "bow_weights": bow_w,
        "cross_object_intersection_pairs_rest": rest_cross,
        "rigid_follow": rigid,
        "outputs": {"blend": a.blend_out, "renders": renders},
        "timings_s": timings,
        "reopen_check": reopen,
        "engine_gap": "engine/command_catalog.py has 0 import/export/open/save verbs (checked 68 verbs); "
                      "an external VRM cannot be brought into a Motion Studio course session, so this R5 glue is a "
                      "Blender-side workbench script. Likewise the course bow has no parameter binding to a host body: "
                      "scale/placement/weight were set by hand (1 manual fit step).",
        "limitations": [
            "Part replacement is object-level (VRM tie faces deleted, MS_Bow added as separate skinned object); "
            "it is not a parametric garment swap inside the engine.",
            "Bow is rigidly weighted (100% UpperChest) - acceptable for a bow tie, not for cloth that folds against the body.",
            "Manual fit parameters (uniform scale, translation) were chosen from bbox arithmetic, not from an automatic fitter.",
            "No UV unwrap/paint was done for the bow (course bow ships without textures; Workbench shows flat material).",
        ],
    }
    with open(a.json_out, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=1)
    print("R5_OK", a.json_out, "bow_verts", bow_topo["base"]["verts"], "bow_faces", bow_topo["base"]["faces"],
          "scale", fit["uniform_scale"], "cross_rest", rest_cross, "removed_tie_polys", removed,
          "total_s", timings["total_script_s"])


if __name__ == "__main__":
    main()