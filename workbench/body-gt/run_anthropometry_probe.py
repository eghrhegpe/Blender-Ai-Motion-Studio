"""Three actual rest bodies and a limited Anny inverse-measurement experiment."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from body_anthropometry import measure

def adapter(names,heads,tails,kind):
    h=dict(zip(names,heads));t=dict(zip(names,tails))
    if kind=="vroid":
        j={"pelvis":h["J_Bip_C_Hips"],"chest":h["J_Bip_C_UpperChest"]}
        for s in ("L","R"):
            for semantic,native in (("shoulder","UpperArm"),("elbow","LowerArm"),("wrist","Hand"),
                    ("middle_tip","Middle3_end"),("hip","UpperLeg"),("knee","LowerLeg"),("ankle","Foot")):
                j[s+"_"+semantic]=h[f"J_Bip_{s}_{native}"]
    else:
        j={"pelvis":h["spine05"],"chest":h["spine01"]}
        for s in ("L","R"):
            for semantic,native in (("shoulder","upperarm01"),("elbow","lowerarm01"),("wrist","wrist"),
                    ("hip","upperleg01"),("knee","lowerleg01"),("ankle","foot")):
                j[s+"_"+semantic]=h[f"{native}.{s}"]
            j[s+"_middle_tip"]=t[f"finger3-3.{s}"]
    return j

def frozen(path,kind):
    x=np.load(path)
    j=adapter(x["names"],x["j"],x["tails"],kind)
    return x["v"],x["f"],j,str(x["meta"])

def body_record(data):
    v,f,j,meta=data
    rec=measure(v,f,j)
    # Use the same coordinate frame and surfaces for every returned witness.
    rec.update(source=meta,vertices=len(v),triangles=len(f),ground_z_m=float(v[:,2].min()))
    return rec

def anny_fit(out, vroid):
    import anny,torch
    from scipy.optimize import least_squares
    from importlib.metadata import version
    torch.set_num_threads(4)
    model=anny.Anny(topology="anny",rig="makehuman",skinning_method="lbs").to(dtype=torch.float32)
    tape=anny.anthropometry.Anthropometry(model)
    names=model.bone_labels;f=model.faces.detach().numpy()
    keys=("height","weight","proportions")
    fixed={"gender":.65,"age":.6,"muscle":.5}
    def forward(x):
        kwargs={k:torch.tensor([float(p)],dtype=torch.float32) for k,p in (dict(zip(keys,x))|fixed).items()}
        with torch.no_grad():
            o=model(phenotype_kwargs=kwargs)
            v=o["rest_vertices"];h=o["rest_bone_heads"][0].numpy();t=o["rest_bone_tails"][0].numpy()
            j=adapter(names,h,t,"anny")
            def arm(s):return np.linalg.norm(j[s+"_shoulder"]-j[s+"_elbow"])+np.linalg.norm(j[s+"_elbow"]-j[s+"_wrist"])
            val=np.array([float(tape.height(v)[0]),float(tape.waist_circumference(v)[0]),arm("L")])
        return val,(v[0].numpy(),f,j,"Anny "+version("anny")+" native rest")
    hidden=np.array([.66,.64,.58])
    target,target_data=forward(hidden)
    initial,base=forward([.5,.5,.5])
    # Solver sees only target tape values, not hidden parameters/mesh.
    res=least_squares(lambda x:(forward(x)[0]-target)*1000,
                      [.5,.5,.5],bounds=([.15]*3,[.85]*3),diff_step=.002,max_nfev=35)
    fitted,fit=forward(res.x)
    b=body_record(base);b["upstream_perimeter_m"]=float(initial[1])
    target_rec=body_record(target_data);fit_rec=body_record(fit)
    np.savez(out/"anny.npz",v=base[0],f=f)
    np.savez(out/"anny-fit.npz",v=fit[0],f=f)
    # Cross-family fit: use the SAME section definition on both meshes, not
    # Anny's native waist ring against VRoid's horizontal proxy.
    def common(record):
        d=record["measurements_m"];w=record["waist_proxy"]["length_m"]
        if w is None:raise ValueError("no validated closed torso section")
        return np.array([d["skin_height_m"],w,d["L_arm_m"]])
    target_cross=common(vroid)
    def cross_forward(x):
        _,data=forward(x);record=body_record(data)
        return common(record),record,data
    cross_base=common(b)
    cross=least_squares(lambda x:(cross_forward(x)[0]-target_cross)*1000,
                       [.5,.5,.5],bounds=([.15]*3,[.85]*3),diff_step=.004,max_nfev=35)
    cross_fit,cross_record,cross_data=cross_forward(cross.x)
    np.savez(out/"anny-cross.npz",v=cross_data[0],f=f)
    # Freeze the same-family fitted shape for the existing native Blender
    # binding oracle, preserving the source pose matrices and skin weights.
    from probe_anny_reference import descendants
    from scipy.spatial.transform import Rotation
    params=dict(zip(keys,res.x))|fixed
    kw={k:torch.tensor([float(v)],dtype=torch.float32) for k,v in params.items()}
    with torch.no_grad():
        o=model(phenotype_kwargs=kw)
        rest=o["rest_bone_poses"][0].numpy()
        parent=np.asarray(model.bone_parents,dtype=int)
        poses=[rest.copy()]
        for name,angle in (("lowerarm01.L",35),("lowerleg01.L",40)):
            i=names.index(name)
            # Rotate the descendant subtree about its actual joint centre,
            # using the joint's local X axis transformed into world space.
            q=rest[i,:3,:3];rot=q@Rotation.from_rotvec([np.deg2rad(angle),0,0]).as_matrix()@q.T
            h=rest[i,:3,3]
            transform=np.eye(4);transform[:3,:3]=rot;transform[:3,3]=h-rot@h
            posed=rest.copy()
            ids=descendants(i,parent)
            posed[ids]=transform@rest[ids]
            poses.append(posed)
        posed=model(pose_parameters=torch.tensor(np.asarray(poses),dtype=torch.float32),
                    phenotype_kwargs=kw,pose_parameterization="world")
        np.savez_compressed(out/"fit-bind.npz",faces=f,bone_labels=np.asarray(names),bone_parents=parent,
            vertex_bone_weights=model.vertex_bone_weights.numpy(),vertex_bone_indices=model.vertex_bone_indices.numpy(),
            fitted_rest_vertices=o["rest_vertices"][0].numpy(),fitted_rest_bone_poses=rest,
            rest_bone_tails=o["rest_bone_tails"][0].numpy(),
            fitted_pose_bone_poses=posed["bone_poses"].numpy(),fitted_pose_vertices=posed["vertices"].numpy())
    cross_report={"objective_names":["height","common_waist_proxy","L_arm_joint_length"],
                  "target_m":target_cross.tolist(),"initial_m":cross_base.tolist(),"fit_m":cross_fit.tolist(),
                  "residual_mm":((cross_fit-target_cross)*1000).tolist(),
                  "fit_parameters":cross.x.tolist(),"nfev":cross.nfev,
                  "held_out_shoulder_span_target_m":vroid["measurements_m"]["shoulder_joint_span_m"],
                  "held_out_shoulder_span_fit_m":cross_record["measurements_m"]["shoulder_joint_span_m"],
                  "fitted":cross_record,"matched_within_1mm":bool(np.max(np.abs(cross_fit-target_cross))<.001)}
    return b,{"cross_family_vroid_target":cross_report,"version":version("anny"),"fixed_parameters":fixed,"parameter_names":keys,
        "hidden_values":hidden.tolist(),"fitted_parameters":res.x.tolist(),
        "objective_names":["height","native_waist_path","L_arm_joint_length"],
        "target_m":target.tolist(),"initial_m":initial.tolist(),"fitted_m":fitted.tolist(),
        "initial_residual_mm":((initial-target)*1000).tolist(),"fitted_residual_mm":((fitted-target)*1000).tolist(),
        "nfev":res.nfev,"success":bool(np.max(np.abs(fitted-target))<.001),
        "target":target_rec,"fitted":fit_rec,"same_topology":True,
        "vertex_rms_mm":float(np.sqrt(np.mean(np.sum((fit[0]-target_data[0])**2,axis=1)))*1000)}

def main():
    p=argparse.ArgumentParser();p.add_argument("--vroid",type=Path,required=True);p.add_argument("--mpfb",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    frames={kind:body_record(frozen(path,kind)) for kind,path in (("vroid",a.vroid),("mpfb",a.mpfb))}
    frames["anny"],fit=anny_fit(a.out,frames["vroid"])
    result={"schema":"body-anthropometry-probe/v1","scope":"rest skin and joint proxies, not clinical anthropometry","models":frames,"anny_measurement_fit":fit}
    (a.out/"body-anthropometry.json").write_text(json.dumps(result,indent=2,ensure_ascii=False))
    for k,m in frames.items(): print(k,{n:round(x*100,2) for n,x in m["measurements_m"].items()},m["waist_proxy"]["status"],m["waist_proxy"]["length_m"])
    print("Anny fit target / initial / fit",fit["target_m"],fit["initial_m"],fit["fitted_m"],"residual mm",fit["fitted_residual_mm"])
if __name__=="__main__":main()
