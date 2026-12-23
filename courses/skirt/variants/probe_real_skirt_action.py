"""Round-trip the real-body research rig locally; never publish the .blend."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from fit_geometry import _points, _rings
from run_real_skirt_rotation import (
    MAIN, RIGHT, apply_angles, compare_native, coordinates, install, layout,
    measured, pose, pose_angles, setup, sha,
)


def probe(args, blend):
    fit_report = json.loads(args.report.read_text())
    if (not fit_report.get("inputs_unchanged")
            or fit_report["blender"] != bpy.app.version_string
            or fit_report["reference_sha256"] != sha(args.reference)
            or fit_report["baseline_sha256"] != sha(args.baseline)):
        raise ValueError("rotation fit receipt mismatch")
    with np.load(args.reference, allow_pickle=False) as ref:
        body, arm, _, _ = setup(args, ref, "weight_med")
        scene = bpy.context.scene
        garment = scene.objects[MAIN]
        points = coordinates(garment)
        _, ring = _rings(garment, _points(garment))
        w, pivots, axes = layout(points, ring["vertex_list"])
        rig = install(scene, garment, w, pivots)
        names, parents, labels = (ref[k].tolist() for k in ("bone_labels","bone_parents","pose_labels"))
        rest, poses, targets = (ref["weight_med_"+k] for k in
                                ("rest_bone_poses","pose_bone_poses","pose_vertices"))
        trained = fit_report["fit"]["radians"]
        keys = {1: ("standing",0.), 32: ("right50",50.), 60: ("standing",0.)}
        scene.frame_end = max(keys)
        rig_name, body_name = rig.name, body.name

        def angles(deg):
            q = np.zeros(4)
            q[list(RIGHT)] = pose_angles(trained, deg)
            return q

        for frame, (label, degree) in keys.items():
            scene.frame_set(frame)
            pose(arm, names, parents, rest, poses[labels.index(label)])
            for bone in arm.pose.bones:
                for prop in ("location","rotation_quaternion","scale"):
                    bone.keyframe_insert(prop, frame=frame, group=bone.name)
            apply_angles(rig, angles(degree), axes, frame=frame)

        # This file contains the reference body, so persistence is explicit.
        bpy.ops.wm.save_as_mainfile(filepath=str(blend))
        bpy.ops.wm.open_mainfile(filepath=str(blend))
        scene = bpy.context.scene
        garment, rig, body = map(scene.objects.__getitem__, (MAIN,rig_name,body_name))
        rows = []
        for frame in (60,32,1,32,60):
            scene.frame_set(frame)
            label, degree = keys[frame]
            error, actual = compare_native(garment, rig, points, w, pivots, axes, angles(degree))
            body_error = measured(body, targets[labels.index(label)])["max_m"]
            motion = float(np.linalg.norm(actual-points,axis=1).max())
            if body_error > 1e-5 or (degree == 0 and motion > 1e-6):
                raise ValueError(("reopened Action endpoint mismatch",frame,body_error,motion))
            rows.append({"frame":frame,"pose":label,"skirt_error_m":error,
                         "body_error_m":body_error,"max_displacement_m":motion})
    return {"schema":1,"blender":bpy.app.version_string,"fit_report_sha256":sha(args.report),
            "local_blend_preserved":args.keep_local_blend,"reopened_frames":rows}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("reference","baseline","report","out"):
        p.add_argument("--"+name,type=lambda v: Path(v).resolve(),required=True)
    p.add_argument("--keep-local-blend",action="store_true",
                   help="Keep a PRIVATE .blend with reference body mesh and rig. Do not share or commit it.")
    a = p.parse_args(sys.argv[sys.argv.index("--")+1:])
    a.out.mkdir(parents=True,exist_ok=False)
    if a.keep_local_blend:
        report = probe(a,a.out/"private-reference-action.blend")
    else:
        with TemporaryDirectory(prefix="skirt-action-") as work:
            report = probe(a,Path(work)/"round-trip.blend")
    (a.out/"action-reopen.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
