"""M3: measure real upstream local changes, fit and freeze native LBS oracle."""
import argparse
import json
from pathlib import Path
import numpy as np
from run_anthropometry_probe import adapter, body_record
from probe_anny_reference import descendants

LABELS = ["measure-waist-circ-incr", "measure-shoulder-dist-incr",
          "measure-upperarm-length-incr", "measure-lowerarm-length-incr"]
METRICS = ["native_waist_path", "shoulder_joint_span", "upperarm_joint_length",
           "forearm_joint_length", "height"]
FIXED = dict(gender=.65, age=.6, muscle=.5, height=.5, weight=.5, proportions=.5)

def metrics(j, waist, height):
    def span(a,b):
        return np.linalg.norm(j[a]-j[b])
    def limb(a,b):
        return sum(span(s+"_"+a,s+"_"+b) for s in ("L","R"))/2
    return np.array([waist,span("L_shoulder","R_shoulder"),limb("shoulder","elbow"),
                     limb("elbow","wrist"),height])

def main():
    import anny, torch
    from scipy.optimize import least_squares
    from scipy.spatial.transform import Rotation
    from importlib.metadata import version
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    if version("anny")!="0.6.2":
        raise ValueError("M3 evidence requires Anny 0.6.2")
    torch.set_num_threads(4)
    model=anny.Anny(topology="anny",rig="makehuman",skinning_method="lbs",
                    local_changes=LABELS.copy()).to(dtype=torch.float32)
    if set(model.local_change_labels)!=set(LABELS):
        raise ValueError("native local controls missing or unexpected")
    print("Native labels:",model.local_change_labels,flush=True)
    tape=anny.anthropometry.Anthropometry(model)
    names=model.bone_labels;f=model.faces.numpy()
    kw={k:torch.tensor([v],dtype=torch.float32) for k,v in FIXED.items()}
    def local(x):
        return {k:torch.tensor([float(v)],dtype=torch.float32) for k,v in zip(LABELS,x)}
    def forward(x):
        with torch.no_grad():
            o=model(phenotype_kwargs=kw,local_changes_kwargs=local(x))
            v=o["rest_vertices"]
            j=adapter(names,o["rest_bone_heads"][0].numpy(),o["rest_bone_tails"][0].numpy(),"anny")
            value=metrics(j,float(tape.waist_circumference(v)[0]),float(tape.height(v)[0]))
        return value,o,j
    base,bo,bj=forward(np.zeros(4))
    sweep=[]
    for i in range(4):
        for amount in (-1.,-.5,.5,1.):
            x=np.zeros(4);x[i]=amount
            val,_,_=forward(x)
            sweep.append(dict(control=LABELS[i],value=amount,metrics_m=val.tolist(),delta_mm=((val-base)*1000).tolist()))
    print("base",base,flush=True)
    for s in sweep:
        print(s["control"],s["value"],np.round(s["delta_mm"],2),flush=True)
    # Solve all five metrics with four bounded controls. Height is an objective,
    # not asserted invariant. Use an absolute finite-difference step to avoid
    # ill-conditioned tiny perturbations at zero.
    def jac(x):
        lo=np.maximum(x-.002,-1);hi=np.minimum(x+.002,1)
        J=[]
        for i in range(4):
            l=x.copy();h=x.copy();l[i]=lo[i];h[i]=hi[i]
            J.append((forward(h)[0]-forward(l)[0])*1000/(hi[i]-lo[i]))
        return np.array(J).T
    reports=[];fits={}
    for amount in (.05,.10,.20):
        target=base.copy();target[:2]*=1-amount
        x0=np.zeros(4)
        res=least_squares(lambda x:(forward(x)[0]-target)*1000,x0,jac=jac,
                          bounds=(-np.ones(4),np.ones(4)),max_nfev=30)
        value,o,j=forward(res.x)
        rec=body_record((o["rest_vertices"][0].numpy(),f,j,"native Anny local fit"))
        row=dict(fraction=amount,target_m=target.tolist(),fit_m=value.tolist(),
                 residual_mm=((value-target)*1000).tolist(),controls=res.x.tolist(),
                 nfev=res.nfev,matched_within_1mm=bool(np.max(np.abs(value-target))<.001),
                 common_horizontal_waist_m=rec["waist_proxy"]["length_m"])
        print("fit",row,flush=True);reports.append(row);fits[amount]=(res.x,o,j)
    # Independent mixed target: shorter waist and shoulders, longer upper
    # arm, shorter forearm. This is a measurement request, not recovery
    # from a known parameter vector.
    target=base*np.array([.95,.95,1.07,.95,1.])
    mixed=least_squares(lambda x:(forward(x)[0]-target)*1000,np.zeros(4),jac=jac,
                        bounds=(-np.ones(4),np.ones(4)),max_nfev=30)
    value,o,j=forward(mixed.x)
    mixed_report=dict(target_m=target.tolist(),fit_m=value.tolist(),
                      residual_mm=((value-target)*1000).tolist(),controls=mixed.x.tolist(),
                      nfev=mixed.nfev,matched_within_1mm=bool(np.max(np.abs(value-target))<.001))
    print("mixed",mixed_report,flush=True)
    # Freeze the independent reachable result for Blender.
    x=mixed.x
    rest=o["rest_bone_poses"][0].numpy();parent=np.asarray(model.bone_parents,dtype=int)
    poses=[rest.copy()]
    for name,angle in (("lowerarm01.L",35),("lowerleg01.L",40),("upperarm01.L",-60)):
        i=names.index(name);q=rest[i,:3,:3]
        rot=q@Rotation.from_rotvec([np.deg2rad(angle),0,0]).as_matrix()@q.T
        h=rest[i,:3,3];transform=np.eye(4);transform[:3,:3]=rot;transform[:3,3]=h-rot@h
        posed=rest.copy();ids=descendants(i,parent);posed[ids]=transform@rest[ids];poses.append(posed)
    with torch.no_grad():
        posed=model(pose_parameters=torch.tensor(np.asarray(poses),dtype=torch.float32),
                    phenotype_kwargs=kw,local_changes_kwargs=local(x),pose_parameterization="world")
    np.savez_compressed(a.out/"fit-bind.npz",faces=f,bone_labels=np.asarray(names),bone_parents=parent,
        vertex_bone_weights=model.vertex_bone_weights.numpy(),vertex_bone_indices=model.vertex_bone_indices.numpy(),
        fitted_rest_vertices=o["rest_vertices"][0].numpy(),fitted_rest_bone_poses=rest,
        rest_bone_tails=o["rest_bone_tails"][0].numpy(),
        fitted_pose_bone_poses=posed["bone_poses"].numpy(),fitted_pose_vertices=posed["vertices"].numpy(),
        pose_labels=np.array(["rest","left_elbow35_localX","left_knee40_localX","left_shoulder_minus60_localX"]))
    np.savez_compressed(a.out/"silhouettes.npz",faces=f,baseline=bo["rest_vertices"][0].numpy(),
                        fitted=o["rest_vertices"][0].numpy(),extreme=fits[.20][1]["rest_vertices"][0].numpy(),
                        baseline_joints=bo["rest_bone_heads"][0].numpy(),fitted_joints=o["rest_bone_heads"][0].numpy(),
                        extreme_joints=fits[.20][1]["rest_bone_heads"][0].numpy(), names=np.asarray(names))
    baseline_rec=body_record((bo["rest_vertices"][0].numpy(),f,bj,"native Anny baseline"))
    result=dict(schema="anny-local-fit/v1",version=version("anny"),fixed_phenotype=FIXED,
                control_names=LABELS,metrics=METRICS,baseline_m=base.tolist(),
                baseline_horizontal_waist_m=baseline_rec["waist_proxy"]["length_m"],
                sweep=sweep,central_jacobian_mm_per_unit=jac(np.zeros(4)).tolist(),fits=reports,mixed_fit=mixed_report,
                scope="native tape and joint proxies; no claim of anatomical accuracy or VRoid fit")
    (a.out/"local-fit.json").write_text(json.dumps(result,indent=2))
if __name__=="__main__":
    main()
