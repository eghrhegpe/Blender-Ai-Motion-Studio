"""Fixed-scale native Cycles witness, baseline vs protected V05.
No geometric editing in the renderer; rest display for the first view.
"""
import argparse
from pathlib import Path
import sys
import bpy
from mathutils import Vector

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--base",type=Path,required=True);p.add_argument("--edited",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:]);a.out.mkdir(parents=True,exist_ok=False)
    for label,path in (("source",a.base),("protected",a.edited)):
        bpy.ops.wm.open_mainfile(filepath=str(path))
        s=bpy.context.scene;s.render.engine="CYCLES";s.cycles.device="CPU";s.cycles.samples=12;s.cycles.use_denoising=False
        s.render.resolution_x=520;s.render.resolution_y=560;s.render.resolution_percentage=100
        s.render.image_settings.file_format="PNG"
        cam=bpy.data.objects.new("V05 Witness",bpy.data.cameras.new("V05 Witness"));s.collection.objects.link(cam);s.camera=cam;cam.data.type="ORTHO"
        if s.world is None:s.world=bpy.data.worlds.new("preview")
        s.world.use_nodes=True;s.world.node_tree.nodes["Background"].inputs[0].default_value=(.32,.36,.42,1)
        s.world.node_tree.nodes["Background"].inputs[1].default_value=.65
        light=bpy.data.objects.new("Softbox",bpy.data.lights.new("Softbox","AREA"));s.collection.objects.link(light)
        light.data.energy=150;light.data.shape="DISK";light.data.size=2.5;light.location=(1,2,2.5)
        light.rotation_euler=(Vector((0,0,.6))-light.location).to_track_quat("-Z","Y").to_euler()
        r=bpy.data.objects["Armature"]
        for view,loc,ctr,scale in (("rest",(0,3,.83),(0,0,.8),1.76),("action",(3,1,.75),(0,0,.80),1.76)):
            r.data.pose_position="REST" if view=="rest" else "POSE"
            s.frame_set(13);bpy.context.view_layer.update()
            cam.location=loc;cam.data.ortho_scale=scale;cam.rotation_euler=(Vector(ctr)-cam.location).to_track_quat("-Z","Y").to_euler()
            s.render.filepath=str(a.out/(label+"-"+view+".png"));bpy.ops.render.render(write_still=True)
if __name__=="__main__":main()
