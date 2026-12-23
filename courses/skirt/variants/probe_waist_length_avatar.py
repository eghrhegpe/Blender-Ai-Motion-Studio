"""Native separate body-waist and authored skirt-length controls.

Uses absolute fit_body endpoints, then tests shape-key interpolation against
fresh refits. Local experimental source only; the full reference is not shared.
"""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import sys

import bpy
import numpy as np
from mathutils import Vector

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parents[2]/"workbench/body-gt")]
from blender_anny_binding import build, pose, sha
from fit_geometry import _points, _rings, _write_world_points
from fit_real_body import fit_body, torso_section
from probe_repeat_fit import cages,restore,identity
from fit_verify import capture as fit_capture,_seam_pairs
from stride_quality import capture, MAIN, WAIST
from fold_transport import cage_grid, ring_detail_errors
from probe_calf_avatar import linked_key
from probe_real_body_oracle import native_snapshot,native_oracle
from run_real_skirt_drive import render
from waist_edit_geometry import waist_shape,skirt_length

W="waist_extent"
L="skirt_length"


def local(obj,world):
    inverse=obj.matrix_world.inverted()
    return np.asarray([tuple(inverse@Vector(p)) for p in world])


def evaluated_cages():
    result=capture()
    return result,{name:np.asarray(result["parts"][name]["points"]) for name in (MAIN,WAIST)}


def evaluate(a,ref,body,rig,waist,grid,seam,baseline,refs):
    faces=[tuple(f) for f in ref["faces"]]
    rows=[];observed={}
    for w,l in ((0,0),(1,1),(.5,.5),(1,0),(0,1),(.5,1),(0,0)):
        rig[W]=float(w);rig[L]=float(l);rig.update_tag();bpy.context.view_layer.update()
        q,pts=evaluated_cages()
        b,bt=native_snapshot(body,faces)
        _,oracle,_=native_oracle(b,faces,bt,waist_z=waist,leg_z=waist-.2)
        err={name:float(np.linalg.norm(pts[name]-refs[w,l][name],axis=1).max()*1000)
             for name in (MAIN,WAIST)}
        gap=max(np.linalg.norm(pts[MAIN][i]-pts[WAIST][j]) for i,j in seam.items())*1000
        m=oracle.measure_skirt()
        part=q["parts"][MAIN]; old=baseline["parts"][MAIN]
        length=(pts[MAIN][old["top"],2].mean()-pts[MAIN][old["bottom"],2].mean())*1000
        original=refs[0,0][MAIN]
        target_length=(original[old["top"],2].mean()-original[old["bottom"],2].mean())*1000+15*l
        hem=np.ptp(pts[MAIN][old["bottom"]],axis=0)[:2]*1000
        details=ring_detail_errors(refs[0,l][MAIN],pts[MAIN],grid)
        stable=all(q["parts"][name][field]==baseline["parts"][name][field]
                   for name in (MAIN,WAIST) for field in ("faces","edges","material_faces","crease","fabrication","pairs"))
        stable=stable and q["material_props"]==baseline["material_props"]
        thick=all(abs(t-expected)<2e-6 for name,expected in ((MAIN,.002),(WAIST,.004))
                  for t in q["parts"][name]["world_layer_m"])
        if gap>.002 or abs(length-target_length)>.002 or not stable or not thick:
            raise ValueError(("design control regression",w,l,gap,length,target_length,stable,thick))
        repeat=None
        if (w,l) in observed:
            repeat=max(float(np.linalg.norm(pts[name]-observed[w,l][name],axis=1).max()*1000) for name in (MAIN,WAIST))
            if repeat>.01:
                raise ValueError("nonabsolute control drift")
        observed[w,l]=pts
        rows.append({"waist":w,"length":l,"seam_gap_mm":float(gap),"designed_length_mm":float(length),
                     "hem_span_mm":hem.tolist(),"refit_max_error_mm":err,"ring_detail_change_mm":details.tolist(),
                     "design_identity":stable,"layer_distance_preserved":thick,
                     "clearance":m,"repeat_drift_mm":repeat})
        print(w,l,err,gap,m[MAIN]["inside_vertices"],m[MAIN]["intersecting_triangles"],flush=True)
        if a.views and (w,l) in ((0,0),(1,1)) and repeat is None:
            render(a.out/f"waist-{w}-length-{l}.png",waist)
    # Explicitly disconnect only garment waist fitting; leave body control and
    # designer length independent. This is a static negative, not a solver.
    for name in (MAIN,WAIST):
        key=bpy.data.objects[name].data.shape_keys.key_blocks["Waist fit"]
        key.driver_remove("value");key.value=0.
    rig[W]=1.;rig[L]=0.;rig.update_tag();bpy.context.view_layer.update()
    b,bt=native_snapshot(body,faces)
    _,oracle,_=native_oracle(b,faces,bt,waist_z=waist,leg_z=waist-.2)
    negative=oracle.measure_skirt()
    _,pts=evaluated_cages()
    negative["skirt_max_error_mm"]=float(np.linalg.norm(pts[MAIN]-refs[1,0][MAIN],axis=1).max()*1000)
    if negative["skirt_max_error_mm"]<1:
        raise ValueError("disconnect did not change actual garment")
    return rows,negative


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("reference","baseline","out"):
        p.add_argument("--"+name,type=Path,required=True)
    p.add_argument("--views",action="store_true")
    p.add_argument("--fit-policy",choices=("fit","envelope"),default="fit")
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    ref_sha,base_sha=sha(a.reference),sha(a.baseline)
    if json.loads((a.reference.parent/"report.json").read_text())["reference_sha256"]!=ref_sha:
        p.error("reference receipt mismatch")
    receipt=json.loads((a.baseline.parent/"replay.json").read_text())
    from engine.native_replay import expected_input_hashes
    expected=expected_input_hashes(HERE.parent/"skirt.json")
    if receipt.get("course")!="skirt" or receipt.get("blender")!=bpy.app.version_string or receipt.get("inputs_sha256")!=expected:
        p.error("replay receipt mismatch")
    a.out.mkdir(parents=True,exist_ok=False)
    bpy.ops.wm.open_mainfile(filepath=str(a.baseline.resolve()))
    authored=cages();obj=bpy.data.objects[MAIN]
    hem,top=_rings(obj,_points(obj))
    with np.load(a.reference,allow_pickle=False) as ref:
        body,rig,_=build(ref,"neutral")
        names=ref["bone_labels"].tolist();parents=ref["bone_parents"].tolist()
        rest=ref["neutral_rest_bone_poses"]
        waist=float(ref["neutral_rest_bone_heads"][names.index("spine04"),2])+.000123
        _,center,_=torso_section(body,waist,0.)
        source_body=np.asarray([tuple(p) for p in _points(body)])
        bodies={w:waist_shape(source_body,center,waist,w) for w in (0,.5,1)}
        refs={}
        for w in (0,.5,1):
            _write_world_points(body,[Vector(p) for p in bodies[w]])
            for l in (0,.5,1):
                design={name:p.copy() for name,p in authored.items()}
                design[MAIN]=skirt_length(design[MAIN],top["vertex_list"],hem["vertex_list"],l)
                restore(design);fit_body(body,waist,mode=a.fit_policy)
                refs[w,l]=cages()
        _write_world_points(body,[Vector(p) for p in bodies[0]])
        restore(refs[0,0])
        pose(rig,names,parents,rest,ref["neutral_pose_bone_poses"][0])
        fit=fit_capture();seam=_seam_pairs(fit[MAIN],fit[WAIST])
        baseline=capture()
        part=baseline["parts"][MAIN]
        grid=cage_grid(part["edges"],part["top"],len(part["points"]))
        for prop,label in ((W,"Waist extent 0..8% at anchor"),(L,"Author skirt length 0..15 mm")):
            rig[prop]=0.
            rig.id_properties_ui(prop).update(min=0.,max=1.,description=label)
        linked_key(body,rig,local(body,bodies[1]),control=W,label="Waist shape")
        for name in (MAIN,WAIST):
            ob=bpy.data.objects[name]
            linked_key(ob,rig,local(ob,refs[1,0][name]),control=W,label="Waist fit")
        linked_key(obj,rig,local(obj,refs[0,1][MAIN]),control=L,label="Author skirt length")
        # Save a non-default state, test controls after reopen independently.
        rig[W]=.5;rig[L]=1.;rig.update_tag();bpy.context.view_layer.update()
        _,pre=evaluated_cages()
        with TemporaryDirectory(prefix="waist-native-") as temp:
            blend=Path(temp)/"private-waist.blend"
            bpy.ops.wm.save_as_mainfile(filepath=str(blend))
            bpy.ops.wm.open_mainfile(filepath=str(blend))
            body=bpy.data.objects["AnnyBody"];rig=bpy.data.objects["AnnyArmature"]
            _,post=evaluated_cages()
            reopen=max(float(np.linalg.norm(pre[name]-post[name],axis=1).max()*1000) for name in (MAIN,WAIST))
            if reopen>.01 or rig[W]!=.5 or rig[L]!=1.:
                raise ValueError("native design state did not persist")
            rows,negative=evaluate(a,ref,body,rig,waist,grid,seam,baseline,refs)
    if (ref_sha,base_sha)!=(sha(a.reference),sha(a.baseline)):
        raise ValueError("frozen files changed")
    (a.out/"report.json").write_text(json.dumps({"blender":bpy.app.version_string,
        "reference_sha256":ref_sha,"baseline_sha256":base_sha,"scope":"rest waist extent and independent author skirt length; no new pose solver",
        "fit_policy":a.fit_policy,"saved_edit_error_mm":reopen,"rows":rows,"disconnected_waist_fit":negative},indent=2,allow_nan=False)+"\n")


if __name__=="__main__":
    main()
