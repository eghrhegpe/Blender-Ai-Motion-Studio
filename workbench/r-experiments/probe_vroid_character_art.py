"""V03 native art assembly, from the exact V02 deliverable and CC0 hair donor.
Run inside Blender; use frozen bow and boot-sole native replays as inputs.
No VRM spring-bone simulation is implied by importing the donor as glTF.
"""
import argparse
from collections import Counter
import hashlib, json, math, struct, sys, tempfile
from pathlib import Path
import bpy
import bmesh
import numpy as np
from mathutils import Matrix, Vector, Quaternion
sys.path.insert(0,str(Path(__file__).resolve().parent))
from probe_vroid_short_boots import (sha, snap, exact_pairs, evaluated, interpolate_weights,
                                      source_weights, make_material)
from run_r2a_vrm import delete_faces_with_material

V02_SHA="63bee10488b9d0eb4ed7e3edcf9699a1cd7ca3b882c501a2f44cde18507e45ad"
HAIR_SHA="d9ef39f04e54b3684d31a8db47efe4c2537b80f1bc15dedce3ae3d1d2acebda2"

def append_meshes(path, wanted=None):
    with bpy.data.libraries.load(str(path),link=False) as (src,dst):
        dst.objects=[n for n in src.objects if wanted is None or n in wanted]
    result=[]
    for obj in dst.objects:
        if obj.type=="MESH":
            bpy.context.scene.collection.objects.link(obj)
            result.append(obj)
    return result

def bind(obj,rig,weights):
    for i,w in enumerate(weights):
        w={k:v for k,v in w.items() if v>1e-6}
        assert w and set(w)<=set(rig.data.bones.keys())
        for k,v in w.items():
            group=obj.vertex_groups.get(k) or obj.vertex_groups.new(name=k)
            group.add([i],v/sum(w.values()),"REPLACE")
    obj.modifiers.new("Native armature","ARMATURE").object=rig

def hair_transfer(path,body,rig):
    # R2a's donor-head rest-space alignment, preserving each donor bone matrix.
    assert sha(path)==HAIR_SHA
    data=path.read_bytes()
    n=struct.unpack_from("<I",data,12)[0]
    assert json.loads(data[20:20+n])["extensions"]["VRM"]["meta"]["licenseName"]=="CC0"
    before=set(bpy.data.objects)
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/"donor.glb";p.write_bytes(data)
        bpy.ops.import_scene.gltf(filepath=str(p))
    incoming=set(bpy.data.objects)-before
    donor=next(o for o in incoming if o.type=="ARMATURE")
    hair=next(o for o in incoming if o.type=="MESH" and o.name.startswith("Hair001"))
    donor_face_pairs=len(exact_pairs(snap(hair),snap(next(o for o in incoming if o.type=="MESH" and o.name.startswith("Face")))))
    donor_body_pairs=len(exact_pairs(snap(hair),snap(next(o for o in incoming if o.type=="MESH" and o.name.startswith("Body")))))
    delta=rig.matrix_world@rig.data.bones["J_Bip_C_Head"].head_local-donor.matrix_world@donor.data.bones["J_Bip_C_Head"].head_local
    tr=Matrix.Translation(delta)
    bones=[b for b in donor.data.bones if b.name.startswith("HairJoint")]
    mats={b.name:(rig.matrix_world.inverted()@tr@donor.matrix_world@b.matrix_local,b.length,b.parent and b.parent.name) for b in bones}
    world=hair.matrix_world.copy()
    bpy.context.view_layer.objects.active=rig
    bpy.ops.object.mode_set(mode="EDIT")
    eb=rig.data.edit_bones
    for name,(mat,length,parent) in mats.items():
        b=eb.new(name);b.matrix=mat;b.length=length;b.use_deform=True
    for name,(_,_,parent) in mats.items():
        eb[name].parent=eb.get(parent) or eb["J_Bip_C_Head"]
    bpy.ops.object.mode_set(mode="OBJECT")
    hair.parent=rig;hair.matrix_world=tr@world
    for m in hair.modifiers:
        if m.type=="ARMATURE":m.object=rig
    used={hair.vertex_groups[g.group].name for v in hair.data.vertices for g in v.groups if g.weight>1e-6}
    assert used<=set(rig.data.bones.keys()),used-set(rig.data.bones.keys())
    for o in incoming-{hair}:bpy.data.objects.remove(o,do_unlink=True)
    hair.name="V03 Layered Hair"
    removed=delete_faces_with_material(body,"HairBack");assert removed==394
    bpy.context.view_layer.update()
    return hair,{"donor_sha":sha(path),"offset_m":list(delta),"added_bones":len(mats),"weighted_bones":len(used),"removed_cap_faces":removed,"donor_face_pairs":donor_face_pairs,"donor_body_pairs":donor_body_pairs}

def bow_transfer(path,body,rig):
    tie_index=next(i for i,s in enumerate(body.material_slots) if "Accessory_Tie" in s.name)
    ids={v for p in body.data.polygons if p.material_index==tie_index for v in p.vertices}
    points=np.array([tuple(body.matrix_world@body.data.vertices[i].co) for i in ids])
    target=(points.min(0)+points.max(0))/2
    bone=Counter(body.vertex_groups[g.group].name for i in ids for g in body.data.vertices[i].groups if g.weight>.1).most_common(1)[0][0]
    parts=append_meshes(path)
    # Native course modifiers remain editable, fitting by the evaluated overall box.
    vv=[evaluated(o)[0] for o in parts];p=np.concatenate(vv)
    lo,hi=p.min(0),p.max(0);s=float(np.ptp(points[:,0])/(hi[0]-lo[0]))
    center=Vector((lo+hi)/2)
    # glTF character faces +Y, course face -Y.
    target[1]=points[:,1].max()-.010;target[2]-=.012
    transform=Matrix.Translation(Vector(target))@Matrix.Rotation(math.radians(30),4,"X")@Matrix.Rotation(math.pi,4,"Z")@Matrix.Scale(s,4)@Matrix.Translation(-center)
    teal=make_material("V03 Ribbon · peacock teal",(.014,.19,.18),.45)
    knot=make_material("V03 Ribbon · deep teal",(.008,.105,.10),.47)
    for o in parts:
        o.matrix_world=transform@o.matrix_world
        o.data.materials.clear();o.data.materials.append(knot if "束带" in o.name else teal)
        for f in o.data.polygons:f.material_index=0
        # Armature modifier after native course modifiers; uniform vertex group.
        bind(o,rig,[{bone:1.0} for v in o.data.vertices])
        o.name="V03 Bow · "+o.name
    removed=delete_faces_with_material(body,"Accessory_Tie");assert removed==214
    bpy.context.view_layer.update()
    return parts,{"source_model_sha":sha(path),"scale":s,"tilt_x_deg":30,"target_m":target.tolist(),"bone":bone,"removed_tie_faces":removed,"parts":[{"name":o.name,"modifiers":[m.type for m in o.modifiers]} for o in parts]}

def garment_signature(body):
    """Source skin and shirt polygon corners, UV coordinates and exact weights."""
    m=body.data;uv=m.uv_layers.active.data
    polys=[]
    for p in m.polygons:
        if p.material_index not in (0,1):continue
        corners=[]
        for i in p.loop_indices:
            v=m.vertices[m.loops[i].vertex_index]
            corners.append((tuple(v.co),tuple(uv[i].uv),tuple(sorted((body.vertex_groups[g.group].name,g.weight) for g in v.groups))))
        polys.append((p.material_index,tuple(corners)))
    return hashlib.sha256(repr(sorted(polys)).encode()).hexdigest(),len(polys)

def straps(boots,rig):
    # V02 ring primitive has 19 outer rings of 40 points; interpolate in its
    # verified rest-space surface instead of inventing a second boot shape.
    from probe_vroid_short_boots import N
    from foot_last_lib import rings_to_quads
    material=make_material("V03 Tonal leather belt",(.085,.052,.033),.54)
    out=[]
    for boot in boots:
        bs=snap(boot);sw=source_weights(boot)
        rings=bs[0][:19*N].reshape(19,N,3);zs=rings[:,0,2]
        assert np.all(np.diff(zs)>0)
        rs=[]
        for z,offset in ((.144,-.0004),(.144,.0015),(.166,.0015),(.166,-.0004)):
            i=int(np.searchsorted(zs,z)-1);t=(z-zs[i])/(zs[i+1]-zs[i])
            r=(1-t)*rings[i]+t*rings[i+1];d=r[:,:2]-r[:,:2].mean(0)
            r[:,:2]+=offset*d/np.linalg.norm(d,axis=1)[:,None];rs.append(r)
        coords=np.concatenate(rs)
        faces=[tuple(f) for f in rings_to_quads(4,N)]
        faces += [(3*N+i,3*N+(i+1)%N,(i+1)%N,i) for i in range(N)]
        me=bpy.data.meshes.new("V03 belt");me.from_pydata(coords.tolist(),[],faces);me.update()
        # Make closed band face normals consistent.
        bm=bmesh.new();bm.from_mesh(me);bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces));bm.to_mesh(me);bm.free()
        ob=bpy.data.objects.new("V03 Belt "+boot.name[-1],me);bpy.context.scene.collection.objects.link(ob);me.materials.append(material)
        bind(ob,rig,[interpolate_weights(p,bs,sw) for p in coords]);out.append(ob)
    bpy.context.view_layer.update();return out

def buckles(path,rig,boots):
    ob=append_meshes(path,{"Boot_Buckle"})[0]
    v,t=evaluated(ob)
    # Evaluated buckle has a mirrored pair. Reuse its actual triangulated geometry,
    # shape and material; fit the exterior to each mature V02 boot.
    out=[]
    for boot,sign in zip(boots,(-1,1)):
        ids=np.unique(t[np.all(v[t,0]*sign>0,axis=1)])
        ix={int(k):i for i,k in enumerate(ids)}
        f=[[ix[int(k)] for k in tri] for tri in t if all(int(k) in ix for k in tri)]
        q=v[ids].copy();q-=q.mean(0);q*=.85
        bs=snap(boot);sw=source_weights(boot)
        # Fit the external side at the buckle center; orient Y toward +Y.
        q[:,1]*=-1;q[:,0]*=-1 # 180-degree turn; then choose exterior-side position
        z=.155; near=bs[0][abs(bs[0][:,2]-z)<.015]; y=float((near[:,1].min()+near[:,1].max())/2)
        origin=Vector((sign*.25,y,z));hit,_,_,_=bs[2].ray_cast(origin,Vector((-sign,0,0)))
        assert hit is not None
        q+=np.array([hit.x+sign*.0028,y,z])
        me=bpy.data.meshes.new("Course buckle");me.from_pydata(q.tolist(),[],f);me.update()
        buckle=bpy.data.objects.new("V03 Buckle "+boot.name[-1],me);bpy.context.scene.collection.objects.link(buckle)
        gold=next(s.material for s in ob.material_slots if "Buckle" in s.name);me.materials.append(gold)
        bind(buckle,rig,[interpolate_weights(p,bs,sw) for p in q]);out.append(buckle)
    bpy.data.objects.remove(ob,do_unlink=True)
    bpy.context.view_layer.update();return out

def checks(body,face,skirt,boots,hair,bow,buckles,belts,rig):
    scene=bpy.context.scene
    rows=[]
    for frame in range(1,49):
        scene.frame_set(frame);bpy.context.view_layer.update()
        skin=snap(body,True);cloth=snap(body);fc=snap(face);hs=snap(hair);ss=snap(skirt)
        bows=[snap(o) for o in bow];bs=[snap(o) for o in boots];ks=[snap(o) for o in buckles];ts=[snap(o) for o in belts]
        hits=exact_pairs(skin,ss)
        witness=skin[0][skin[1][[i for i,_ in hits]]].mean(1) if hits else np.empty((0,3))
        row={"frame":frame,"hair_face":len(exact_pairs(hs,fc)),"hair_body":len(exact_pairs(hs,cloth)),
             "bow_skin":sum(len(exact_pairs(a,skin)) for a in bows),"bow_hair":sum(len(exact_pairs(a,hs)) for a in bows),
             "buckle_skin":[len(exact_pairs(a,skin)) for a in ks],"buckle_boot":[len(exact_pairs(a,b)) for a,b in zip(ks,bs)],
             "buckle_skirt":[len(exact_pairs(a,ss)) for a in ks],"belt_skin":[len(exact_pairs(a,skin)) for a in ts],"belt_skirt":[len(exact_pairs(a,ss)) for a in ts],"buckle_belt":[len(exact_pairs(a,b)) for a,b in zip(ks,ts)],"skin_skirt":len(hits),
             "skin_skirt_witness_bbox_m":[witness.min(0).tolist(),witness.max(0).tolist()] if len(witness) else None}
        rows.append(row)
    scene.frame_set(1)
    head=rig.pose.bones["J_Bip_C_Head"];head.rotation_mode="QUATERNION"
    rest=evaluated(hair)[0];head.rotation_quaternion=Quaternion((0,1,0),math.radians(15));bpy.context.view_layer.update()
    moved=evaluated(hair)[0];pose={"max_hair_motion_mm":float(np.linalg.norm(moved-rest,axis=1).max()*1000),
      "hair_face_pairs":len(exact_pairs(snap(hair),snap(face))),"hair_body_pairs":len(exact_pairs(snap(hair),snap(body)))}
    head.rotation_quaternion=Quaternion();bpy.context.view_layer.update()
    return rows,pose

def bow_attachment(body,bows,rig):
    """Measure projection contacts and rigid follow; shirt intersections are
    not automatically defects (knot anchoring), nor guaranteed harmless."""
    def sample():
        surface=snap(body);skin=snap(body,True)
        result={}
        for o in bows:
            x=snap(o)
            result[o.name]={"body_pairs":len(exact_pairs(x,surface)),
                "skin_pairs":len(exact_pairs(x,skin)),
                "min_vertex_to_body_mm":min(surface[2].find_nearest(Vector(v))[3] for v in x[0])*1000}
        return result
    rest=sample();v0=[evaluated(o)[0] for o in bows]
    pb=rig.pose.bones["J_Bip_C_UpperChest"];old=pb.matrix_basis.copy()
    pb.rotation_mode="QUATERNION";pb.rotation_quaternion=Quaternion((1,0,0),math.radians(15))
    bpy.context.view_layer.update();posed=sample();v1=[evaluated(o)[0] for o in bows]
    movement={};edge_error={}
    for o,p,q in zip(bows,v0,v1):
        t=evaluated(o)[1];edges=np.unique(np.sort(np.concatenate([t[:,[0,1]],t[:,[1,2]],t[:,[2,0]]]),axis=1),axis=0)
        l=np.linalg.norm(p[edges[:,0]]-p[edges[:,1]],axis=1);k=np.linalg.norm(q[edges[:,0]]-q[edges[:,1]],axis=1)
        movement[o.name]=float(np.linalg.norm(p-q,axis=1).max()*1000)
        edge_error[o.name]=float(np.abs(k-l).max()*1000)
    pb.matrix_basis=old;bpy.context.view_layer.update()
    return {"rest":rest,"upper_chest_15_deg_local_x":posed,"movement_mm":movement,"edge_error_mm":edge_error}

def main():
    p=argparse.ArgumentParser()
    for name in ("base","hair","bow","boot","out","report"):p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    assert sha(a.base)==V02_SHA and not a.out.exists()
    bpy.ops.wm.open_mainfile(filepath=str(a.base));bpy.context.scene.frame_set(1)
    body=bpy.data.objects["Body"];rig=bpy.data.objects["Armature"];skirt=bpy.data.objects["Skirt"];face=bpy.data.objects["Face"]
    boots=[bpy.data.objects["V02.Boot.L"],bpy.data.objects["V02.Boot.R"]]
    signature=garment_signature(body)
    hair,hr=hair_transfer(a.hair,body,rig)
    bow,br=bow_transfer(a.bow,body,rig)
    buckle=buckles(a.boot,rig,boots);belts=straps(boots,rig)
    rows,head=checks(body,face,skirt,boots,hair,bow,buckle,belts,rig)
    attachment=bow_attachment(body,bow,rig)
    assert signature==garment_signature(body)
    assert all(x["skin_pairs"]==0 for stage in ("rest","upper_chest_15_deg_local_x") for x in attachment[stage].values())
    assert all(not any(r["buckle_skin"]+r["buckle_skirt"]+r["belt_skin"]+r["belt_skirt"]) for r in rows),rows
    bpy.context.scene.frame_set(1);bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(a.out),compress=True)
    bpy.ops.wm.open_mainfile(filepath=str(a.out))
    assert bpy.context.scene.frame_end==48 and bpy.data.objects["Armature"].animation_data.action.name=="V02 short boot motion probe"
    report={"schema":"v03-character-art/v1","base_sha":V02_SHA,"blend_sha":sha(a.out),"blender":bpy.app.version_string,
            "hair":hr,"bow":br,"bow_attachment":attachment,"boot_course_sha":sha(a.boot),"rows":rows,"head_pose":head,
            "reopen":True,"skin_shirt_signature":signature,"face_shape_keys":len(bpy.data.objects["Face"].data.shape_keys.key_blocks)}
    a.report.write_text(json.dumps(report,indent=2,ensure_ascii=False))
if __name__=="__main__":main()
