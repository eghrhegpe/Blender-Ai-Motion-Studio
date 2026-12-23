"""Merge the V02 short boots (and V03 course belt/buckle hardware) into the
R2a edited character, preserving hair, asymmetric bow, shape keys, rig and the
existing 12-frame walk action.

Run (inside Blender):
  blender -b -t 2 --python-exit-code 1 -P workbench/r-experiments/r2a_boots_transfer.py -- \
    --base build/round4/jk-girl-edited.blend \
    --boots build/Character-V02.blend \
    --boot-course build/boot-sole-native/model.blend \
    --out build/round4/jk-girl-edited-boots.blend \
    --report build/round4/r2a-boots.json

Coordinate convention: the V02 character faces +Y while the R2a character
faces -Y. Both rest meshes share the same local coordinates after Rz(180 deg),
and both rigs expose J_Bip_L/R_Foot, _ToeBase and _LowerLeg with the same
names. The boots therefore keep their V02 meshes/weights, receive an
ARMature modifier aimed at the R2a rig, and are parented with matrix_world =
Rz(180 deg), matching Part_Body/Part_Skirt.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import struct
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix

sys.path.insert(0, str(Path(__file__).resolve().parent))
from probe_vroid_short_boots import (  # noqa: E402
    evaluated,
    exact_pairs,
    sha,
    snap,
    source_weights,
)
import probe_vroid_character_art as art  # noqa: E402

RZ180 = Matrix.Rotation(math.pi, 4, "Z")
PRESERVED = ["Part_Body", "Part_Tops", "Part_Skirt", "Part_Bow_Asym",
             "Hair001", "Face"]
BOOT_BONES = {
    "L": ["J_Bip_L_Foot", "J_Bip_L_ToeBase", "J_Bip_L_LowerLeg"],
    "R": ["J_Bip_R_Foot", "J_Bip_R_ToeBase", "J_Bip_R_LowerLeg"],
}


def _h(parts):
    h = hashlib.sha256()
    for p in parts:
        h.update(p)
    return h.hexdigest()


def mesh_fingerprint(obj):
    me = obj.data
    verts = _h(struct.pack("<3f", float(v.co.x), float(v.co.y), float(v.co.z))
               for v in me.vertices)
    faces = _h(struct.pack("<%di" % len(p.vertices), *p.vertices)
               for p in me.polygons)
    loops = _h(struct.pack("<i", loop.vertex_index) for loop in me.loops)
    uv = _h(struct.pack("<2f", float(l.uv.x), float(l.uv.y))
            for layer in me.uv_layers for l in layer.data)
    weights = _h(
        struct.pack("<if", g.group, float(g.weight))
        for v in me.vertices
        for g in sorted(v.groups, key=lambda x: x.group)
    )
    shape = None
    if me.shape_keys:
        shape = {
            "names": [k.name for k in me.shape_keys.key_blocks],
            "values": [round(float(k.value), 7) for k in me.shape_keys.key_blocks],
            "coords": _h(
                struct.pack("<3f", float(v.co.x), float(v.co.y), float(v.co.z))
                for k in me.shape_keys.key_blocks for v in k.data
            ),
        }
    return {
        "vertices": len(me.vertices),
        "faces": len(me.polygons),
        "loops": len(me.loops),
        "materials": [s.name for s in me.materials],
        "vertex_groups": [g.name for g in obj.vertex_groups],
        "modifiers": [[m.type, m.object.name if getattr(m, "object", None) else None]
                      for m in obj.modifiers],
        "parent": obj.parent.name if obj.parent else None,
        "mesh_hash": verts + ":" + faces + ":" + loops + ":" + uv + ":" + weights,
        "shape_keys": shape,
    }


def capture_pose(rig, frames):
    """Snapshot every pose-bone world matrix on each tested frame."""
    scene = bpy.context.scene
    out = {}
    for f in frames:
        scene.frame_set(f)
        bpy.context.view_layer.update()
        out[f] = {pb.name: tuple(float(x) for row in pb.matrix for x in row)
                  for pb in rig.pose.bones}
    scene.frame_set(1)
    bpy.context.view_layer.update()
    return out


def pose_delta(a, b):
    worst = 0.0
    for f in a:
        for name, vals in a[f].items():
            other = b[f][name]
            worst = max(worst, max(abs(x - y) for x, y in zip(vals, other)))
    return worst


def pose_hash(pose):
    h = hashlib.sha256()
    for f in sorted(pose):
        for name in sorted(pose[f]):
            h.update(struct.pack("<16i", *[int(round(v * 1000)) for v in pose[f][name]]))
    return h.hexdigest()


def set_rest_pose(rig):
    if rig.animation_data:
        rig.animation_data.action = None
    for pb in rig.pose.bones:
        pb.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()


def restore_walk(rig, action, slot, scene):
    rig.animation_data.action = action
    if slot is not None and hasattr(rig.animation_data, "action_slot"):
        try:
            rig.animation_data.action_slot = slot
        except Exception:
            pass
    scene.frame_set(1)
    bpy.context.view_layer.update()


def find_layer_collection(lc, name):
    if lc.name == name:
        return lc
    for child in lc.children:
        found = find_layer_collection(child, name)
        if found is not None:
            return found
    return None


def append_objects(path, names):
    with bpy.data.libraries.load(str(path), link=False) as (src, dst):
        dst.objects = [n for n in names if n in src.objects]
    out = list(dst.objects)
    missing = set(names) - {o.name for o in out}
    assert not missing, f"missing objects in {path}: {missing}"
    return out


def weight_stats(boot, side):
    allowed = set(BOOT_BONES[side])
    sums, influences = [], []
    names = set()
    for v in boot.data.vertices:
        groups = [(boot.vertex_groups[g.group].name, float(g.weight))
                  for g in v.groups if g.weight > 1e-8]
        influences.append(len(groups))
        sums.append(sum(w for _, w in groups))
        names.update(n for n, _ in groups)
    assert names <= allowed, (boot.name, names, allowed)
    assert max(abs(s - 1.0) for s in sums) < 1e-4, (boot.name, max(abs(s - 1.0) for s in sums))
    return {
        "vertices": len(boot.data.vertices),
        "faces": len(boot.data.polygons),
        "bones": sorted(names),
        "max_influences": max(influences),
        "max_weight_sum_error": max(abs(s - 1.0) for s in sums),
    }


def collision_row(parts, boots, belts, buckles):
    """Exact triangle-triangle surface intersections at the current frame."""
    row = {}
    row["skin_tops"] = len(exact_pairs(parts["skin"], parts["tops"]))
    row["skin_skirt"] = len(exact_pairs(parts["skin"], parts["skirt"]))
    row["boot_pair"] = len(exact_pairs(boots[0][2], boots[1][2]))
    for boot in boots:
        side = boot[0]
        name = boot[1]
        row[f"boot_{name}_skin"] = len(exact_pairs(parts["skin"], boot[2]))
        row[f"boot_{name}_skirt"] = len(exact_pairs(boot[2], parts["skirt"]))
    row["belt_skin"] = sum(len(exact_pairs(b[1], parts["skin"])) for b in belts)
    row["belt_skirt"] = sum(len(exact_pairs(b[1], parts["skirt"])) for b in belts)
    row["belt_boot"] = sum(len(exact_pairs(b[1], boot[2])) for b in belts for boot in boots)
    row["buckle_skin"] = sum(len(exact_pairs(k[1], parts["skin"])) for k in buckles)
    row["buckle_skirt"] = sum(len(exact_pairs(k[1], parts["skirt"])) for k in buckles)
    row["buckle_boot"] = sum(len(exact_pairs(k[1], boot[2])) for k in buckles for boot in boots)
    row["buckle_belt"] = sum(len(exact_pairs(k[1], b[1])) for k in buckles for b in belts)
    # Existing attachments should stay clean too.
    row["hair_face"] = len(exact_pairs(parts["hair"], parts["face"]))
    row["bow_skin"] = len(exact_pairs(parts["bow"], parts["skin"]))
    return row


DEFECT_KEYS = (
    "boot_pair", "boot_L_skin", "boot_L_skirt", "boot_R_skin", "boot_R_skirt",
    "boot_L_self", "boot_R_self", "belt_skin", "belt_skirt",
    "buckle_skin", "buckle_skirt",
)


def defect_counts(row):
    return {k: row[k] for k in DEFECT_KEYS if k in row and row[k] != 0}


def snap_parts():
    skin = snap(bpy.data.objects["Part_Body"])
    skirt = snap(bpy.data.objects["Part_Skirt"])
    tops = snap(bpy.data.objects["Part_Tops"])
    hair = snap(bpy.data.objects["Hair001"])
    face = snap(bpy.data.objects["Face"])
    bow = snap(bpy.data.objects["Part_Bow_Asym"])
    boots = []
    for name in ("R2a.Boot.L", "R2a.Boot.R"):
        o = bpy.data.objects[name]
        boots.append([o.name, o.name.split(".")[-1], snap(o)])
    belts = [[o.name, snap(o)] for o in bpy.data.objects if o.name.startswith("R2a.Belt.")]
    buckles = [[o.name, snap(o)] for o in bpy.data.objects if o.name.startswith("R2a.Buckle.")]
    return {"skin": skin, "skirt": skirt, "tops": tops, "hair": hair,
            "face": face, "bow": bow}, boots, belts, buckles


def sole_edge_stretch(boots, scene, frames):
    refs = {}
    for obj in boots:
        v, _ = evaluated(obj)
        edges = set()
        for poly in obj.data.polygons:
            if poly.material_index == 1:
                vi = list(poly.vertices)
                edges.update(tuple(sorted((a, b))) for a, b in zip(vi, vi[1:] + vi[:1]))
        e = np.array(sorted(edges))
        lengths = np.linalg.norm(v[e[:, 0]] - v[e[:, 1]], axis=1)
        assert np.all(lengths > 0)
        refs[obj.name] = (e, lengths)
    stats = {o.name: [] for o in boots}
    for f in frames:
        scene.frame_set(f)
        for obj in boots:
            v, _ = evaluated(obj)
            e, l = refs[obj.name]
            arr = np.linalg.norm(v[e[:, 0]] - v[e[:, 1]], axis=1) / l
            stats[obj.name].append((float(arr.min()), float(np.percentile(abs(arr - 1), 95)), float(arr.max())))
    return {
        k: {"edge_count": len(refs[k][0]), "min_ratio": min(x[0] for x in a),
            "max_ratio": max(x[2] for x in a), "max_frame_abs_p95": max(x[1] for x in a)}
        for k, a in stats.items()
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", type=Path, required=True)
    ap.add_argument("--boots", type=Path, required=True)
    ap.add_argument("--boot-course", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--report", type=Path, required=True)
    a = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
    if a.out.exists():
        raise FileExistsError(a.out)
    t0 = time.perf_counter()
    base_sha, boots_sha, course_sha = sha(a.base), sha(a.boots), sha(a.boot_course)

    bpy.ops.wm.open_mainfile(filepath=str(a.base))
    scene = bpy.context.scene
    scene.frame_set(1)
    rig = bpy.data.objects["Armature"]
    assert rig.type == "ARMATURE" and len(rig.data.bones) == 99
    assert rig.matrix_world == Matrix.Identity(4)
    walk = rig.animation_data.action if rig.animation_data else None
    assert walk is not None and walk.name == "Walk_12f"
    slot = getattr(rig.animation_data, "action_slot", None)
    action_range = [float(x) for x in walk.frame_range]
    frames = list(range(scene.frame_start, scene.frame_end + 1))
    pre_pose = capture_pose(rig, frames)
    pre_pose_hash = pose_hash(pre_pose)
    pre = {name: mesh_fingerprint(bpy.data.objects[name]) for name in PRESERVED}
    pre_shoes = mesh_fingerprint(bpy.data.objects["Part_Shoes"])
    # Original loafer ground-clearance baseline on the inherited walk.
    baseline_shoe_min_z = 99.0
    _old = bpy.data.objects["Part_Shoes"]
    for f in frames:
        scene.frame_set(f)
        bpy.context.view_layer.update()
        e = _old.evaluated_get(bpy.context.evaluated_depsgraph_get())
        me = e.to_mesh()
        try:
            baseline_shoe_min_z = min(baseline_shoe_min_z, min((e.matrix_world @ v.co).z for v in me.vertices))
        finally:
            e.to_mesh_clear()
    pre_rig_bones = [b.name for b in rig.data.bones]
    pre_actions = sorted(x.name for x in bpy.data.actions)
    pre_scene = [scene.frame_start, scene.frame_end, scene.render.fps]

    # Rest pose for deterministic boot / strap / buckle construction.
    set_rest_pose(rig)

    # Preserve the original loafers as an excluded, reversible collection.
    old_collection = bpy.data.collections.new("R2a_Original_Shoes_Excluded")
    scene.collection.children.link(old_collection)
    shoes = bpy.data.objects["Part_Shoes"]
    for col in list(shoes.users_collection):
        col.objects.unlink(shoes)
    old_collection.objects.link(shoes)
    shoes.hide_render = True
    shoes.hide_viewport = True
    layer = find_layer_collection(bpy.context.view_layer.layer_collection,
                                  old_collection.name)
    assert layer is not None
    layer.exclude = True

    # Append V02 boot shells, keeping their exact geometry, UV, materials and
    # vertex weights; only parent/armature target changes to the R2a rig.
    appended = append_objects(a.boots, ["V02.Boot.L", "V02.Boot.R"])
    source_boot_geo = {}
    for obj in appended:
        side = obj.name[-1]
        source_boot_geo[side] = np.array([tuple(p.co) for p in obj.data.vertices], dtype=float)
        if not obj.users_collection:
            scene.collection.objects.link(obj)
        for m in list(obj.modifiers):
            if m.type == "ARMATURE":
                obj.modifiers.remove(m)
        obj.parent = rig
        obj.matrix_parent_inverse = Matrix.Identity(4)
        obj.matrix_world = RZ180.copy()
        mod = obj.modifiers.new("Native armature", "ARMATURE")
        mod.object = rig
        mod.use_vertex_groups = True
        obj.name = f"R2a.Boot.{side}"
        obj.data.name = f"R2a Boot {side}"
        obj["r2a_source"] = f"V02:{a.boots.name}"
        obj["r2a_transform"] = "Rz(180deg) rest-space alignment; V02 mesh and weights unchanged"
    bpy.context.view_layer.update()
    boots = [bpy.data.objects["R2a.Boot.L"], bpy.data.objects["R2a.Boot.R"]]

    # Verify exact rest-space registration against the source V02 coordinates.
    rest_error = {}
    for side in ("L", "R"):
        obj = bpy.data.objects[f"R2a.Boot.{side}"]
        got, _ = evaluated(obj)
        expect = (np.array(RZ180) @ np.c_[source_boot_geo[side], np.ones(len(source_boot_geo[side]))].T).T[:, :3]
        rest_error[side] = float(np.linalg.norm(got - expect, axis=1).max() * 1000)
    assert max(rest_error.values()) < 1e-3, rest_error

    weight = {s: weight_stats(bpy.data.objects[f"R2a.Boot.{s}"], s) for s in ("L", "R")}

    # Course belt + buckle hardware, fitted to the R2a world-space boot surface.
    belts = art.straps(sorted(boots, key=lambda o: o.name), rig)
    for o in belts:
        side = o.name[-1]
        o.name = f"R2a.Belt.{side}"
        o.data.name = f"R2a Belt {side}"
        o["r2a_source"] = f"V03 course straps on R2a boots from {a.boot_course.name}"
        o.parent = rig
        o.matrix_parent_inverse = Matrix.Identity(4)
        o.matrix_world = Matrix.Identity(4)
    # art.buckles expects (negative-X boot -> sign -1, positive-X boot -> +1).
    boots_sorted = sorted(boots, key=lambda o: float(np.mean(evaluated(o)[0][:, 0])))
    buckles = art.buckles(a.boot_course, rig, boots_sorted)
    for o in buckles:
        side = o.name[-1]
        o.name = f"R2a.Buckle.{side}"
        o.data.name = f"R2a Buckle {side}"
        o["r2a_source"] = f"V03 course buckle fit on R2a boot from {a.boot_course.name}"
        o.parent = rig
        o.matrix_parent_inverse = Matrix.Identity(4)
        o.matrix_world = Matrix.Identity(4)
    bpy.context.view_layer.update()
    belt_objs = [bpy.data.objects[f"R2a.Belt.{s}"] for s in ("L", "R")]
    buckle_objs = [bpy.data.objects[f"R2a.Buckle.{s}"] for s in ("L", "R")]
    new_objects = boots + belt_objs + buckle_objs
    for o in new_objects:
        assert o.parent == rig
        if any(m.type == "ARMATURE" for m in o.modifiers):
            for m in o.modifiers:
                if m.type == "ARMATURE":
                    m.object = rig

    # Rest-pose collision baseline + self-intersection of boots.
    parts, bsnaps, lsnaps, ksnaps = snap_parts()
    bmap = {name.split(".")[-1]: (name, side, tri) for name, side, tri in bsnaps}
    rest_row = collision_row(parts, bsnaps, lsnaps, ksnaps)
    rest_row["boot_self_nonadjacent"] = {
        side: len(exact_pairs(bmap[side][2], bmap[side][2], self_test=True))
        for side in ("L", "R")
    }
    rest_row["boot_L_self"] = rest_row["boot_self_nonadjacent"]["L"]
    rest_row["boot_R_self"] = rest_row["boot_self_nonadjacent"]["R"]
    rest_sole_min_z = {side: float(bmap[side][2][0][:, 2].min()) for side in ("L", "R")}

    # Restore and verify the inherited Walk_12f action before walking tests.
    restore_walk(rig, walk, slot, scene)
    post_restore_pose = capture_pose(rig, frames)
    restore_pose_delta = pose_delta(pre_pose, post_restore_pose)
    assert restore_pose_delta < 1e-4, ("Walk_12f pose changed after restoring action", restore_pose_delta)
    assert rig.animation_data.action.name == "Walk_12f"

    rest_boot_verts = {o.name: evaluated(o)[0].copy() for o in boots}
    edge_refs = {}
    for o in boots:
        v0 = rest_boot_verts[o.name]
        e = set()
        for poly in o.data.polygons:
            vi = list(poly.vertices)
            e.update(tuple(sorted((a, b))) for a, b in zip(vi, vi[1:] + vi[:1]))
        e = np.array(sorted(e))
        edge_refs[o.name] = (e, np.linalg.norm(v0[e[:, 0]] - v0[e[:, 1]], axis=1))

    rows = []
    motion = {o.name: 0.0 for o in boots}
    edge_change = {o.name: 0.0 for o in boots}
    min_z = {o.name: 99.0 for o in boots}
    for f in frames:
        scene.frame_set(f)
        bpy.context.view_layer.update()
        parts, bsnaps, lsnaps, ksnaps = snap_parts()
        row = {"frame": f, **collision_row(parts, bsnaps, lsnaps, ksnaps)}
        row["boot_L_self"] = len(exact_pairs(bsnaps[0][2], bsnaps[0][2], self_test=True))
        row["boot_R_self"] = len(exact_pairs(bsnaps[1][2], bsnaps[1][2], self_test=True))
        rows.append(row)
        for name, side, (v, t, tree) in bsnaps:
            o = bpy.data.objects[name]
            motion[name] = max(motion[name], float(np.linalg.norm(v - rest_boot_verts[name], axis=1).max() * 1000))
            min_z[name] = min(min_z[name], float(v[:, 2].min()))
            e, l0 = edge_refs[name]
            l = np.linalg.norm(v[e[:, 0]] - v[e[:, 1]], axis=1)
            edge_change[name] = max(edge_change[name], float(np.abs(l - l0).max() * 1000))
    stretch = sole_edge_stretch(boots, scene, frames)
    scene.frame_set(1)
    bpy.context.view_layer.update()

    # Restore clean initial frame, save, reopen and verify persistence.
    assert rig.animation_data.action.name == "Walk_12f"
    a.out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(a.out), compress=True)
    bpy.ops.wm.open_mainfile(filepath=str(a.out))
    scene = bpy.context.scene
    scene.frame_set(1)
    rig = bpy.data.objects["Armature"]
    out_sha = sha(a.out)
    post = {name: mesh_fingerprint(bpy.data.objects[name]) for name in PRESERVED}
    post_shoes = mesh_fingerprint(bpy.data.objects["Part_Shoes"])
    out_pose = capture_pose(rig, frames)
    out_pose_delta = pose_delta(pre_pose, out_pose)
    preservation = {
        "objects_unchanged": {name: pre[name] == post[name] for name in PRESERVED},
        "old_shoes_unchanged": pre_shoes == post_shoes,
        "rig_bones_unchanged": pre_rig_bones == [b.name for b in rig.data.bones],
        "actions_preserved": set(pre_actions) <= {x.name for x in bpy.data.actions},
        "walk_active": bool(rig.animation_data and rig.animation_data.action
                            and rig.animation_data.action.name == "Walk_12f"),
        "walk_pose_identical": out_pose_delta < 1e-4,
        "walk_pose_hash_before": pre_pose_hash,
        "walk_pose_hash_after": pose_hash(out_pose),
        "walk_pose_max_abs_delta": out_pose_delta,
        "scene_range_fps_unchanged": [scene.frame_start, scene.frame_end, scene.render.fps] == pre_scene,
        "shape_keys": {name: {
            "count": len(kb),
            "names": [k.name for k in kb],
        } for name in ("Face", "Hair001", "Part_Skirt")
            if (kb := bpy.data.objects[name].data.shape_keys.key_blocks)},
    }
    old_col = bpy.data.collections.get("R2a_Original_Shoes_Excluded")
    old_lc = find_layer_collection(bpy.context.view_layer.layer_collection, old_col.name) if old_col else None
    preservation["old_shoes_excluded_collection"] = bool(
        old_col and old_lc and old_lc.exclude and old_col.objects.get("Part_Shoes")
        and bpy.data.objects["Part_Shoes"].hide_render
    )
    assert all(preservation["objects_unchanged"].values()), preservation["objects_unchanged"]
    assert preservation["old_shoes_unchanged"]
    assert preservation["rig_bones_unchanged"]
    assert preservation["actions_preserved"]
    assert preservation["walk_active"] and preservation["walk_pose_identical"]
    assert preservation["scene_range_fps_unchanged"]
    assert preservation["old_shoes_excluded_collection"]

    reopened = {}
    for o in [bpy.data.objects[n] for n in ("R2a.Boot.L", "R2a.Boot.R",
                                           "R2a.Belt.L", "R2a.Belt.R",
                                           "R2a.Buckle.L", "R2a.Buckle.R")]:
        reopened[o.name] = mesh_fingerprint(o)
    for side in ("L", "R"):
        o = bpy.data.objects[f"R2a.Boot.{side}"]
        assert max(abs(float(o.matrix_world[i][j]) - float(RZ180[i][j]))
                   for i in range(4) for j in range(4)) < 1e-4, o.matrix_world
        assert all(m.type == "ARMATURE" and m.object == rig for m in o.modifiers if m.type == "ARMATURE")
        assert any(m.type == "ARMATURE" for m in o.modifiers)
        assert [s.name for s in o.data.materials] == ["V02 Leather", "V02 Sole", "V02 Cuff"]

    # Collision assertions focus on contacts the boot replacement introduces:
    # boot-skin, boot-skirt, boot-boot, boot self, and belt/buckle against skin
    # or skirt. Belt/buckle seating on the boot is intentional hardware contact
    # (same convention as V03 checks). Existing R2a layer contacts are baseline.
    bad_rest = defect_counts(rest_row)
    bad_walk = [{"frame": r["frame"], **defect_counts(r)}
                for r in rows if defect_counts(r)]
    assert not bad_rest, bad_rest
    assert not bad_walk, bad_walk[:2]
    assert max(motion.values()) > 10.0, motion
    # The inherited walk rotates the stance foot below z=0 by ~4.7 mm even on
    # the original loafers; require the boots to be no worse than that baseline.
    assert all(z >= baseline_shoe_min_z - 0.001 for z in min_z.values()), (min_z, baseline_shoe_min_z)
    baseline_rest = {k: rest_row[k] for k in ("skin_tops", "skin_skirt", "hair_face", "bow_skin")}
    baseline_walk_max = {k: max(r[k] for r in rows) for k in ("skin_tops", "skin_skirt", "hair_face", "bow_skin")}
    seating_rest = {k: rest_row[k] for k in ("belt_boot", "buckle_boot", "buckle_belt")}
    seating_walk_max = {k: max(r[k] for r in rows) for k in ("belt_boot", "buckle_boot", "buckle_belt")}

    report = {
        "schema": "r2a-boots-transfer/v1",
        "generated_at_utc": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "blender": bpy.app.version_string,
        "elapsed_s": round(time.perf_counter() - t0, 2),
        "inputs": {
            "base": a.base.name, "base_sha256": base_sha,
            "boots": a.boots.name, "boots_sha256": boots_sha,
            "boot_course": a.boot_course.name, "boot_course_sha256": course_sha,
        },
        "output": {"blend": a.out.name, "blend_sha256": out_sha},
        "coordinate_alignment": {
            "transform": "Rz(180 deg) on boot object world matrix; V02 local mesh unchanged",
            "rest_error_mm": rest_error,
            "shared_leg_bones": {s: BOOT_BONES[s] for s in ("L", "R")},
        },
        "weights": weight,
        "objects": {name: {
            "vertices": len(o.data.vertices),
            "faces": len(o.data.polygons),
            "materials": [m.name for m in o.data.materials],
            "parent": o.parent.name if o.parent else None,
            "modifiers": [m.type for m in o.modifiers],
            "matrix_world_rotation": "Rz(180deg)" if name.startswith("R2a.Boot.") else "identity",
        } for name in ("R2a.Boot.L", "R2a.Boot.R", "R2a.Belt.L", "R2a.Belt.R",
                       "R2a.Buckle.L", "R2a.Buckle.R")
            for o in [bpy.data.objects[name]]},
        "preservation": preservation,
        "rest": rest_row,
        "rest_sole_min_z_m": rest_sole_min_z,
        "baseline_original_shoe_min_z_m_walk": baseline_shoe_min_z,
        "action": {"name": "Walk_12f", "frame_range": action_range, "tested_frames": frames},
        "walk": rows,
        "baseline_contacts": {
            "note": "Pre-existing R2a layer contacts (hair/face, bow/skin, skin/tops, skin/skirt); preserved meshes are bit-identical to base. Not caused by boot transfer.",
            "rest": baseline_rest, "walk_max": baseline_walk_max,
        },
        "hardware_seating": {
            "note": "Intentional belt/buckle contact with the boot shell; same convention as V03 (assertions exclude these and require zero skin/skirt contact).",
            "rest": seating_rest, "walk_max": seating_walk_max,
        },
        "walk_summary": {
            "new_contact_free": not bad_walk,
            "max_boot_motion_mm": motion,
            "max_boot_edge_change_mm": edge_change,
            "min_boot_z_m": min_z,
            "sole_edge_stretch": stretch,
        },
        "reopen": {
            "verified": True,
            "objects": reopened,
            "old_shoes_collection_excluded": preservation["old_shoes_excluded_collection"],
        },
        "scope": "Exact triangle-triangle surface intersections (not penetration depth) on R2a's existing 12-frame Walk_12f (frames 1-12) plus rest pose. Boots attach through the R2a armature; no changes to hair, bow, shape keys, textures, rig or other clothing.",
    }
    a.report.parent.mkdir(parents=True, exist_ok=True)
    def _json_default(o):
        if hasattr(o, "tolist"):
            return o.tolist()
        raise TypeError(type(o).__name__)
    a.report.write_text(json.dumps(report, ensure_ascii=False, indent=1, default=_json_default) + "\n")
    print("R2A_BOOTS_OK", a.report, a.out, "elapsed_s", report["elapsed_s"])


if __name__ == "__main__":
    main()
