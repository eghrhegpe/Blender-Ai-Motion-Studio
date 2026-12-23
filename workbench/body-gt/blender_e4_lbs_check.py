"""Blender native-armature LBS check for the E4 rest-space retargeted body (see e4_rest_binding.py).

Builds an armature from the NEW rest bone matrices + vertex groups from the original weights,
applies each new pose target (rest / knee bend / hip swing) and compares evaluated vertices
with the independent NumPy LBS reference in the npz. Mismatch means the retargeted rig is not
a valid LBS binding; match only proves numeric equivalence, not deformation quality.

Run: blender -b -t 2 --factory-startup --python-exit-code 1 -P workbench/body-gt/blender_e4_lbs_check.py -- --npz out/e4_binding/e4_rest_binding.npz --out out/e4_binding/blender
"""
import argparse
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Matrix


def build(npz):
    vertices = npz["rest_vertices"]
    faces = npz["faces"]
    names = npz["bone_labels"].tolist()
    parent = npz["bone_parents"].tolist()
    rest = npz["rest_bone_poses"]
    weights = npz["vertex_bone_weights"]
    indices = npz["vertex_bone_indices"]

    mesh = bpy.data.meshes.new("E4Mesh")
    mesh.from_pydata(vertices.tolist(), [], faces.tolist()); mesh.update()
    body = bpy.data.objects.new("E4Body", mesh); bpy.context.collection.objects.link(body)
    rigdata = bpy.data.armatures.new("E4Rig")
    rig = bpy.data.objects.new("E4Armature", rigdata); bpy.context.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True); bpy.ops.object.mode_set(mode="EDIT")
    for n, m in zip(names, rest, strict=True):
        b = rigdata.edit_bones.new(n)
        b.head = m[:3, 3].tolist()
        b.tail = (m[:3, 3] + m[:3, 1] * .035).tolist()
        b.align_roll(m[:3, 2].tolist())
    for i, k in enumerate(parent):
        if k >= 0 and k != i:
            rigdata.edit_bones[names[i]].parent = rigdata.edit_bones[names[k]]
    bpy.ops.object.mode_set(mode="OBJECT")
    err = max(float(np.max(np.abs(np.array(rigdata.bones[n].matrix_local) - r))) for n, r in zip(names, rest))
    if err > 3e-6:
        raise RuntimeError(f"rest bone matrix mismatch {err:g}")
    for n in names:
        body.vertex_groups.new(name=n)
    for i, (ids, ws) in enumerate(zip(indices, weights, strict=True)):
        summed = {}
        for j, w in zip(ids, ws, strict=True):
            if w > 0 and int(j) >= 0:
                summed[int(j)] = summed.get(int(j), 0.) + float(w)
        for j, w in summed.items():
            body.vertex_groups[j].add([i], w, "REPLACE")
    mod = body.modifiers.new("LBS", "ARMATURE"); mod.object = rig
    mod.use_deform_preserve_volume = False; mod.use_vertex_groups = True; mod.use_bone_envelopes = False
    return body, rig, err


def apply_pose(rig, names, parent, rest, target):
    for i, name in enumerate(names):
        p = parent[i]
        local_rest = Matrix(rest[i])
        if p >= 0 and p != i:
            reference = Matrix(target[p]) @ Matrix(rest[p]).inverted() @ local_rest
        else:
            reference = local_rest
        rig.pose.bones[name].matrix_basis = reference.inverted() @ Matrix(target[i])
    bpy.context.view_layer.update()
    return max(float(np.max(np.abs(np.array(rig.pose.bones[n].matrix) - t))) for n, t in zip(names, target))


def measured(body, expected):
    dg = bpy.context.evaluated_depsgraph_get(); obj = body.evaluated_get(dg)
    mesh = obj.to_mesh()
    try:
        xyz = np.asarray([tuple(obj.matrix_world @ v.co) for v in mesh.vertices])
        dist = np.linalg.norm(xyz - expected, axis=1)
    finally:
        obj.to_mesh_clear()
    return {"max_mm": float(dist.max() * 1000.0), "mean_mm": float(dist.mean() * 1000.0)}


def main():
    argv = sys.argv[sys.argv.index("--") + 1:]
    p = argparse.ArgumentParser(); p.add_argument("--npz", type=Path, required=True); p.add_argument("--out", type=Path, required=True)
    args = p.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    d = np.load(args.npz)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    body, rig, re = build(d)
    names = d["bone_labels"].tolist(); parent = d["bone_parents"].tolist()
    rest = d["rest_bone_poses"]; labels = d["pose_labels"].tolist()
    targets = d["pose_bone_poses"]; expected = d["pose_vertices"]
    rows = {}
    for label, tgt, exp in zip(labels, targets, expected):
        me = apply_pose(rig, names, parent, rest, tgt)
        m = measured(body, exp); m["pose_matrix_max_abs_error"] = me
        rows[label] = m
        print("E4", label, m, flush=True)
    # wrong-pose negative control: rest target must not satisfy knee bend
    apply_pose(rig, names, parent, rest, targets[0])
    neg = measured(body, expected[1])
    report = {"blender": bpy.app.version_string, "rest_matrix_max_abs_error": re, "poses": rows,
              "wrong_pose_control_max_mm": neg["max_mm"],
              "scope": "numeric LBS equivalence only for E4 retargeted rest skeleton; not deformation quality"}
    (args.out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    if any(r["max_mm"] > 1e-2 or r["pose_matrix_max_abs_error"] > 1e-5 for r in rows.values()) or neg["max_mm"] < 10.0:
        raise RuntimeError("E4 LBS equivalence failed")


if __name__ == "__main__":
    main()