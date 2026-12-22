"""Fit the frozen formal skirt to a local-only Anny source reference. Blender 4.3+."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

import bpy
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from fit_real_body import fit_body, torso_section
from real_body_clearance import BodyClearance, self_test
from fit_verify import capture, _seam_pairs, _loop, _phase, MAIN, WAIST


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def reference_object(vertices,faces):
    mesh=bpy.data.meshes.new("AnnyLocalReference")
    mesh.from_pydata(vertices.tolist(),[],faces.tolist()); mesh.update()
    obj=bpy.data.objects.new("AnnyLocalReference",mesh)
    bpy.context.scene.collection.objects.link(obj)
    mat=bpy.data.materials.new("Research neutral grey"); mat.diffuse_color=(.53,.56,.62,1)
    mesh.materials.append(mat)
    return obj


def geometry_contract(old,new,mode):
    a,b=new[MAIN],new[WAIST]; oa,ob=old[MAIN],old[WAIST]
    pair=_seam_pairs(oa,ob)
    gap=max(math.dist(a["vertices"][i],b["vertices"][j]) for i,j in pair.items())
    old_hem=np.asarray(_loop(oa,"bottom")); new_hem=np.asarray(_loop(a,"bottom"))
    translation=new_hem.mean(0)-old_hem.mean(0)
    invariant=all(new[x][k]==old[x][k] for x in (MAIN,WAIST)
                  for k in ("faces","material_faces","modifiers","crease","matrix"))
    thickness={x:all(abs(d-t)<2e-6 for d in new[x]["world_pair_separation_m"])
               for x,t in ((MAIN,.002),(WAIST,.004))}
    h=lambda o:np.asarray(_loop(o,"top"))[:,2].mean()-np.asarray(_loop(o,"bottom"))[:,2].mean()
    shape={"unchanged_topology_material_modifiers":invariant,
           "world_pair_thickness_preserved":all(thickness.values()),
           "hem_rigid_translation":bool(np.max(np.linalg.norm(new_hem-old_hem-translation,axis=1))<2e-6),
           "hem_16_peaks":_phase((new_hem-new_hem.mean(0)).tolist())==_phase((old_hem-old_hem.mean(0)).tolist()) and _phase((new_hem-new_hem.mean(0)).tolist()).count(1)==16,
           "length_preserved":bool(abs(h(a)-h(oa))<2e-6),
           "waist_height_preserved":bool(abs(h(b)-h(ob))<2e-6),
           "interface_preserved":gap<2e-6}
    return {"checks":shape,"pass":all(shape.values()),"seam_gap_mm":gap*1000,
            "baseline_native_hem_span_m":np.ptp(old_hem[:,:2],axis=0).tolist(),
            "current_native_hem_span_m":np.ptp(new_hem[:,:2],axis=0).tolist(),
            "world_layer_m":{x:new[x]["world_pair_separation_m"] for x in (MAIN,WAIST)}}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reference",type=Path,required=True)
    p.add_argument("--baseline",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--ease-mm",type=float,default=10.)
    args=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    args.reference=args.reference.resolve(strict=True); args.baseline=args.baseline.resolve(strict=True)
    if args.out.exists():
        p.error("new output directory required")
    summary=json.loads((args.reference.parent/"report.json").read_text())
    ref_hash=sha(args.reference); base_hash=sha(args.baseline)
    if summary.get("reference_sha256")!=ref_hash:
        p.error("reference hash mismatch")
    baseline_receipt=json.loads((args.baseline.parent/"replay.json").read_text())
    root=HERE.parents[2]
    inputs={name:root/"engine"/name for name in ("scene.py","mesh_ops.py","snapshot_rows.py","export.py")}
    inputs["skirt.json"]=HERE.parent/"skirt.json"
    if (baseline_receipt.get("course")!="skirt" or baseline_receipt.get("steps")!=85
            or baseline_receipt.get("blender")!=bpy.app.version_string
            or baseline_receipt.get("inputs_sha256")!={n:sha(q) for n,q in inputs.items()}):
        p.error("baseline replay source receipt mismatch")
    args.out.mkdir(parents=True)
    data=np.load(args.reference,allow_pickle=False)
    faces=data["faces"]
    names=data["bone_labels"].tolist()
    poses=data["pose_labels"].tolist()
    report={"schema":1,"blender":bpy.app.version_string,"baseline_sha256":base_hash,
            "reference_sha256":ref_hash,"baseline_receipt":baseline_receipt,
            "waist_rule":"reference spine04 head height; no scale; +Y front; radial seam ease only",
            "clearance_controls":self_test(),"variants":{}}
    for shape in ("neutral","weight_med"):
        rest=data[f"{shape}_rest_vertices"]; heads=data[f"{shape}_rest_bone_heads"]
        # Fixed source landmark, not selected from the observed penetration result.
        waist=float(heads[names.index("spine04"),2])+.000123
        leg=float(heads[names.index("lowerleg01.L"),2])
        data_poses=data[f"{shape}_pose_vertices"]
        row={"waist_z_m":waist,"leg_z_m":leg,"cases":{}}
        oracle={name:BodyClearance(v,faces.tolist(),waist_z=waist,leg_z=leg)
                for name,v in zip(poses,data_poses) if name=="standing"}
        # Pose components remain the same topology, but pelvis alignment is
        # unchanged. Reuse verified component identity via original anchor
        # check on each posed frame; select a knee band that includes both legs.
        row["body_components"]=oracle["standing"].summary
        # frozen source still, baseline/leak/fitted against exactly same body
        for mode in ("static","leak","fit","envelope"):
            bpy.ops.wm.open_mainfile(filepath=str(args.baseline))
            old=capture()
            body=reference_object(rest,faces)
            result=fit_body(body,waist,ease=args.ease_mm/1000.,mode=mode)
            new=capture()
            geom=geometry_contract(old,new,mode)
            result["invariants"]=geom
            result["standing"]=oracle["standing"].measure_skirt()
            row["cases"][mode]=result
            print(shape,mode,geom["pass"],result["standing"],flush=True)
            if mode in {"fit","envelope"}:
                result["waist_slices"]=[torso_section(body,waist+dz,0.)[2] for dz in (-.02,.02)]
                # Pose body changes; garment is intentionally frozen. This is
                # a transfer stress test, *not* an animation or rig verdict.
                result["posed_body_against_static_garment"]={}
                for i,name in enumerate(poses):
                    if name=="standing":continue
                    # Raised knee changes its height; both thighs still cross
                    # a hip-adjacent band. Use a declared anatomical relative slice.
                    body_pose=BodyClearance(data_poses[i],faces.tolist(),waist_z=waist,
                                          leg_z=waist-.20)
                    result["posed_body_against_static_garment"][name]=body_pose.measure_skirt()
                    print(shape,name,result["posed_body_against_static_garment"][name],flush=True)
                # Save only the editable garment; source reference not redistributed.
                source_mesh=body.data
                source_mat=source_mesh.materials[0]
                bpy.data.objects.remove(body,do_unlink=True)
                bpy.data.meshes.remove(source_mesh)
                if source_mat.users==0:
                    bpy.data.materials.remove(source_mat)
                bpy.ops.wm.save_as_mainfile(filepath=str(args.out/f"{shape}-{mode}-garment.blend"))
                bpy.ops.wm.open_mainfile(filepath=str(args.out/f"{shape}-{mode}-garment.blend"))
                result["reopen_invariants"]=geometry_contract(old,capture(),mode)
                if any(name.startswith("AnnyLocalReference") for name in (*bpy.data.objects.keys(),*bpy.data.meshes.keys())):
                    raise RuntimeError("source reference unexpectedly retained in garment output")
        report["variants"][shape]=row
    report["inputs_unchanged"]=sha(args.reference)==ref_hash and sha(args.baseline)==base_hash
    report["status"]="evidence-only: clearance and geometry reported independently"
    (args.out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    if not report["inputs_unchanged"] or any(not row["cases"]["fit"]["invariants"]["pass"]
       or not row["cases"]["fit"]["reopen_invariants"]["pass"]
       or not row["cases"]["envelope"]["invariants"]["pass"]
       or not row["cases"]["envelope"]["reopen_invariants"]["pass"]
       or row["cases"]["leak"]["invariants"]["checks"]["interface_preserved"]
       for row in report["variants"].values()):
        raise RuntimeError("geometry controls rejected; inspect report")


if __name__=="__main__":
    main()
