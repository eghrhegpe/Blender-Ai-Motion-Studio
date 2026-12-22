"""Private fixed-camera comparison; references are regenerated locally, not shipped."""
import argparse
from pathlib import Path
import sys
import bpy
import numpy as np
from mathutils import Vector

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from run_real_body_fit import reference_object
from fit_real_body import fit_body


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reference",type=Path,required=True)
    p.add_argument("--baseline",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:])
    a.out.mkdir(parents=True,exist_ok=False)
    d=np.load(a.reference,allow_pickle=False)
    shape="weight_med"; v=d[f"{shape}_rest_vertices"]; faces=d["faces"]
    waist=float(d[f"{shape}_rest_bone_heads"][d["bone_labels"].tolist().index("spine04"),2])+.000123
    for mode,pose in (("static","standing"),("fit","standing"),("fit","left50")):
        bpy.ops.wm.open_mainfile(filepath=str(a.baseline.resolve()))
        obj=reference_object(v,faces)
        fit_body(obj,waist,mode=mode)
        index=d["pose_labels"].tolist().index(pose)
        for vertex,q in zip(obj.data.vertices,d[f"{shape}_pose_vertices"][index]):
            vertex.co=q.tolist()
        obj.data.update()
        sc=bpy.context.scene; sc.render.engine="BLENDER_WORKBENCH"
        sh=sc.display.shading; sh.light="STUDIO"; sh.color_type="MATERIAL"
        sh.show_shadows=True; sh.show_cavity=True; sh.cavity_type="BOTH"
        sh.show_object_outline=True; sh.background_type="WORLD"
        sc.display.render_aa="8"; sc.render.resolution_x=sc.render.resolution_y=540
        sc.render.resolution_percentage=100; sc.render.image_settings.file_format="PNG"
        if not sc.world:sc.world=bpy.data.worlds.new("Evidence world")
        sc.world.color=(.09,.09,.09)
        data=bpy.data.cameras.new("Evidence"); cam=bpy.data.objects.new("Evidence",data)
        sc.collection.objects.link(cam); sc.camera=cam; data.type="ORTHO"; data.ortho_scale=.65
        target=Vector((0.,.04,waist-.23))
        for view,offset in (("front",(0,1.7,0)),("side",(1.7,0,0))):
            cam.location=target+Vector(offset)
            cam.rotation_euler=(target-cam.location).to_track_quat("-Z","Y").to_euler()
            sc.render.filepath=str((a.out/f"{mode}-{pose}-{view}.png").resolve())
            bpy.ops.render.render(write_still=True)

if __name__=="__main__":main()
