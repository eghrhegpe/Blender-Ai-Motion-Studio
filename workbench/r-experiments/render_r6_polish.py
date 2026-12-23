# -*- coding: utf-8 -*-
"""MToon+EEVEE renders of the R6 polished character (static closeups + walk frames)."""
from __future__ import annotations
import argparse, json, math, os, sys, time
from datetime import datetime, timezone
import bpy
VIEWS=[("front",0,1.95,.86,480,720),("face",0,.62,1.44,560,560),("boots",35,.68,.16,640,480),("legs",0,.82,.45,480,600),("threequarter",35,1.95,.86,480,720),("back",180,1.95,.86,480,720)]
WALK=[("walk_f01_side",1,90),("walk_f06_side",6,90),("walk_f12_side",12,90),("walk_f18_side",18,90),("walk_f24_side",24,90),("walk_f30_side",30,90)]
def main():
 argv=sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
 ap=argparse.ArgumentParser(); ap.add_argument("--out-dir",default="build/round6/renders/static_raw"); ap.add_argument("--json",default="build/round6/r2a-polish-render.json"); ap.add_argument("--samples",type=int,default=12); ap.add_argument("--walk",action="store_true"); a=ap.parse_args(argv)
 scn=bpy.context.scene; scn.render.engine="BLENDER_EEVEE"; scn.eevee.taa_render_samples=a.samples; scn.eevee.use_raytracing=False; scn.eevee.use_shadows=True
 scn.render.resolution_percentage=100; scn.render.image_settings.file_format="PNG"; scn.render.film_transparent=False
 w=bpy.data.worlds.new("W"); scn.world=w; w.use_nodes=True; bg=w.node_tree.nodes["Background"]; bg.inputs[0].default_value=(.83,.86,.90,1); bg.inputs[1].default_value=.75
 sd=bpy.data.lights.new("S","SUN"); so=bpy.data.objects.new("S",sd); scn.collection.objects.link(so); sd.energy=2.6; sd.angle=math.radians(3); so.rotation_euler=(math.radians(52),0,math.radians(28))
 cd=bpy.data.cameras.new("C"); cam=bpy.data.objects.new("C",cd); scn.collection.objects.link(cam); scn.camera=cam; cd.type="ORTHO"
 arm=next(o for o in bpy.data.objects if o.type=="ARMATURE"); walk=bpy.data.actions.get("Walk_M2M_Female_CC0")
 outdir=os.path.abspath(a.out_dir); os.makedirs(outdir,exist_ok=True); files=[]; timings={}; t0=time.perf_counter()
 def shot(name,frame,ang,ortho,zc,rx,ry):
  t=time.perf_counter(); scn.frame_set(frame); scn.render.resolution_x,scn.render.resolution_y=rx,ry; cd.ortho_scale=ortho; r=math.radians(ang); d=3.0; cam.location=(d*math.sin(r),-d*math.cos(r),zc); cam.rotation_euler=(math.radians(90),0,r); p=os.path.join(outdir,name+".png"); scn.render.filepath=p; bpy.ops.render.render(write_still=True); timings[name]=round(time.perf_counter()-t,2); files.append(p)
 saved=arm.animation_data.action if arm.animation_data else None
 arm.animation_data_clear()
 for p in arm.pose.bones: p.rotation_mode="QUATERNION"; p.rotation_quaternion=(1,0,0,0); p.location=(0,0,0)
 bpy.context.view_layer.update()
 for name,ang,ortho,zc,rx,ry in VIEWS: shot(name,1,ang,ortho,zc,rx,ry)
 if a.walk and walk:
  arm.animation_data_create().action=walk
  for name,frame,ang in WALK: shot(name,frame,ang,1.95,.86,360,540)
 timings["total_s"]=round(time.perf_counter()-t0,2)
 doc={"schema":"r2a-mtoon-render/v1","generated_at_utc":datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),"blender":bpy.app.version_string,"engine":"BLENDER_EEVEE","source_blend":bpy.data.filepath,"action":walk.name if walk else None,"raw_files":[os.path.relpath(p) for p in files],"timings_s":timings,"post_step":"PIL 3x3 median filter only"}
 with open(a.json,"w",encoding="utf-8") as fh: json.dump(doc,fh,ensure_ascii=False,indent=1)
 print("R6_RENDER_OK",a.json,len(files),timings["total_s"])
if __name__=="__main__": main()
