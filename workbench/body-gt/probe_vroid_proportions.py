"""M2: local edits on the exact native V03 T-rest asset, not a new character.

Use existing skin/top mesh/weights and rigidly translate the arm subtree in
rest space. Separate source, static edits, and the stale-rig negative.
"""
import argparse,hashlib,json,math,sys
from pathlib import Path
import bpy,numpy as np
from mathutils import Vector,Quaternion

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE));sys.path.insert(0,str(HERE.parent/"r-experiments"))
from local_proportion_fields import waist,shoulder
from body_anthropometry import measure_section
from probe_vroid_short_boots import snap,exact_pairs,evaluated,bvh

SOURCE_SHA="138498284b142dfea67b9e888fa49bb6c521082f0ba7ba8b5b8893a330127781"
VARIANTS={"baseline":(0.,0.,True),"waist10":(.1,0.,True),"waist20":(.2,0.,True),
          "shoulder10":(0.,.1,True),"shoulder20":(0.,.2,True),
          "combo10":(.1,.1,True),"combo20":(.2,.2,True),"stale20":(0.,.2,False),
          "bone_only20":(0.,.2,True),"weight10":(0.,.1,True),"weight20":(0.,.2,True),
          "combo10_ease":(.1,.1,True),"combo10_loose":(.1,.1,True),"combo10_cloth_fixed":(.1,.1,True)}
POSES={"rest":(0,0),"T_down45":(45,0),"T_down90":(90,0),"down45_elbow60":(45,60),"up45_elbow60":(-45,60),"up90_elbow60":(-90,60)}

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def coords(obj):return np.array([tuple(obj.matrix_world@v.co) for v in obj.data.vertices])
def subset(obj,slot):
    obj.data.calc_loop_triangles()
    return np.array([tuple(t.vertices) for t in obj.data.loop_triangles if obj.data.polygons[t.polygon_index].material_index==slot])
def recursive(b):
    return {b.name}|{n for x in b.children for n in recursive(x)}
def boneq(b,axis,degrees):
    b.rotation_mode="QUATERNION"
    b.rotation_quaternion=Quaternion(b.bone.matrix_local.to_quaternion().inverted()@Vector(axis),math.radians(degrees))
def pose(rig,down,bend):
    for b in rig.pose.bones:
        b.location=(0,0,0);b.scale=(1,1,1);b.rotation_mode="QUATERNION";b.rotation_quaternion=Quaternion()
    for side,sign in (("R",1),("L",-1)):
        boneq(rig.pose.bones[f"J_Bip_{side}_UpperArm"],(0,1,0),sign*down)
        boneq(rig.pose.bones[f"J_Bip_{side}_LowerArm"],(0,0,1),sign*bend)
    bpy.context.view_layer.update()

def main():
    p=argparse.ArgumentParser();p.add_argument("--base",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--ease-only",action="store_true")
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    assert sha(a.base)==SOURCE_SHA
    a.out.mkdir(parents=True,exist_ok=False)
    bpy.ops.wm.open_mainfile(filepath=str(a.base))
    rig=bpy.data.objects["Armature"];body=bpy.data.objects["Body"];skirt=bpy.data.objects["Skirt"]
    assert body.data.shape_keys is None and "Skin" in body.data.materials[0].name
    assert np.allclose(np.array(body.matrix_world),np.eye(4),atol=1e-6) and np.allclose(np.array(rig.matrix_world),np.eye(4),atol=1e-6)
    rig.animation_data.action.use_fake_user=True;rig.animation_data.action=None
    rig.data.pose_position="POSE";pose(rig,0,0)
    v0=coords(body);f=subset(body,0);skin_ids=np.unique(f)
    shirt_f=subset(body,1);shirt_ids=np.unique(shirt_f)
    assert not np.intersect1d(skin_ids,shirt_ids).size
    j0={b.name:np.array(b.head_local) for b in rig.data.bones}
    tail0={b.name:np.array(b.tail_local) for b in rig.data.bones}
    mats0={b.name:np.array(b.matrix_local) for b in rig.data.bones}
    arm_sets={s:recursive(rig.data.bones[f"J_Bip_{s}_UpperArm"]) for s in ("L","R")}
    w_arm={s:np.array([sum(g.weight for g in v.groups if body.vertex_groups[g.group].name in arm_sets[s])
                       for v in body.data.vertices]) for s in arm_sets}
    hp=j0["J_Bip_C_Hips"];ch=j0["J_Bip_C_UpperChest"]
    ls=j0["J_Bip_L_UpperArm"];rs=j0["J_Bip_R_UpperArm"]
    mid=float((ls[0]+rs[0])/2);half=float((rs[0]-ls[0])/2);zs=float((ls[2]+rs[2])/2)
    # Source-only refinement: 14 vs 28 vs 56, then local bracket 0.5 mm.
    scan=[]
    for n in (14,28,56):
        rows=[measure_section(v0,f,float(q[2]),q[:2]) for u in np.linspace(.25,.90,n) for q in [hp*(1-u)+ch*u]]
        good=[r for r in rows if r["status"]=="ok"];assert good
        q=min(good,key=lambda r:r["length_m"]);scan.append({"n":n,"z":q["plane_z_m"],"girth":q["length_m"]})
    z=scan[-1]["z"];dz=float((ch[2]-hp[2])*.65/55)
    ctr=hp[:2]+(ch[:2]-hp[:2])*(z-hp[2])/(ch[2]-hp[2])
    q=min([r for plane in np.linspace(z-dz,z+dz,21) for r in [measure_section(v0,f,float(plane),ctr)] if r["status"]=="ok"],key=lambda r:r["length_m"])
    peak=q["plane_z_m"];cont=np.array(q["contour_xy_m"]);center=(cont.min(0)+cont.max(0))/2
    high=zs-.12;assert hp[2]<peak<high
    upper_z=zs-.06;upper_center=(ls[:2]+rs[:2])/2
    base_waist=measure_section(v0,f,peak,center);base_upper=measure_section(v0,f,upper_z,upper_center)
    assert base_waist["status"]==base_upper["status"]=="ok"
    edges=np.unique(np.sort(np.vstack((f[:,[0,1]],f[:,[1,2]],f[:,[2,0]])),axis=1),axis=0)
    original_lengths=np.linalg.norm(v0[edges[:,0]]-v0[edges[:,1]],axis=1)
    valid_edges=original_lengths>.0003
    shoulder_region=(v0[:,2]>zs-.12)&(v0[:,2]<zs+.13)&(np.abs(v0[:,0]-mid)>.04)&(np.abs(v0[:,0]-mid)<.22)
    mixed_edges=valid_edges & np.any(shoulder_region[edges],axis=1)
    _,wgeo=shoulder(v0,mid,half,zs,.2)
    rigid={s:(w_arm[s]>.9999)&(wgeo>.9999)&np.isin(np.arange(len(v0)),skin_ids) for s in arm_sets}
    assert all(np.count_nonzero(x)>100 for x in rigid.values())
    def reset_bones(frac,sync):
        bpy.context.view_layer.objects.active=rig;rig.select_set(True)
        bpy.ops.object.mode_set(mode="EDIT")
        for b in rig.data.edit_bones:
            shift=0.
            if sync:
                if b.name in arm_sets["L"]:shift=half*frac
                if b.name in arm_sets["R"]:shift=-half*frac
            d=np.array([shift,0,0]);b.head=Vector(j0[b.name]+d);b.tail=Vector(tail0[b.name]+d)
        bpy.ops.object.mode_set(mode="OBJECT");bpy.context.view_layer.update()
    # Freeze true baseline posed vertices for arm rigid-motion and edge oracles.
    base={}
    report={"schema":"m2-vroid-proportions/v1","source_sha":SOURCE_SHA,"blender":bpy.app.version_string,
        "waist_scan":scan,"refined_waist_z_m":peak,"fixed_waist_m":base_waist["length_m"],
        "fixed_upper_torso_plane_m":upper_z,"upper_torso_width_proxy_m":base_upper["width_m"],
        "rigid_skin_point_counts":{k:int(np.count_nonzero(x)) for k,x in rigid.items()},"variants":{}}
    # A vertex-wise field is interpolated across triangles, so a numerical
    # amplitude of 10% is not exactly a 10% tape change. Solve the fixed
    # contour target instead of claiming the slider itself is the answer.
    amplitudes={0.:0.}
    for wf in (.1,.2):
        lo,hi=0.,.3
        target=base_waist["length_m"]*(1-wf)
        for _ in range(18):
            amp=(lo+hi)/2
            val=measure_section(waist(v0,center,hp[2],peak,high,amp),f,peak,center)["length_m"]
            if val is None:raise ValueError("invalid calibrated section")
            if val>target:lo=amp
            else:hi=amp
        amplitudes[wf]=(lo+hi)/2
    report["waist_amplitudes"]=amplitudes
    for name,(wf,sf,sync) in VARIANTS.items():
        if a.ease_only and name not in ("baseline","combo10_loose","combo10_cloth_fixed"):continue
        pose(rig,0,0);reset_bones(sf,sync)
        v=waist(v0,center,hp[2],peak,high,amplitudes[wf])
        if name in ("combo10_ease","combo10_loose","combo10_cloth_fixed"):
            # Preserve more garment ease instead of using the same narrowing
            # for two separately triangulated skin/shirt layers.
            v[shirt_ids]=waist(v0[shirt_ids],center,hp[2],peak,high,amplitudes[wf]*{"combo10_ease":.40,"combo10_loose":.10,"combo10_cloth_fixed":0.}[name])
        if name.startswith("weight"):
            v[:,0]+=half*sf*(w_arm["L"]-w_arm["R"])
        elif name!="bone_only20":
            v,_=shoulder(v,mid,half,zs,sf)
        for point,new in zip(body.data.vertices,v):point.co=Vector(new)
        body.data.update();bpy.context.view_layer.update()
        w=measure_section(v,f,peak,center);u=measure_section(v,f,upper_z,upper_center)
        assert w["status"]==u["status"]=="ok"
        heads={b.name:np.array(b.head_local) for b in rig.data.bones}
        def arm(j,s):return sum(float(np.linalg.norm(j[f"J_Bip_{s}_{x}"]-j[f"J_Bip_{s}_{y}"])) for x,y in (("UpperArm","LowerArm"),("LowerArm","Hand")))
        span=float(np.linalg.norm(heads["J_Bip_L_UpperArm"]-heads["J_Bip_R_UpperArm"]))
        orientation=max(float(np.abs(np.array(b.matrix_local)[:3,:3]-mats0[b.name][:3,:3]).max()) for b in rig.data.bones)
        row={"waist_fraction":wf,"shoulder_fraction":sf,"rig_sync":sync,"waist_m":w["length_m"],
             "waist_error_mm":(w["length_m"]-base_waist["length_m"]*(1-wf))*1000,
             "upper_torso_width_proxy_m":u["width_m"],"shoulder_joint_span_m":span,
             "arm_delta_mm":{s:(arm(heads,s)-arm(j0,s))*1000 for s in arm_sets},
             "height_delta_mm":float((np.ptp(v[skin_ids,2])-np.ptp(v0[skin_ids,2]))*1000),
             "max_rest_axis_delta":orientation,"poses":{}}
        # Independent surface/rig negative: no anatomy claim from joint pivots.
        assert abs(row["waist_error_mm"])<.05 and max(abs(x) for x in row["arm_delta_mm"].values())<.002,row
        assert abs(row["height_delta_mm"])<.001 and orientation<1e-4
        for label,(down,bend) in POSES.items():
            pose(rig,down,bend);p=evaluated(body)[0]
            if name=="baseline":base[label]=p.copy()
            ref=base[label];err=[]
            for s,mask in rigid.items():
                shift=(half*sf if s=="L" else -half*sf)
                err.extend(np.linalg.norm(p[mask]-ref[mask]-[shift,0,0],axis=1).tolist())
            old=np.linalg.norm(ref[edges[:,0]]-ref[edges[:,1]],axis=1)
            new=np.linalg.norm(p[edges[:,0]]-p[edges[:,1]],axis=1)
            mask=mixed_edges&(old>.0003);ratio=new[mask]/old[mask]
            pr={"rigid_arm_p95_error_mm":float(np.percentile(err,95)*1000),
                "shoulder_region_edge_ratio_p95":float(np.percentile(ratio,95)),
                "shoulder_region_edge_ratio_min":float(ratio.min()),"shoulder_region_edge_ratio_max":float(ratio.max()),
                "shoulder_edges_gt1_5":int((ratio>1.5).sum()),"shoulder_edges_lt0_66":int((ratio<.66).sum())}
            if label in ("rest","T_down90","down45_elbow60","up90_elbow60"):
                skin=snap(body,True);pr["skin_self_candidate_pairs"]=len(exact_pairs(skin,skin,self_test=True))
                pr["skin_skirt_pairs"]=len(exact_pairs(skin,snap(skirt)))
                shirt=(p,shirt_f,bvh(p,shirt_f))
                hits=exact_pairs(skin,shirt)
                pr["skin_shirt_pairs"]=len(hits)
                pr["skin_shirt_waist_pairs"]=int(sum(hp[2]<p[skin[1][i]].mean(0)[2]<high for i,_ in hits))
            row["poses"][label]=pr
            if sync and not name.startswith(("bone_only","weight")):assert pr["rigid_arm_p95_error_mm"]<.01, (name,label,pr)
        pose(rig,0,0)
        report["variants"][name]=row
        np.savez_compressed(a.out/(name+".npz"),v=v[skin_ids],f=np.searchsorted(skin_ids,f),
                           joints=np.array([heads[n] for n in heads]),names=np.array(list(heads)),
                           waist=w["contour_xy_m"],upper=u["contour_xy_m"])
        print(name,row["waist_m"],row["shoulder_joint_span_m"],row["poses"]["T_down90"],flush=True)
        if name in ("combo10","combo10_ease","combo10_loose","combo10_cloth_fixed"):
            # Retain waist as an editable native key on a separate experiment file.
            vv,_=shoulder(v0,mid,half,zs,sf)
            for pt,new in zip(body.data.vertices,vv):pt.co=Vector(new)
            body.shape_key_add(name="Basis");key=body.shape_key_add(name="M2 Waist minus 10 percent",from_mix=False)
            for pt,new in zip(key.data,v):pt.co=Vector(new)
            key.value=1
            pose(rig,45,60);bpy.ops.wm.save_as_mainfile(filepath=str(a.out/("M2-VRoid-"+name+".blend")),compress=True)
            # Remove trial keys in current scratch scene to continue other variants.
            bpy.context.view_layer.objects.active=body;body.shape_key_clear()
            pose(rig,0,0)
    if not a.ease_only:
        # Bone-only negative at fixed source skin and surface-only negative.
        assert report["variants"]["stale20"]["shoulder_joint_span_m"]==report["variants"]["baseline"]["shoulder_joint_span_m"]
        stale=report["variants"]["stale20"]["poses"]["T_down90"]["rigid_arm_p95_error_mm"]
        assert stale>1
        assert abs(report["variants"]["bone_only20"]["upper_torso_width_proxy_m"]-report["variants"]["baseline"]["upper_torso_width_proxy_m"])<1e-9
        assert abs(report["variants"]["stale20"]["upper_torso_width_proxy_m"]-report["variants"]["baseline"]["upper_torso_width_proxy_m"])>.01
        report["stale_control_error_mm"]=stale
    report["source_unchanged"]=sha(a.base)==SOURCE_SHA
    (a.out/"vroid-proportions.json").write_text(json.dumps(report,indent=2))
if __name__=="__main__":main()
