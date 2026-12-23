"""V06 reusable native facial expression performance (four-second, 24 fps).

Only for the verified Base_Female-derived 57-key topology; all coordinates,
existing actions and skinning remain untouched.  It copies the body action
and appends head/eye channels; independent face action stores brow/mouth/
eye/blink values.  No new shape keys or expression runtime are introduced.

CLI: blender -b -t 2 -P vroid_face_performance.py -- --base V05.blend
     --out V06-face.blend --report face.json --render-dir face-pics
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Quaternion, Vector

# These are native morph components, independently verified against V04 Joy's
# source-bound target_3 on the exact V05 asset, not a guessed semantic mapping.
FACE_SHA = "8849fe6585fd13348320184c0269dc916e71615a1ba9033990de0595c392233b"
# Native timeline: edit these curves to change the performance.
JOY = [(1,0.0),(13,0.0),(25,.52),(32,.63),(56,.65),(70,.52),(84,.18),(96,0.0)]
BLINK = [(1,0.0),(9,0.0),(11,1.0),(12,.8),(15,0.0),(39,0.0),
         (42,1.0),(43,.9),(46,0.0),(73,0.0),(75,1.0),(76,.7),(79,0.0),(96,0.0)]
# Head yaw/pitch, and gaze relative to head. Eyes lead the turn modestly.
POSES = [(1,0,0,0),(8,0,0,3),(16,7,-2,3),(26,11,-3,-2),(36,8,0,-3),
         (48,3,1,0),(58,-5,2,-3),(66,-9,1,2),(78,-5,0,2),(88,0,0,0),(96,0,0,0)]

def sig_keys(face):
    h = hashlib.sha256()
    for k in face.data.shape_keys.key_blocks:
        a = np.empty(len(k.data)*3, dtype=np.float32)
        k.data.foreach_get("co",a)
        h.update(a.tobytes())
    return h.hexdigest()

def action_signature(act):
    return hashlib.sha256(json.dumps([(f.data_path,f.array_index,
        [(list(k.co),list(k.handle_left),list(k.handle_right),k.interpolation)
            for k in f.keyframe_points]) for f in act.fcurves]).encode()).hexdigest()

def original_key_map(face):
    """Accept raw target_N or V04 renamed aliases with original index retained."""
    ks = face.data.shape_keys.key_blocks
    if len(ks) != 57 or sig_keys(face) != FACE_SHA:
        raise ValueError("Unknown face basis/morph coordinates; refuse hard-coded semantics")
    result={}
    for i,key in enumerate(ks[1:]):
        n = f"target_{i}"
        if key.name != n and not key.name.endswith(f"({n})"):
            raise ValueError(f"Shape key order/name differs: {key.name!r} vs {n!r}")
        result[i]=key
    return result

def key_delta(k, base):
    a=np.empty(len(k.data)*3,dtype=np.float32)
    k.data.foreach_get("co",a)
    return a.reshape(-1,3).astype(np.float64)-base

def material_indices(face, fragments):
    ids=[i for i,s in enumerate(face.material_slots) if s.material is not None
         and any(x in s.material.name for x in fragments)]
    return sorted({int(i) for p in face.data.polygons if p.material_index in ids for i in p.vertices})

def decomposition_witness(face, keys):
    b=face.data.shape_keys.key_blocks[0]
    v=np.array([tuple(x.co) for x in b.data],dtype=np.float64)
    delta={i:key_delta(keys[i],v) for i in (3,8,13,17,31)}
    err=float(np.linalg.norm(delta[3]-delta[8]-delta[17]-delta[31],axis=1).max()*1000)
    if err > .002:
        raise ValueError(f"Joy components failed identity check: {err:.6f} mm")
    # Full-blink region by actual vertex displacement rather than world-coordinate guess.
    eye=np.linalg.norm(delta[13],axis=1)>.001
    if not eye.any():
        raise ValueError("Missing measurable blink delta")
    mouth=material_indices(face,("FaceMouth",))
    eyeline=material_indices(face,("FaceEyeline","FaceEyelash"))
    if not mouth or not eyeline:
        raise ValueError("Expected facial material groups not present")
    # At Joy=.65/blink=1, naive addition contributes extra eye Joy deformation.
    # Compare excess from blink-only reference on the exact same vertex IDs.
    naive=(delta[3]*.65+delta[13])
    split=(delta[8]*.65+delta[31]*.65+delta[13])
    out={"joy_component_max_error_mm":err,"blink_moved_vertices_gt_1mm":int(eye.sum()),
         "naive_extra_vs_blink_on_blink_region_mm":float(np.linalg.norm(naive[eye]-delta[13][eye],axis=1).max()*1000),
         "split_extra_vs_blink_on_blink_region_mm":float(np.linalg.norm(split[eye]-delta[13][eye],axis=1).max()*1000),
         "mouth_joy_blend_preserved_mm":float(np.linalg.norm((split-naive)[mouth],axis=1).max()*1000),
         "native_joy_eye_delta_mm":float(np.linalg.norm(delta[17][eyeline],axis=1).max()*1000),
         "native_blink_delta_mm":float(np.linalg.norm(delta[13][eyeline],axis=1).max()*1000)}
    if not out["split_extra_vs_blink_on_blink_region_mm"] < out["naive_extra_vs_blink_on_blink_region_mm"]:
        raise ValueError("Split did not reduce additive over-closure witness")
    # This is a displacement bound, not a claim about eye watertightness.
    return out

def smooth_at(points,f):
    if f<=points[0][0]:return points[0][1]
    if f>=points[-1][0]:return points[-1][1]
    for (lo,a),(hi,b) in zip(points,points[1:]):
        if lo<=f<=hi:
            t=(f-lo)/(hi-lo)
            return a+(b-a)*t*t*(3-2*t)
    raise AssertionError("outside interval")

def axis_rotation(bone, axis, angle):
    # Same rest-axis conversion as existing probe_vroid_performance.py.
    local = bone.bone.matrix_local.to_quaternion().inverted() @ Vector(axis)
    return Quaternion(local, math.radians(angle))

def pose(bone, rotations, frame):
    q=Quaternion()
    for a,d in rotations:q=axis_rotation(bone,a,d)@q
    bone.rotation_mode="QUATERNION"
    bone.rotation_quaternion=q
    bone.keyframe_insert("rotation_quaternion",frame=frame,group=bone.name)

def apply_face_performance(scene,rig,face,body_action=None, *, start=1, end=96, add_arms=False, retime_body=False):
    """Install separate face action and body-action copy; preserve input actions.

    Body-action frame times are unchanged unless retime_body=True (standalone
    demo only). For an integrated 96-frame body clip, keep retime_body=False.
    Refuse pre-existing head/eye/optional arm channels to avoid collision.
    Source signature and independent face curve names are verified in report.
    """
    if end <= start:
        raise ValueError("invalid clip range")
    tm=lambda f: start+(end-start)*(f-1)/95
    keys=original_key_map(face)
    witness=decomposition_witness(face,keys)
    source=body_action or (rig.animation_data.action if rig.animation_data else None)
    if source is None:
        raise ValueError("body Action required")
    src_hash=action_signature(source)
    names=["J_Bip_C_Head","J_Adj_L_FaceEye","J_Adj_R_FaceEye"]
    armnames=["J_Bip_L_UpperArm","J_Bip_L_LowerArm","J_Bip_R_UpperArm","J_Bip_R_LowerArm"]
    if add_arms: names+=armnames
    if any(f.data_path.startswith(f'pose.bones["{n}"].') for f in source.fcurves for n in names):
        raise ValueError("input already animates target head/eye/arm channels; refuse override")
    source.use_fake_user=True
    # Keep the original curve payload and actual values as the lower-body oracle.
    body=source.copy()
    body.name="V06 • Body + head and gaze"
    body.use_fake_user=True
    rig.animation_data_create().action=body
    # Retiming only this copy's key points+handles; parent integration defaults off.
    if retime_body:
        lo,hi=source.frame_range
        if hi<=lo:raise ValueError("source body action has no duration")
        for fc in body.fcurves:
            for kp in fc.keyframe_points:
                for attr in ("co","handle_left","handle_right"):
                    v=getattr(kp,attr); v.x=start+(end-start)*(v.x-lo)/(hi-lo)
    if add_arms:
        for fr in (1,96):
            for side,sgn in (("L",-1),("R",1)):
                pose(rig.pose.bones[f"J_Bip_{side}_UpperArm"],[((0,1,0),sgn*61),((0,0,1),sgn*-3)],tm(fr))
                pose(rig.pose.bones[f"J_Bip_{side}_LowerArm"],[((0,1,0),sgn*7)],tm(fr))
    for fr,yaw,pitch,gaze in POSES:
        pose(rig.pose.bones["J_Bip_C_Head"],[((0,0,1),yaw),((1,0,0),pitch)],tm(fr))
        for side in ("L","R"):
            pose(rig.pose.bones[f"J_Adj_{side}_FaceEye"],[((0,0,1),gaze)],tm(fr))
    if not retime_body:
        # Every original channel must survive unchanged, including the hold
        # after the 48-frame stress probe.  Sample full source frame range and
        # the extended clip; reject cycles or nonconstant extrapolation if
        # the caller expects a stationary second half.
        orig_span=source.frame_range
        checks=[]
        for old_fc in source.fcurves:
            new_fc=body.fcurves.find(old_fc.data_path,index=old_fc.array_index)
            if not new_fc:raise ValueError("copy lost a source channel")
            for frame in range(int(start),int(end)+1):
                expected=old_fc.evaluate(min(float(frame),float(orig_span[1])))
                checks.append(abs(float(new_fc.evaluate(frame))-expected))
        held_curve_max=max(checks,default=0.)
        if held_curve_max>1e-6:raise ValueError(f"body-copy/hold mismatch {held_curve_max}")
    else: held_curve_max=None
    # Preserve an existing face Action, if any; this clip is independent.
    face_data=face.data.shape_keys
    anim=face_data.animation_data_create()
    old_face=anim.action
    if old_face:
        old_face.use_fake_user=True
    anim.action=None
    for k in keys.values():k.value=0.
    expr=bpy.data.actions.new("V06 • Smile with blink")
    expr.use_fake_user=True
    anim.action=expr
    # Sample each frame because eye-smile attenuation is the product of two
    # independent smooth curves; native editable fcurves, not a runtime driver.
    for frame in range(1,97):
        j=smooth_at(JOY,frame); b=smooth_at(BLINK,frame)
        # Eyes yield to blink. Eyebrow and mouth keep joy throughout.
        for i,w in ((8,j),(31,j),(17,j*(1-b)),(13,b)):
            keys[i].value=w; keys[i].keyframe_insert("value",frame=tm(frame),group=keys[i].name)
    for fc in expr.fcurves:
        for kp in fc.keyframe_points:kp.interpolation="LINEAR"
    # Identity of all imported morph coordinate arrays and original Action.
    assert sig_keys(face)==FACE_SHA and action_signature(source)==src_hash
    scene.frame_start=start;scene.frame_end=end;scene.render.fps=24
    scene.frame_set(round(tm(32)))
    bpy.context.view_layer.update()
    return {"source_body_action":source.name,"source_body_sha":src_hash,
            "body_action":body.name,"face_action":expr.name,
            "source_face_action":old_face.name if old_face else None,
            "source_body_preserved":action_signature(source)==src_hash,
            "face_coordinate_signature":sig_keys(face),"face_key_count":len(face_data.key_blocks),
            "retimed_copy":bool(retime_body),"body_copy_hold_max_error":held_curve_max,"decomposition":witness,
            "frames":[int(start),int(end)],"fps":24}

def evaluated(o):
    dg=bpy.context.evaluated_depsgraph_get(); ev=o.evaluated_get(dg)
    m=ev.to_mesh()
    try:return np.array([tuple(ev.matrix_world @ v.co) for v in m.vertices])
    finally:ev.to_mesh_clear()

def snapshots(scene,rig,face,samples):
    result={};keys=original_key_map(face)
    face_anim=face.data.shape_keys.animation_data
    expr=face_anim.action
    coords={}
    for fr in samples:
        scene.frame_set(fr);bpy.context.view_layer.update()
        posed=evaluated(face)
        coords[fr]=posed.copy()
        values={i:float(keys[i].value) for i in (8,13,17,31)}
        # isolate native expression at identical head/eye pose; remove expression
        # action only temporarily and zero keys explicitly (no action overwrites).
        face_anim.action=None
        for k in keys.values():k.value=0
        bpy.context.view_layer.update()
        neutral=evaluated(face)
        face_anim.action=expr;scene.frame_set(fr);bpy.context.view_layer.update()
        replay=evaluated(face)
        assert np.max(np.abs(replay-posed))<1e-6
        result[str(fr)]={"weights":values,"expression_max_mm":float(np.linalg.norm(posed-neutral,axis=1).max()*1000),
                        "head_rotation_deg":math.degrees(rig.pose.bones["J_Bip_C_Head"].rotation_quaternion.angle),
                        "eye_rotation_deg":math.degrees(rig.pose.bones["J_Adj_L_FaceEye"].rotation_quaternion.angle)}
    return result,coords

def render_pair(scene,face,rig,directory):
    directory.mkdir(parents=True,exist_ok=True)
    # Same head center/photography in both renders. No camera tracking the pose.
    world=bpy.data.worlds.new("V06 Face preview World");world.use_nodes=True
    world.node_tree.nodes["Background"].inputs[0].default_value=(.36,.40,.46,1)
    world.node_tree.nodes["Background"].inputs[1].default_value=.6
    scene.world=world
    for label,loc,power,size in (
        ("Key",(-.6,1.7,2.1),110,1.2),("Fill",(.8,1.3,1.7),65,1.0),("Rim",(.0,-.75,2.1),75,.8)):
        ld=bpy.data.lights.new("V06 "+label,"AREA");ld.energy=power;ld.shape="DISK";ld.size=size
        li=bpy.data.objects.new("V06 "+label,ld);scene.collection.objects.link(li)
        li.location=loc;li.rotation_euler=(Vector((0,0,1.45))-li.location).to_track_quat("-Z","Y").to_euler()
    camd=bpy.data.cameras.new("V06 portrait");cam=bpy.data.objects.new("V06 portrait",camd)
    scene.collection.objects.link(cam);scene.camera=cam
    camd.type="ORTHO";camd.ortho_scale=.42
    cam.location=(.22,2.35,1.49)
    cam.rotation_euler=(Vector((0,.015,1.455))-cam.location).to_track_quat("-Z","Y").to_euler()
    scene.render.engine="CYCLES";scene.cycles.device="CPU";scene.cycles.samples=12
    scene.cycles.use_denoising=False;scene.render.resolution_x=scene.render.resolution_y=480
    scene.render.resolution_percentage=100;scene.render.image_settings.file_format="PNG"
    for fr,tag in ((32,"smile"),(42,"blink_while_smiling")):
        scene.frame_set(fr)
        scene.render.filepath=str(directory/(tag+".png"))
        bpy.ops.render.render(write_still=True)

def main():
    ap=argparse.ArgumentParser()
    for k in ("base","out","report"):ap.add_argument("--"+k,type=Path,required=True)
    ap.add_argument("--render-dir",type=Path);ap.add_argument("--hold-body",action="store_true",help="preserve the original body frame times; verify constant hold after its final frame");a=ap.parse_args(sys.argv[sys.argv.index("--")+1:])
    if a.out.exists():raise ValueError("refuse overwrite")
    src_sha=hashlib.sha256(a.base.read_bytes()).hexdigest()
    bpy.ops.wm.open_mainfile(filepath=str(a.base))
    sc=bpy.context.scene;r=bpy.data.objects["Armature"];f=bpy.data.objects["Face"]
    report=apply_face_performance(sc,r,f,add_arms=True,retime_body=not a.hold_body)
    samples=[1,11,16,32,42,56,75,96]
    rows,coords=snapshots(sc,r,f,samples)
    assert rows["42"]["weights"][13]>.99 and rows["42"]["weights"][17]<1e-6
    assert rows["42"]["weights"][31]>.5 and rows["42"]["expression_max_mm"]>1
    report["source_sha"]=src_sha; report["blender"]=bpy.app.version_string;report["samples"]=rows
    sc.frame_set(32)
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(a.out),compress=True)
    bpy.ops.wm.open_mainfile(filepath=str(a.out))
    sc=bpy.context.scene; r=bpy.data.objects["Armature"];f=bpy.data.objects["Face"]
    err=0.
    for fr in samples:
        sc.frame_set(fr);bpy.context.view_layer.update()
        err=max(err,float(np.linalg.norm(evaluated(f)-coords[fr],axis=1).max()*1000))
    report["reopen_max_mm"]=err
    report["reopen_source_body_preserved"]=action_signature(bpy.data.actions[report["source_body_action"]])==report["source_body_sha"]
    assert err<.001 and report["reopen_source_body_preserved"] and sig_keys(f)==FACE_SHA
    report["source_unchanged"]=hashlib.sha256(a.base.read_bytes()).hexdigest()==src_sha
    assert report["source_unchanged"]
    a.report.write_text(json.dumps(report,indent=2,ensure_ascii=False))
    if a.render_dir:render_pair(sc,f,r,a.render_dir)
    print("V06_FACE_PASS",report["decomposition"],"reopen max mm",err)
if __name__=="__main__":main()
