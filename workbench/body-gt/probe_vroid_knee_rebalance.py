"""V05: native VRoid, fixed height and foot/hip anchors. Compare geometry fields,
rig-stale negative, original Action and exact garment collision witnesses.
Use frozen V03; never overwrite it. Output scratch variants and JSON.
"""
import argparse
import hashlib
import math
import json
import sys
from pathlib import Path
import bpy
import numpy as np
from mathutils import Vector, Quaternion
from mathutils.kdtree import KDTree

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parent/"r-experiments")]
from local_proportion_fields import knee_shift
from probe_vroid_short_boots import sha, snap, exact_pairs, evaluated
from probe_vroid_performance import key_signature, action_signature, V03_SHA

FRAMES=(1,5,9,13,17,21,25,29,33,37,41,45,48)
PARTS=("V02.Boot.L","V02.Boot.R","Skirt")
ROUTES=("baseline","linear","smooth","protected","protected_ramp","stale")

def coords(o, data=None):
    return np.asarray([tuple(o.matrix_world@p.co) for p in (o.data.vertices if data is None else data)])
def mesh_contract(o):
    """Connectivity, corner UVs, material assignment and bone-group weights."""
    m=o.data
    return hashlib.sha256(repr((
        tuple((tuple(p.vertices),p.material_index) for p in m.polygons),
        tuple((l.name,tuple(tuple(u.uv) for u in l.data)) for l in m.uv_layers),
        tuple(tuple((g.group,g.weight) for g in v.groups) for v in m.vertices),
        tuple(g.name for g in o.vertex_groups),
        tuple(x.name if x else None for x in m.materials)
    )).encode()).hexdigest()
def rig_heads(r):
    return {b.name:np.array(b.head_local) for b in r.data.bones}
def anchors(h):
    return {part:{s:h[f"J_Bip_{s}_{name}"] for s in ("L","R")}
            for part,name in (("hip","UpperLeg"),("knee","LowerLeg"),("ankle","Foot"))}
def maxdiff(a,b):
    return float(np.max(np.linalg.norm(a-b,axis=-1))*1000)
def face_bone_pose(r,angle):
    r.animation_data.action=None
    for b in r.pose.bones:
        b.location=(0,0,0);b.scale=(1,1,1);b.rotation_mode="QUATERNION";b.rotation_quaternion=Quaternion()
    b=r.pose.bones["J_Bip_C_Head"]
    b.rotation_quaternion=Quaternion(b.bone.matrix_local.to_quaternion().inverted()@Vector((0,0,1)),math.radians(angle))
    bpy.context.view_layer.update()
def neck_neighbours(body,face):
    # Raw skin vertices only, at the lower face / upper trunk overlap band.
    ids=lambda o,slot:sorted({i for poly in o.data.polygons if poly.material_index==slot for i in poly.vertices})
    bi=np.array(ids(body,0));fi=np.array(ids(face,7))
    b=coords(body)[bi];f=coords(face)[fi]
    bm=(b[:,2]>=1.30)&(b[:,2]<=1.42)&(abs(b[:,0])<.10)
    fm=(f[:,2]>=1.30)&(f[:,2]<=1.42)&(abs(f[:,0])<.10)
    b,bi=b[bm],bi[bm];f,fi=f[fm],fi[fm]
    tree=KDTree(len(b))
    for i,p in enumerate(b):tree.insert(p,i)
    tree.balance()
    near=[tree.find(p) for p in f]
    dist=np.array([q[2] for q in near])*1000
    pairs=np.array([(int(bi[q[1]]),int(i)) for i,q in zip(fi,near) if q[2]<.00001],dtype=int)
    def weights(o,i):
        return {o.vertex_groups[g.group].name:g.weight for g in o.data.vertices[i].groups}
    differences=[]
    for i,j in pairs:
        x,y=weights(body,i),weights(face,j)
        differences.append(sum(abs(x.get(k,0)-y.get(k,0)) for k in x.keys()|y.keys()))
    return pairs,{"body_samples":len(b),"face_samples":len(f),"coincident_0_01mm":int((dist<.01).sum()),
            "nearest_mm_p50":float(np.median(dist)),"nearest_mm_max":float(dist.max()),
            "coincident_weight_l1_max":max(differences,default=None),
            "note":"vertex proximity only; not surface weld or proof of watertightness"}

def main():
    p=argparse.ArgumentParser();p.add_argument("--base",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:]);assert sha(a.base)==V03_SHA
    a.out.mkdir(parents=True,exist_ok=False)
    report={"schema":"v05-vroid-knee-rebalance/v1","source_sha":V03_SHA,"blender":bpy.app.version_string,
            "frames":FRAMES,"variants":{}}
    base_faces={};base_pairs={};base_edges={};base_stress={};base_stress_pairs={}
    for route in ROUTES:
        bpy.ops.wm.open_mainfile(filepath=str(a.base))
        s=bpy.context.scene;rig=bpy.data.objects["Armature"];body=bpy.data.objects["Body"];face=bpy.data.objects["Face"]
        act=rig.animation_data.action;signature=action_signature(act);keys=key_signature(face)
        h=rig_heads(rig);ref=anchors(h)
        z={n:float(np.mean([x[2] for x in v.values()])) for n,v in ref.items()}
        vec=ref["knee"]["L"]-ref["ankle"]["L"]
        wanted=np.linalg.norm(vec)*1.05
        delta=math.sqrt(wanted*wanted-np.dot(vec[:2],vec[:2]))-vec[2]
        lo,z_k,hi=z["ankle"],z["knee"],z["hip"]
        if route.startswith("protected"):
            lo=max(coords(bpy.data.objects[n])[:,2].max() for n in PARTS[:2])
            hi=coords(bpy.data.objects["Skirt"])[:,2].min()
        d=0. if route=="baseline" else delta
        warp=lambda v:knee_shift(v,lo,z_k,hi,d,smooth=route not in ("linear","stale"),rounding=.18 if route=="protected_ramp" else None)
        row={"field_anchors_m":[float(lo),z_k,float(hi)],"requested_knee_shift_mm":float(d*1000)}
        skin=coords(body);face0=coords(face)
        if route=="baseline":
            seam_pairs,report["neck_rest"]=neck_neighbours(body,face)
        # Same world map on live rig-bound meshes. Archival excluded meshes
        # remain untouched; original rig and archive are in the frozen source.
        edited={};contracts={}
        for o in bpy.data.objects:
            if o.type!="MESH" or o.name not in bpy.context.view_layer.objects or not any(m.type=="ARMATURE" and m.object==rig for m in o.modifiers):continue
            contracts[o.name]=mesh_contract(o)
            original_keys=[(k,coords(o,k.data)) for k in o.data.shape_keys.key_blocks] if o.data.shape_keys else []
            orig=coords(o); mapped=warp(orig[:,2]); moved=np.flatnonzero(abs(mapped-orig[:,2])>1e-10)
            edited[o.name]=len(moved)
            inv=o.matrix_world.inverted()
            for i in moved:
                t=orig[i].copy();t[2]=mapped[i];o.data.vertices[int(i)].co=inv@Vector(t)
            if len(moved) and o.data.shape_keys:
                for key,vv in original_keys:
                    zz=warp(vv[:,2])
                    for i in np.flatnonzero(abs(zz-vv[:,2])>1e-10):
                        t=vv[i].copy();t[2]=zz[i];key.data[int(i)].co=inv@Vector(t)
            if len(moved):o.data.update()
        row["edited_vertices"]=edited
        row["mesh_contracts_identical"]=all(mesh_contract(bpy.data.objects[n])==v for n,v in contracts.items())
        assert row["mesh_contracts_identical"]
        # Only move pivots, not VRoid artificial +Z tails or local axis directions.
        if route!="stale" and d:
            assert not any(b.use_connect for b in rig.data.bones)
            bpy.context.view_layer.objects.active=rig;rig.select_set(True);bpy.ops.object.mode_set(mode="EDIT")
            for b in rig.data.edit_bones:
                dz=float(warp(np.array([h[b.name][2]]))[0]-h[b.name][2])
                if abs(dz)>1e-10:
                    b.head.z+=dz;b.tail.z+=dz
            bpy.ops.object.mode_set(mode="OBJECT")
        bpy.context.view_layer.update()
        h_new=rig_heads(rig)
        row["moved_pivots"]=[n for n in h if np.linalg.norm(h[n]-h_new[n])>1e-7]
        new=anchors(h_new)
        row["length_mm"]={s:{part:float(np.linalg.norm(new[hi][s]-new[lo][s])*1000)
           for part,hi,lo in (("thigh","hip","knee"),("shin","knee","ankle"))} for s in ("L","R")}
        row["height_delta_mm"]=float((np.ptp(coords(body)[:,2])-np.ptp(skin[:,2]))*1000)
        row["face_rest_max_mm"]=maxdiff(coords(face),face0)
        row["face_keys_identical"]=key_signature(face)==keys
        row["action_identical"]=action_signature(act)==signature
        assert abs(row["height_delta_mm"])<.001 and row["face_keys_identical"] and row["action_identical"]
        assert row["face_rest_max_mm"]==0
        assert maxdiff(np.array(list(new["ankle"].values())),np.array(list(ref["ankle"].values())))<.001
        assert maxdiff(np.array(list(new["hip"].values())),np.array(list(ref["hip"].values())))<.001
        if route.startswith("protected"):assert all(edited[n]==0 for n in PARTS)
        # Skin edges fixed by source face IDs, compare exact same edge identities
        body.data.calc_loop_triangles()
        tri=np.array([t.vertices[:] for t in body.data.loop_triangles if body.data.polygons[t.polygon_index].material_index==0])
        edges=np.unique(np.sort(np.vstack([tri[:,[0,1]],tri[:,[1,2]],tri[:,[2,0]]]),axis=1),axis=0)
        mask=(np.abs(skin[edges,2]-z_k)<.08).any(1)
        edges=edges[mask]
        rest_l=np.linalg.norm(skin[edges[:,0]]-skin[edges[:,1]],axis=1)
        edges=edges[rest_l>.0003]
        row["frames"]={}
        for f in FRAMES:
            s.frame_set(f);bpy.context.view_layer.update()
            posed=snap(body,True);pv=posed[0]
            fv=evaluated(face)[0]
            lengths=np.linalg.norm(pv[edges[:,0]]-pv[edges[:,1]],axis=1)
            if route=="baseline":base_edges[f]=lengths;base_faces[f]=fv
            rel=lengths/np.maximum(base_edges[f],1e-10)
            rec={"face_max_mm_vs_baseline":maxdiff(fv,base_faces[f]),"knee_edge_ratio_p05":float(np.percentile(rel,5)),
                 "knee_edge_ratio_p95":float(np.percentile(rel,95)),"pairs":{}}
            for n in PARTS:
                garment=snap(bpy.data.objects[n]);hits=set(exact_pairs(posed,garment))
                if route=="baseline":base_pairs[f,n]=hits
                rec["pairs"][n]={"total":len(hits),"delta":len(hits)-len(base_pairs[f,n]),
                                 "new_pair_ids":len(hits-base_pairs[f,n])}
            assert rec["face_max_mm_vs_baseline"]<.001
            row["frames"][str(f)]=rec
        # Verify facial expression and yaw at same pose, independent of leg field.
        row["head_pose"]={}
        # All shape key coordinates already checked; choose first non-basis key
        # with a measurable effect on the evaluated face, without guessing name.
        key=face.data.shape_keys.key_blocks[1];old_value=key.value;key.value=.7
        row["head_test_key"]=key.name
        for angle in (-30,30):
            face_bone_pose(rig,angle);fv=evaluated(face)[0]
            if route=="baseline":base_faces[angle]=fv
            row["head_pose"][str(angle)]=maxdiff(fv,base_faces[angle])
            sk=evaluated(body)[0]
            row.setdefault("coincident_neck_gap_mm",{})[str(angle)]=maxdiff(sk[seam_pairs[:,0]],fv[seam_pairs[:,1]])
            assert row["head_pose"][str(angle)]<.001
        key.value=old_value
        row["stress"]={}
        # Authoring stress poses, not new Actions. Knee bends use the original
        # world X axis in local rest coordinates, with same rotation on both legs.
        for angle in (60,90):
            face_bone_pose(rig,0)
            for side in ("L","R"):
                b=rig.pose.bones[f"J_Bip_{side}_LowerLeg"]
                b.rotation_quaternion=Quaternion(b.bone.matrix_local.to_quaternion().inverted()@Vector((1,0,0)),math.radians(angle))
            bpy.context.view_layer.update()
            posed=snap(body,True)
            lengths=np.linalg.norm(posed[0][edges[:,0]]-posed[0][edges[:,1]],axis=1)
            if route=="baseline":base_stress[angle]=lengths
            rel=lengths/np.maximum(base_stress[angle],1e-10)
            rec={"knee_edge_ratio_p05":float(np.percentile(rel,5)),"knee_edge_ratio_p95":float(np.percentile(rel,95)),"pairs":{}}
            for n in PARTS:
                hits=set(exact_pairs(posed,snap(bpy.data.objects[n])))
                if route=="baseline":base_stress_pairs[angle,n]=hits
                rec["pairs"][n]={"total":len(hits),"new_pair_ids":len(hits-base_stress_pairs[angle,n])}
            row["stress"][str(angle)]=rec
        face_bone_pose(rig,0);rig.animation_data.action=act;s.frame_set(13);bpy.context.view_layer.update()
        native=evaluated(body)[0].copy()
        if route.startswith("protected"):
            file=a.out/("V05-knee-"+route+".blend")
            bpy.ops.wm.save_as_mainfile(filepath=str(file),compress=True)
            bpy.ops.wm.open_mainfile(filepath=str(file));bpy.context.scene.frame_set(13)
            row["reopen_body_max_mm"]=maxdiff(evaluated(bpy.data.objects["Body"])[0],native)
            assert row["reopen_body_max_mm"]<.001
        report["variants"][route]=row
        print(route, row["length_mm"], "edited", {k:v for k,v in edited.items() if v},
              "pair sums",{n:sum(f["pairs"][n]["total"] for f in row["frames"].values()) for n in PARTS},flush=True)
        (a.out/"v05-knee.json").write_text(json.dumps(report,indent=2))
    report["source_unchanged"]=sha(a.base)==V03_SHA
    (a.out/"v05-knee.json").write_text(json.dumps(report,indent=2))
if __name__=="__main__":main()
