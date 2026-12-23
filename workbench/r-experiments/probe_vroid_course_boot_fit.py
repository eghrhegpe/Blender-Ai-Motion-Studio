"""Negative comparison: coarse alignment of the boot-sole course boot to V01.

Input is the native replay-produced model.blend. Measure actual evaluated surfaces,
including Subsurf/Solidify and the source shoe sole/heel. No asset saved.
"""
import argparse
import json
from pathlib import Path
import sys
import bpy
import numpy as np
from mathutils import Matrix
sys.path.insert(0,str(Path(__file__).resolve().parent))
from probe_vroid_short_boots import snap, exact_pairs, smoothstep, sha


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,required=True);p.add_argument("--boot-sole",type=Path,required=True)
    p.add_argument("--report",type=Path,required=True)
    args=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    bpy.ops.wm.open_mainfile(filepath=str(args.source))
    skin=snap(bpy.data.objects["Body"],True)
    with bpy.data.libraries.load(str(args.boot_sole),link=False) as (src,dst):
        dst.objects=[x for x in src.objects if x.startswith("Boot_")]
    templates=dst.objects
    for o in templates:bpy.context.scene.collection.objects.link(o)
    bpy.context.view_layer.update()
    center=bpy.data.objects["Body"].modifiers[0].object.data.bones["J_Bip_R_Foot"].head_local.x
    trials=[]
    for scale,zshift in ((1.04,0.0),(1.15,.005)):
        parts={}
        for template in templates:
            o=template.copy();o.data=template.data.copy();bpy.context.scene.collection.objects.link(o)
            old=np.array([tuple(template.matrix_world@p.co) for p in template.data.vertices])
            o.matrix_world=Matrix.Identity(4)
            for m in list(o.modifiers):
                if m.type=="MIRROR":o.modifiers.remove(m)
            v=old.copy()
            v[:,0]=center+(old[:,0]-.085)*scale
            v[:,1]=-old[:,1]-.020
            v[:,2]-=.008+.020*smoothstep((old[:,1]+.010)/.055)
            v[:,2]+=zshift
            if template.name=="Boot_Heel":v[:,2]=-.008+(old[:,2]/.038)*.020+zshift
            o.data.vertices.foreach_set("co",v.astype(np.float32).ravel());o.data.flip_normals();o.data.update()
            bpy.context.view_layer.update()
            geom=snap(o)
            parts[template.name]={"skin_surface_pairs":len(exact_pairs(geom,skin)),
                                  "bbox_min_m":geom[0].min(0).round(6).tolist(),"bbox_max_m":geom[0].max(0).round(6).tolist()}
            bpy.data.objects.remove(o,do_unlink=True)
        trials.append({"width_scale":scale,"z_shift_mm":zshift*1000,"parts":parts})
    report={"source_sha256":sha(args.source),"course_boot_sha256":sha(args.boot_sole),
            "blender":bpy.app.version_string,"trials":trials,
            "scope":"positive-X side only; two coarse affine/pitch alignment trials, not proof all course-derived fits fail"}
    args.report.parent.mkdir(parents=True,exist_ok=True);args.report.write_text(json.dumps(report,indent=2)+"\n")
    print(json.dumps(report),flush=True)


if __name__=="__main__":main()
