"""Reuse modeling-knowledge star clip geometry on V05; source asset unchanged."""
import argparse, hashlib, json, math, sys
from pathlib import Path
import bpy
import numpy as np
from mathutils import Vector, Matrix, Quaternion

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--repo',type=Path,required=True); p.add_argument('--base',type=Path,required=True); p.add_argument('--out',type=Path,required=True)
    a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
    a.out.mkdir(parents=True,exist_ok=True)
    source=a.base.resolve(); source_sha=sha(source)
    folder=a.repo/'workbench/modeling-knowledge'
    sys.path[:0]=[str(folder),str(a.repo)]
    import mk_lib as mk
    from wear_assets import apply_transform, STAR_PARTS
    from engine.geometry_math import triangles_intersect
    # The upstream builder is now import-safe; reuse original geometry directly.
    from build_assets import build_proc_star
    buildfile=folder/'build_assets.py'

    bpy.ops.wm.open_mainfile(filepath=str(source))
    s=bpy.context.scene; rig=bpy.data.objects['Armature']; hair=bpy.data.objects['V03 Layered Hair']
    head=rig.pose.bones['J_Bip_C_Head']; face=bpy.data.objects['Face']; body=bpy.data.objects['Body']
    # Preserve existing authored Action and original pose animation all along.
    action=rig.animation_data.action; action_name=action.name
    rig.data.pose_position='REST'; s.frame_set(1); bpy.context.view_layer.update()
    def geometry_sig(o):
        h=hashlib.sha256()
        h.update(np.asarray([v.co[:] for v in o.data.vertices],dtype=np.float32).tobytes())
        h.update(json.dumps([p.vertices[:] for p in o.data.polygons]).encode())
        return h.hexdigest()
    protected={o.name:geometry_sig(o) for o in s.objects if o.type=='MESH'}

    coll=mk.ensure_collection('V06 Star Hairclip')
    generated=build_proc_star(coll,mk.palette())
    parts=[generated['main'],generated['enamel'],generated['stud']]+generated['clip_parts']
    assert sorted(o.name for o in parts)==sorted(STAR_PARTS)
    for o in parts: apply_transform(o)
    # Candidate geometry kept identical to upstream, only rigid SE(3) placement varies.
    rest={o.name:mk.evaluated_geometry(o) for o in parts}
    zmin=min(v[:,2].min() for v,t in rest.values())
    observed={o.name:mk.evaluated_geometry(o) for o in (hair,face,body)}
    bvhs={name:mk.bvh_from(*g) for name,g in observed.items()}
    tree=bvhs[hair.name]
    head_center=np.array([float(head.bone.head_local.x),-.008,1.50])
    def transform(loc,n,clearance):
        n=np.array(n,dtype=float); n/=np.linalg.norm(n)
        if np.dot(n,np.array(loc)-head_center)<0: n=-n
        up=np.array([0.,0.,1.]); y=up-n*np.dot(up,n); y/=np.linalg.norm(y); x=np.cross(y,n)
        rotation=np.column_stack([x,y,n]); base=np.array(loc)+n*(-zmin+clearance)
        return rotation,base,n

    def count(v,t,othername):
        geom=observed[othername]; tree_b=bvhs[othername]
        b=mk.bvh_from(v,t); hits=b.overlap(tree_b)
        return sum(bool(triangles_intersect(v[t[i]],geom[0][geom[1][j]])) for i,j in hits)
    def distance(v):
        return min(float(tree.find_nearest(Vector(p))[3]) for p in v)
    # V03 faces +Y, unlike original R2a wear_assets (faces -Y).
    # Front ray over true hair avoids selecting an inner card with nearest-only fit.
    # Search outer temple/bang patches (not facial features) around source mirror location.
    candidates=[]
    for x in (-.07,-.085,-.10):
        for z in (1.52,1.54,1.56,1.58):
            loc,nrm,idx,d=tree.ray_cast(Vector((x,.50,z)),Vector((0.,-1.,0.)),.8)
            if loc is None: continue
            # Blend hair-card normal and anatomical radial direction; rear-facing cards are rejected.
            radial=np.array(loc)-head_center; radial/=np.linalg.norm(radial)
            normal=np.array(nrm); normal*=1 if np.dot(normal,radial)>0 else -1
            for mix in (.3,.8):
                n=mix*normal+(1-mix)*radial;n[2]*=.8
                for gap in (.0003,.0012,.0032):
                    R,b,normal=transform(loc,n,gap)
                    if normal[1]<.35: continue
                    transformed={name:(v@R.T+b,t) for name,(v,t) in rest.items()}
                    hc={name:count(v,t,hair.name) for name,(v,t) in transformed.items()}
                    if sum(hc.values())>0: continue
                    fc=sum(count(v,t,face.name)+count(v,t,body.name) for v,t in transformed.values())
                    if fc: continue
                    clipgap=min(distance(v) for name,(v,t) in transformed.items() if 'BladeLower' in name or 'Hinge' in name)
                    # prefer temple near original reflected target and a close seating.
                    score=clipgap*1000+abs(x+.085)*30+abs(z-1.54)*35
                    candidates.append((score,R,b,normal,np.array(loc),gap,clipgap,x,z,mix))
    if not candidates:
        raise RuntimeError('No zero-exact-intersection hair/face/body candidate in tested grid')
    candidates.sort(key=lambda e:e[0]); score,R,b,n,loc,gap,clipgap,x,z,mix=candidates[0]
    M=Matrix((*[tuple(R[i])+ (float(b[i]),) for i in range(3)],(0.,0.,0.,1.)))
    for o in parts:
        o.matrix_world=M@o.matrix_world
        apply_transform(o)
        mk.bind_rigid(o,rig,{'J_Bip_C_Head':1.0})
        o.parent=rig; o.matrix_parent_inverse=rig.matrix_world.inverted()
    bpy.context.view_layer.update()

    def geometry(p):return mk.evaluated_geometry(p)[0]
    def snapshot():
        return {o.name:geometry(o) for o in parts+[hair,face,body]}
    def revision_check():
        assert all(geometry_sig(bpy.data.objects[n])==g for n,g in protected.items())
        assert rig.animation_data.action is None or rig.animation_data.action.name==action_name
    def test_pose(label):
        observed_new={o.name:mk.evaluated_geometry(o) for o in (hair,face,body)}
        trees={name:mk.bvh_from(*g) for name,g in observed_new.items()}
        row={}
        for o in parts:
            av,at=mk.evaluated_geometry(o); ba=mk.bvh_from(av,at); cols={}
            for nm,(v,t) in observed_new.items():
                bv=trees[nm]
                cols[nm]=sum(bool(triangles_intersect(av[at[i]],v[t[j]])) for i,j in ba.overlap(bv))
            row[o.name]=cols
        return row
    # Evaluate clean source head rotation without mutating the original action.
    # Pose bone rotation world Z relative to native rest basis.
    rig.animation_data.action=None
    rig.data.pose_position='POSE'
    for pb in rig.pose.bones: pb.matrix_basis=Matrix.Identity(4)
    head.rotation_mode='QUATERNION'
    local_axis=head.bone.matrix_local.to_quaternion().inverted()@Vector((0,0,1))
    bpy.context.view_layer.update()
    rows={}; ref=snapshot(); refhead=(rig.matrix_world@head.matrix).copy()
    for yaw in (0,-30,30):
        head.rotation_quaternion=Quaternion(local_axis,math.radians(yaw));bpy.context.view_layer.update()
        row=test_pose(str(yaw)); actual=snapshot()
        head_transform=(rig.matrix_world@head.matrix)@refhead.inverted()
        rot=np.array(head_transform.to_3x3());tr=np.array(head_transform.translation)
        err=max(float(np.abs(actual[o.name]-(ref[o.name]@rot.T+tr)).max()*1000) for o in parts)
        rows[str(yaw)]={'exact_pairs':row,'rigid_follow_max_coordinate_error_mm':err}
    # Reset pose and restore original Action. The new clip does not overwrite animation.
    head.rotation_quaternion=Quaternion((1,0,0,0))
    rig.animation_data.action=action; s.frame_set(13);bpy.context.view_layer.update()
    revision_check()
    asset=a.out/'V06-star-clip.blend'
    before=snapshot()
    bpy.ops.wm.save_as_mainfile(filepath=str(asset),compress=True)
    bpy.ops.wm.open_mainfile(filepath=str(asset))
    parts=[bpy.data.objects[n] for n in STAR_PARTS]
    rig=bpy.data.objects['Armature']; hair=bpy.data.objects['V03 Layered Hair']; face=bpy.data.objects['Face']; body=bpy.data.objects['Body']; s=bpy.context.scene
    s.frame_set(13);bpy.context.view_layer.update();after=snapshot()
    reopen=max(float(np.abs(before[n]-after[n]).max()*1000) for n in before)
    revision_check()
    report={'source_sha256':source_sha,'source_unchanged':sha(source)==source_sha,
            'builder_sha256':sha(buildfile),'mk_lib_sha256':sha(folder/'mk_lib.py'),
            'blender':bpy.app.version_string,'parts':[{'name':o.name,'vertices':len(o.data.vertices),'faces':len(o.data.polygons)} for o in parts],
            'candidates_clear':len(candidates),'placement':{'target_ray_x_z_m':[x,z],'surface_hit':loc.tolist(),'origin':b.tolist(),'normal':n.tolist(),'normal_mix':mix,'clearance_setting_mm':gap*1000,'rest_lowerblade_hinge_min_sample_mm':clipgap*1000},
            'poses':rows,'original_mesh_fingerprints_equal':True,'original_action_name':action_name,'saved_reopen_max_coordinate_error_mm':reopen}
    (a.out/'v06-star.json').write_text(json.dumps(report,indent=2))
    # Actual fixed-scale Cycles closeups. Do not save lighting/cameras into editable asset.
    rig.animation_data.action=None; rig.data.pose_position='POSE'
    for pb in rig.pose.bones: pb.matrix_basis=Matrix.Identity(4)
    s.render.engine='CYCLES';s.cycles.device='CPU';s.cycles.samples=14;s.cycles.use_denoising=False
    s.render.resolution_x=560;s.render.resolution_y=620;s.render.resolution_percentage=100
    s.render.image_settings.file_format='PNG'
    cam=bpy.data.objects.new('V06 Star witness',bpy.data.cameras.new('V06 Star witness'));s.collection.objects.link(cam);s.camera=cam;cam.data.type='ORTHO';cam.data.ortho_scale=.37
    if s.world is None:s.world=bpy.data.worlds.new('preview')
    s.world.use_nodes=True;s.world.node_tree.nodes['Background'].inputs[0].default_value=(.32,.36,.42,1);s.world.node_tree.nodes['Background'].inputs[1].default_value=.65
    for name,location,energy,size in [('Key',(0,2,2.1),100,1.8),('Fill',(-1,1,1.6),50,1.2)]:
        light=bpy.data.objects.new(name,bpy.data.lights.new(name,'AREA'));s.collection.objects.link(light);light.data.energy=energy;light.data.size=size;light.location=location
        light.rotation_euler=(Vector((0,0,1.5))-light.location).to_track_quat('-Z','Y').to_euler()
    head=rig.pose.bones['J_Bip_C_Head'];head.rotation_mode='QUATERNION'
    for label,loc,yaw in [('front',(0,2,1.5),0),('oblique',(-1.2,2,1.59),0),('yaw-30',(0,2,1.5),-30),('yaw+30',(0,2,1.5),30)]:
        head.rotation_quaternion=Quaternion(local_axis,math.radians(yaw));bpy.context.view_layer.update()
        cam.location=loc;cam.rotation_euler=(Vector((0,0,1.48))-cam.location).to_track_quat('-Z','Y').to_euler()
        s.render.filepath=str(a.out/(label+'.png'));bpy.ops.render.render(write_still=True)
    print('STAR_DONE',json.dumps(report),flush=True)

if __name__=='__main__':main()
