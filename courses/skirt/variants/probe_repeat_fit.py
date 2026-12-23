"""Test absolute skirt refitting against accidental cumulative edits.

Local research only; the authored skirt cage has a fixed +15mm length edit.
Reference meshes and the original replay remain untouched.
"""
import argparse
import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Vector

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE),str(HERE.parents[2]/"workbench/body-gt")]
from fit_geometry import _points, _rings, _write_world_points
from fit_real_body import fit_body
from stride_quality import capture, phase_signature
from blender_anny_binding import build, sha

NAMES=("Skirt_Main","Skirt_Waistband")
LENGTH_EDIT=.015


def cages():
    return {name:np.asarray([tuple(v) for v in _points(bpy.data.objects[name])]) for name in NAMES}


def restore(points):
    for name,xyz in points.items():
        _write_world_points(bpy.data.objects[name],[Vector(p) for p in xyz])
    bpy.context.view_layer.update()


def drift(p,q):
    return max(float(np.linalg.norm(p[name]-q[name],axis=1).max()*1000) for name in NAMES)


def identity():
    obj={n:bpy.data.objects[n] for n in NAMES}
    return {n:{"faces":[list(f.vertices) for f in o.data.polygons],
               "materials":[f.material_index for f in o.data.polygons],
               "slots":[m.name for m in o.data.materials],
               "modifiers":[m.type for m in o.modifiers],
               "crease":{a.name:[x.value for x in a.data] for a in o.data.attributes if a.name.startswith("crease_")}}
            for n,o in obj.items()}


def run(a):
    ref_sha,base_sha=sha(a.reference),sha(a.baseline)
    if json.loads((a.reference.parent/"report.json").read_text())["reference_sha256"]!=ref_sha:
        raise ValueError("reference receipt mismatch")
    receipt=json.loads((a.baseline.parent/"replay.json").read_text())
    sources={name:HERE.parents[2]/"engine"/name for name in ("scene.py","mesh_ops.py","snapshot_rows.py","export.py")}
    sources["skirt.json"]=HERE.parent/"skirt.json"
    if receipt.get("course")!="skirt" or receipt.get("blender")!=bpy.app.version_string or receipt.get("inputs_sha256")!={k:sha(v) for k,v in sources.items()}:
        raise ValueError("replay receipt mismatch")
    bpy.ops.wm.open_mainfile(filepath=str(a.baseline.resolve()))
    original=cages(); authored={n:p.copy() for n,p in original.items()}
    main=bpy.data.objects[NAMES[0]]
    hem,top=_rings(main,_points(main))
    z=float(original[NAMES[0]][top["vertex_list"],2].mean())
    length=z-float(original[NAMES[0]][hem["vertex_list"],2].mean())
    depth=z-authored[NAMES[0]][:,2]
    authored[NAMES[0]][:,2]-=LENGTH_EDIT*depth/length
    authored[NAMES[0]][top["vertex_list"]]=original[NAMES[0]][top["vertex_list"]]
    restore(authored)
    frozen_id=identity()
    authored_phase=phase_signature(capture())
    with np.load(a.reference,allow_pickle=False) as data:
        names=data["bone_labels"].tolist()
        bodies={shape:build(data,shape)[0] for shape in ("neutral","weight_med")}
        waists={shape:float(data[shape+"_rest_bone_heads"][names.index("spine04"),2])+.000123 for shape in bodies}
        baselines={}; results={}
        for mode in ("absolute","cumulative"):
            restore(authored)
            rows=[]
            # Different body then return, followed by repeated same-state fits.
            for i,shape in enumerate(("neutral","weight_med","neutral","neutral","neutral","neutral")):
                if mode=="absolute":
                    restore(authored)
                fit=fit_body(bodies[shape],waists[shape])
                now=cages()
                if mode=="absolute" and shape not in baselines:
                    baselines[shape]=now
                phase=phase_signature(capture())
                row={"step":i,"shape":shape,"max_drift_from_absolute_mm":drift(now,baselines[shape]),
                     "seam_gap_mm":fit["after"]["seam_max_gap_m"]*1000,
                     "edited_length_mm":fit["after"]["body_length_m"]*1000,
                     "hem_span_xy_mm":[x*1000 for x in fit["after"]["hem_span_xy_m"]],
                     "peak_count":len(phase),"identity_preserved":identity()==frozen_id}
                if not row["identity_preserved"] or row["seam_gap_mm"]>.002 or abs(row["edited_length_mm"]-(length+LENGTH_EDIT)*1000)>.002:
                    raise ValueError(("structural or authored edit drift",mode,row))
                rows.append(row)
                print(mode,row,flush=True)
            results[mode]=rows
    if max(r["max_drift_from_absolute_mm"] for r in results["absolute"])>.01 or max(r["max_drift_from_absolute_mm"] for r in results["cumulative"])<=.01:
        raise ValueError("absolute/cumulative control did not discriminate")
    if (ref_sha,base_sha)!=(sha(a.reference),sha(a.baseline)):
        raise ValueError("source changed")
    a.out.write_text(json.dumps({"schema":1,"blender":bpy.app.version_string,"reference_sha256":ref_sha,
                                "baseline_sha256":base_sha,"authored_length_edit_mm":15.,"original_length_mm":length*1000,
                                "original_peak_count":len(authored_phase),"histories":results,
                                "scope":"static control cage identity and fit path dependence; not a collision or full character gate"},
                                indent=2,allow_nan=False)+"\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("reference","baseline","out"):
        p.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    if a.out.exists():
        p.error("new output file required")
    run(a)
