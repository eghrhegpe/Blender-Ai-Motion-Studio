"""Render the saved V03 native file, with a separate visual-only shoulder pose."""
import argparse
import math
from pathlib import Path
import sys
import bpy
from mathutils import Vector, Quaternion

def main():
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:]);a.out.mkdir(parents=True,exist_ok=True)
    s=bpy.context.scene;s.render.engine="CYCLES";s.cycles.device="CPU";s.cycles.samples=20;s.cycles.use_denoising=False
    s.render.resolution_x=560;s.render.resolution_y=760;s.render.resolution_percentage=100;s.render.image_settings.file_format="PNG"
    cam=bpy.data.objects.new("V03 Preview",bpy.data.cameras.new("V03 Preview"));s.collection.objects.link(cam);s.camera=cam;cam.data.type="ORTHO"
    if s.world is None:s.world=bpy.data.worlds.new("preview")
    s.world.use_nodes=True;s.world.node_tree.nodes["Background"].inputs[0].default_value=(.32,.36,.42,1);s.world.node_tree.nodes["Background"].inputs[1].default_value=.65
    light=bpy.data.objects.new("Softbox",bpy.data.lights.new("Softbox","AREA"));s.collection.objects.link(light)
    light.data.energy=150;light.data.shape="DISK";light.data.size=2.5;light.location=(1,2,2.5)
    light.rotation_euler=(Vector((0,0,.6))-light.location).to_track_quat("-Z","Y").to_euler()
    views=[("front",1,(0,3,.85),(0,0,.80),1.73),("back",1,(0,-3,.85),(0,0,.80),1.73),
           ("face",1,(.4,3,1.43),(0,0,1.4),.51),("motion",13,(3,1,.22),(0,0,.16),.48),
           ("portrait",1,(1.1,3,.85),(0,0,.80),1.73),("buckle",1,(3,.12,.18),(0,0,.13),.37)]
    for label,frame,loc,ctr,scale in views:
        s.frame_set(frame)
        if label in ("portrait","buckle"):
            rig=bpy.data.objects["Armature"]
            for name in ("J_Bip_L_UpperArm","J_Bip_R_UpperArm"):
                b=rig.pose.bones[name];angle=math.radians(58)*(1 if b.bone.head_local.x>0 else -1)
                axis=b.bone.matrix_local.to_quaternion().inverted()@Vector((0,1,0))
                b.rotation_mode="QUATERNION";b.rotation_quaternion=Quaternion(axis,angle)
            bpy.context.view_layer.update()
        cam.location=loc;cam.data.ortho_scale=scale;cam.rotation_euler=(Vector(ctr)-cam.location).to_track_quat("-Z","Y").to_euler()
        s.render.filepath=str(a.out/(label+".png"));bpy.ops.render.render(write_still=True)
if __name__=="__main__":main()
