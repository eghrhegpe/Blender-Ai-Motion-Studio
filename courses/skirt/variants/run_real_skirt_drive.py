"""Compare real Anny fixed, native bone and editable pose correction routes."""
import argparse
import json
from pathlib import Path
import sys

import bpy
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parents[2]/"workbench/body-gt")]
from blender_anny_binding import build, pose, measured
from fit_real_body import fit_body
from real_body_clearance import BodyClearance, self_test
from real_body_rig import install, pelvis_ancestor
from stride_quality import capture, measure, MAIN, WAIST
from run_real_body_fit import sha
from mathutils import Vector


def native_cage_error(base,target,rest,names):
    transforms=target@np.linalg.inv(rest)
    now=capture()["parts"]
    worst=0.
    for name in (MAIN,WAIST):
        obj=bpy.data.objects[name]
        p=np.asarray(base["parts"][name]["points"])
        expected=[]
        for vertex,xyz in zip(obj.data.vertices,p,strict=True):
            q=np.array([*xyz,1.])
            ws=[(names.index(obj.vertex_groups[g.group].name),g.weight) for g in vertex.groups]
            if abs(sum(w for _,w in ws)-1)>1e-6:
                raise ValueError("garment weight sum")
            expected.append(sum(w*(transforms[i]@q)[:3] for i,w in ws))
        err=np.linalg.norm(np.asarray(expected)-np.asarray(now[name]["points"]),axis=1)
        worst=max(worst,float(err.max()))
    return worst


def setup(args,data,shape):
    bpy.ops.wm.open_mainfile(filepath=str(args.baseline))
    body,rig,err=build(data,shape)
    names=data["bone_labels"].tolist()
    heads=data[f"{shape}_rest_bone_heads"]
    waist=float(heads[names.index("spine04"),2])+.000123
    fit_body(body,waist)
    return body,rig,waist,err


def render(out,waist):
    sc=bpy.context.scene
    sc.render.engine="BLENDER_WORKBENCH"
    sh=sc.display.shading
    sh.light="STUDIO"; sh.color_type="MATERIAL"; sh.show_shadows=True
    sh.show_cavity=True; sh.cavity_type="BOTH"; sh.background_type="WORLD"
    sc.display.render_aa="8"
    sc.render.resolution_x=sc.render.resolution_y=450
    sc.render.resolution_percentage=100
    sc.render.image_settings.file_format="PNG"
    if not sc.world:
        sc.world=bpy.data.worlds.new("Evidence world")
    sc.world.color=(.09,.09,.09)
    camdata=bpy.data.cameras.new("DriveEvidence")
    cam=bpy.data.objects.new("DriveEvidence",camdata)
    sc.collection.objects.link(cam); sc.camera=cam
    camdata.type="ORTHO"; camdata.ortho_scale=.72
    target=Vector((0.,.04,waist-.23))
    cam.location=target+Vector((1.7,0,0))
    cam.rotation_euler=(target-cam.location).to_track_quat("-Z","Y").to_euler()
    sc.render.filepath=str(out.resolve())
    bpy.ops.render.render(write_still=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reference",type=Path,required=True)
    p.add_argument("--baseline",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--views",action="store_true")
    p.add_argument("--routes",nargs="+",default=["static","bone"],choices=["static","bone","corrective","cloth"])
    p.add_argument("--cloth-bending",type=float,default=.25,
                   help="Angular bending stiffness for the independent cloth experiment")
    p.add_argument("--cloth-teacher",action="store_true",
                   help="Save local garment-only world-space cages for all frames")
    p.add_argument("--cloth-no-negative",action="store_true",
                   help="Skip the already established no-collider negative control")
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    a.reference=a.reference.resolve(strict=True); a.baseline=a.baseline.resolve(strict=True)
    reference_sha=sha(a.reference)
    if json.loads((a.reference.parent/"report.json").read_text())["reference_sha256"]!=reference_sha:
        p.error("reference receipt mismatch")
    baseline_sha=sha(a.baseline)
    receipt=json.loads((a.baseline.parent/"replay.json").read_text())
    root=HERE.parents[2]
    sources={name:root/"engine"/name for name in ("scene.py","mesh_ops.py","snapshot_rows.py","export.py")}
    sources["skirt.json"]=HERE.parent/"skirt.json"
    if receipt.get("course")!="skirt" or receipt.get("blender")!=bpy.app.version_string or receipt.get("inputs_sha256")!={k:sha(v) for k,v in sources.items()}:
        p.error("baseline replay receipt mismatch")
    a.out.mkdir(parents=True,exist_ok=False)
    data=np.load(a.reference,allow_pickle=False)
    names=data["bone_labels"].tolist(); parents=data["bone_parents"].tolist()
    labels=data["pose_labels"].tolist()
    report={"schema":1,"reference_sha256":reference_sha,"baseline_sha256":baseline_sha,
            "blender":bpy.app.version_string,"clearance_controls":self_test(),"cases":{}}
    fields={}
    if "corrective" in a.routes:
        from real_body_corrective import self_test as corrective_controls
        report["corrective_controls"]=corrective_controls()
    for shape in ("neutral","weight_med"):
        rest=data[f"{shape}_rest_bone_poses"]; targets=data[f"{shape}_pose_bone_poses"]
        goals=data[f"{shape}_pose_vertices"]
        # Current quality oracle assumes the anchored pelvis does not move.
        pelvis=names.index(pelvis_ancestor(names,parents))
        if float(np.max(np.abs(targets[:,pelvis]-rest[pelvis])))>1e-6:
            raise ValueError("research oracle assumes fixed pelvis")
        for label,target in zip(labels,targets,strict=True):
            actual=[]
            for name in ("upperleg01.L","upperleg01.R"):
                i=names.index(name)
                rot=target[i,:3,:3]@rest[i,:3,:3].T
                actual.append(float(np.degrees(np.arccos(np.clip((np.trace(rot)-1)/2,-1,1)))))
            want={"standing":(0,0),"left30":(30,8.4),"left50":(50,14),"right50":(14,50)}[label]
            if not np.allclose(actual,want,atol=.05):
                raise ValueError(("unexpected source pose angles",label,actual))
        cases=report["cases"][shape]={}
        for route in a.routes:
            if route=="cloth":
                from real_body_cloth import run_case
                cases[route]=run_case(a,data,shape,setup,render)
                continue
            body,rig,waist,rest_err=setup(a,data,shape)
            pose(rig,names,parents,rest,targets[0])
            base=capture()
            result={"rest_matrix_error":rest_err,"poses":{}}
            if route=="bone":
                result["weights"]=install(rig,names,parents)
            if route=="corrective":
                from real_body_corrective import install_keys
                if not fields:
                    if shape!="neutral":
                        raise ValueError("neutral training must precede held-out shape")
                    fields.update(install_keys(base,waist,data,shape))
                else:
                    install_keys(base,waist,data,shape,fields=fields)
                result["training"]={"shape":"neutral","pose":"left50","samples":len(fields["samples"]),
                                    "max_exit_plus_margin_mm":float(fields["samples"][:,2].max()*1000) if len(fields["samples"]) else 0.}
            for i,label in enumerate(labels):
                pe=pose(rig,names,parents,rest,targets[i])
                native=measured(body,goals[i])
                if max(native["max_m"],pe)>1e-5:
                    raise ValueError(("source pose mismatch",shape,label,native,pe))
                if route=="corrective":
                    from real_body_corrective import set_pose
                    set_pose(label)
                oracle=BodyClearance(goals[i],data["faces"].tolist(),waist_z=waist,leg_z=waist-.20)
                quality=measure(base)
                row={"body_native":native,"pose_matrix_error":pe,"clearance":oracle.measure_skirt(),"quality":quality}
                if route=="bone":
                    row["garment_lbs_max_m"]=native_cage_error(base,targets[i],rest,names)
                    if row["garment_lbs_max_m"]>1e-5:
                        raise ValueError(("garment LBS mismatch",shape,label,row["garment_lbs_max_m"]))
                result["poses"][label]=row
                m=row["clearance"][MAIN]
                print(shape,route,label,m["inside_vertices"],m["intersecting_triangles"],
                      m["inside_depth_mm"],quality["warnings"],flush=True)
                if a.views and shape=="weight_med" and label=="right50":
                    render(a.out/f"{route}-{shape}-{label}.png",waist)
            cases[route]=result
            (a.out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    report["inputs_unchanged"]=reference_sha==sha(a.reference) and baseline_sha==sha(a.baseline)
    if not report["inputs_unchanged"]:
        raise ValueError("modified source")
    (a.out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")

if __name__=="__main__":
    main()
