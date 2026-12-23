"""Research-only constrained torso fit, retaining editable cage and negative results."""
import sys
from pathlib import Path
from types import SimpleNamespace
import json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from probe_character_upper_staging import (np,bpy,Vector,Matrix,setup,append,loops,mesh,surf,pose,
    native_snapshot,native_oracle,triangles_intersect,identity,boundary_loops,check_receipt,sha)

def main():
    ref,skirt,tpath=[Path(p).resolve(strict=True) for p in sys.argv[sys.argv.index('--')+1:]]
    paths=(ref,skirt,tpath); fingerprints=[sha(p) for p in paths]
    assert json.loads((ref.parent/'report.json').read_text())['reference_sha256']==fingerprints[0]
    check_receipt(skirt,'skirt');check_receipt(tpath,'tshirt-d')
    with np.load(ref,allow_pickle=False) as f:
        d={k:f[k] for k in f.files}
    body,rig,waist,_=setup(SimpleNamespace(baseline=skirt),d,'neutral')
    ns=d['bone_labels'].tolist(); ps=d['bone_parents'].tolist()
    heads=d['neutral_rest_bone_heads']; rest=d['neutral_rest_bone_poses']; xyz=d['neutral_rest_vertices']
    coll=bpy.data.collections.new('Upper staging research'); bpy.context.scene.collection.children.link(coll)
    shirt,=append(tpath,['衣身'],coll)
    hem,cuff,neck=loops(shirt)
    a,b=[heads[ns.index(n)] for n in ('upperarm01.R','lowerarm01.R')]
    arm=a+.56*(b-a); neck_z=float(heads[ns.index('neck01'),2]-.022)
    cx=xyz[(abs(xyz[:,2]-.4)<.03)&(abs(xyz[:,0])<.15),1]; yy=float((cx.min()+cx.max())/2)
    shirt.matrix_world=Matrix.Translation((0,yy,waist+.014))@Matrix.Diagonal((float(arm[0]/cuff[0]),.9,float((neck_z-waist-.014)/(neck[2]-hem[2])),1.))@Matrix.Translation((0,-float(hem[1]),-float(hem[2])))@shirt.matrix_world
    bpy.context.view_layer.update()
    faces=[tuple(f) for f in d['faces']]
    def getoracle(i):
        pose(rig,ns,ps,rest,d['neutral_pose_bone_poses'][i]); v,t=native_snapshot(body,faces)
        return native_oracle(v,faces,t,waist_z=waist,leg_z=waist-.2)[1]
    oracle=getoracle(0)
    print('affine_negative',oracle.measure(surf(shirt)),flush=True)
    so=next(m for m in shirt.modifiers if m.type=='SOLIDIFY'); mat=shirt.matrix_world.copy()
    signature=identity(shirt); fs0=[tuple(f.vertices) for f in shirt.data.polygons]; mi0=[f.material_index for f in shirt.data.polygons]
    coords=np.array([tuple(mat@v.co) for v in shirt.data.vertices])
    for v,q in zip(shirt.data.vertices,coords): v.co=Vector(q-np.array(tuple(mat.translation)))
    shirt.matrix_world=Matrix.Translation(mat.translation)
    shirt.data.update(); bpy.context.view_layer.update()
    orig=np.array([tuple(v.co) for v in shirt.data.vertices]); n=len(orig)
    def update(ctrl):
        for v,p in zip(shirt.data.vertices,orig+ctrl): v.co=Vector(p)
        shirt.data.update(); bpy.context.view_layer.update()
    def evalmid():
        so.show_viewport=False
        try:
            bpy.context.view_layer.update(); v,t,f=mesh(shirt)
            return np.array(v),t,f
        finally:
            so.show_viewport=True; bpy.context.view_layer.update()
    print('affine_baked_width',oracle.measure(surf(shirt)),flush=True)
    p0,_,mf=evalmid(); K=np.zeros((len(p0),n)); h=.02
    for j in range(n):
        u=np.zeros_like(orig); u[j,1]=h; update(u)
        pk,_,_=evalmid(); K[:,j]=(pk[:,1]-p0[:,1])/h
    update(np.zeros_like(orig)); assert np.max(abs(K.sum(1)-1))<1e-4
    edges=np.asarray([list(e.vertices) for e in shirt.data.edges]); D=np.eye(n)[edges[:,0]]-np.eye(n)[edges[:,1]]
    iz=np.flatnonzero(abs(orig[:,0])>1e-5)
    S=(p0[:,0]>=0)*2.-1; S[abs(p0[:,0])<1e-5]=0
    rings=boundary_loops(len(p0),mf)
    assert len(rings)==4 and all(ring['closed'] for ring in rings)
    def ringstats(p):
        out=[]
        for ls in rings:
            u=p[ls['vertex_list']]; e=np.asarray(ls['edge_list']); c=u.mean(0)
            out.append({'center_m':c.tolist(),'perimeter_m':float(np.linalg.norm(p[e[:,0]]-p[e[:,1]],axis=1).sum()),'vertices':len(u)})
        return out
    print('starting_rings',ringstats(p0),flush=True)
    cuff_ids=max(rings,key=lambda q:float(p0[q['vertex_list'],0].mean()))['vertex_list']
    c0=p0[cuff_ids].mean(0)
    n0=np.linalg.svd(p0[cuff_ids]-c0,full_matrices=False)[2][-1]; n0*=np.sign(n0[0])
    r=np.array([tuple(row) for row in Vector(n0).rotation_difference(Vector(b-a)).to_matrix()])
    cutoff=max(a[0],c0[0]-.12); w=np.clip((coords[:,0]-cutoff)/max(.012,c0[0]-cutoff),0,1); w=w*w*(3-2*w)
    start=(arm-c0+(coords-c0)@(r-np.eye(3)).T)*w[:,None]
    update(start); anchored,_,_=evalmid()
    print('cuff_only_negative',np.linalg.norm(anchored[cuff_ids].mean(0)-arm)*1000,oracle.measure(surf(shirt)),flush=True)
    def fit(bound,margin,constrained,iters):
        delta=start.copy() if constrained else np.zeros_like(orig)
        goal=delta.copy(); rw=np.zeros(len(p0))
        if constrained:
            for i,ring in enumerate(rings): rw[ring['vertex_list']]=(2.,1.,.6,.6)[i]
        DK=K*rw[:,None]; zero=np.zeros_like(DK)
        P=np.r_[np.c_[(S[:,None]*DK)[:,iz],zero,zero],np.c_[zero[:,iz],DK,zero],np.c_[zero[:,iz],zero,DK]]
        P=P[np.any(P!=0,axis=1)]; g=np.r_[goal[iz,0],goal[:,1],goal[:,2]]
        for _ in range(iters):
            update(delta); p,_,_=evalmid(); normals=np.zeros_like(p); push=np.zeros(len(p))
            for i,q in enumerate(p):
                loc,nrm,_,sd=oracle.tree.find_nearest(Vector(q)); label,_=oracle.point(q)
                if label not in ('contact','outside','inside') or sd is None: continue
                side=-1 if label=='inside' else 1
                normals[i]=(q-np.array(tuple(loc)))/sd*side if sd>1e-7 else np.array(tuple(nrm))
                push[i]=np.clip(margin-sd*side,0.,.02)
            act=np.flatnonzero(push>0.)
            if not len(act): break
            A=np.c_[(K[act]*normals[act,0,None]*S[act,None])[:,iz],K[act]*normals[act,1,None],K[act]*normals[act,2,None]]
            z=np.zeros_like(D)
            M=1.5*np.r_[np.c_[D[:,iz],z,z],np.c_[z[:,iz],D,z],np.c_[z[:,iz],z,D]]
            R=.4*np.eye(A.shape[1]); da=np.r_[delta[iz,0],delta[:,1],delta[:,2]]
            u=np.linalg.lstsq(np.r_[A,M,R,P],np.r_[push[act]*.85,-.2*(M@da),-.08*(R@da),P@(g-da)],rcond=1e-7)[0]
            nz=len(iz); delta[iz,0]+=u[:nz]; delta[:,1]+=u[nz:nz+n]; delta[:,2]+=u[nz+n:]
            delta*=np.minimum(1.,bound/np.maximum(np.linalg.norm(delta,axis=1),1e-12))[:,None]
        update(delta); pp,_,ff=evalmid(); assert ff==mf and len(pp)==len(p0)
        report=oracle.measure(surf(shirt))
        _,t,_=mesh(shirt); _,ev,tree=surf(shirt); sets=[set(x) for x in t]
        self_pairs=sum(i<j and sets[i].isdisjoint(sets[j]) and triangles_intersect(ev[i],ev[j]) for i,j in tree.overlap(tree))
        print('bounded_fit',constrained,margin,report,'self_pairs',self_pairs,'cage_max_mm',np.linalg.norm(delta,axis=1).max()*1000,'cuff_mm',np.linalg.norm(pp[cuff_ids].mean(0)-arm)*1000,ringstats(pp),flush=True)
        assert identity(shirt)==signature and [tuple(f.vertices) for f in shirt.data.polygons]==fs0 and [f.material_index for f in shirt.data.polygons]==mi0
        assert not report['clear_on_measured_samples']
        return delta
    fit(.06,.004,False,8)
    fit(.07,.004,True,16)
    delta=fit(.07,.007,True,16)
    for i in (1,3): print(str(d['pose_labels'][i]),getoracle(i).measure(surf(shirt)),flush=True)
    pose(rig,ns,ps,rest,d['neutral_pose_bone_poses'][0]); update(np.zeros_like(orig))
    shirt.shape_key_add(name='Affinely staged 3mm'); key=shirt.shape_key_add(name='Local fit, trial only')
    for row,pp in zip(key.data,orig+delta): row.co=Vector(pp)
    key.value=1; bpy.context.view_layer.update(); vv,_,_=evalmid(); assert np.max(abs(vv-p0))>.01
    static_mesh=mesh(shirt)[0]
    key.value=0; bpy.context.view_layer.update(); vv,_,_=evalmid(); assert np.max(abs(vv-p0))<1e-6
    key.value=1; bpy.context.view_layer.update(); assert np.array_equal(static_mesh,mesh(shirt)[0])
    assert [sha(p) for p in paths]==fingerprints
    print('SHAPEKEY_REVERSIBLE',True,flush=True)

if __name__=='__main__': main()
