"""Compare local-frame fold restoration against a frozen real cloth teacher."""
import argparse
import json
from pathlib import Path
import sys
import bpy
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE), str(HERE.parents[2]/"workbench/body-gt")]
from fold_transport import cage_grid, restore, sector_masks, local_detail_error
from run_real_skirt_drive import setup, render, sha
from blender_anny_binding import pose, measured
from real_body_clearance import BodyClearance
from stride_quality import capture, measure, MAIN
from fit_geometry import _write_world_points
from mathutils import Vector


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reference",type=Path,required=True)
    p.add_argument("--baseline",type=Path,required=True)
    p.add_argument("--teacher-dir",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--views",action="store_true")
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    a.reference=a.reference.resolve(strict=True)
    a.baseline=a.baseline.resolve(strict=True)
    ref_sha=sha(a.reference); baseline_sha=sha(a.baseline)
    if json.loads((a.reference.parent/"report.json").read_text())["reference_sha256"]!=ref_sha:
        p.error("reference receipt mismatch")
    receipt=json.loads((a.baseline.parent/"replay.json").read_text())
    sources={name:HERE.parents[2]/"engine"/name for name in ("scene.py","mesh_ops.py","snapshot_rows.py","export.py")}
    sources["skirt.json"]=HERE.parent/"skirt.json"
    if receipt.get("course")!="skirt" or receipt.get("blender")!=bpy.app.version_string or receipt.get("inputs_sha256")!={k:sha(v) for k,v in sources.items()}:
        p.error("baseline replay receipt mismatch")
    a.out.mkdir(parents=True,exist_ok=False)
    report={"schema":1,"reference_sha256":ref_sha,"baseline_sha256":baseline_sha,
            "blender":bpy.app.version_string,"cases":{}}
    with np.load(a.reference,allow_pickle=False) as data:
        names=data["bone_labels"].tolist(); parents=data["bone_parents"].tolist()
        labels=data["pose_labels"].tolist()
        for shape in ("neutral","weight_med"):
            body,rig,waist,_=setup(a,data,shape)
            garment=bpy.context.scene.objects[MAIN]
            base=capture()
            part=base["parts"][MAIN]
            rest=np.asarray(part["points"])
            grid=cage_grid(part["edges"],part["top"],len(rest))
            path=a.teacher_dir/f"cloth-teacher-{shape}.npz"
            teacher_sha=sha(path)
            with np.load(path,allow_pickle=False) as teacher:
                if not np.allclose(rest,teacher["rest"],atol=2e-6,rtol=0) or not np.array_equal(teacher["frames"],np.arange(1,69)):
                    raise ValueError("teacher cage/trajectory mismatch")
                moving=teacher["moving"].copy(); standing=teacher["standing"].copy()
                if moving.shape!=(68,*rest.shape) or standing.shape!=moving.shape or not all(np.isfinite(x).all() for x in (moving,standing)):
                    raise ValueError("teacher trajectory invalid")
            case=report["cases"][shape]={"teacher_sha256":teacher_sha,"frames":{}}
            r=data[f"{shape}_rest_bone_poses"]
            target=data[f"{shape}_pose_bone_poses"]
            goal=data[f"{shape}_pose_vertices"]
            for f in (14,32,38,68):
                label="standing" if f in (14,68) else ("left50" if shape=="neutral" else "right50")
                i=labels.index(label)
                err=pose(rig,names,parents,r,target[i])
                if max(err,measured(body,goal[i])["max_m"])>1e-5:
                    raise ValueError("body pose mismatch")
                oracle=BodyClearance(goal[i],data["faces"].tolist(),waist_z=waist,leg_z=waist-.2)
                rows=case["frames"][str(f)]={}
                for amount in (0.,.5,1.):
                    points=restore(rest,moving[f-1],grid,amount)
                    s=restore(rest,standing[f-1],grid,amount)
                    _write_world_points(garment,[Vector(x) for x in points])
                    bpy.context.view_layer.update()
                    q=measure(base)
                    m=oracle.measure_skirt()[MAIN]
                    row={"clearance":m,"quality":q,"local_hem_detail_rmse_mm":local_detail_error(rest,points,grid),
                         "return_delta_max_mm":float(np.linalg.norm(points-s,axis=1).max()*1000)}
                    rows[str(amount)]=row
                    print(shape,f,amount,m["inside_vertices"],m["intersecting_triangles"],q["readings"]["hem_phase"],flush=True)
                    if a.views and shape=="weight_med" and f==32:
                        render(a.out/f"fold-{amount}.png",waist)
                # Only accept local detail restoration from a clean baseline.
                # Four predeclared half-strength edits; no adaptive parameter sweep.
                if f in (32,38) and rows["0.0"]["clearance"]["clear_on_measured_samples"]:
                    original=moving[f-1]
                    delta=restore(rest,original,grid)-original
                    current=original.copy()
                    score=local_detail_error(rest,current,grid)
                    steps=[]
                    for sector,mask in enumerate(sector_masks(grid)):
                        trial=current+.5*mask[:,None]*delta
                        _write_world_points(garment,[Vector(x) for x in trial])
                        bpy.context.view_layer.update()
                        m=oracle.measure_skirt()[MAIN]
                        q=measure(base)
                        error=local_detail_error(rest,trial,grid)
                        accepted=bool(m["clear_on_measured_samples"] and q["invariant_pass"] and error<score)
                        steps.append({"sector":sector,"accepted":accepted,"clearance":m,
                                      "local_hem_detail_rmse_mm":error})
                        if accepted:
                            current,score=trial,error
                    _write_world_points(garment,[Vector(x) for x in current])
                    bpy.context.view_layer.update()
                    m=oracle.measure_skirt()[MAIN]; q=measure(base)
                    rows["guarded"]={"clearance":m,"quality":q,"local_hem_detail_rmse_mm":score,"trials":steps}
                    print(shape,f,"guarded",m["inside_vertices"],m["intersecting_triangles"],score,
                          "accepted",sum(x["accepted"] for x in steps),flush=True)
                    if a.views and shape=="weight_med" and f==32:
                        render(a.out/"fold-guarded.png",waist)
            if sha(path)!=teacher_sha:
                raise ValueError("teacher changed")
            (a.out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    if ref_sha!=sha(a.reference) or baseline_sha!=sha(a.baseline):
        raise ValueError("source changed")

if __name__=="__main__":
    main()
