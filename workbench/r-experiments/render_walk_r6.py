# -*- coding: utf-8 -*-
"""R6: continuous 33-frame walk (Loop: 1..33, frame 34 == frame 1) on the polished
character with a contact-corrected root height + moving ground belt, fixed ortho cameras.
Usage:
  blender -b build/round6/jk-girl-polished.blend -P workbench/r-experiments/render_walk_r6.py -- \
    --view side --out-dir build/round6/renders/walk_frames_side --samples 4
"""
from __future__ import annotations
import argparse, json, math, os, sys, time
import bpy
def main():
 argv=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
 ap=argparse.ArgumentParser(); ap.add_argument('--view',choices=['side','oblique'],default='side'); ap.add_argument('--out-dir',default='build/round6/renders/walk_frames_side'); ap.add_argument('--plan',default='build/round6/walk-fix-plan.json'); ap.add_argument('--samples',type=int,default=4); ap.add_argument('--res',default='320x480'); ap.add_argument('--only',type=int,default=0)
 a=ap.parse_args(argv); rx,ry=[int(x) for x in a.res.split('x')]
 plan=json.load(open(a.plan)); v=plan['belt_v_m_per_frame']; oz=[0.0]+plan['vertical_offset_per_frame'][:33]
 P=v*33/3.0  # belt pattern period -> 3 periods over the 33-interval loop => seamless
 scn=bpy.context.scene; scn.render.engine='BLENDER_EEVEE'; scn.eevee.taa_render_samples=a.samples; scn.eevee.use_raytracing=False; scn.eevee.use_shadows=True
 scn.render.resolution_x=rx; scn.render.resolution_y=ry; scn.render.resolution_percentage=100; scn.render.image_settings.file_format='PNG'; scn.render.film_transparent=False
 w=bpy.data.worlds.new('W'); scn.world=w; w.use_nodes=True; bg=w.node_tree.nodes['Background']; bg.inputs[0].default_value=(.80,.84,.90,1); bg.inputs[1].default_value=.7
 # lights
 sd=bpy.data.lights.new('S','SUN'); so=bpy.data.objects.new('S',sd); scn.collection.objects.link(so); sd.energy=2.4; sd.angle=math.radians(4); so.rotation_euler=(math.radians(48),math.radians(-12),math.radians(32))
 # floor + belt grid
 def mat(name,col,rough=.8,metal=0):
  m=bpy.data.materials.new(name); m.use_nodes=True; b=m.node_tree.nodes['Principled BSDF']; b.inputs['Base Color'].default_value=(*col,1); b.inputs['Roughness'].default_value=rough; b.inputs['Metallic'].default_value=metal; return m
 floor=bpy.data.meshes.new('Floor'); floor.from_pydata([(-2,-3,-0.002),(2,-3,-0.002),(2,3,-0.002),(-2,3,-0.002)],[],[(0,1,2,3)]); fo=bpy.data.objects.new('Floor',floor); scn.collection.objects.link(fo); floor.materials.append(mat('FloorMat',(.62,.65,.68)))
 def strip(verts,faces,x0,x1,y0,y1,z=0.002):
  b=len(verts); verts += [(x0,y0,z),(x1,y0,z),(x1,y1,z),(x0,y1,z)]; faces.append((b,b+1,b+2,b+3))
 verts=[];faces=[];mverts=[];mfaces=[]
 ny=int(6.0/(P/6)); cell=P/6.0
 for k in range(-ny,ny+1):
  y=k*cell
  if k%6==0:
   strip(mverts,mfaces,-1.2,1.2,y-0.008,y+0.008)  # orange marker line each period
  else:
   strip(verts,faces,-1.2,1.2,y-0.004,y+0.004)
 for x in (-0.6,-0.4,-0.2,0.0,0.2,0.4,0.6):
  strip(verts,faces,x-0.003,x+0.003,-2.4,2.4)
 def mk(name,vv,ff,mat_):
  me=bpy.data.meshes.new(name); me.from_pydata(vv,[],ff); ob=bpy.data.objects.new(name,me); scn.collection.objects.link(ob); me.materials.append(mat_); return ob
 belt=bpy.data.objects.new('Belt',None); scn.collection.objects.link(belt)
 g=mk('GridLines',verts,faces,mat('GridMat',(.18,.21,.24))); g.parent=belt
 mk_=mk('PeriodMarkers',mverts,mfaces,mat('MarkerMat',(.85,.42,.12))); mk_.parent=belt
 # camera
 cd=bpy.data.cameras.new('C'); cam=bpy.data.objects.new('C',cd); scn.collection.objects.link(cam); scn.camera=cam; cd.type='ORTHO'; cd.ortho_scale=1.95
 ang=90 if a.view=='side' else 48; r=math.radians(ang); d=3.0
 cam.location=(d*math.sin(r),-d*math.cos(r),1.55)
 from mathutils import Vector
 cam.rotation_euler=(Vector((0,0,0.74))-cam.location).to_track_quat('-Z','Y').to_euler()
 arm=next(o for o in bpy.data.objects if o.type=='ARMATURE'); act=bpy.data.actions.get('Walk_M2M_Female_CC0'); arm.animation_data_create().action=act
 outdir=os.path.abspath(a.out_dir); os.makedirs(outdir,exist_ok=True); t0=time.perf_counter()
 for f in ([a.only] if a.only else range(1,34)):
  scn.frame_set(f)
  arm.location.z=oz[f]
  belt.location.y=(v*(f-1)) % P
  bpy.context.view_layer.update()
  scn.render.filepath=os.path.join(outdir,'f%02d.png'%f); bpy.ops.render.render(write_still=True)
 print('WALK_FRAMES_OK',a.view,outdir,round(time.perf_counter()-t0,1),'samples',a.samples)
if __name__=='__main__': main()
