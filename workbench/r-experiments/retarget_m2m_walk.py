# -*- coding: utf-8 -*-
"""Retarget Mesh2Motion CC0 'Walk_Female' action onto the unified R2a/V02 rig.

Source: https://github.com/Mesh2Motion/mesh2motion-assets (CC0-1.0),
rigs/human/locomotion/animation-human-walk-female.blend, action Walk_Female
(0..33 frames @ 24 fps, in place, T-pose rest, 147-bone IK/FK control rig).
Both source and target rest in T-pose facing -Y with matching humanoid joints,
so world-space joint rotation deltas (rest -> animated) transfer cleanly onto
R2a's 99-bone VRM armature.  No IK controls are copied; only 20 mapped joints
get baked FK keys on the target action.

Run:
  blender -b build/round5/jk-girl-unified.blend --python-exit-code 1 \
    -P workbench/r-experiments/retarget_m2m_walk.py -- \
    --source build/round5/assets/m2m-assets/rigs/human/locomotion/animation-human-walk-female.blend \
    --out build/round5/jk-girl-unified.blend --report build/round5/r2a-walk-retarget.json
"""
from __future__ import annotations
import argparse, json, math, os, sys, time
from datetime import datetime, timezone
import bpy
from mathutils import Matrix, Quaternion

# source bone -> target bone
MAP = {
    "DRV_hips": "J_Bip_C_Hips",
    "DRV_spine.001": "J_Bip_C_Spine",
    "DRV_spine_002": "J_Bip_C_Chest",
    "DRV_spine.003": "J_Bip_C_UpperChest",
    "DRV_neck": "J_Bip_C_Neck",
    "DRV_head": "J_Bip_C_Head",
    "DRV_shoulder_L": "J_Bip_L_Shoulder",
    "DRV_upper_arm_L": "J_Bip_L_UpperArm",
    "DRV_forearm_L": "J_Bip_L_LowerArm",
    "DRV_shoulder_R": "J_Bip_R_Shoulder",
    "DRV_upper_arm_R": "J_Bip_R_UpperArm",
    "DRV_forearm_R": "J_Bip_R_LowerArm",
    "DRV_thigh_L": "J_Bip_L_UpperLeg",
    "DRV_shin_L": "J_Bip_L_LowerLeg",
    "DRV_foot_L": "J_Bip_L_Foot",
    "DRV_toe_L": "J_Bip_L_ToeBase",
    "DRV_thigh_R": "J_Bip_R_UpperLeg",
    "DRV_shin_R": "J_Bip_R_LowerLeg",
    "DRV_foot_R": "J_Bip_R_Foot",
    "DRV_toe_R": "J_Bip_R_ToeBase",
}
PARENT = {
    "J_Bip_C_Hips": None, "J_Bip_C_Spine": "J_Bip_C_Hips", "J_Bip_C_Chest": "J_Bip_C_Spine",
    "J_Bip_C_UpperChest": "J_Bip_C_Chest", "J_Bip_C_Neck": "J_Bip_C_UpperChest", "J_Bip_C_Head": "J_Bip_C_Neck",
    "J_Bip_L_Shoulder": "J_Bip_C_UpperChest", "J_Bip_L_UpperArm": "J_Bip_L_Shoulder", "J_Bip_L_LowerArm": "J_Bip_L_UpperArm",
    "J_Bip_R_Shoulder": "J_Bip_C_UpperChest", "J_Bip_R_UpperArm": "J_Bip_R_Shoulder", "J_Bip_R_LowerArm": "J_Bip_R_UpperArm",
    "J_Bip_L_UpperLeg": "J_Bip_C_Hips", "J_Bip_L_LowerLeg": "J_Bip_L_UpperLeg", "J_Bip_L_Foot": "J_Bip_L_LowerLeg", "J_Bip_L_ToeBase": "J_Bip_L_Foot",
    "J_Bip_R_UpperLeg": "J_Bip_C_Hips", "J_Bip_R_LowerLeg": "J_Bip_R_UpperLeg", "J_Bip_R_Foot": "J_Bip_R_LowerLeg", "J_Bip_R_ToeBase": "J_Bip_R_Foot",
}


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--report", required=True)
    a = ap.parse_args(argv)
    t0 = time.perf_counter()
    tgt = next(o for o in bpy.data.objects if o.type == "ARMATURE" and o.name == "Armature")
    # append source armature + action under distinct names
    with bpy.data.libraries.load(os.path.abspath(a.source), link=False) as (src, dst):
        dst.objects = [n for n in src.objects if n.startswith("Armature")]
        dst.actions = [n for n in src.actions if "Walk_Female" in n]
    src_arm = next(o for o in dst.objects if o.type == "ARMATURE")
    bpy.context.scene.collection.objects.link(src_arm)
    act_src = dst.actions[0]
    if src_arm.animation_data is None:
        src_arm.animation_data_create()
    src_arm.animation_data.action = act_src
    src_arm.hide_render = True
    f0, f1 = [int(round(x)) for x in act_src.frame_range]
    scn = bpy.context.scene
    scn.render.fps = 24

    # rest world rotation matrices
    S_rest = {s: (src_arm.matrix_world.to_3x3() @ src_arm.data.bones[s].matrix_local.to_3x3()) for s in MAP}
    src_parent = {}
    for s, t in MAP.items():
        p = src_arm.data.bones[s].parent
        # nearest mapped ancestor
        cur = p
        while cur is not None and cur.name not in MAP:
            cur = cur.parent
        src_parent[t] = MAP[cur.name] if cur is not None else None
    T_rest = {t: (tgt.matrix_world.to_3x3() @ tgt.data.bones[t].matrix_local.to_3x3()) for t in MAP.values()}
    T_rest_head = {t: (tgt.matrix_world @ tgt.data.bones[t].head_local) for t in MAP.values()}

    # fresh action on target
    if tgt.animation_data is None:
        tgt.animation_data_create()
    new_act = bpy.data.actions.new("Walk_M2M_Female_CC0")
    tgt.animation_data.action = new_act
    for p in tgt.pose.bones:
        p.rotation_mode = "QUATERNION"
        p.rotation_quaternion = (1, 0, 0, 0); p.location = (0, 0, 0)

    joint_motion = {t: 0.0 for t in MAP.values()}
    hip_amp = 0.0
    for f in range(f0, f1 + 1):
        scn.frame_set(f)
        bpy.context.view_layer.update()
        # source world delta rotations D_total = R_anim @ R_rest^T
        D = {}
        for s, t in MAP.items():
            R_anim = src_arm.matrix_world.to_3x3() @ src_arm.pose.bones[s].matrix.to_3x3()
            D[t] = R_anim @ S_rest[s].transposed()
        # hip translation delta in world (source anim hip - source rest hip)
        src_hip = src_arm.matrix_world @ src_arm.pose.bones["DRV_hips"].head
        src_hip_rest = src_arm.matrix_world @ src_arm.data.bones["DRV_hips"].head_local
        t_world = src_hip - src_hip_rest
        hip_amp = max(hip_amp, t_world.length)
        out_frame = f - f0 + 1
        for t in MAP.values():
            par = PARENT[t]
            D_par = D.get(par, Matrix.Identity(3)) if par else Matrix.Identity(3)
            D_local = D_par.transposed() @ D[t]
            B = T_rest[t]
            basis = B.transposed() @ D_local @ B
            q = basis.to_quaternion()
            pb = tgt.pose.bones[t]
            pb.rotation_quaternion = q
            pb.keyframe_insert(data_path="rotation_quaternion", frame=out_frame)
            joint_motion[t] = max(joint_motion[t], math.degrees(q.angle) if q.angle is not None else 0.0)
        # hips root translation (local bone axes); parent Root is static
        pb = tgt.pose.bones["J_Bip_C_Hips"]
        pb.location = T_rest["J_Bip_C_Hips"].transposed() @ t_world
        pb.keyframe_insert(data_path="location", frame=out_frame)
    # linear-ish smooth interpolation; cyclic by identical first/last? source 0..33 has 34 frames, last may not equal first
    # Blender 5.x layered Actions expose channelbags instead of .fcurves;
    # default Bezier interpolation on baked keys is fine here.
    try:
        new_act.use_frame_range = True
        new_act.frame_start = 1
        new_act.frame_end = f1 - f0 + 1
    except Exception:
        pass
    scn.frame_start, scn.frame_end = 1, f1 - f0 + 1
    scn.frame_set(1)
    bpy.context.view_layer.update()
    # remove source rig helper from final file (keep only action data? action belongs to target now)
    bpy.data.objects.remove(src_arm, do_unlink=True)
    for act in list(bpy.data.actions):
        if act.name.startswith("Walk_Female") and act != new_act:
            try:
                bpy.data.actions.remove(act)
            except Exception:
                pass

    report = {
        "schema": "r2a-walk-retarget/v1",
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": "Mesh2Motion mesh2motion-assets (CC0-1.0) rigs/human/locomotion/animation-human-walk-female.blend :: Walk_Female",
        "license": "CC0-1.0 (repo LICENSE verified)",
        "source_action_frames": [f0, f1], "target_action": new_act.name,
        "target_frames": [1, f1 - f0 + 1], "fps": 24,
        "mapped_joints": len(MAP), "joints": list(MAP.values()),
        "max_rotation_deg": {k: round(v, 1) for k, v in joint_motion.items()},
        "hip_translation_max_mm": round(hip_amp * 1000, 2),
        "total_s": round(time.perf_counter() - t0, 3),
    }
    os.makedirs(os.path.dirname(os.path.abspath(a.report)), exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath(a.out))
    # reopen verify
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath(a.out))
    rig = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    report["reopen_action"] = rig.animation_data.action.name if rig.animation_data and rig.animation_data.action else None
    report["reopen_actions"] = [x.name for x in bpy.data.actions]
    report["reopen_frame_range"] = [bpy.context.scene.frame_start, bpy.context.scene.frame_end]
    report["bytes"] = os.path.getsize(os.path.abspath(a.out))
    with open(a.report, "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=1)
    print("RETARGET_OK", report["reopen_action"], report["reopen_frame_range"], report["bytes"], "total_s", report["total_s"])


if __name__ == "__main__":
    main()