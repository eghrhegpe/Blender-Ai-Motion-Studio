"""V04: native 4-second greeting; source VRM proves the expression indices.

Blender 4.3.2, no plugin or new rig. The previous boot action is retained.
Run with --base V03.blend --source Base_Female.vrm --out V04.blend --report report.json.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
import tempfile

import bpy
import numpy as np
from mathutils import Quaternion, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vroid_expression_bindings import single_target_names
from probe_vroid_short_boots import sha, snap, exact_pairs, evaluated
from probe_vroid_character_art import garment_signature

V03_SHA = "138498284b142dfea67b9e888fa49bb6c521082f0ba7ba8b5b8893a330127781"
VRM_SHA = "1995f174f6c8f2211f3c56c9e5fe4f9daf27ee5e648f129479582a259238149b"

def key_signature(face):
    h = hashlib.sha256()
    for k in face.data.shape_keys.key_blocks:
        arr = np.empty(3*len(k.data), dtype=np.float32)
        k.data.foreach_get("co", arr)
        h.update(arr.tobytes())
    return h.hexdigest()

def action_signature(action):
    return hashlib.sha256(json.dumps([(f.data_path, f.array_index,
        [(list(k.co), list(k.handle_left), list(k.handle_right), k.interpolation)
         for k in f.keyframe_points]) for f in action.fcurves]).encode()).hexdigest()

def axis_rotation(bone, axis, angle):
    local = bone.bone.matrix_local.to_quaternion().inverted() @ Vector(axis)
    return Quaternion(local, math.radians(angle))

def pose(bone, rotations, frame):
    q = Quaternion()
    for axis, degrees in rotations:
        q = axis_rotation(bone, axis, degrees) @ q
    bone.rotation_mode = "QUATERNION"
    bone.rotation_quaternion = q
    bone.keyframe_insert("rotation_quaternion", frame=frame, group=bone.name)

def scene_snapshot(scene, objects, frame):
    scene.frame_set(frame)
    bpy.context.view_layer.update()
    return {o.name: evaluated(o)[0] for o in objects}

def main():
    p = argparse.ArgumentParser()
    for k in ("base","source","out","report"):
        p.add_argument("--"+k, type=Path, required=True)
    a = p.parse_args(sys.argv[sys.argv.index("--")+1:])
    assert sha(a.base)==V03_SHA and sha(a.source)==VRM_SHA and not a.out.exists()
    raw = a.source.read_bytes()
    doc = json.loads(raw[20:20+struct.unpack_from("<I",raw,12)[0]])
    vrm = doc["extensions"]["VRM"]
    assert vrm["meta"]["licenseName"]=="CC0"
    groups = vrm["blendShapeMaster"]["blendShapeGroups"]
    # Compare actual glTF import, including every original target's coordinates.
    bpy.ops.wm.read_factory_settings(use_empty=True)
    with tempfile.TemporaryDirectory() as d:
        glb = Path(d)/"reference.glb"; glb.write_bytes(raw)
        bpy.ops.import_scene.gltf(filepath=str(glb))
    ref = key_signature(bpy.data.objects["Face"])
    bpy.ops.wm.open_mainfile(filepath=str(a.base))
    s = bpy.context.scene; s.frame_set(1)
    rig = bpy.data.objects["Armature"]; face = bpy.data.objects["Face"]
    hair = bpy.data.objects["V03 Layered Hair"]; body = bpy.data.objects["Body"]
    assert key_signature(face)==ref
    old = rig.animation_data.action; old_hash=action_signature(old)
    old.use_fake_user=True
    rig.animation_data.action=None
    for b in rig.pose.bones:
        b.location=(0,0,0); b.scale=(1,1,1)
        b.rotation_mode="QUATERNION"; b.rotation_quaternion=Quaternion()
    keys = face.data.shape_keys.key_blocks
    names=single_target_names(groups,0,len(keys)-1)
    for i,name in names.items():
        assert keys[i+1].name==f"target_{i}"
        keys[i+1].name=name
    keyed = {name:keys[i+1] for i,name in names.items()}
    face.data.shape_keys["VRM0_source_sha256"]=VRM_SHA
    face.data.shape_keys["VRM0_original_clips"]=json.dumps(groups,ensure_ascii=False)
    face_sig=key_signature(face); body_sig=garment_signature(body)
    # Natural sides down; positive X is the character's right arm.
    # Gesture uses a modest lateral forearm wave away from head/hair.
    Y=(0,1,0); Z=(0,0,1); X=(1,0,0)
    points=[(1,0,65,5,0,0,0),(12,-7,65,5,0,0,0),
            (24,-10,24,-92,-8,8,0),(36,-5,24,-108,4,-2,-5),
            (48,3,24,-92,-8,-5,4),(60,0,27,-103,4,4,-4),
            (72,0,45,-25,0,0,2),(84,0,65,5,0,0,0),(96,0,65,5,0,0,0)]
    # The two long root→mid→tip hair branches are identified by their hierarchy,
    # rather than arbitrary numeric target names.
    roots=[b for b in rig.pose.bones if b.name.startswith("HairJoint") and
           b.parent.name=="J_Bip_C_Head" and len(b.children)==1 and
           len(b.children[0].children)==1]
    assert len(roots)==2
    weighted={hair.vertex_groups[g.group].name for v in hair.data.vertices for g in v.groups if g.weight>1e-6}
    for frame,head,upper,lower,wrist,tilt,sway in points:
        pose(rig.pose.bones["J_Bip_L_UpperArm"],[(Y,-63),(Z,3)],frame)
        pose(rig.pose.bones["J_Bip_L_LowerArm"],[(Y,-5),(Z,8)],frame)
        pose(rig.pose.bones["J_Bip_R_UpperArm"],[(Y,upper),(Z,-5)],frame)
        pose(rig.pose.bones["J_Bip_R_LowerArm"],[(X,-65 if upper<50 else 0),(Y,lower)],frame)
        pose(rig.pose.bones["J_Bip_R_Hand"],[(Y,wrist)],frame)
        pose(rig.pose.bones["J_Bip_C_Head"],[(Z,head),(Y,tilt)],frame)
        for b in roots:
            pose(b,[(Y,sway)],frame)
            pose(b.children[0],[(Y,-sway*.55)],frame)
    rig.animation_data.action.name="V04 • Turn and greet (96f)"
    # Use source clip targets directly. Avoid compounding full blink and smile.
    face_points=[(1,0,0),(8,0,0),(10,0,1),(13,0,0),(24,.58,0),
                 (48,.65,0),(54,.15,0),(56,0,1),(59,.15,0),
                 (68,.58,0),(84,.12,0),(96,0,0)]
    blink=keyed["Blink (target_13)"]; joy=keyed["Joy (target_3)"]
    for fr,j,b in face_points:
        for key,value in ((joy,j),(blink,b)):
            key.value=value; key.keyframe_insert("value",frame=fr,group=key.name)
    face.data.shape_keys.animation_data.action.name="V04 • Smile and blink"
    s.render.fps=24; s.frame_start=1; s.frame_end=96
    for f,label in ((1,"Ready"),(10,"Blink"),(24,"Greeting"),(48,"Wave"),(56,"Blink"),(84,"Settle")):
        s.timeline_markers.new(label,frame=f)
    obs=[face,hair,body,*[o for o in bpy.data.objects if o.name.startswith("V03 Bow")]]
    probes=[1,10,24,36,48,56,72,96]
    snapshots={f:scene_snapshot(s,obs,f) for f in probes}
    rows=[]
    for f in probes:
        s.frame_set(f); bpy.context.view_layer.update()
        fs=snap(face); hs=snap(hair); bs=snap(body); skin=snap(body,True)
        bows=[snap(o) for o in obs if o.name.startswith("V03 Bow")]
        rows.append({"frame":f,"blink":blink.value,"joy":joy.value,
          "hair_face_pairs":len(exact_pairs(hs,fs)),"hair_body_pairs":len(exact_pairs(hs,bs)),
          "bow_skin_pairs":sum(len(exact_pairs(b,skin)) for b in bows),
          "hair_movement_mm":float(np.linalg.norm(snapshots[f][hair.name]-snapshots[1][hair.name],axis=1).max()*1000)})
    # Isolate expression displacement at the same bone pose, rather than
    # mistaking head movement for facial animation.
    expression_motion={}
    for frame,key in ((10,blink),(24,joy)):
        s.frame_set(frame); bpy.context.view_layer.update()
        expressed=evaluated(face)[0]
        key.value=0; bpy.context.view_layer.update()
        neutral=evaluated(face)[0]
        expression_motion[key.name]=float(np.linalg.norm(expressed-neutral,axis=1).max()*1000)
        assert expression_motion[key.name]>1
        s.frame_set(frame); bpy.context.view_layer.update()
    # Isolate the independent hair-bone effect from head rotation.
    s.frame_set(48); bpy.context.view_layer.update(); before=evaluated(hair)[0]
    for b in roots:
        b.rotation_quaternion=Quaternion(); b.children[0].rotation_quaternion=Quaternion()
    bpy.context.view_layer.update(); after=evaluated(hair)[0]
    independent=float(np.linalg.norm(before-after,axis=1).max()*1000)
    assert independent>1
    s.frame_set(1); bpy.context.view_layer.update()
    assert key_signature(face)==face_sig==ref and garment_signature(body)==body_sig
    assert action_signature(old)==old_hash
    # Open on a genuinely non-default greeting pose, not an untested T-pose.
    s.frame_set(24); bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(a.out),compress=True)
    bpy.ops.wm.open_mainfile(filepath=str(a.out))
    s=bpy.context.scene; assert s.frame_current==24
    rig=bpy.data.objects["Armature"]; face=bpy.data.objects["Face"]
    assert key_signature(face)==ref and action_signature(bpy.data.actions["V02 short boot motion probe"])==old_hash
    reopened=0.0
    for fr in probes:
        now=scene_snapshot(s,[bpy.data.objects[n] for n in snapshots[fr]],fr)
        for n,v in now.items():
            reopened=max(reopened,float(np.abs(v-snapshots[fr][n]).max()))
    assert reopened<1e-6, reopened
    assert max(float(np.linalg.norm(snapshots[f]["Face"]-snapshots[1]["Face"],axis=1).max()) for f in probes)>.001
    report={"schema":"v04-character-performance/v1","base_sha":V03_SHA,"vrm_sha":VRM_SHA,
        "blender":bpy.app.version_string,"blend_sha":sha(a.out),"original_face_signature":ref,
        "renamed_indices":names,"face_keys":len(face.data.shape_keys.key_blocks),
        "old_action_sha":old_hash,"old_action_preserved":True,"hair_joint_weighted":len({b.name for b in rig.pose.bones if b.name.startswith("HairJoint")}&weighted),
        "hair_roots":[b.name for b in rig.pose.bones if b.name.startswith("HairJoint") and b.parent.name=="J_Bip_C_Head" and len(b.children)==1 and len(b.children[0].children)==1],
        "independent_hair_motion_mm":independent,"expression_motion_mm":expression_motion,"reopen_max_coordinate_error_m":reopened,
        "frames":96,"fps":24,"rows":rows,"skin_shirt_signature":body_sig}
    a.report.write_text(json.dumps(report,indent=2,ensure_ascii=False))
if __name__=="__main__":main()
