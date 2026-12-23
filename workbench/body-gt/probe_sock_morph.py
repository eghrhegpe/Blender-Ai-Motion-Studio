"""Research-only E5-D independent sock calf endpoint and fixed-weight refit comparison."""
import argparse
import json, hashlib, sys
from pathlib import Path
import numpy as np
import trimesh
import e5d_pose_optimized as d
import e5_independent_sock as e
import e4_direct_controls as c
from scipy.sparse import csr_matrix

def stats(arr):
    return {'min':float(arr.min()),'max':float(arr.max()),'p95':float(np.percentile(arr,95))}
def log(**data):
    print(json.dumps(data,allow_nan=False),flush=True)
def smoothing(w,q):
    a,b=np.concatenate([q[:,[0,1]],q[:,[1,2]],q[:,[2,3]],q[:,[3,0]]]).T
    A=csr_matrix((np.ones(2*len(a)),(np.r_[a,b],np.r_[b,a])),shape=(len(w),len(w)))
    A.data[:]=1
    deg=np.asarray(A.sum(1))
    for _ in range(4): w=.5*w+.5*((A@w)/deg)
    return w/w.sum(1,keepdims=True)

def run(path, *, native=False, blender="blender"):
    digest=hashlib.sha256(path.read_bytes()).hexdigest()
    if digest!=json.loads(path.with_name("report.json").read_text())["reference_sha256"]:raise ValueError("source receipt mismatch")
    cp=trimesh.proximity.closest_point
    def chunked(mesh,pts):
        if len(pts)<=2048:return cp(mesh,pts)
        return tuple(np.concatenate(xs,axis=0) for xs in zip(*(cp(mesh,pts[i:i+2048]) for i in range(0,len(pts),2048))))
    trimesh.proximity.closest_point=chunked
    with np.load(path,allow_pickle=False) as src:
        names=src['bone_labels'].tolist(); parents=src['bone_parents'].tolist()
        v=src['neutral_rest_vertices'].astype(float)
        rest=src['neutral_rest_bone_poses'].astype(float)
        tris=e.tris_of(src['faces'])
        slots=src['vertex_bone_weights']; idx=src['vertex_bone_indices']
    W=np.zeros((len(v),len(names))); rows=np.broadcast_to(np.arange(len(v))[:,None],slots.shape)
    mask=(slots>0)&(idx>=0); np.add.at(W,(rows[mask],idx[mask]),slots[mask]); W/=W.sum(1,keepdims=True)
    side=min('RL',key=lambda s:rest[names.index('upperleg01.'+s),0,3])
    c.Z_KNEE,c.Z_ANKLE=(rest[names.index(x+'.'+side),2,3] for x in ('lowerleg01','foot'))
    band=np.abs(v[:,2]-(c.Z_KNEE+c.Z_ANKLE)*.5)<.05
    axes={s:v[band & (v[:,0]*sign>.02),:2].mean(0) for s,sign in [('L',-1),('R',1)]}
    log(reference=digest,side=side,knee=c.Z_KNEE,ankle=c.Z_ANKLE)
    poses={p:e.chain_pose(rest,names,parents,[(b.rsplit('.',1)[0]+'.'+side,axis,deg*p) for b,axis,deg in d.ROTS]) for p in (0,.5,1)}
    fits={}
    for alpha in (0,1,.5):
        body=c.deform_calf_girth(v,alpha*.08,axes)
        sv,q,st,inn,info=d.build_tube(body,tris,c.Z_ANKLE+.02,c.Z_KNEE+d.OVER_KNEE_M,4.)
        assert info['watertight'] and (not fits or np.array_equal(q,fits[0][2]))
        w=smoothing(e.transfer_weights(sv,body,W,rest,names,parents,(),'surface_interp'),q)
        if alpha==0:
            # Match dense legacy smoothing on a small indexed mesh to validate sparse equivalence separately.
            assert np.allclose(smoothing(w[:4],np.array([[0,1,2,3]])),d.smooth_weights(w[:4],np.array([[0,1,2,3]]),4))
        assert np.allclose(w.sum(1),1)
        fits[alpha]=(body,sv,q,st,inn,w)
        log(alpha=alpha,build=info)
    body0,s0,_,_,_,w0=fits[0]
    _,s1,_,_,_,w1=fits[1]
    if native:
        from tempfile import TemporaryDirectory
        import subprocess
        poselist=list(poses.values())
        with TemporaryDirectory(prefix="c01_sock_morph_native_") as tmp:
            tmp=Path(tmp)
            data=tmp/"tuples.npz"
            runner=tmp/"runner.py"
            runner.write_text("import sys, json\nfrom pathlib import Path\nimport numpy as np\nimport bpy\nsys.path.insert(0, '/tmp/bams_next_character/workbench/body-gt')\nfrom blender_anny_binding import build, pose, measured\nfrom probe_native_e5d import attach_tube\nsrc=np.load(sys.argv[-2],allow_pickle=False)\ntests=np.load(sys.argv[-1],allow_pickle=False)\nbpy.ops.wm.read_factory_settings(use_empty=True)\nbody,rig,rest_error=build(src,'neutral')\nnames=src['bone_labels'].tolist(); parents=src['bone_parents'].tolist(); rest=src['neutral_rest_bone_poses']\nsock=attach_tube('sock',{'verts':tests['s0'],'weights':tests['w0'],'quads':tests['q']},rig,names)\ndef key(obj,v):\n    obj.shape_key_add(name='Basis')\n    edit=obj.shape_key_add(name='Calf +8%')\n    edit.data.foreach_set('co',v.astype(np.float32).reshape(-1))\n    return edit\nbx=key(body,tests['body1']); sx=key(sock,tests['s1'])\nmax_error=0\nfor ai,a in enumerate((0,.5,1)):\n    bx.value=sx.value=a\n    for pi,expected_pose in enumerate(tests['poses']):\n        p=pose(rig,names,parents,rest,expected_pose)\n        assert p<1e-5,p\n        bv=measured(body,tests['body_poses'][ai,pi])['max_m']*1000\n        sv=measured(sock,tests['sock_poses'][ai,pi])['max_m']*1000\n        assert max(bv,sv)<.01,(a,pi,bv,sv)\n        max_error=max(max_error,bv,sv)\n        print('NATIVE',json.dumps(dict(a=a,pose=pi/2,blender=bpy.app.version_string,body_lbs_max_error_mm=bv,sock_dqs_max_error_mm=sv)),flush=True)\nprint('NATIVE OK',max_error,flush=True)\n")
            np.savez(data, s0=s0,s1=s1,w0=w0,q=fits[0][2],body1=fits[1][0],poses=poselist,
                body_poses=[[e.lbs_dense(fits[a][0],rest,target,W) for target in poselist] for a in (0,.5,1)],
                sock_poses=[[d.dqs(s0+a*(s1-s0),rest,target,w0) for target in poselist] for a in (0,.5,1)])
            import os
            env=dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parent)+os.pathsep+os.environ.get("PYTHONPATH",""))
            subprocess.run([blender,"-b","-t","1","--python-exit-code","3","--python",str(runner),"--",str(path),str(data)],check=True,env=env)
        return
    for alpha in (0, .5,1):
        body,sr,q,st,inn,wr=fits[alpha]
        sk=s0+alpha*(s1-s0)
        np.testing.assert_allclose(body,body0+alpha*(fits[1][0]-body0),atol=1e-12)
        log(alpha=alpha,key_vs_refit_mm=stats(np.linalg.norm(sk-sr,axis=1)*1000),weight_l1_refit_vs_neutral=stats(np.sum(np.abs(w0-wr),axis=1)))
        for p,target in poses.items():
            ev=e.lbs_dense(body,rest,target,W)
            m=trimesh.Trimesh(ev,tris,process=False)
            for label,vert,wt in [('stale',s0,w0),('shape_key',sk,w0),('refit_fixed_weights',sr,w0),('refit',sr,wr)][:1 if not alpha else 4]:
                drv=d.dqs(vert,rest,target,wt)
                assert np.isfinite(drv).all()
                body_tree=m.triangles_tree
                tq=drv[st]
                calf_core=(
                    np.abs(vert[st, 2].mean(axis=1)-(c.Z_KNEE+c.Z_ANKLE)*.5)
                    <= (c.Z_KNEE-c.Z_ANKLE)*.25) & inn
                intersect=sum(e.tri_tri(t,m.triangles[j]) for t in tq for j in body_tree.intersection(tuple(np.r_[t.min(0),t.max(0)])))
                log(alpha=alpha,pose=p,design=label,sock_body_face_pairs=int(intersect),stats=d.clearance_stats(m,m.face_normals,drv,st,inn),calf_core=d.clearance_stats(m,m.face_normals,drv,st,calf_core),max_pose_motion_mm=float(np.max(np.linalg.norm(drv-vert,axis=1))*1000))
if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference",type=Path,required=True)
    parser.add_argument("--native",action="store_true")
    parser.add_argument("--blender",default="blender")
    a=parser.parse_args()
    run(a.reference.resolve(strict=True),native=a.native,blender=a.blender)
