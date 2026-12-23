"""Real Cycles views and nondefault key/pose reopen check for M2."""
import argparse,json,sys
from pathlib import Path
import bpy,numpy as np
from mathutils import Vector
sys.path.insert(0,str(Path(__file__).resolve().parent))
from probe_vroid_proportions import pose,subset,evaluated,measure_section

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--out",type=Path,required=True);p.add_argument("--check",type=Path);p.add_argument("--variant",default="combo10")
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:]);a.out.mkdir(parents=True,exist_ok=True)
    rig=bpy.data.objects["Armature"];body=bpy.data.objects["Body"]
    if rig.animation_data:rig.animation_data.action=None
    s=bpy.context.scene
    if a.check:
        rec=json.loads((a.check/"vroid-proportions.json").read_text())
        f=subset(body,0);idx=np.unique(f);f=np.searchsorted(idx,f)
        key=body.data.shape_keys.key_blocks["M2 Waist minus 10 percent"]
        assert abs(key.value-1)<1e-6
        pose(rig,0,0);v=evaluated(body)[0][idx]
        ref=np.load(a.check/(a.variant+".npz"))["v"]
        error=float(np.abs(v-ref).max());assert error<1e-6,error
        peak=rec["refined_waist_z_m"]
        center=np.load(a.check/(a.variant+".npz"))["waist"].mean(axis=0)
        # A source-verified interior point in this section (the measured contour
        # mean is used only for this known convex-ish candidate).
        key.value=0;bpy.context.view_layer.update()
        q=measure_section(evaluated(body)[0][idx],f,peak,center)
        assert q["status"]=="ok" and abs(q["length_m"]-rec["fixed_waist_m"])<1e-6,q
        key.value=1;bpy.context.view_layer.update()
        err_return=float(np.abs(evaluated(body)[0][idx]-v).max());assert err_return<1e-6
        (a.out/"reopen.json").write_text(json.dumps({"skin_rest_max_m":error,"key_zero_waist_m":q["length_m"],
            "key_return_max_m":err_return,"scope":"rest geometry/waist key reopened; not production avatar"},indent=2))
    s.render.engine="CYCLES";s.cycles.device="CPU";s.cycles.samples=20;s.cycles.use_denoising=False
    s.render.resolution_x=500;s.render.resolution_y=680;s.render.resolution_percentage=100
    s.render.image_settings.file_format="PNG"
    cam=bpy.data.objects.new("M2 preview",bpy.data.cameras.new("M2 preview"));s.collection.objects.link(cam)
    s.camera=cam;cam.data.type="ORTHO"
    if s.world is None:s.world=bpy.data.worlds.new("M2 preview world")
    s.world.use_nodes=True;s.world.node_tree.nodes["Background"].inputs[0].default_value=(.32,.36,.42,1)
    s.world.node_tree.nodes["Background"].inputs[1].default_value=.65
    light=bpy.data.objects.new("Softbox",bpy.data.lights.new("Softbox","AREA"));s.collection.objects.link(light)
    light.data.energy=150;light.data.shape="DISK";light.data.size=2.5;light.location=(1,2,2.5)
    light.rotation_euler=(Vector((0,0,.6))-light.location).to_track_quat("-Z","Y").to_euler()
    for name,angles,loc,ctr,scale in (
        ("front",(55,0),(0,3,.85),(0,0,.85),1.82),
        ("side",(55,0),(3,.15,1.12),(0,0,1.10),.75),
        ("elbow",(45,60),(.35,3,1.3),(0,0,1.13),1.45)):
        pose(rig,*angles);cam.location=loc;cam.data.ortho_scale=scale
        cam.rotation_euler=(Vector(ctr)-cam.location).to_track_quat("-Z","Y").to_euler()
        s.render.filepath=str(a.out/(name+".png"));bpy.ops.render.render(write_still=True)
if __name__=="__main__":main()
