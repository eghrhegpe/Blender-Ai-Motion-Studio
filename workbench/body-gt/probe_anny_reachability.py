"""M4: bounded native parameter sweep and cross-family inverse measurement.

Uses M1's frozen VRoid measurements and identical horizontal waist proxy.
No global-optimality or production-quality claim.
"""
import argparse
import itertools
import json
from pathlib import Path
import numpy as np
from probe_anny_local_fit import LABELS, FIXED, metrics
from run_anthropometry_probe import adapter, body_record

GLOBAL = ("height","weight","proportions")
NAMES = ("skin_height_m","waist_proxy_m","shoulder_joint_span_m",
         "upperarm_joint_length_m","forearm_joint_length_m",
         "thigh_joint_length_m","shin_joint_length_m","hand_joint_to_tip_m")
TOL = np.array([10,5,5,5,5,5,5,5],dtype=float)/1000
# All eight dimensions are visible. Fit first five; remaining three held out.
FIT = slice(0,5)

def shared_metrics(record):
    d=record["measurements_m"]
    w=record["waist_proxy"]["length_m"]
    if w is None:
        raise ValueError("no validated common waist proxy")
    def mean(key):
        return (d["L_"+key]+d["R_"+key])/2
    return np.array([d["skin_height_m"],w,d["shoulder_joint_span_m"],
                     mean("upperarm_m"),mean("forearm_m"),mean("thigh_m"),
                     mean("shin_m"),mean("hand_joint_to_tip_m")])

def normalized_residual(actual,target,tolerance=TOL):
    a,t,s=map(np.asarray,(actual,target,tolerance))
    if a.shape!=t.shape or a.shape!=s.shape or not np.isfinite([a,t,s]).all() or np.any(s<=0):
        raise ValueError("expected equally shaped finite metrics and positive tolerances")
    return (a-t)/s

def local_grid():
    x=[np.zeros(4)]
    for k in range(4):
        for a in (-1.,-.5,.5,1.):
            v=np.zeros(4);v[k]=a;x.append(v)
    return np.array(x)

def main():
    import torch, anny
    from importlib.metadata import version
    from scipy.optimize import least_squares
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--reference",type=Path,default=Path(__file__).resolve().parents[2]/"docs/media/evidence/body-gt/body-anthropometry.json")
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    if version("anny")!="0.6.2":raise ValueError("requires Anny 0.6.2")
    torch.set_num_threads(4)
    m=anny.Anny(topology="anny",rig="makehuman",skinning_method="lbs",local_changes=LABELS.copy()).to(dtype=torch.float32)
    if set(m.local_change_labels)!=set(LABELS):raise ValueError("unexpected native labels")
    print("loaded",flush=True)
    names=m.bone_labels;f=m.faces.numpy();tape=anny.anthropometry.Anthropometry(m)
    ref=json.loads(a.reference.read_text())["models"]["vroid"]
    target=shared_metrics(ref)
    def batch(x):
        x=np.atleast_2d(x).astype(np.float32)
        kw={k:torch.full((len(x),),v,dtype=torch.float32) for k,v in FIXED.items() if k not in GLOBAL}
        kw.update({k:torch.from_numpy(x[:,i].copy()) for i,k in enumerate(GLOBAL)})
        local={k:torch.from_numpy(x[:,i+3].copy()) for i,k in enumerate(LABELS)}
        with torch.no_grad():
            o=m(phenotype_kwargs=kw,local_changes_kwargs=local)
            waist=tape.waist_circumference(o["rest_vertices"]).numpy()
            height=tape.height(o["rest_vertices"]).numpy()
        return o,waist,height
    def row(o,i):
        v=o["rest_vertices"][i].numpy()
        j=adapter(names,o["rest_bone_heads"][i].numpy(),o["rest_bone_tails"][i].numpy(),"anny")
        return v,j
    def common(x):
        o,_,_=batch(x)
        return np.array([shared_metrics(body_record((v,f,j,"Anny 0.6.2"))) for v,j in (row(o,i) for i in range(len(np.atleast_2d(x))))])
    grid=local_grid();sweep=[];starts=[]
    for g in itertools.product((.15,.5,.85),repeat=3):
        x=np.c_[np.tile(g,(len(grid),1)),grid]
        o,waist,height=batch(x)
        vals=[]
        for i in range(len(grid)):
            _,j=row(o,i);vals.append(metrics(j,float(waist[i]),float(height[i])))
        vals=np.array(vals)
        v,j=row(o,0);base=shared_metrics(body_record((v,f,j,"Anny 0.6.2")))
        delta=(vals-vals[0])*1000
        # columns: approximate centered derivative for each control
        J=np.array([(vals[4*k+3]-vals[4*k+2]) for k in range(4)]).T*1000
        S=np.linalg.svd(J[:4],compute_uv=False)
        rec=dict(phenotype=dict(zip(GLOBAL,g)),baseline_native_m=vals[0].tolist(),
                 common_baseline_m=base.tolist(),native_deltas_mm=delta.tolist(),
                 jacobian_condition_mm=float(S[0]/S[-1]) if S[-1]>1e-8 else None,
                 max_off_diagonal_mm=float(np.max(np.abs(J[:4]-np.diag(np.diag(J[:4]))))),
                 held_height_max_delta_mm=float(np.max(np.abs(delta[:,-1]))))
        sweep.append(rec)
        starts.append((np.linalg.norm(normalized_residual(base,target)[FIT]),np.array(g),base))
    print("459 native samples complete",flush=True)
    # A and B share the same common proxy, target and tolerances. Start at
    # neutral phenotype and at the best baseline grid point (not target-derived
    # local parameters). No optimization occurs in the native tape metric.
    starts.sort(key=lambda s:s[0])
    init=[np.array([.5,.5,.5]),starts[0][1]]
    if np.array_equal(init[0],init[1]):init[1]=starts[1][1]
    fits={};meshes={}
    for route,n in (("A_global",3),("B_global_local",7)):
        lb=np.r_[np.full(3,.15),np.full(n-3,-1.)]
        ub=np.r_[np.full(3,.85),np.full(n-3,1.)]
        def pad(x):
            return np.pad(np.atleast_2d(x),((0,0),(0,7-n)))
        def val(x):
            return common(pad(x))
        cache={}
        def get(x):
            key=np.asarray(x).tobytes()
            if key not in cache:cache[key]=val(x)[0]
            return cache[key]
        def fun(x):return normalized_residual(get(x),target)[FIT]
        def jac(x):
            step=np.where(x+.004<=ub,.004,-.004)
            xp=np.tile(x,(n,1));xp[np.arange(n),np.arange(n)]+=step
            base=get(x)
            return ((val(xp)-base)/TOL/step[:,None])[:,FIT].T
        rows=[]
        for g in init:
            x0=np.r_[g,np.zeros(n-3)]
            res=least_squares(fun,x0,jac=jac,bounds=(lb,ub),max_nfev=20,ftol=1e-4,xtol=1e-4,gtol=1e-4)
            actual=get(res.x);err=normalized_residual(actual,target)
            rec=dict(initial_parameters=x0.tolist(),parameters=res.x.tolist(),actual_m=actual.tolist(),
                     residual_mm=((actual-target)*1000).tolist(),error_normalized=err.tolist(),
                     max_fit_error=float(np.max(np.abs(err[FIT]))),fit_rms=float(np.sqrt(np.mean(err[FIT]**2))),
                     fits_all_requested_dimensions=bool(np.max(np.abs(err[FIT]))<=1),
                     held_out_max_error=float(np.max(np.abs(err[5:]))),
                     status=int(res.status),message=res.message,optimality=float(res.optimality),
                     active_mask=res.active_mask.tolist(),nfev=res.nfev,njev=res.njev)
            rows.append(rec);print(route,rec,flush=True)
        # Select by objective used by solver, not post hoc by convenient metric.
        winner=min(rows,key=lambda r:r["fit_rms"])
        fits[route]={"starts":rows,"selected":rows.index(winner)}
        o,_,_=batch(pad(np.array(winner["parameters"])))
        v,j=row(o,0);meshes[route]=v
        if route=="B_global_local":
            np.savez_compressed(a.out/"selected-native.npz",vertices=v,faces=f,
                                heads=o["rest_bone_heads"][0].numpy(),tails=o["rest_bone_tails"][0].numpy(),
                                bone_labels=np.array(names))
    o,_,_=batch(np.r_[np.full(3,.5),np.zeros(4)])
    np.savez_compressed(a.out/"silhouettes.npz",faces=f,baseline=row(o,0)[0],**meshes)
    report=dict(schema="anny-reachability/v1",version=version("anny"),reference=ref["source"],
                reference_file_sha256=__import__("hashlib").sha256(a.reference.read_bytes()).hexdigest(),
                parameters=list(GLOBAL)+LABELS,fixed_phenotype={k:v for k,v in FIXED.items() if k not in GLOBAL},
                metric_names=NAMES,target_m=target.tolist(),tolerance_m=TOL.tolist(),fit_metrics=list(NAMES[:5]),
                held_out=list(NAMES[5:]),sample_local_controls=grid.tolist(),sample_count=len(sweep)*len(grid),
                native_sweep_metrics=["native_waist_path","shoulder_joint_span","upperarm","forearm","native_height"],
                sweep=sweep,fits=fits,
                scope="finite native parameter sample and two-start constrained least-squares; not global impossibility or shape quality")
    (a.out/"reachability.json").write_text(json.dumps(report,indent=2)+"\n")

if __name__=="__main__":
    main()
