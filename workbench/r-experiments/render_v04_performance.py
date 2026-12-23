"""Render actual V04 native action (never edits pose or source blend)."""
import argparse
from pathlib import Path
import sys
import bpy
from mathutils import Vector

def main():
    p=argparse.ArgumentParser(); p.add_argument("--out",type=Path,required=True)
    p.add_argument("--clip",action="store_true")
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:]); a.out.mkdir(parents=True,exist_ok=True)
    s=bpy.context.scene; s.render.engine="CYCLES"; s.cycles.device="CPU"
    s.cycles.samples=12 if a.clip else 24; s.cycles.use_denoising=False
    s.render.resolution_x=440 if a.clip else 560
    s.render.resolution_y=600 if a.clip else 760
    s.render.resolution_percentage=100; s.render.image_settings.file_format="PNG"
    cam=bpy.data.objects.new("V04 Preview",bpy.data.cameras.new("V04 Preview"));s.collection.objects.link(cam)
    s.camera=cam;cam.data.type="ORTHO"
    if s.world is None:s.world=bpy.data.worlds.new("preview")
    s.world.use_nodes=True
    s.world.node_tree.nodes["Background"].inputs[0].default_value=(.32,.36,.42,1)
    s.world.node_tree.nodes["Background"].inputs[1].default_value=.65
    light=bpy.data.objects.new("Softbox",bpy.data.lights.new("Softbox","AREA"));s.collection.objects.link(light)
    light.data.energy=150;light.data.shape="DISK";light.data.size=2.5;light.location=(1,2,2.5)
    light.rotation_euler=(Vector((0,0,.6))-light.location).to_track_quat("-Z","Y").to_euler()
    def render(label,frame,loc,ctr,scale):
        s.frame_set(frame); cam.location=loc; cam.data.ortho_scale=scale
        cam.rotation_euler=(Vector(ctr)-cam.location).to_track_quat("-Z","Y").to_euler()
        s.render.filepath=str(a.out/(label+".png"));bpy.ops.render.render(write_still=True)
    if a.clip:
        for n,frame in enumerate(range(1,97)):
            render(f"frame_{n:03d}",frame,(.25,3,.85),(-.025,0,.84),1.86)
    else:
        for f in (1,24,48,96):
            render(f"pose_{f:03d}",f,(.25,3,1.38),(-.025,0,1.14),1.50)
        for f in (1,10,24):
            render(f"face_{f:03d}",f,(.2,3,1.43),(0,0,1.45),.47)
        render("whole_024",24,(.4,3,.85),(0,0,.8),1.76)
if __name__=="__main__":main()
