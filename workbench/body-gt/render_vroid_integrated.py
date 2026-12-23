"""Render the actual 96-frame native V06 performance; no rig or pose changes."""
import argparse,sys
from pathlib import Path
import bpy
from mathutils import Vector

def main():
    p=argparse.ArgumentParser();p.add_argument("--base",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--only",type=int);p.add_argument("--start",type=int,default=1);p.add_argument("--samples",type=int,default=8);p.add_argument("--width",type=int,default=360);p.add_argument("--height",type=int,default=540)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:]);a.out.mkdir(parents=True,exist_ok=False)
    bpy.ops.wm.open_mainfile(filepath=str(a.base));sc=bpy.context.scene
    sc.render.engine="CYCLES";sc.cycles.device="CPU";sc.cycles.samples=a.samples;sc.cycles.use_denoising=False
    sc.render.resolution_x=a.width;sc.render.resolution_y=a.height;sc.render.resolution_percentage=100
    sc.render.image_settings.file_format="PNG"
    cam=bpy.data.objects.new("V06 camera",bpy.data.cameras.new("V06 camera"));sc.collection.objects.link(cam);sc.camera=cam;cam.data.type="ORTHO"
    world=bpy.data.worlds.new("V06 Studio");sc.world=world;world.use_nodes=True;world.node_tree.nodes["Background"].inputs[0].default_value=(.32,.36,.42,1);world.node_tree.nodes["Background"].inputs[1].default_value=.65
    for name,loc,energy,size in (("Key",(1.1,2,2.5),150,2.5),("Fill",(-1.4,1.8,1.9),60,1.6)):
        light=bpy.data.objects.new(name,bpy.data.lights.new(name,"AREA"));sc.collection.objects.link(light);light.data.energy=energy;light.data.size=size;light.location=loc;light.rotation_euler=(Vector((0,0,.9))-light.location).to_track_quat("-Z","Y").to_euler()
    for f in ([a.only] if a.only else range(a.start,97)):
        sc.frame_set(f);bpy.context.view_layer.update()
        t=max(0,min(1,(f-42)/24));t=t*t*(3-2*t)
        # Full character in the step-stress part, closer composition once the
        # legs settle. No floor added: this is not yet a grounded walking clip.
        center=Vector((.08*t,0,.82+.20*t));cam.location=center+Vector((.35,3,.11))
        cam.data.ortho_scale=1.76-.24*t;cam.rotation_euler=(center-cam.location).to_track_quat("-Z","Y").to_euler()
        sc.render.filepath=str(a.out/f"f{f:03d}.png");bpy.ops.render.render(write_still=True)
if __name__=="__main__":main()
