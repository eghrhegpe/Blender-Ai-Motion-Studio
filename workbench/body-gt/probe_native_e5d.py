"""Native Blender E5-D preserve-volume check; local-only source and .blend."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
import numpy as np
from mathutils import Vector

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1]/"courses/skirt/variants")]
from blender_anny_binding import build, pose, sha
from fit_pose_probe import _surface
from probe_real_body_oracle import native_oracle, native_snapshot
from probe_calf_avatar import evidence_view

FRAMES = (1, 15, 30, 45)
NAMES = ("sock", "boot_shaft")


def attach_tube(tag, data, rig, bones):
    mesh = bpy.data.meshes.new(tag)
    mesh.from_pydata(data["verts"].tolist(), [], data["quads"].tolist())
    mesh.update()
    obj = bpy.data.objects.new(tag, mesh)
    bpy.context.collection.objects.link(obj)
    weights = data["weights"]
    if (weights.shape != (len(mesh.vertices), len(bones)) or (weights < 0).any()
            or not np.allclose(weights.sum(1),1.)):
        raise ValueError("unnormalized or invalid independent tube weights")
    for i in np.flatnonzero((weights > 0).any(axis=0)):
        g = obj.vertex_groups.new(name=bones[i])
        for v in np.flatnonzero(weights[:,i] > 0):
            g.add([int(v)], float(weights[v,i]), "REPLACE")
    mod = obj.modifiers.new("E5-D k4 Preserve Volume", "ARMATURE")
    mod.object = rig
    mod.use_vertex_groups = True
    mod.use_bone_envelopes = False
    mod.use_deform_preserve_volume = True
    return obj


def deviations(got, expected):
    e = np.linalg.norm(got-expected,axis=1)*1000
    return {"max_mm":float(e.max()), "p95_mm":float(np.percentile(e,95)),
            "rms_mm":float(np.sqrt(np.mean(e*e)))}


def measure(oracle, vertices, tris):
    surf = _surface(vertices,tris)
    vertex_stats = oracle.measure(surf)
    a,b,c = vertices[np.asarray(tris)].transpose(1,0,2)
    samples = np.concatenate(((a+b)/2,(b+c)/2,(c+a)/2,(a+b+c)/3))
    labels = Counter()
    clearances = []
    fallback_start = oracle.fallback_count
    for sample in samples:
        label, dist = oracle.point(sample)
        labels[label] += 1
        if dist is not None and label != "unknown":
            clearances.append((-dist if label == "inside" else dist if label == "outside" else 0.)*1000)
    return vertex_stats | {"dense_samples":len(samples), "dense_inside":labels["inside"],
        "dense_unknown":labels["unknown"], "dense_contacts":labels["contact"],
        "dense_min_signed_mm":min(clearances,default=None),
        "dense_solid_angle_fallbacks":oracle.fallback_count-fallback_start}


def run(inputs, blend, view_dir):
    manifest = json.loads((inputs/"report.json").read_text())
    for name in ("body.npz", *(f"{n}.npz" for n in NAMES)):
        if sha(inputs/name)!=manifest["files_sha256"][name]:
            raise ValueError(f"prepared input receipt mismatch: {name}")
    with np.load(inputs/"body.npz", allow_pickle=False) as source:
        data = dict(source)
    tubes = {}
    for tag in NAMES:
        with np.load(inputs/f"{tag}.npz", allow_pickle=False) as t:
            tubes[tag] = dict(t)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    body, rig, rest_error = build(data, "neutral")
    rig.name = "IndependentE5D_104Bones"
    bones = data["bone_labels"].tolist()
    parents = data["bone_parents"].tolist()
    rest = data["neutral_rest_bone_poses"]
    targets = data["poses"]
    for tag, tube in tubes.items():
        attach_tube(tag, tube, rig, bones)
    # Separate candidate variants; they are NOT validated as one layered outfit.
    bpy.data.objects["boot_shaft"].hide_set(True)
    bpy.data.objects["boot_shaft"].hide_render = True
    scene = bpy.context.scene
    scene.frame_end = FRAMES[-1]
    for frame, target in zip(FRAMES,targets,strict=True):
        scene.frame_set(frame)
        for bone in rig.pose.bones:
            bone.rotation_mode = "QUATERNION"
        if pose(rig,bones,parents,rest,target)>1e-5:
            raise ValueError("native bone endpoint mismatch before saving")
        for bone in rig.pose.bones:
            for prop in ("location", "rotation_quaternion", "scale"):
                bone.keyframe_insert(prop,frame=frame,group=bone.name)
    scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(blend))
    bpy.ops.wm.open_mainfile(filepath=str(blend))
    body = bpy.data.objects["AnnyBody"]
    rig = bpy.data.objects["IndependentE5D_104Bones"]
    if not rig.animation_data or rig.animation_data.action is None:
        raise ValueError("native Action did not survive reopening")
    waist = float(rest[bones.index("spine04"),2,3])+.000123
    report = {"reference_sha256":manifest["reference_sha256"], "blender":bpy.app.version_string,
        "rest_matrix_max_error":rest_error, "action":rig.animation_data.action.name,
        "assets":manifest["assets"], "leg_delta":manifest["leg_delta"],
        "tube_bone_side":manifest["tube_bone_side"],
        "frame_roles":{"1":"rest","15":"same-side half bend","30":"same-side full bend","45":"opposite-side control"}, "frames":{}, "scope":"separate E5-D sock and boot shaft; not a layered outfit"}
    for frame in (30, 1, 15, 45, 30):
        i = FRAMES.index(frame)
        bpy.context.scene.frame_set(frame)
        b,bt = native_snapshot(body,data["faces"])
        err = deviations(b,data["body_eval"][i])
        if err["max_mm"] > .01:
            raise ValueError(f"body LBS after reopen mismatch: {frame}, {err}")
        _, oracle, flips = native_oracle(b,data["faces"],bt,waist_z=waist,leg_z=waist-.2)
        row = {"body_lbs_delta":err,"native_body_diagonal_changes":int(flips),"tubes":{}}
        for tag in NAMES:
            obj = bpy.data.objects[tag]
            tube = tubes[tag]
            obj.hide_set(False)
            mod = obj.modifiers[0]
            bpy.context.view_layer.update()
            if not mod.use_deform_preserve_volume or mod.object != rig:
                raise ValueError("reopened object lost its native preserve-volume binding")
            xyz,ts = native_snapshot(obj,tube["quads"])
            ts = [t for _,t in ts]
            err_dqs = deviations(xyz,tube["dqs"][i])
            if err_dqs["max_mm"] > .01:
                raise ValueError(f"native DQS after reopen mismatch: {tag} {frame}, {err_dqs}")
            max_move = deviations(xyz,tube["verts"])["max_mm"]
            if (frame == 30 and max_move < 50.) or (frame == 45 and max_move > .01):
                raise ValueError(f"{tag}: native same-/opposite-side control failed: {max_move}")
            mod.use_deform_preserve_volume = False
            bpy.context.view_layer.update()
            lbs,lt = native_snapshot(obj,tube["quads"])
            err_lbs = deviations(lbs,tube["lbs"][i])
            mod.use_deform_preserve_volume = True
            bpy.context.view_layer.update()
            if err_lbs["max_mm"] > .01:
                raise ValueError(f"native LBS negative control mismatch: {tag} {frame}, {err_lbs}")
            native_difference = deviations(xyz,lbs)
            if frame == 30 and native_difference["max_mm"] < .1:
                raise ValueError(f"{tag}: preserve-volume and LBS controls unexpectedly coincide")
            result = {"dqs_delta":err_dqs,"lbs_delta":err_lbs,
                "dqs_vs_native_lbs":native_difference,"max_native_motion_mm":max_move,
                "native_dqs_clearance":measure(oracle,xyz,ts)}
            if frame == 30:
                result["native_lbs_clearance"] = measure(oracle,lbs,[t for _,t in lt])
            row["tubes"][tag] = result
            if view_dir is not None and frame == 30 and str(frame) not in report["frames"]:
                obj.hide_render = False
                other = bpy.data.objects[next(n for n in NAMES if n!=tag)]
                other.hide_render = True
                evidence_view(view_dir/f"{tag}-bend.png",body,obj,Vector(xyz.mean(0)))
            obj.hide_set(tag == "boot_shaft")
        previous = report["frames"].setdefault(str(frame),row)
        if previous != row:
            raise ValueError("out-of-order replay changed reported metrics")
        print(frame, json.dumps(row["tubes"],allow_nan=False), flush=True)
    report["replayed_frames"]=[30,1,15,45,30]
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--inputs",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--keep-local-blend",action="store_true")
    p.add_argument("--views",action="store_true")
    args=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    with TemporaryDirectory(prefix="native-e5d-") as tmp:
        blend = out/"PRIVATE-e5d.blend" if args.keep_local_blend else Path(tmp)/"native-e5d.blend"
        report=run(args.inputs.resolve(strict=True),blend,out if args.views else None)
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")


if __name__ == "__main__":
    main()
