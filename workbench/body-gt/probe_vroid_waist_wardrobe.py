"""V06 independent rest waist+5% native wardrobe experiment. Compare original,
frozen-cloth expansion, same-field cloth, and frozen closest-skin correspondence.
No target remesh or per-pose baking. All saved meshes keep original rig, UV,
shape keys, weights and connectivity. This source is authored V05 only."""
import argparse, hashlib, json, sys
from pathlib import Path
import bpy, numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

def run():
    parser=argparse.ArgumentParser()
    for name in ('base','repo','out'):
        parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    args.out.mkdir(exist_ok=True)
    sys.path[:0]=[str(args.repo/'workbench/body-gt'),str(args.repo/'workbench/r-experiments')]
    from local_proportion_fields import waist
    from body_anthropometry import measure_section
    from probe_vroid_short_boots import exact_pairs,bvh
    from probe_vroid_performance import action_signature,key_signature
    from probe_vroid_knee_rebalance import mesh_contract
    digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    sourcehash=digest(args.base)
    def coords(o, arr=None):
        return np.array([tuple(o.matrix_world@v.co) for v in (o.data.vertices if arr is None else arr)])
    def frozen_tri(o,slot=None):
        m=o.data;m.calc_loop_triangles()
        return np.array([tuple(t.vertices) for t in m.loop_triangles if slot is None or m.polygons[t.polygon_index].material_index==slot]), np.array([t.polygon_index for t in m.loop_triangles if slot is None or m.polygons[t.polygon_index].material_index==slot])
    def ev(o):
        e=o.evaluated_get(bpy.context.evaluated_depsgraph_get());m=e.to_mesh()
        try:return np.array([tuple(e.matrix_world@p.co) for p in m.vertices])
        finally:e.to_mesh_clear()
    def write(o, old, new, arr=None):
        data=o.data.vertices if arr is None else arr
        inv=o.matrix_world.inverted()
        for i in np.flatnonzero(np.linalg.norm(new-old,axis=1)>1e-10):data[int(i)].co=inv@Vector(new[i])
        o.data.update()
    def surface(v,tri):return v,tri,bvh(v,tri)
    def bary(p,f):
        v0,v1,v2=f
        a,b=v1-v0,v2-v0;c=p-v0
        dot=lambda x,y:float(x@y)
        aa,ab,bb=dot(a,a),dot(a,b),dot(b,b);den=aa*bb-ab*ab
        if den<1e-20:raise ValueError('degenerate source triangle')
        u=(bb*dot(a,c)-ab*dot(b,c))/den;v=(aa*dot(b,c)-ab*dot(a,c))/den
        return np.array([1-u-v,u,v])
    def correspondence(p, skin, tri, tree, low, high):
        ids=[];bs=[];valid=[]
        for v in p:
            if not low<=v[2]<=high:
                ids.append(tri[0]);bs.append([0,0,0]);valid.append(False);continue
            loc,n,idx,dist=tree.find_nearest(Vector(v))
            if idx is None or dist>.12:
                ids.append(tri[0]);bs.append([0,0,0]);valid.append(False);continue
            chosen=tri[idx];w=bary(np.array(loc),skin[chosen])
            ids.append(chosen);bs.append(w);valid.append(True)
        return np.array(ids),np.array(bs),np.array(valid)
    def transfer(p, corr, delta):
        ids,bs,valid=corr
        result=p+np.einsum('ij,ijk->ik',bs,delta[ids])
        return result
    def render(outpath, target_z, angle, scene):
        camera=bpy.data.objects.new('V06 waist witness',bpy.data.cameras.new('V06 waist witness'));scene.collection.objects.link(camera);scene.camera=camera
        camera.data.type='ORTHO';camera.data.ortho_scale=.65
        center=Vector((0,0,target_z))
        camera.location=center+Vector((np.sin(angle),np.cos(angle),.1))*3
        camera.rotation_euler=(center-camera.location).to_track_quat('-Z','Y').to_euler()
        if scene.world is None:scene.world=bpy.data.worlds.new('witness')
        scene.world.use_nodes=True;nodes=scene.world.node_tree.nodes
        nodes.get('Background').inputs[0].default_value=(.35,.38,.44,1);nodes.get('Background').inputs[1].default_value=.75
        light=bpy.data.objects.new('V06 waist softbox',bpy.data.lights.new('V06 waist softbox','AREA'));scene.collection.objects.link(light);light.location=center+Vector((1,2,1.8));light.rotation_euler=(center-light.location).to_track_quat('-Z','Y').to_euler();light.data.energy=100;light.data.size=2
        scene.render.engine='CYCLES';scene.cycles.device='CPU';scene.cycles.samples=12;scene.cycles.use_denoising=False
        scene.render.resolution_x=400;scene.render.resolution_y=400;scene.render.resolution_percentage=100;scene.render.image_settings.file_format='PNG';scene.render.filepath=str(outpath)
        bpy.ops.render.render(write_still=True)
        bpy.data.objects.remove(camera,do_unlink=True);bpy.data.objects.remove(light,do_unlink=True)
    routes=('original','unchanged_cloth','same_field','anchor_offset')
    report={'source_sha256':sourcehash,'blender':bpy.app.version_string,'routes':{},'frame_samples':[1,5,9,13,17,21,25,29,33,37,41,45,48]}
    baseline={}
    for route in routes:
        bpy.ops.wm.open_mainfile(filepath=str(args.base));sc=bpy.context.scene;rig=bpy.data.objects['Armature'];body=bpy.data.objects['Body'];skirt=bpy.data.objects['Skirt'];face=bpy.data.objects['Face']
        assert body.data.shape_keys is None;assert np.allclose(np.array(body.matrix_world),np.eye(4),atol=1e-6)
        ac=rig.animation_data.action;ac0=action_signature(ac);keys0=key_signature(face)
        live={o.name:o for o in bpy.context.view_layer.objects if o.type=='MESH' and any(m.type=='ARMATURE' and m.object==rig for m in o.modifiers)}
        initial={n:(coords(o),mesh_contract(o),[coords(o,k.data) for k in o.data.shape_keys.key_blocks] if o.data.shape_keys else []) for n,o in live.items()}
        v0=coords(body);f,skin_polys=frozen_tri(body,0);shirt_f,shirt_polys=frozen_tri(body,1);skirt_f,skirt_polys=frozen_tri(skirt)
        skin_ids=np.unique(f);shirt_ids=np.unique(shirt_f);assert not np.intersect1d(skin_ids,shirt_ids).size
        hp=np.array(rig.data.bones['J_Bip_C_Hips'].head_local);ch=np.array(rig.data.bones['J_Bip_C_UpperChest'].head_local)
        shoulder=np.mean([rig.data.bones['J_Bip_'+s+'_UpperArm'].head_local[2] for s in 'LR'])
        rows=[measure_section(v0,f,float(q[2]),q[:2]) for u in np.linspace(.25,.90,56) for q in [hp*(1-u)+ch*u]]
        q=min([r for r in rows if r['status']=='ok'],key=lambda x:x['length_m']);z=q['plane_z_m'];cont=np.asarray(q['contour_xy_m']);center=(cont.min(0)+cont.max(0))/2
        low=float(hp[2]);high=shoulder-.12
        base=measure_section(v0,f,z,center)['length_m'];target=base*1.05
        left,right=-.10,0
        for _ in range(20):
            mid=(left+right)/2
            val=measure_section(waist(v0,center,low,z,high,mid),f,z,center)['length_m']
            if val>target:left=mid
            else:right=mid
        fraction=(left+right)/2
        newskin=waist(v0,center,low,z,high,fraction)
        if route=='original':fraction=0;newskin=v0.copy()
        skin_delta=newskin-v0
        newbody=v0.copy();newbody[skin_ids]=newskin[skin_ids]
        tree=bvh(v0,f)
        maps={}
        if route=='same_field':
            newbody[shirt_ids]=newskin[shirt_ids]
        if route=='anchor_offset':
            c=correspondence(v0[shirt_ids],v0,f,tree,low,high)
            newbody[shirt_ids]=transfer(v0[shirt_ids],c,skin_delta)
            maps['shirt']=int(c[2].sum())
        write(body,v0,newbody)
        if route in ('same_field','anchor_offset'):
            old=initial['Skirt'][0]
            c=correspondence(old,v0,f,tree,low,high) if route=='anchor_offset' else None
            new=transfer(old,c,skin_delta) if c else waist(old,center,low,z,high,fraction)
            if c:maps['skirt']=int(c[2].sum())
            write(skirt,old,new)
            if skirt.data.shape_keys:
                for k,k0 in zip(skirt.data.shape_keys.key_blocks,initial['Skirt'][2]):
                    # Preserve authored skirt key displacements in local coordinates.
                    write(skirt,k0,k0+(new-old),k.data)
        bpy.context.view_layer.update()
        assert ac0==action_signature(rig.animation_data.action) and keys0==key_signature(face)
        assert all(initial[n][1]==mesh_contract(o) for n,o in live.items())
        exact_waist=measure_section(coords(body),f,z,center)['length_m']
        obj_deltas={n:float(np.linalg.norm(coords(o)-initial[n][0],axis=1).max()*1e3) for n,o in live.items()}
        assert abs(exact_waist-(base if route=='original' else target))<1e-5
        assert all(x<1e-5 for n,x in obj_deltas.items() if n not in ('Skirt','Body'))
        rec={'waist_m':exact_waist,'base_m':base,'amplitude':fraction,'band_m':[low,z,high],'max_object_change_mm':obj_deltas,'map_counts':maps,'frames':{}}
        # Fixed source triangles: no recomputation on deformed quads.
        for frame in report['frame_samples']:
            sc.frame_set(frame);bpy.context.view_layer.update();p=ev(body);q=ev(skirt)
            assert len(p)==len(v0) and len(q)==len(initial['Skirt'][0])
            skin=surface(p,f);garments={'shirt':(surface(p,shirt_f),shirt_polys),'skirt':(surface(q,skirt_f),skirt_polys)}
            row={}
            for n,(geom,polys) in garments.items():
                hits=set(exact_pairs(skin,geom))
                newh=hits-baseline.get((frame,n),set()) if route!='original' else set()
                if route=='original':baseline[(frame,n)]=hits
                pairpolys={(int(skin_polys[i]),int(polys[j])) for i,j in hits}
                verts=p[f[[i for i,j in hits]]] if hits else np.zeros((0,3,3))
                row[n]={'tri_pairs':len(hits),'new_fixed_tri_pairs':len(newh),'source_poly_pairs':len(pairpolys),
                        'skin_triangle_z_extent_m':[float(verts[:,:,2].min()),float(verts[:,:,2].max())] if len(verts) else None}
                if n=='shirt':
                    row[n]['waist_skin_centroid_pairs']=sum(low<p[f[i],2].mean()<high for i,j in hits)
            rec['frames'][str(frame)]=row
        report['routes'][route]=rec
        print(route,exact_waist,obj_deltas, rec['frames']['13'],flush=True)
        # Interim report even if renderer unavailable.
        (args.out/'waist.json').write_text(json.dumps(report,indent=2,default=lambda x:x.item()))
        sc.frame_set(13);bpy.context.view_layer.update()
        if route in ('original','unchanged_cloth','same_field','anchor_offset'):
            render(args.out/(route+'-front.png'),z,0,sc)
            render(args.out/(route+'-side.png'),z,np.pi/2,sc)
        if route in ('same_field','anchor_offset'):
            p=ev(body).copy();q=ev(skirt).copy()
            fp=args.out/('V06-waist-'+route.replace('_','-')+'.blend')
            bpy.ops.wm.save_as_mainfile(filepath=str(fp),compress=True)
            bpy.ops.wm.open_mainfile(filepath=str(fp));bpy.context.scene.frame_set(13)
            rec['reopen_max_mm']=max(float(np.linalg.norm(ev(bpy.data.objects['Body'])-p,axis=1).max()*1000),float(np.linalg.norm(ev(bpy.data.objects['Skirt'])-q,axis=1).max()*1000))
            assert rec['reopen_max_mm']<.001
    report['source_unchanged']=digest(args.base)==sourcehash
    (args.out/'waist.json').write_text(json.dumps(report,indent=2,default=lambda x:x.item()))
if __name__=='__main__':run()
