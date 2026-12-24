"""Smart-UV the Arachne quad body and measure overlap / continuity.

Run on body-quad.blend from arachne_body_quad_rebuild.py.
"""
import bpy, sys, json, numpy as np
from pathlib import Path
out=Path(sys.argv[sys.argv.index('--')+1]); out.mkdir(parents=True, exist_ok=True)
obj=next(o for o in bpy.context.scene.objects if o.type=='MESH' and 'quads' in o.name)
for o in bpy.context.view_layer.objects:
    o.select_set(o is obj); o.hide_set(o is not obj)
bpy.context.view_layer.objects.active=obj
bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
import time; t=time.time(); bpy.ops.uv.smart_project(island_margin=.01); ms=(time.time()-t)*1000
bpy.ops.object.mode_set(mode='OBJECT')
me=obj.data; uv=me.uv_layers.active.data
uv_area=[]; v3=[]; stretch=[]; flip=0
for p in me.polygons:
    lps=list(p.loop_indices); uvs=[(uv[i].uv.x,uv[i].uv.y) for i in lps]
    a=0.5*sum(uvs[i][0]*uvs[(i+1)%len(uvs)][1]-uvs[(i+1)%len(uvs)][0]*uvs[i][1] for i in range(len(uvs)))
    uv_area.append(a); v3.append(p.area)
    if a<0: flip+=1
uv_area=np.array(uv_area); v3=np.array(v3)
N=512; count=np.zeros((N,N),dtype=np.int16)
for p in me.polygons:
    lps=list(p.loop_indices); tri=[(uv[i].uv.x,uv[i].uv.y) for i in lps]
    tris=[(tri[0],tri[1],tri[2])] if len(tri)==3 else [(tri[0],tri[1],tri[2]),(tri[0],tri[2],tri[3])]
    for t3 in tris:
        xs=[q[0]*N for q in t3]; ys=[q[1]*N for q in t3]
        x0,x1=max(int(min(xs)),0),min(int(max(xs))+1,N); y0,y1=max(int(min(ys)),0),min(int(max(ys))+1,N)
        if x1<=x0 or y1<=y0: continue
        gx,gy=np.meshgrid(np.arange(x0,x1)+.5,np.arange(y0,y1)+.5)
        e=lambda ax,ay,bx,by:(bx-ax)*(gy-ay)-(by-ay)*(gx-ax)
        d1=e(xs[0],ys[0],xs[1],ys[1]); d2=e(xs[1],ys[1],xs[2],ys[2]); d3=e(xs[2],ys[2],xs[0],ys[0])
        inside=((d1>=0)&(d2>=0)&(d3>=0))|((d1<=0)&(d2<=0)&(d3<=0))
        count[y0:y1,x0:x1]+=inside.astype(np.int16)
rep={'faces':len(me.polygons),'smart_uv_ms':round(ms,1),
 'uv_area_sum':round(float(abs(uv_area).sum()),4),'surface_area_m2':round(float(v3.sum()),6),
 'flipped_faces':flip,'zero_uv_faces':int((abs(uv_area)<1e-12).sum()),
 'uv_raster_overlap_pct':round(100*int((count>1).sum())/(N*N),3),
 'uv_raster_covered_pct':round(100*int((count>0).sum())/(N*N),2),
 'ratio_uv_over_3d':round(float(abs(uv_area).sum()/v3.sum()),2)}
bpy.ops.wm.save_as_mainfile(filepath=str(out/'body-quad-uv.blend'))
json.dump(rep,open(out/'uv-rewrap.json','w'),indent=1,ensure_ascii=False)
print('REWRAP',json.dumps(rep,ensure_ascii=False))
