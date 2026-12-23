"""Research-only native hip-to-skirt drivers with an independent manual layer."""
import argparse
import json
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector
sys.path.insert(0,str(Path(__file__).resolve().parent))
from run_real_skirt_rotation import install, layout, coordinates, cage, LEFT, RIGHT
from real_body_rig import pelvis_ancestor, THIGHS
from real_body_rotation import deform, pose_angles
from run_real_skirt_drive import MAIN, setup, pose, sha, BodyClearance
from fit_geometry import _points, _rings

def controls(scene,garment,w,pivots,axes,source,names,parents):
    if source.matrix_world != Matrix.Identity(4):
        raise ValueError("source must use canonical scene coordinates")
    pel=pelvis_ancestor(names,parents)
    source_rest=source.data.bones[pel].matrix_local.copy()
    rig=install(scene,garment,w,pivots)
    bpy.ops.object.mode_set(mode="EDIT")
    try:
        eb=rig.data.edit_bones
        b=eb["Waist"]
        sectors=[eb[f"Sector_{i}"] for i in range(4)]
        rest=[(s.head.copy(),s.tail.copy(),s.roll) for s in sectors]
        for s in sectors: s.parent=None
        b.head=source_rest.translation
        b.tail=b.head+source_rest.to_3x3().col[1]*.12
        b.align_roll(source_rest.to_3x3().col[2])
        for i,(s,(h,t,roll)) in enumerate(zip(sectors,rest)):
            auto=eb.new(f"Auto_{i}")
            auto.head,auto.tail,auto.roll=h,t,roll
            auto.parent=b
            auto.use_deform=False
            s.head,s.tail,s.roll=h,t,roll
            s.parent=auto
    finally:
        bpy.ops.object.mode_set(mode="OBJECT")
    c=rig.pose.bones["Waist"].constraints.new("COPY_TRANSFORMS")
    c.target=source
    c.subtarget=pel
    c.owner_space=c.target_space="POSE"
    for side,indices in enumerate((LEFT,RIGHT)):
        hip=source.pose.bones[THIGHS[side]]
        hip.rotation_mode="QUATERNION"
        v=hip.bone.matrix_local.to_3x3().inverted()@Vector((1.,0.,0.))
        for i,gain in zip(indices,(math.radians(26.009),math.radians(-5.912))):
            a=rig.pose.bones[f"Auto_{i}"]
            uv=a.bone.matrix_local.to_3x3().inverted()@Vector(axes[i])
            a.rotation_mode=rig.pose.bones[f"Sector_{i}"].rotation_mode="QUATERNION"
            twist=f"(2*atan2((1 if qw >= 0 else -1)*({v.x:.9g}*qx+{v.y:.9g}*qy+{v.z:.9g}*qz),abs(qw)))"
            a["activation"]=0.
            d=a.driver_add('["activation"]').driver
            for j,n in enumerate(("qw","qx","qy","qz")):
                var=d.variables.new()
                var.name=n
                var.type="SINGLE_PROP"
                tar=var.targets[0]
                tar.id=source
                tar.data_path=hip.path_from_id("rotation_quaternion")+f"[{j}]"
            d.expression=f"min(1,max(0,({twist}-{math.radians(10):.9g})/{math.radians(40):.9g}))"
            for idx in range(4):
                d=a.driver_add("rotation_quaternion",idx).driver
                var=d.variables.new()
                var.name="t"
                var.type="SINGLE_PROP"
                tar=var.targets[0]
                tar.id=rig
                tar.data_path=a.path_from_id()+'["activation"]'
                expression=f"({gain:.9g}*t*t*(3-2*t))"
                d.expression=f"cos({expression}/2)" if idx==0 else f"{uv[idx-1]}*sin({expression}/2)"
    bpy.context.view_layer.update()
    assert all(fc.driver.is_simple_expression for fc in rig.animation_data.drivers)
    return rig,pel

def experiment(a, data, shape):
    body,source,waist,_=setup(a,data,shape)
    scene=bpy.context.scene
    g=scene.objects[MAIN]
    p=coordinates(g)
    _,ring=_rings(g,_points(g))
    top=ring["vertex_list"]
    w,piv,axes=layout(p,top)
    names,parents=[data[k].tolist() for k in ("bone_labels","bone_parents")]
    r,pel=controls(scene,g,w,piv,axes,source,names,parents)
    source_name=source.name
    rig_name=r.name
    fabrication=[m.name for m in g.modifiers if m.type!="ARMATURE" and m.show_viewport]
    for name in fabrication: g.modifiers[name].show_viewport=False
    rows=[]
    def compare(l,right,move=False,manual=0.,frozen=False,sign=1):
        exp=np.zeros(4)
        for side,value,idx in zip(THIGHS,(l,right),(LEFT,RIGHT)):
            hip=source.pose.bones[side]
            u=hip.bone.matrix_local.to_3x3().inverted()@Vector((1.,0.,0.))
            if not frozen:
                hip.rotation_quaternion=tuple(x*sign for x in Quaternion(u,math.radians(value)))
            exp[list(idx)]=pose_angles(np.radians([26.009,-5.912]),value)
        pelvis=source.pose.bones[pel]
        if not frozen:
            pelvis.rotation_mode="QUATERNION"
            pelvis.location=(.06,-.04,.13) if move else (0,0,0)
            pelvis.rotation_quaternion=Quaternion((0,1,0),.43 if move else 0)
        pb=bpy.data.objects[rig_name].pose.bones["Sector_1"]
        uv=pb.bone.matrix_local.to_3x3().inverted()@Vector(axes[1])
        pb.rotation_quaternion=Quaternion(uv,math.radians(manual))
        exp[1]+=math.radians(manual)
        bpy.context.view_layer.update()
        pm=np.asarray(pelvis.matrix@pelvis.bone.matrix_local.inverted())
        oracle=deform(p,w,piv,axes,exp)@pm[:3,:3].T+pm[:3,3]
        actual=cage(g)
        d=np.linalg.norm(actual-oracle,axis=1)
        manual_impact=np.linalg.norm(actual-(deform(p,w,piv,axes,exp-np.eye(4)[1]*math.radians(manual))@pm[:3,:3].T+pm[:3,3]),axis=1).max()*1e3
        assert d.max()<1e-5
        assert all(fc.driver.is_valid for fc in bpy.data.objects[rig_name].animation_data.drivers)
        rows.append(dict(left=l,right=right,pelvis_move=move,manual=manual,sign=sign,
                         error_um=float(d.max()*1e6),waist_error_um=float(d[top].max()*1e6),
                         manual_impact_mm=float(manual_impact),frozen=frozen))
        return actual
    for l,rr,m,o,s in [(0,0,False,0,1),(25,0,False,0,1),(0,50,False,0,1),(-30,70,False,0,1),(25,17,True,0,1),(25,17,True,12,1),(25,17,True,12,-1),(0,0,False,0,1)]:
        compare(l,rr,m,o,sign=s)
    before=compare(25,17,True,12).copy()
    with TemporaryDirectory() as tmp:
        saved=Path(tmp)/"controls.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(saved))
        bpy.ops.wm.open_mainfile(filepath=str(saved))
        source=bpy.data.objects[source_name]
        g=bpy.data.objects[MAIN]
        bpy.context.view_layer.update()
        reopen=float(np.linalg.norm(cage(g)-before,axis=1).max()*1e6)
        assert reopen<10
    rest,targets=[data[shape+"_"+k] for k in ("rest_bone_poses","pose_bone_poses")]
    physical=[]
    for i,(l,rr) in enumerate([(0,0),(30,-8.4),(50,-14),(-14,50)]):
        pose(source,names,parents,rest,targets[i])
        compare(l,rr,frozen=True)
        for name in fabrication: g.modifiers[name].show_viewport=True
        bpy.context.view_layer.update()
        m=BodyClearance(data[shape+"_pose_vertices"][i],data["faces"].tolist(),waist_z=waist,leg_z=waist-.20).measure_skirt()[MAIN]
        physical.append(m)
        for name in fabrication: g.modifiers[name].show_viewport=False
        bpy.context.view_layer.update()
    return dict(rows=rows,reopen_error_um=reopen,actual_clearance=physical)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("reference","baseline","out"): p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    a.reference=a.reference.resolve()
    a.baseline=a.baseline.resolve()
    fingerprints=(sha(a.reference),sha(a.baseline))
    assert json.loads((a.reference.parent/"report.json").read_text())["reference_sha256"]==fingerprints[0]
    from engine.native_replay import expected_input_hashes
    receipt=json.loads((a.baseline.parent/"replay.json").read_text())
    assert receipt.get("course")=="skirt" and receipt.get("blender")==bpy.app.version_string
    assert receipt.get("inputs_sha256")==expected_input_hashes(Path(__file__).resolve().parent.parent/"skirt.json")
    with np.load(a.reference,allow_pickle=False) as data:
        result={shape:experiment(a,data,shape) for shape in ("neutral","weight_med")}
    assert (sha(a.reference),sha(a.baseline))==fingerprints
    a.out.parent.mkdir(parents=True,exist_ok=True)
    a.out.write_text(json.dumps(dict(blender=bpy.app.version_string,reference_sha256=fingerprints[0],baseline_sha256=fingerprints[1],cases=result),indent=2))
if __name__=="__main__": main()
