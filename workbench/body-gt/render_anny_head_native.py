"""Actual Blender Cycles head-and-neck grey-model view, fixed metric framing."""
import argparse
import sys
from pathlib import Path
import bpy
import numpy as np
from mathutils import Vector

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--input",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:]);a.out.mkdir(parents=True,exist_ok=True)
    q=np.load(a.input)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s=bpy.context.scene;s.render.engine="CYCLES";s.cycles.device="CPU";s.cycles.samples=12
    s.cycles.use_denoising=False;s.render.resolution_x=360;s.render.resolution_y=360;s.render.resolution_percentage=100
    s.render.image_settings.file_format="PNG";s.render.film_transparent=False
    s.world=bpy.data.worlds.new("M5 world");s.world.use_nodes=True
    bg=s.world.node_tree.nodes["Background"];bg.inputs[0].default_value=(.18,.21,.27,1);bg.inputs[1].default_value=.7
    mat=bpy.data.materials.new("M5 neutral clay");mat.diffuse_color=(.53,.56,.62,1);mat.use_nodes=True
    bs=mat.node_tree.nodes.get("Principled BSDF");bs.inputs["Base Color"].default_value=(.53,.56,.62,1);bs.inputs["Roughness"].default_value=.75
    cam=bpy.data.objects.new("Camera",bpy.data.cameras.new("Camera"));s.collection.objects.link(cam);s.camera=cam;cam.data.type="ORTHO";cam.data.ortho_scale=.46
    lights=[]
    for name,loc,power in (("key",(.5,-1,2.0),95),("fill",(-.6,-.2,1.8),55)):
        light=bpy.data.objects.new(name,bpy.data.lights.new(name,"AREA"));s.collection.objects.link(light)
        light.location=loc;light.rotation_euler=(Vector((0,0,1.42))-light.location).to_track_quat("-Z","Y").to_euler()
        light.data.energy=power;light.data.size=.75;lights.append((light,loc))
    for key in ("reference_v","baseline","D_limbs","E_head_waist"):
        if key not in q:continue
        v=q[key].copy();v[:,2]-=v[:,2].min()
        # Centre forehead region in horizontal axes only; preserve ground and scale.
        near=v[:,2]>.9*np.ptp(v[:,2]);v[:,:2]-=(v[near,:2].min(0)+v[near,:2].max(0))/2
        f=q["reference_f"] if key=="reference_v" else q["faces"]
        mesh=bpy.data.meshes.new(key);mesh.from_pydata(v.tolist(),[],f.tolist());mesh.update()
        obj=bpy.data.objects.new(key,mesh);s.collection.objects.link(obj);mesh.materials.append(mat)
        for face in mesh.polygons:face.use_smooth=True
        # V03 face looks toward +Y; Anny toward -Y (coordinate conventions).
        front=1 if key=="reference_v" else -1
        frame=-front
        for light,loc in lights:
            light.location=(frame*loc[0],frame*loc[1],loc[2])
            light.rotation_euler=(Vector((0,0,1.42))-light.location).to_track_quat("-Z","Y").to_euler()
        for view,loc in (("front",(0,front*2,1.43)),("side",(frame*2,0,1.43))):
            cam.location=loc;cam.rotation_euler=(Vector((0,0,1.43))-cam.location).to_track_quat("-Z","Y").to_euler()
            s.render.filepath=str(a.out/f"{key}-{view}.png");bpy.ops.render.render(write_still=True)
        obj.hide_render=True
if __name__=="__main__":main()
