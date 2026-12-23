"""M4b: hold skin height at the VRoid reference while fitting shape.

Tests two additional existing torso controls, not a new generator. All output
is measured; interpolation of height parameter is verified, not assumed exact.
"""
import argparse
import json
from pathlib import Path
import numpy as np
from probe_anny_reachability import GLOBAL, LABELS, FIXED, TOL, FIT, shared_metrics, normalized_residual
from run_anthropometry_probe import adapter, body_record

EXTRA=["torso-scale-horiz-incr","torso-scale-depth-incr"]

def height_parameter(low,high,target):
    low,high=np.asarray(low),np.asarray(high)
    if not np.isfinite([low,high]).all() or np.any(high<=low):
        raise ValueError("height endpoints not increasing")
    return np.clip(.15+.7*(target-low)/(high-low),.15,.85)

def joint_stretch(rest,posed,faces,center,radius=.075):
    """E7-style local in-plane principal stretches, on rest-near triangles.
    Exclude degenerate rest triangles explicitly; not a collision test.
    """
    t=np.asarray(faces)
    r=np.asarray(rest,dtype=float)[t];q=np.asarray(posed,dtype=float)[t]
    near=np.linalg.norm(r.mean(1)-center,axis=1)<=radius
    er=r[near,1:]-r[near,:1];en=q[near,1:]-q[near,:1]
    g=er@er.transpose(0,2,1)
    good=np.linalg.det(g)>1e-20
    if not np.any(good):raise ValueError("no nondegenerate rest triangles near joint")
    F=en[good].transpose(0,2,1)@np.linalg.inv(g[good])@er[good]
    S=np.linalg.svd(F,compute_uv=False)[:,:2]
    return dict(triangles=int(near.sum()),excluded_degenerate_rest=int((~good).sum()),
                s2_p05=float(np.percentile(S[:,1],5)),s2_min=float(S[:,1].min()),
                fraction_s2_below_03=float(np.mean(S[:,1]<.3)),s1_p95=float(np.percentile(S[:,0],95)))


def main():
    import torch,anny
    from importlib.metadata import version
    from scipy.optimize import least_squares
    from scipy.spatial.transform import Rotation
    from probe_anny_reference import descendants
    p=argparse.ArgumentParser();p.add_argument("--results",type=Path,required=True);p.add_argument("--quality-only",action="store_true");a=p.parse_args()
    r=json.loads((a.results/"reachability.json").read_text())
    target=np.array(r["target_m"])
    if version("anny")!="0.6.2":raise ValueError("requires Anny 0.6.2")
    labels=LABELS+EXTRA
    torch.set_num_threads(4)
    m=anny.Anny(topology="anny",rig="makehuman",skinning_method="lbs",local_changes=labels.copy()).to(dtype=torch.float32)
    if set(m.local_change_labels)!=set(labels):raise ValueError("unexpected native controls")
    print("loaded native torso controls",flush=True)
    names=m.bone_labels;f=m.faces.numpy()
    def forward(x):
        x=np.atleast_2d(x).astype(np.float32)
        fixed={k:torch.full((len(x),),v,dtype=torch.float32) for k,v in FIXED.items() if k not in GLOBAL}
        fixed.update({k:torch.from_numpy(x[:,i].copy()) for i,k in enumerate(GLOBAL)})
        local={k:torch.from_numpy(x[:,i+3].copy()) for i,k in enumerate(labels)}
        with torch.no_grad():return m(phenotype_kwargs=fixed,local_changes_kwargs=local)
    def height(o):return np.ptp(o["rest_vertices"].numpy()[:,:,2],axis=1)
    def lift(q):
        q=np.atleast_2d(q);x=np.c_[np.full(len(q),.15),q]
        lo=height(forward(x));x[:,0]=.85;hi=height(forward(x))
        x[:,0]=height_parameter(lo,hi,target[0]);o=forward(x)
        return x,o
    def read(o,i):
        v=o["rest_vertices"][i].numpy()
        j=adapter(names,o["rest_bone_heads"][i].numpy(),o["rest_bone_tails"][i].numpy(),"anny")
        return shared_metrics(body_record((v,f,j,"Anny 0.6.2")))
    routes={};meshes={}
    quality={}
    def posed_probe(x,o,tag):
        rest=o["rest_bone_poses"][0].numpy();v=o["rest_vertices"][0].numpy()
        parent=np.asarray(m.bone_parents,dtype=int)
        poses=[rest.copy()];labs=["rest"];joints=[]
        # E7 audit showed world-X sign matters. For knee specifically,
        # derive anterior from ankle-to-toe direction and require posterior ankle motion.
        toe_y=np.mean([rest[i,1,3] for i,n in enumerate(names) if n.startswith("toe") and n.endswith(".L")])
        ankle=rest[names.index("foot.L"),:3,3]
        anterior=np.sign(toe_y-ankle[1])
        if not anterior:raise ValueError("ambiguous anterior")
        for name,angle,world in (("lowerarm01.L",90,False),("lowerleg01.L",float(-anterior*90),True),("upperarm01.L",-60,False)):
            i=names.index(name);q=rest[i,:3,:3];h=rest[i,:3,3]
            R=Rotation.from_rotvec([np.deg2rad(angle),0,0]).as_matrix()
            rot=R if world else q@R@q.T
            if world and anterior*((rot@(ankle-h)+h)[1]-ankle[1])>=0:
                raise ValueError("knee flexion did not move ankle posteriorly")
            tf=np.eye(4);tf[:3,:3]=rot;tf[:3,3]=h-rot@h
            pp=rest.copy();ids=descendants(i,parent);pp[ids]=tf@rest[ids]
            poses.append(pp);labs.append(f"{name}_{angle:g}_"+("worldX_posterior" if world else "localX"));joints.append(h)
        kw={k:torch.tensor([float(z)],dtype=torch.float32) for k,z in (dict(zip(GLOBAL,x[:3]))|{k:v for k,v in FIXED.items() if k not in GLOBAL}).items()}
        local={k:torch.tensor([float(z)],dtype=torch.float32) for k,z in zip(labels,x[3:])}
        with torch.no_grad():
            ev=m(pose_parameters=torch.tensor(np.asarray(poses),dtype=torch.float32),
                 phenotype_kwargs=kw,local_changes_kwargs=local,pose_parameterization="world")
        pv=ev["vertices"].numpy()
        quality[tag]={label:joint_stretch(v,points,f,h) for label,points,h in zip(labs[1:],pv[1:],joints)}
        if tag=="C_torso_height":
            np.savez_compressed(a.results/"height-fit-bind.npz",faces=f,bone_labels=np.array(names),
                  bone_parents=parent,vertex_bone_weights=m.vertex_bone_weights.numpy(),vertex_bone_indices=m.vertex_bone_indices.numpy(),
                  fitted_rest_vertices=v,fitted_rest_bone_poses=rest,rest_bone_tails=o["rest_bone_tails"][0].numpy(),
                  fitted_pose_bone_poses=ev["bone_poses"].numpy(),fitted_pose_vertices=pv,pose_labels=np.array(labs))

    if a.quality_only:
        report=json.loads((a.results/"height-fit.json").read_text())
        for key in ("B_height","C_torso_height"):
            q=report["routes"][key];x=np.array(q["starts"][q["selected"]]["parameters"])
            posed_probe(x,forward(x),key)
            control=x.copy();control[3:]=0
            posed_probe(control,forward(control),key+"_same_global_no_local")
        report["source_lbs_joint_stretches"]=quality
        (a.results/"height-fit.json").write_text(json.dumps(report,indent=2)+"\n")
        print(quality,flush=True)
        return
    for key,n,source in (("A_height",2,"A_global"),("B_height",6,"B_global_local"),("C_torso_height",8,"B_global_local")):
        q=r["fits"][source];params=np.array(q["starts"][q["selected"]]["parameters"])[1:]
        x0=np.r_[params,np.zeros(n-len(params))]
        low=np.r_[np.full(2,.15),np.full(n-2,-1.)]
        high=np.r_[np.full(2,.85),np.full(n-2,1.)]
        def pad(q):
            return np.pad(np.atleast_2d(q),((0,0),(0,8-n)))
        def values(q):
            _,o=lift(pad(q))
            return np.array([read(o,i) for i in range(len(np.atleast_2d(q)))])
        cache={}
        def get(q):
            k=np.asarray(q).tobytes()
            if k not in cache:cache[k]=values(q)[0]
            return cache[k]
        def fun(q):return normalized_residual(get(q),target)[FIT]
        def jac(q):
            step=np.where(q+.004<=high,.004,-.004)
            q2=np.tile(q,(n,1));q2[np.arange(n),np.arange(n)]+=step
            return ((values(q2)-get(q))/TOL/step[:,None])[:,FIT].T
        tries=[]
        for start in (x0,np.r_[np.full(2,.5),np.zeros(n-2)]):
            res=least_squares(fun,start,jac=jac,bounds=(low,high),max_nfev=16,ftol=1e-4,xtol=1e-4,gtol=1e-4)
            val=get(res.x);x,o=lift(pad(res.x))
            err=normalized_residual(val,target)
            rec=dict(parameters=x[0].tolist(),actual_m=val.tolist(),residual_mm=((val-target)*1000).tolist(),
                     error_normalized=err.tolist(),max_fit_error=float(np.max(np.abs(err[FIT]))),
                     fit_rms=float(np.sqrt(np.mean(err[FIT]**2))),height_verified_within_1mm=bool(abs(val[0]-target[0])<.001),
                     status=int(res.status),message=res.message,optimality=float(res.optimality),active_mask=res.active_mask.tolist(),
                     nfev=res.nfev,njev=res.njev)
            tries.append(rec);print(key,rec,flush=True)
        selected=min(range(len(tries)),key=lambda i:tries[i]["fit_rms"])
        routes[key]={"starts":tries,"selected":selected}
        x=np.array(tries[selected]["parameters"]);o=forward(x)
        meshes[key]=o["rest_vertices"][0].numpy()
        if key in ("B_height","C_torso_height"):
            posed_probe(x,o,key)
            control=x.copy();control[3:]=0
            posed_probe(control,forward(control),key+"_same_global_no_local")

    np.savez_compressed(a.results/"height-silhouettes.npz",faces=f,**meshes)
    (a.results/"height-fit.json").write_text(json.dumps(
        dict(schema="anny-fixed-height/v1",parameters=list(GLOBAL)+labels,target_m=target.tolist(),
             tolerance_m=TOL.tolist(),routes=routes,source_lbs_joint_stretches=quality,scope="height iteration using endpoint interpolation measured at output; two starts per route, not global proof"),indent=2)+"\n")
if __name__=="__main__":
    main()
