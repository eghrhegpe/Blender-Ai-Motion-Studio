"""Validate fitted Anny rest matrix and two posed meshes in native Blender."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import bpy
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parent))
from blender_anny_binding import build,pose,measured

def main():
    p=argparse.ArgumentParser();p.add_argument("--input",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    a.out.mkdir(parents=True,exist_ok=False)
    data=np.load(a.input,allow_pickle=False)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    body,rig,err=build(data,"fitted",matrix_tolerance=5e-5)
    names=data["bone_labels"].tolist();parent=data["bone_parents"].tolist()
    rest=data["fitted_rest_bone_poses"];tails=data["rest_bone_tails"]
    # Replace the reference helper's arbitrary display lengths with source
    # lengths, while retaining its validated local axis and bone matrix.
    bpy.context.view_layer.objects.active=rig;bpy.ops.object.mode_set(mode="EDIT")
    lengths=np.linalg.norm(tails-rest[:,:3,3],axis=1)
    for n,length in zip(names,lengths):
        if length>1e-5:rig.data.edit_bones[n].length=float(length)
    bpy.ops.object.mode_set(mode="OBJECT")
    err2=max(float(np.max(np.abs(np.array(rig.data.bones[n].matrix_local)-m))) for n,m in zip(names,rest))
    assert err2<5e-5
    rows={}
    labels=data["pose_labels"].tolist() if "pose_labels" in data else ["rest","left_elbow35_localX","left_knee40_localX"]
    assert labels[0]=="rest" and len(set(labels))==len(labels)
    for key,target,expected in zip(labels,data["fitted_pose_bone_poses"],data["fitted_pose_vertices"],strict=True):
        matrix_error=pose(rig,names,parent,rest,target);row=measured(body,expected);row["bone_matrix_max_abs_error"]=matrix_error
        row["source_pose_displacement_max_m"]=float(np.linalg.norm(expected-data["fitted_rest_vertices"],axis=1).max())
        if key!="rest":assert row["source_pose_displacement_max_m"]>.02
        assert row["max_m"]<1e-5 and matrix_error<5e-5,row
        rows[key]=row
    # Save genuinely posed fit; reopen and verify against the same source.
    target=data["fitted_pose_bone_poses"][-1];expected=data["fitted_pose_vertices"][-1]
    file=a.out/"Anny-measurement-fit.blend";bpy.ops.wm.save_as_mainfile(filepath=str(file),compress=True)
    bpy.ops.wm.open_mainfile(filepath=str(file))
    body=bpy.data.objects["AnnyBody"];rig=bpy.data.objects["AnnyArmature"]
    reopened=measured(body,expected);assert reopened["max_m"]<1e-5,reopened
    report={"blender":bpy.app.version_string,"rest_matrix_max":err2,"bones":len(names),
        "rows":rows,"reopened":reopened,"blend_sha256":hashlib.sha256(file.read_bytes()).hexdigest(),
        "scope":"source LBS parity, not anatomical or production deformation quality"}
    (a.out/"binding.json").write_text(json.dumps(report,indent=2))
    print(report)
if __name__=="__main__":main()
