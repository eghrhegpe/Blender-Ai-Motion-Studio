"""V02: fit complete low-heel boots to the V01 body; native action + surface checks.

Uses the original shoe outline and the existing foot-last section/ring primitives.
The new shell has a sole, inner floor, upper, cuff rim and independent materials.
No global inside test on the open VRoid skin. No replacement of source mesh/rig.
"""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector, Matrix, Quaternion
from mathutils.bvhtree import BVHTree
from mathutils.geometry import convex_hull_2d

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "workbench/body-gt/foot_last"))
from foot_last_lib import section_segments, sample_outer_radii, rings_to_quads, smoothstep
from engine.geometry_math import triangles_intersect

N = 40
ANGLES = np.arange(N)*2*np.pi/N
DIRECTIONS = np.c_[np.cos(ANGLES), np.sin(ANGLES)]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def evaluated(obj, skin=False):
    e = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    m = e.to_mesh()
    try:
        m.calc_loop_triangles()
        v = np.asarray([tuple(e.matrix_world @ p.co) for p in m.vertices])
        t = np.asarray([tuple(f.vertices) for f in m.loop_triangles
                        if not skin or m.polygons[f.polygon_index].material_index == 0], dtype=int)
        return v,t
    finally:
        e.to_mesh_clear()


def bvh(v,t):
    return BVHTree.FromPolygons([Vector(p) for p in v],t.tolist(),all_triangles=True)


def exact_pairs(a,b, *, self_test=False):
    av,at,ab=a; bv,bt,bb=b
    pairs=ab.overlap(bb)
    hits=[]
    for i,j in pairs:
        if self_test and (i>=j or len(set(at[i])&set(bt[j]))):
            continue
        if triangles_intersect(av[at[i]],bv[bt[j]]):
            hits.append((i,j))
    return hits


def snap(obj,skin=False):
    v,t=evaluated(obj,skin)
    return v,t,bvh(v,t)


def shape_profile(points):
    # Convex hull avoids holes between toes; the original shoe silhouette is the reference.
    hull=np.asarray(convex_hull_2d([Vector(p) for p in points]), dtype=int)
    q=points[hull]
    center=(q.min(0)+q.max(0))*.5
    seg=np.stack([q,np.roll(q,-1,axis=0)],1)
    r=sample_outer_radii(seg,center,N,smooth_sigma=0)
    return center,r


def actual_ring(v,t,z,pad):
    seg=section_segments(v,t,float(z))
    if len(seg)==0:
        raise ValueError(f"no foot slice at {z}")
    c,r=shape_profile(seg.reshape(-1,2))
    return c,r+pad


def boot_geometry(v,t,oldshoe,extra):
    c0,r0=shape_profile(oldshoe[:,:2])
    # Outer sole follows the mature shoe footprint. Ring-by-ring target clearance
    # is only used above the authored footprint, not a global scale.
    floor=float(v[v[:,2]<.10,2].min())-.004
    ground=floor-.010
    zlist=np.array([floor,.022,.032,.042,.052,.062,.072,.082,.092,.102,.112,.124,.138,.152,.166,.182,.198,.214])
    inner=[]
    for i,z in enumerate(zlist):
        if i==0:
            c,r=c0,r0-.0015
        else:
            c,r=actual_ring(v,t,z,.005+extra)
            # Keep a designed toe-box through the lower part before transitioning
            # to ankle cross sections. Re-express footprint rays about their own
            # centre, then interpolate world points (not angular radii).
            k=float(smoothstep((z-.032)/.065))
            pts=(1-k)*(c0+(r0-.0015)[:,None]*DIRECTIONS)+k*(c+r[:,None]*DIRECTIONS)
            c,r=shape_profile(pts)
        inner.append(np.c_[c+r[:,None]*DIRECTIONS,np.full(N,z)])
    inner=np.asarray(inner)
    # Offset each ring in its local radial plane. The cuff and sole are one
    # closed shell, with separate material regions rather than intersecting parts.
    outer=[]
    for i,ring in enumerate(inner):
        c=ring[:,:2].mean(0)
        d=ring[:,:2]-c
        thickness=.0028 if i<len(inner)-2 else .0035
        xy=ring[:,:2]+d/np.linalg.norm(d,axis=1)[:,None]*thickness
        outer.append(np.c_[xy,ring[:,2]])
    outer=np.asarray(outer)
    bottom=outer[0].copy();bottom[:,2]=ground;bottom[:,:2]=c0+(r0+.0018)[:,None]*DIRECTIONS
    upper=np.concatenate([bottom[None],outer])
    verts=np.concatenate([upper.reshape(-1,3),inner.reshape(-1,3)])
    u=len(upper)*N; n=len(inner)*N
    f=[]; mats=[]
    for q in rings_to_quads(len(upper),N):
        f.append(tuple(q));mats.append(1 if q[0]<N else (2 if q[0]>=u-2*N else 0))
    for q in rings_to_quads(len(inner),N):
        f.append(tuple((q+u)[::-1]));mats.append(0)
    for i in range(N):
        j=(i+1)%N
        f.append((u-N+i,u-N+j,u+n-N+j,u+n-N+i));mats.append(2)
    f.append(tuple(range(N-1,-1,-1)));mats.append(1)
    f.append(tuple(range(u,u+N)));mats.append(1)
    # Bound the cavity by horizontal cross-sections in the rest pose. This
    # local convex-ring witness is not a closed-body inside classifier.
    points=v[(v[:,2]>=zlist[0])&(v[:,2]<=zlist[-1])]
    margin=[]
    for p in points:
        ri=int(np.clip(np.searchsorted(zlist,p[2])-1,0,len(zlist)-2))
        a=(p[2]-zlist[ri])/(zlist[ri+1]-zlist[ri])
        ring=(1-a)*inner[ri,:,:2]+a*inner[ri+1,:,:2]
        d=np.roll(ring,-1,axis=0)-ring
        q=p[:2]-ring
        margin.append(float(np.min((d[:,0]*q[:,1]-d[:,1]*q[:,0])/np.linalg.norm(d,axis=1))*1000))
    counts=Counter(tuple(sorted((a,b))) for face in f for a,b in zip(face,face[1:]+face[:1]))
    assert all(n==2 for n in counts.values())
    return verts,f,mats,{"floor_m":floor,"ground_m":ground,"ring_count":len(inner),
                         "closed_edge_incidence_2":True,"surface_euler":len(verts)-len(counts)+len(f),
                         "cavity_vertex_samples":len(margin),"cavity_outside_vertices":sum(x<0 for x in margin),
                         "cavity_min_edge_margin_mm":min(margin),
                         "source_footprint_mm":[float(np.ptp(oldshoe[:,i])*1000) for i in (0,1)],
                         "boot_footprint_mm":[float(np.ptp(verts[:,i])*1000) for i in (0,1)]}


def make_material(name,color,rough):
    mat=bpy.data.materials.new(name);mat.diffuse_color=(*color,1);mat.use_nodes=True
    bs=mat.node_tree.nodes.get("Principled BSDF")
    bs.inputs["Base Color"].default_value=(*color,1);bs.inputs["Roughness"].default_value=rough
    return mat


def source_weights(obj):
    return [{obj.vertex_groups[g.group].name:g.weight for g in v.groups} for v in obj.data.vertices]


def interpolate_weights(p,geom,sw):
    v,t,tree=geom
    loc,_,idx,_=tree.find_nearest(Vector(p))
    if idx is None: raise ValueError("cannot map weights")
    ids=t[idx]; a,b,c=v[ids]; q=np.asarray(loc)
    # Barycentric coordinates on the actual nearest triangle.
    A=np.stack([b-a,c-a],axis=1)
    bc=np.linalg.lstsq(A,q-a,rcond=None)[0]
    bary=np.clip(np.array([1-bc.sum(),*bc]),0,1);bary/=bary.sum()
    result={}
    for i,w in zip(ids,bary):
        for k,val in sw[i].items(): result[k]=result.get(k,0)+w*val
    return result


def bind_boot(obj, rig, skin, shoe, bodyw, shoew, side):
    names={n.name for n in rig.data.bones}
    # Interpolate existing shoe skinning below the ankle and skin weights at the cuff.
    data=obj.data
    for vert in data.vertices:
        p=np.asarray(vert.co)
        z=float(p[2])
        if z<.015: p=p.copy();p[2]=.015
        a=interpolate_weights(p,shoe,shoew)
        b=interpolate_weights(p,skin,bodyw)
        k=float(smoothstep((z-.065)/.065))
        merged={key:(1-k)*a.get(key,0)+k*b.get(key,0) for key in set(a)|set(b)}
        # Keep dominant local foot/lower-leg weights; don't accidentally use the opposite leg.
        merged={x:w for x,w in merged.items() if x in names and f"_{side}_" in x and w>1e-5}
        if not merged: raise ValueError("empty local boot weights")
        ranked=sorted(merged,key=merged.get,reverse=True)[:4];total=sum(merged[x] for x in ranked)
        for key in ranked:
            g=obj.vertex_groups.get(key) or obj.vertex_groups.new(name=key)
            g.add([vert.index],merged[key]/total,"REPLACE")
    mod=obj.modifiers.new("Armature","ARMATURE");mod.object=rig
    mod.use_deform_preserve_volume=False;mod.use_vertex_groups=True


def new_boot(name,coords,faces,mat_ids,materials,collection):
    me=bpy.data.meshes.new(name);me.from_pydata(coords.tolist(),[],faces);me.update()
    ob=bpy.data.objects.new(name,me);collection.objects.link(ob)
    for mat in materials: me.materials.append(mat)
    for p,i in zip(me.polygons,mat_ids):p.material_index=i;p.use_smooth=(i!=1)
    return ob


def split_leg(v,t,side):
    # Restrict skin to triangles wholly on this leg and below 30cm, but keep global
    # vertex indices for weight interpolation.
    return t[(np.all(v[t,0]*side>0,axis=1)) & (v[t,2].min(1)<.30)]


def action(rig):
    if rig.animation_data and rig.animation_data.action:
        raise ValueError("V01 action already exists; refuse overwrite")
    scene=bpy.context.scene;scene.render.fps=24;scene.frame_start=1;scene.frame_end=48
    for f in range(1,49):
        ph=2*np.pi*(f-1)/47
        # Smooth rest -> opposite steps -> rest; not an IK-grounded walk.
        amp=math.sin(np.pi*(f-1)/47)**2
        for s,offset in (("L",0),("R",np.pi)):
            t=math.sin(ph+offset)
            for suffix,deg in (("UpperLeg",22*t*amp),("LowerLeg",-38*max(0,t)*amp),
                               ("Foot",10*math.sin(ph+offset+.5)*amp),("ToeBase",6*max(0,-t)*amp)):
                bone=rig.pose.bones[f"J_Bip_{s}_{suffix}"]
                bone.rotation_mode="QUATERNION"
                bone.rotation_quaternion=Quaternion((1,0,0),math.radians(deg))
                bone.keyframe_insert(data_path="rotation_quaternion",frame=f)
    rig.animation_data.action.name="V02 short boot motion probe"
    scene.frame_set(1);bpy.context.view_layer.update()


def collision_rows(body,skirt,boots,*,selfcheck):
    sk=snap(body,True); sr=snap(skirt)
    out={"skin_skirt":len(exact_pairs(sk,sr))}
    boot_snaps=[snap(obj) for obj in boots]
    out["shoe_pair"]=len(exact_pairs(boot_snaps[0],boot_snaps[1]))
    for obj,bs in zip(boots,boot_snaps):
        pairs=exact_pairs(sk,bs)
        out[obj.name+"_skin"]=len(pairs)
        out[obj.name+"_skirt"]=len(exact_pairs(bs,sr))
        if selfcheck:
            out[obj.name+"_self_nonadjacent"]=len(exact_pairs(bs,bs,self_test=True))
        if pairs:
            # Preserve actual witness triangles' coordinates via centroids; not depth.
            points=bs[0][bs[1][[j for _,j in pairs]]].mean(1)
            out[obj.name+"_witness_bbox_m"]=[points.min(0).round(6).tolist(),points.max(0).round(6).tolist()]
    return out


def sole_edge_stretch(boots, scene):
    """Measure the actual native outsole edge stretching over the same action."""
    initial=scene.frame_current
    scene.frame_set(1)
    refs={}
    for obj in boots:
        v,_=evaluated(obj)
        edges=set()
        for poly in obj.data.polygons:
            if poly.material_index==1:
                vi=list(poly.vertices)
                edges.update(tuple(sorted((a,b))) for a,b in zip(vi,vi[1:]+vi[:1]))
        e=np.array(sorted(edges))
        lengths=np.linalg.norm(v[e[:,0]]-v[e[:,1]],axis=1)
        assert np.all(lengths>0)
        refs[obj.name]=(e,lengths)
    stats={o.name:[] for o in boots}
    for f in range(1,49):
        scene.frame_set(f)
        for obj in boots:
            v,_=evaluated(obj);e,l=refs[obj.name]
            arr=np.linalg.norm(v[e[:,0]]-v[e[:,1]],axis=1)/l
            stats[obj.name].append((float(arr.min()),float(np.percentile(abs(arr-1),95)),float(arr.max())))
    scene.frame_set(initial)
    return {k:{"edge_count":len(refs[k][0]),"min_ratio":min(x[0] for x in a),
               "max_ratio":max(x[2] for x in a),"max_frame_abs_p95":max(x[1] for x in a)}
            for k,a in stats.items()}


def render_preview(directory):
    d=Path(directory);d.mkdir(parents=True,exist_ok=True)
    s=bpy.context.scene;s.render.engine='CYCLES';s.cycles.device='CPU';s.cycles.samples=12;s.cycles.use_denoising=False
    s.render.resolution_x=480;s.render.resolution_y=640;s.render.resolution_percentage=100;s.render.image_settings.file_format='PNG'
    cam=bpy.data.objects.new('Preview',bpy.data.cameras.new('Preview'));s.collection.objects.link(cam);s.camera=cam;cam.data.type='ORTHO'
    if s.world is None:s.world=bpy.data.worlds.new('preview')
    s.world.use_nodes=True;s.world.node_tree.nodes['Background'].inputs[0].default_value=(.32,.36,.42,1);s.world.node_tree.nodes['Background'].inputs[1].default_value=.65
    light=bpy.data.objects.new('Softbox',bpy.data.lights.new('Softbox','AREA'));s.collection.objects.link(light);light.data.energy=130;light.data.shape='DISK';light.data.size=2.5;light.location=(1,2,2.5);light.rotation_euler=(Vector((0,0,.4))-light.location).to_track_quat('-Z','Y').to_euler()
    body=bpy.data.objects['Body'];skirt=bpy.data.objects['Skirt'];shoes=[bpy.data.objects[n] for n in ['Shoe.negX','Shoe.posX']];boots=[bpy.data.objects[n] for n in ['V02.Boot.L','V02.Boot.R']]
    oldcol=bpy.data.collections["V02 Original Shoes (excluded)"]
    layer=bpy.context.view_layer.layer_collection.children[oldcol.name]
    for label,frame,old,loc,ctr,scale in [('original',1,True,(1,3,.65),(0,0,.65),1.30),('boots',1,False,(1,3,.65),(0,0,.65),1.30),('boot_side',1,False,(3,.3,.22),(0,0,.20),.53),('motion',13,False,(2,3,.64),(0,0,.64),1.30)]:
        layer.exclude=not old;oldcol.hide_render=not old
        for o in shoes:o.hide_render=False
        for o in boots:o.hide_render=old;o.hide_set(old)
        skirt.data.shape_keys.key_blocks['Hem +35mm'].value=0
        body['SockTint']=0.0 if old else 1.0;body.update_tag();s.frame_set(frame)
        cam.location=loc;cam.data.ortho_scale=scale;cam.rotation_euler=(Vector(ctr)-cam.location).to_track_quat('-Z','Y').to_euler()
        s.render.filepath=str(d/(label+'.png'));bpy.ops.render.render(write_still=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--report",type=Path,required=True)
    p.add_argument("--preview-dir",type=Path)
    args=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    src=args.source.resolve();out=args.out.resolve()
    if out.exists() or out==src:raise ValueError("new output required")
    checksum=sha(src)
    bpy.ops.wm.open_mainfile(filepath=str(src))
    body=bpy.data.objects["Body"];skirt=bpy.data.objects["Skirt"];rig=body.modifiers[0].object
    assert body.data.materials[0].name.startswith("V01 Skin")
    shoes=[bpy.data.objects[n] for n in ("Shoe.negX","Shoe.posX")]
    bodyw=source_weights(body)
    original_shoe_rest={o.name:evaluated(o)[0] for o in shoes}
    v,t=evaluated(body,True)
    materials=[make_material("V02 Leather",(.045,.028,.020),.55),
               make_material("V02 Sole",(.016,.013,.012),.82),
               make_material("V02 Cuff",(.065,.042,.030),.65)]
    collection=bpy.data.collections.new("V02 Short Boots")
    bpy.context.scene.collection.children.link(collection)
    variants=[]; boots=[]
    for side,sign,shoe in (("L",-1,shoes[0]),("R",1,shoes[1])):
        oldv,oldt=evaluated(shoe); lt=split_leg(v,t,sign)
        skin=(v,lt,bvh(v,lt)); old=(oldv,oldt,bvh(oldv,oldt))
        local=v[np.unique(lt)]
        candidate=[]
        for margin in (0,.003,.006):
            c,f,m,info=boot_geometry(local, np.searchsorted(np.unique(lt),lt),oldv,margin)
            obj=new_boot(f"V02.Boot.{side}",c,f,m,materials,collection)
            bind_boot(obj,rig,skin,old,bodyw,source_weights(shoe),side)
            bpy.context.view_layer.update()
            bs=snap(obj);n=len(exact_pairs(skin,bs));self_n=len(exact_pairs(bs,bs,self_test=True))
            candidate.append((n+self_n,n,self_n,margin,obj,info))
        candidate.sort(key=lambda x:(x[0],x[3]))
        selected=candidate[0];boots.append(selected[4])
        variants.append({"side":side,"static_trials":[{"extra_mm":r[3]*1000,"surface_pairs":r[1],"self_pairs":r[2]} for r in candidate],
                         "selected_extra_mm":selected[3]*1000,**selected[5]})
        for row in candidate[1:]:
            bpy.data.objects.remove(row[4],do_unlink=True)
        selected[4].name=f"V02.Boot.{side}"
    action(rig)
    weights={}
    for ob in boots:
        sums=[sum(g.weight for g in vertex.groups) for vertex in ob.data.vertices]
        assert max(abs(s-1) for s in sums)<1e-6
        weights[ob.name]={"vertices":len(sums),"faces":len(ob.data.polygons),"max_influences":max(len(vertex.groups) for vertex in ob.data.vertices),"max_weight_sum_error":max(abs(s-1) for s in sums)}
    rest_coords={o.name:evaluated(o)[0] for o in [body,*boots]}
    pose_motion={}
    states={}
    key=skirt.data.shape_keys.key_blocks["Hem +35mm"]
    for name,objects,k,tint in (("original",shoes,0,0),("boots",boots,0,0),("combined",boots,1,1)):
        key.value=k;body["SockTint"]=tint;body.update_tag()
        rows=[]
        for f in range(1,49):
            bpy.context.scene.frame_set(f);bpy.context.view_layer.update()
            rows.append({"frame":f,**collision_rows(body,skirt,objects,selfcheck=(name!="original"))})
            if name=="boots":
                pose_motion[str(f)]={o.name:float(np.linalg.norm(evaluated(o)[0]-rest_coords[o.name],axis=1).max()*1000) for o in [body,*boots]}
        states[name]=rows
    assert all(max(row[n] for row in pose_motion.values())>10 for n in rest_coords)
    old_collection=bpy.data.collections.new("V02 Original Shoes (excluded)")
    bpy.context.scene.collection.children.link(old_collection)
    for obj in shoes:
        for col in list(obj.users_collection):col.objects.unlink(obj)
        old_collection.objects.link(obj);obj.hide_set(False);obj.hide_render=False
    old_collection.hide_render=True
    bpy.context.view_layer.layer_collection.children[old_collection.name].exclude=True
    for obj in boots:obj.hide_set(False);obj.hide_render=False
    key.value=.6;body["SockTint"]=.7;body.update_tag()
    bpy.context.scene.frame_set(11);bpy.context.view_layer.update()
    before={o.name:evaluated(o)[0] for o in [body,skirt,*boots]}
    out.parent.mkdir(parents=True,exist_ok=True)
    proof=out.with_name(out.stem+"-nondefault-proof.blend")
    if proof.exists(): raise ValueError("proof output already exists")
    bpy.ops.wm.save_as_mainfile(filepath=str(proof))
    bpy.ops.wm.open_mainfile(filepath=str(proof))
    body=bpy.data.objects["Body"];skirt=bpy.data.objects["Skirt"]
    assert abs(body["SockTint"]-.7)<1e-6 and abs(skirt.data.shape_keys.key_blocks["Hem +35mm"].value-.6)<1e-6
    assert bpy.context.scene.frame_current==11
    errors={}
    for n,verts in before.items():
        errors[n]=float(np.linalg.norm(evaluated(bpy.data.objects[n])[0]-verts,axis=1).max()*1000)
    assert max(errors.values())<.01
    for f in (48,5,11):
        bpy.context.scene.frame_set(f);bpy.context.view_layer.update()
    assert all(np.max(np.linalg.norm(evaluated(bpy.data.objects[n])[0]-verts,axis=1))<1e-5 for n,verts in before.items())
    # Verify both original shoes restore without any new binding/mesh edits.
    old_collection=bpy.data.collections["V02 Original Shoes (excluded)"]
    layer=bpy.context.view_layer.layer_collection.children[old_collection.name]
    assert layer.exclude and old_collection.hide_render
    layer.exclude=False;old_collection.hide_render=False
    bpy.context.scene.frame_set(1);bpy.context.view_layer.update()
    for name,ref in original_shoe_rest.items():
        np.testing.assert_allclose(evaluated(bpy.data.objects[name])[0],ref,atol=1e-6,rtol=0)
    old_collection.hide_render=True;layer.exclude=True
    # Final creative deliverable preserves the original skirt length: a longer
    # skirt remains an editable option but introduces extra measured contacts.
    skirt.data.shape_keys.key_blocks["Hem +35mm"].value=0
    body["SockTint"]=1.0;body.update_tag();bpy.context.scene.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(out))
    assert sha(src)==checksum
    report={"source_sha256":checksum,"blender":bpy.app.version_string,"variants":variants,
            "states":states,"weights":weights,"pose_motion_max_mm":{n:max(x[n] for x in pose_motion.values()) for n in rest_coords},"reopen_max_mm":errors,"original_shoes_restored":True,"source_unchanged":True,
            "scope":"surface intersection pairs, not penetration depth or walking IK. Skin is not assumed watertight."}
    report["sole_edge_stretch"]=sole_edge_stretch([bpy.data.objects[n] for n in ("V02.Boot.L","V02.Boot.R")],bpy.context.scene)
    report["boot_surface_checks_pass"]=all(
        all(val==0 for key,val in row.items() if (key=="shoe_pair" or key.startswith("V02.Boot.")) and isinstance(val,int))
        for state in ("boots","combined") for row in states[state])
    report["skirt_baseline_unchanged"]=all(a["skin_skirt"]==b["skin_skirt"] for a,b in zip(states["original"],states["boots"]))
    args.report.parent.mkdir(parents=True,exist_ok=True);args.report.write_text(json.dumps(report,indent=2)+"\n")
    if not report["boot_surface_checks_pass"]:raise RuntimeError("boot collision checks failed; see report")
    print("V02 report written",args.report,flush=True)
    if args.preview_dir: render_preview(args.preview_dir)


if __name__=="__main__":main()
