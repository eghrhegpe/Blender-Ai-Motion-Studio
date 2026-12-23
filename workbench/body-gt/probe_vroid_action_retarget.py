"""V06: preserve authored source ankle and foot trajectories after V05 edit.

No claim of grounded gait: the old V02 Action is an FK stress motion. Preserve
the source as an independent geometric target. The new baked Action is a copy.
"""
import argparse,json,sys,math
from pathlib import Path
import bpy
import numpy as np
from mathutils import Vector
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent/"r-experiments")]
from probe_vroid_short_boots import sha,evaluated,snap,exact_pairs
from probe_vroid_performance import V03_SHA,action_signature,key_signature
from probe_vroid_knee_rebalance import mesh_contract
from vroid_retarget_math import knee_for_target

V05_SHA="8ec17fe56a82977db3ca2e2229c9d603167cc3f19237da8f7f69e876d8cfade1"
FRAMES=range(1,49)
SIDES=("L","R")
PARTS=("V02.Boot.L","V02.Boot.R","Skirt")

def arr(v):return np.array(tuple(v),dtype=float)
def maxmm(a,b):return float(np.max(np.linalg.norm(a-b,axis=-1))*1000)
def names(side):return [f"J_Bip_{side}_{n}" for n in ("UpperLeg","LowerLeg","Foot","ToeBase")]
def joints(r,side):return [r.pose.bones[n] for n in names(side)]
def measure(r,s):
    hip,knee,foot,toe=joints(r,s)
    o=bpy.data.objects[f"V02.Boot.{s}"]
    # Authored exterior cap: existing boot builder appends outer bottom cap
    # ahead of the inner cavity cap. Never use inner-floor vertices.
    cap=sorted(o.data.polygons[1440].vertices)
    assert cap==list(range(40))
    return {"hip":arr(hip.head),"knee":arr(knee.head),"ankle":arr(foot.head),
            "foot_q":foot.matrix.to_quaternion(),"toe_q":toe.matrix.to_quaternion(),
            "sole":evaluated(o)[0][cap]}
def source_rows():
    r=bpy.data.objects["Armature"]
    assert np.allclose(np.asarray(r.matrix_world),np.eye(4),atol=1e-7)
    sc=bpy.context.scene;r.data.pose_position="POSE"
    rows={}
    for f in FRAMES:
        sc.frame_set(f);bpy.context.view_layer.update()
        rows[f]={s:measure(r,s) for s in SIDES}
    return rows
def point_at(pb,child,target):
    # Align actual evaluated child HEAD vector, not Blender's artificial bone tail.
    old=child.head-pb.head;desired=Vector(target)-pb.head
    if old.length<1e-8 or desired.length<1e-8:raise ValueError("zero segment")
    q=old.rotation_difference(desired)
    m=(q.to_matrix()@pb.matrix.to_3x3()).to_4x4();m.translation=pb.head.copy()
    pb.matrix=m
    bpy.context.view_layer.update()
def orient(pb,q):
    m=q.to_matrix().to_4x4();m.translation=pb.head.copy();pb.matrix=m
    bpy.context.view_layer.update()
def angle_deg(a,b):
    q=a.rotation_difference(b);ang=math.degrees(q.angle)
    return min(ang,360-ang)
def source_tri_faces(obj,skin=False):
    e=obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    m=e.to_mesh()
    try:
        m.calc_loop_triangles()
        attr=m.attributes.get("v01_source_face")
        return [int(attr.data[t.polygon_index].value) if attr else int(t.polygon_index)
                for t in m.loop_triangles if not skin or m.polygons[t.polygon_index].material_index==0]
    finally:e.to_mesh_clear()
def pair_rows():
    o=bpy.data.objects["Body"];body=snap(o,True);bf=source_tri_faces(o,True)
    out={}
    for n in PARTS:
        obj=bpy.data.objects[n];hit=exact_pairs(body,snap(obj));gf=source_tri_faces(obj)
        out[n]={"triangle_pairs":len(hit),"face_pairs":sorted({(bf[i],gf[j]) for i,j in hit})}
    return out
def err(a,b):
    return {"ankle_mm":maxmm(a["ankle"],b["ankle"]),"sole_mm":maxmm(a["sole"],b["sole"]),
            "foot_deg":float(angle_deg(a["foot_q"],b["foot_q"])),
            "toe_deg":float(angle_deg(a["toe_q"],b["toe_q"])),
            "min_sole_z_mm":float(b["sole"][:,2].min()*1000)}
def pose_dims(r,s):
    h,k,a,_=joints(r,s)
    return np.array([(k.head-h.head).length,(a.head-k.head).length])
def main():
    p=argparse.ArgumentParser();p.add_argument("--source",type=Path,required=True);p.add_argument("--edited",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:]);assert sha(a.source)==V03_SHA and sha(a.edited)==V05_SHA
    a.out.mkdir(parents=True,exist_ok=False)
    bpy.ops.wm.open_mainfile(filepath=str(a.source))
    source=source_rows()
    bpy.ops.wm.open_mainfile(filepath=str(a.edited))
    r=bpy.data.objects["Armature"];sc=bpy.context.scene;old=r.animation_data.action
    old_sig=action_signature(old)
    assert old.name=="V02 short boot motion probe"
    old.use_fake_user=True
    face_sig=key_signature(bpy.data.objects["Face"])
    contracts={o.name:mesh_contract(o) for o in bpy.context.view_layer.objects if o.type=="MESH"}
    rest={s:np.array([(r.data.bones[names(s)[i+1]].head_local-r.data.bones[names(s)[i]].head_local).length for i in (0,1)]) for s in SIDES}
    direct=source_rows();base_collision={}
    for f in FRAMES:
        sc.frame_set(f);base_collision[f]=pair_rows()
    native=old.copy();native.name="V06 source trajectory retarget";native.use_fake_user=True;r.animation_data.action=native
    quats={};rejected=[];location_errors=[];scale_errors=[];length_errors=[]
    for f in FRAMES:
        sc.frame_set(f);bpy.context.view_layer.update()
        for s in SIDES:
            h,k,foot,toe=joints(r,s);ref=source[f][s]
            assert np.linalg.norm(arr(h.head)-ref["hip"])<1e-6
            # Original pose's bend plane expressed as direction toward source knee.
            try:goal=knee_for_target(arr(h.head),ref["ankle"],*rest[s],ref["knee"]-ref["hip"])
            except ValueError as e:
                rejected.append({"f":f,"side":s,"reason":str(e)});continue
            point_at(h,k,goal);point_at(k,foot,ref["ankle"]);orient(foot,ref["foot_q"]);orient(toe,ref["toe_q"])
            for pb in (h,k,foot,toe):
                location_errors.append(pb.location.length);scale_errors.append(max(abs(v-1) for v in pb.scale))
                q=pb.rotation_quaternion.copy()
                if pb.name in quats and q.dot(quats[pb.name])<0:q.negate()
                pb.rotation_quaternion=q;quats[pb.name]=q.copy()
                pb.keyframe_insert(data_path="rotation_quaternion",frame=f,group=pb.name)
            length_errors.append(float(np.max(abs(pose_dims(r,s)-rest[s]))))
    # Re-evaluate only keyed rotation channels after Blender has discarded transient
    # matrix-derived location/scale. Verify unchanged source and exact mesh contracts.
    assert action_signature(old)==old_sig and key_signature(bpy.data.objects["Face"])==face_sig
    assert all(mesh_contract(bpy.data.objects[n])==v for n,v in contracts.items())
    report={"schema":"v06-native-trajectory/v1","blender":bpy.app.version_string,"source_sha":V03_SHA,"edited_sha":V05_SHA,
            "scope":"48-frame FK stress trajectory, not ground contact or real gait",
            "old_action_preserved":True,"mesh_contracts_preserved":True,"face_keys_preserved":True,
            "rest_length_mm":{s:(v*1000).tolist() for s,v in rest.items()},
            "rejected":rejected,"transient_max_translation_mm":max(location_errors)*1000,
            "transient_max_scale_error":max(scale_errors),"max_length_residual_mm":max(length_errors)*1000,
            "frames":[]}
    expected={}
    for f in FRAMES:
        sc.frame_set(f);bpy.context.view_layer.update()
        pairs=pair_rows()
        row={"frame":f,"sides":{},"direct_pairs":{n:v["triangle_pairs"] for n,v in base_collision[f].items()},
             "retarget_pairs":{n:v["triangle_pairs"] for n,v in pairs.items()},
             "source_face_pair_sets_equal":all(v["face_pairs"]==base_collision[f][n]["face_pairs"] for n,v in pairs.items())}
        expected[f]={}
        for s in SIDES:
            q=measure(r,s);expected[f][s]=q["sole"]
            row["sides"][s]={"direct":err(source[f][s],direct[f][s]),"retarget":err(source[f][s],q)}
        report["frames"].append(row)
    # Explicitly fail rather than hide an unreachable frame or a new collision.
    report["max_direct_ankle_mm"]=max(v["direct"]["ankle_mm"] for row in report["frames"] for v in row["sides"].values())
    report["max_retarget_ankle_mm"]=max(v["retarget"]["ankle_mm"] for row in report["frames"] for v in row["sides"].values())
    report["max_retarget_sole_mm"]=max(v["retarget"]["sole_mm"] for row in report["frames"] for v in row["sides"].values())
    report["max_retarget_foot_deg"]=max(v["retarget"]["foot_deg"] for row in report["frames"] for v in row["sides"].values())
    report["max_retarget_toe_deg"]=max(v["retarget"]["toe_deg"] for row in report["frames"] for v in row["sides"].values())
    (a.out/"motion.json").write_text(json.dumps(report,indent=2))
    assert not rejected and report["max_direct_ankle_mm"]>5 and report["max_retarget_ankle_mm"]<1 and report["max_retarget_sole_mm"]<1,report
    assert all(row["retarget_pairs"]==row["direct_pairs"] and row["source_face_pair_sets_equal"] for row in report["frames"])
    sc.frame_set(17);file=a.out/"V06-trajectory.blend";bpy.ops.wm.save_as_mainfile(filepath=str(file),compress=True)
    bpy.ops.wm.open_mainfile(filepath=str(file));r=bpy.data.objects["Armature"];sc=bpy.context.scene
    replay=0.
    for f in (48,17,32,1,17):
        sc.frame_set(f);bpy.context.view_layer.update()
        replay=max(replay,max(maxmm(measure(r,s)["sole"],expected[f][s]) for s in SIDES))
    report["reopen_max_sole_mm"]=replay;assert replay<.001
    assert sha(a.source)==V03_SHA and sha(a.edited)==V05_SHA
    (a.out/"motion.json").write_text(json.dumps(report,indent=2))
    print({k:v for k,v in report.items() if k!="frames"},flush=True)
if __name__=="__main__":main()
