"""M5: native limb and head controls, shared frozen-body geometry witnesses."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from probe_anny_reachability import GLOBAL,LABELS,FIXED,NAMES,TOL,shared_metrics
from probe_anny_height_control import EXTRA,height_parameter,joint_stretch
from run_anthropometry_probe import adapter,body_record
from probe_anny_reference import descendants

PAIRS=[("measure-upperleg-height-incr",),("measure-lowerleg-height-incr",),
       ("l-hand-scale-incr","r-hand-scale-incr"),
       ("l-hand-fingers-length-incr","r-hand-fingers-length-incr"),
       ("head-scale-vert-incr",),("head-scale-horiz-incr",),("head-scale-depth-incr",)]
LOCAL=LABELS+EXTRA+[label for pair in PAIRS for label in pair]
KNOBS=list(GLOBAL)+LABELS+EXTRA+["/".join(pair) for pair in PAIRS]
HEAD_NAMES=("head_joint_to_skin_top_m","top_12pct_width_m","top_12pct_depth_m")
SURFACE_NAMES=("waist_proxy_width_m","waist_proxy_depth_m")

def head_proxies(v,joint):
    """Upright rest-mesh proxies, not anatomical head/chin measurements."""
    v=np.asarray(v,dtype=float)
    if not np.isfinite(v).all() or v.ndim!=2 or v.shape[1]!=3:raise ValueError("invalid body vertices")
    lo,hi=np.min(v[:,2]),np.max(v[:,2])
    q=v[v[:,2]>lo+.88*(hi-lo)]
    if not len(q) or not lo<joint[2]<hi:raise ValueError("head proxy has no valid landmarks")
    return np.array([hi-joint[2],np.ptp(q[:,0]),np.ptp(q[:,1])])

def expand_local(x):
    x=np.atleast_2d(x)
    if x.shape[1]!=len(KNOBS):raise ValueError("invalid knob count")
    cols=[x[:,i+3] for i in range(len(LABELS)+len(EXTRA))]
    for i,pair in enumerate(PAIRS):cols.extend([x[:,9+i]]*len(pair))
    return dict(zip(LOCAL,cols,strict=True))

def measure_full(v,f,j,head):
    rec=body_record((v,f,j,"rest skin"))
    w=rec["waist_proxy"]
    return np.r_[shared_metrics(rec),head_proxies(v,head),w["width_m"],w["depth_m"]]

def main():
    import torch,anny
    from importlib.metadata import version
    from scipy.optimize import least_squares
    from scipy.spatial.transform import Rotation
    p=argparse.ArgumentParser();p.add_argument("--m4",type=Path,required=True);p.add_argument("--reference",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--quality-only",action="store_true");a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    if version("anny")!="0.6.2":raise ValueError("requires Anny 0.6.2")
    torch.set_num_threads(4)
    r=np.load(a.reference,allow_pickle=False)
    if "138498284b142dfea67b9e888fa49bb6c521082f0ba7ba8b5b8893a330127781" not in str(r["meta"]):raise ValueError("not M1 frozen V03")
    j=adapter(r["names"],r["j"],r["tails"],"vroid")
    head=r["j"][r["names"].tolist().index("J_Bip_C_Head")]
    target=measure_full(r["v"],r["f"],j,head)
    tol=np.r_[TOL,[.005]*5]
    m4=json.loads(a.m4.read_text());q=m4["routes"]["C_torso_height"];prior=np.array(q["starts"][q["selected"]]["parameters"])
    # Same actual frozen M1 reference, not just approximate values.
    if not np.allclose(target[:8],m4["target_m"],atol=1e-7):raise ValueError("V03 reference metrics changed")
    m=anny.Anny(topology="anny",rig="makehuman",skinning_method="lbs",local_changes=LOCAL.copy()).to(dtype=torch.float32)
    if set(m.local_change_labels)!=set(LOCAL):raise ValueError("unexpected native labels")
    print("loaded",len(LOCAL),"labels",flush=True)
    names=m.bone_labels;f=m.faces.numpy()
    def forward(x):
        x=np.atleast_2d(x).astype(np.float32)
        kw={k:torch.full((len(x),),v,dtype=torch.float32) for k,v in FIXED.items() if k not in GLOBAL}
        kw.update({k:torch.from_numpy(x[:,i].copy()) for i,k in enumerate(GLOBAL)})
        local={k:torch.from_numpy(v.copy()) for k,v in expand_local(x).items()}
        with torch.no_grad():return m(phenotype_kwargs=kw,local_changes_kwargs=local)
    def lift(q):
        q=np.atleast_2d(q);x=np.c_[np.full(len(q),.15),q]
        lo=np.ptp(forward(x)["rest_vertices"].numpy()[:,:,2],axis=1)
        x[:,0]=.85;hi=np.ptp(forward(x)["rest_vertices"].numpy()[:,:,2],axis=1)
        x[:,0]=height_parameter(lo,hi,target[0]);o=forward(x)
        return x,o
    def read(o,i):
        v=o["rest_vertices"][i].numpy();h=o["rest_bone_heads"][i].numpy();t=o["rest_bone_tails"][i].numpy()
        j=adapter(names,h,t,"anny")
        return measure_full(v,f,j,h[names.index("head")])
    def fullvalues(q):
        _,o=lift(q);return np.array([read(o,i) for i in range(len(np.atleast_2d(q)))])
    seed=np.r_[prior,np.zeros(len(KNOBS)-len(prior))]
    b=forward(seed);base=read(b,0)
    # Isolated +/- endpoints at C baseline; height compensated, then measured.
    sweep=[]
    X=np.tile(seed[1:],(len(PAIRS)*2+1,1))
    for i in range(len(PAIRS)):
        X[2*i+1,8+i]=-1;X[2*i+2,8+i]=1
    vals=fullvalues(X)
    for i,pair in enumerate(PAIRS):
        sweep.append(dict(knob="/".join(pair),minus_delta_mm=((vals[2*i+1]-vals[0])*1000).tolist(),
                          plus_delta_mm=((vals[2*i+2]-vals[0])*1000).tolist()))
    print("base",base,"target",target,flush=True)
    for s in sweep:print(s["knob"],np.round(s["minus_delta_mm"],2),np.round(s["plus_delta_mm"],2),flush=True)
    routes={};meshes={};best=seed
    if a.quality_only:
        routes=json.loads((a.out/"wholebody.json").read_text())["routes"]
    # D fits the original 8 dimensions; E includes additional head proxies
    # and measured waist width/depth. Mild regularization selects a nearby
    # solution rather than forcing all unused knobs arbitrarily to extremes.
    for key,n,fit_count in (() if a.quality_only else (("D_limbs",12,8),("E_head_waist",15,13))):
        # n is number of independent knobs excluding height.
        low=np.r_[np.full(2,.15),np.full(n-2,-1.)];high=np.r_[np.full(2,.85),np.full(n-2,1.)]
        def pad(q):return np.pad(np.atleast_2d(q),((0,0),(0,len(KNOBS)-1-n)))
        def values(q):return fullvalues(pad(q))
        anchor=best[1:n+1].copy()
        def fun(q):
            a=values(q)[0];e=(a-target)/tol
            return np.r_[e[:fit_count],.04*(q-anchor)]
        def jac(q):
            step=np.where(q+.004<=high,.004,-.004)
            pts=np.tile(q,(n,1));pts[np.arange(n),np.arange(n)]+=step
            vals=values(np.vstack((q,pts)))
            D=((vals[1:]-vals[0])/tol/step[:,None])[:,:fit_count].T
            return np.vstack((D,.04*np.eye(n)))
        res=least_squares(fun,anchor,jac=jac,bounds=(low,high),max_nfev=22,ftol=1e-4,xtol=1e-4,gtol=1e-4)
        x,o=lift(pad(res.x));actual=read(o,0);e=(actual-target)/tol
        routes[key]=dict(parameters=x[0].tolist(),actual_m=actual.tolist(),residual_mm=((actual-target)*1000).tolist(),
                         max_fit_error=float(np.max(np.abs(e[:fit_count]))),fit_count=fit_count,success_within_tolerance=bool(np.max(np.abs(e[:fit_count]))<=1),
                         status=int(res.status),message=res.message,optimality=float(res.optimality),active_mask=res.active_mask.tolist(),nfev=res.nfev)
        print(key,routes[key],flush=True);best=x[0]
        meshes[key]=o["rest_vertices"][0].numpy()
        # Write partial evidence immediately; no false success if interrupted.
        (a.out/"wholebody.json").write_text(json.dumps(dict(schema="anny-wholebody/v1",parameters=KNOBS,names=NAMES+HEAD_NAMES+SURFACE_NAMES,
                    target_m=target.tolist(),tolerance_m=tol.tolist(),baseline_m=base.tolist(),sweep=sweep,routes=routes,
                    reference_source=str(r["meta"]),reference_npz_sha256=hashlib.sha256(a.reference.read_bytes()).hexdigest(),
                    scope="upstream native controls, proxy dimensions, no aesthetic or collision assurance"),indent=2)+"\n")
        np.savez_compressed(a.out/"wholebody-meshes.npz",faces=f,reference_v=r["v"],reference_f=r["f"],baseline=b["rest_vertices"][0].numpy(),**meshes)
    # Freeze selected E and D actual output for independent LBS geometry and Blender parity.
    quality={};fixed_faces={};fixed_quality={}
    for key in ("D_limbs","E_head_waist"):
        x=np.array(routes[key]["parameters"]);o=forward(x);v=o["rest_vertices"][0].numpy()
        rest=o["rest_bone_poses"][0].numpy();parent=np.asarray(m.bone_parents,dtype=int)
        poses=[rest.copy()];labs=["rest"];centers=[]
        ankle=rest[names.index("foot.L"),:3,3]
        toe_y=np.mean([rest[i,1,3] for i,n in enumerate(names) if n.startswith("toe") and n.endswith(".L")])
        anterior=np.sign(toe_y-ankle[1])
        if not anterior:raise ValueError("anterior ambiguous")
        for name,angle,world in (("lowerarm01.L",90,False),("lowerleg01.L",float(-anterior*90),True),("upperarm01.L",-60,False)):
            i=names.index(name);h=rest[i,:3,3];q=rest[i,:3,:3]
            R=Rotation.from_rotvec([np.deg2rad(angle),0,0]).as_matrix();rot=R if world else q@R@q.T
            if world and anterior*((rot@(ankle-h)+h)[1]-ankle[1])>=0:raise ValueError("knee direction wrong")
            tf=np.eye(4);tf[:3,:3]=rot;tf[:3,3]=h-rot@h
            pp=rest.copy();ids=descendants(i,parent);pp[ids]=tf@rest[ids];poses.append(pp);labs.append(f"{name}_{angle:g}_"+("worldX_posterior" if world else "localX"));centers.append(h)
        kw={k:torch.tensor([float(z)],dtype=torch.float32) for k,z in (dict(zip(GLOBAL,x[:3]))|{k:v for k,v in FIXED.items() if k not in GLOBAL}).items()}
        local={k:torch.tensor(z.copy(),dtype=torch.float32) for k,z in expand_local(x).items()}
        with torch.no_grad():
            ev=m(pose_parameters=torch.tensor(np.asarray(poses),dtype=torch.float32),phenotype_kwargs=kw,local_changes_kwargs=local,pose_parameterization="world")
        pv=ev["vertices"].numpy();quality[key]={l:joint_stretch(v,points,f,h) for l,points,h in zip(labs[1:],pv[1:],centers)}
        # Fixed D rest face IDs for D/E attribution, plus individual
        # new-joint neighborhoods above for final quality evaluation.
        if key=="D_limbs":
            fixed_faces={l:f[np.linalg.norm(v[f].mean(1)-h,axis=1)<=.075] for l,h in zip(labs[1:],centers)}
        fixed_quality[key]={l:joint_stretch(v,points,fixed_faces[l],h,radius=np.inf)
                            for l,points,h in zip(labs[1:],pv[1:],centers)}
        if key=="E_head_waist":
            np.savez_compressed(a.out/"fit-bind.npz",faces=f,bone_labels=np.array(names),bone_parents=parent,
                vertex_bone_weights=m.vertex_bone_weights.numpy(),vertex_bone_indices=m.vertex_bone_indices.numpy(),
                fitted_rest_vertices=v,fitted_rest_bone_poses=rest,rest_bone_tails=o["rest_bone_tails"][0].numpy(),
                fitted_pose_bone_poses=ev["bone_poses"].numpy(),fitted_pose_vertices=pv,pose_labels=np.array(labs))
    report=json.loads((a.out/"wholebody.json").read_text());report["source_lbs_joint_stretches"]=quality;report["fixed_D_face_id_joint_stretches"]=fixed_quality
    (a.out/"wholebody.json").write_text(json.dumps(report,indent=2)+"\n")
if __name__=="__main__":main()
