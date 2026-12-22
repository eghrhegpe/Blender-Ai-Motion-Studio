import moderngl as gl,numpy as np
from PIL import Image
from math import ceil,floor,isfinite
import os,sys,struct,perf
def _context():
 """MOTION_STUDIO_GL_BACKEND wins; otherwise use the platform default and fall back to EGL on POSIX."""
 requested=os.environ.get("MOTION_STUDIO_GL_BACKEND")
 if requested:return gl.create_standalone_context(backend=requested)
 try:return gl.create_standalone_context()
 except Exception as first:
  if os.name=="nt" or sys.platform=="darwin":raise
  try:return gl.create_standalone_context(backend="egl")
  except Exception:
   raise RuntimeError("No OpenGL context: default backend and EGL both failed. "
     "Set MOTION_STUDIO_GL_BACKEND (for example egl), install libEGL, or run under Xvfb.") from first
ctx=_context()
wh=(1920,1620)
geo=ctx.texture(wh,4,dtype='f2')
depth=ctx.depth_renderbuffer(wh)
f=ctx.framebuffer([geo],depth)
out=ctx.simple_framebuffer((960,810))
p=ctx.program(vertex_shader="""#version 330
in vec3 point,normal;
in float idx;
out vec3 n;flat out float tag;
uniform vec3 right,up,eye;uniform vec2 origin;uniform float zoom;
void main(){
 vec2 xy=origin+zoom*vec2(dot(point,right),-dot(point,up));
 gl_Position=vec4(xy/vec2(480,405)-1.,-dot(point,eye)*.05,1.);
 n=normal;tag=idx;
}""",fragment_shader="""#version 330
in vec3 n;flat in float tag;
out vec4 data;
uniform vec3 eye;
void main(){
 vec3 norm=normalize(n);
 if(dot(norm,eye)<0.)norm=-norm;
 data=vec4(norm.xy,tag+(norm.z+1.)*.2,20.-40.*gl_FragCoord.z);
}""")
_SCENE_VERTEX="""#version 330
void main(){gl_Position=vec4(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.,0,1);}
"""
_SCENE_FRAGMENT="""#version 330
uniform vec3 right,up,eye,base;
uniform vec3 tint[8];
uniform float zoom,finish,selected,ground,fabric;
uniform vec2 origin;
uniform sampler2D tex;uniform sampler2D mtex;
uniform vec3 mats[8];uniform int nmats;
uniform vec4 blobs[32];uniform int count;
out vec4 col;
vec3 paint(vec2 pixel){
 vec2 uv=pixel/vec2(960,810);
 vec4 data=texture(tex,uv);
 float tag=floor(data.z);
 vec2 xy=(pixel-origin)/zoom;
 vec3 plane=right*xy.x-up*xy.y;
 vec3 color;
 if(tag==0.){
  float ezn=max(abs(eye.z),.06);
  float gz=smoothstep(.02,.12,abs(eye.z));
  vec2 world=(plane-eye*(plane.z/ezn)).xy;
  float rad=length((pixel-vec2(480,350))/630.);
  color=mix(vec3(.285,.301,.331),vec3(.113,.126,.152),smoothstep(.05,1.2,rad));
  if(gz>.001){
   vec2 grid=abs(fract(world*2.+.5)-.5)*zoom*.5;
   float line=min(grid.x,grid.y)*eye.z;
   color*=1.-.23*(1.-smoothstep(.02,.65,line))*(1.-finish);
   color=mix(color,vec3(.77,.26,.32),.65*(1.-smoothstep(.1,.86,abs(world.y)*zoom*eye.z))*(1.-finish));
   color=mix(color,vec3(.41,.68,.31),.65*(1.-smoothstep(.1,.86,abs(world.x)*zoom*eye.z))*(1.-finish));
  }
  float shadow=0.;
  for(int i=0;i<count;i++){
   vec4 b=blobs[i];vec2 d=(world-b.xy)/b.zw;
   shadow=max(shadow,.78*exp(-dot(d,d)*.8));
  }
  color*=1.-ground*shadow*gz;
  if(finish>1.5){
   float g=length((pixel-vec2(510,340))/740.);
   color=mix(vec3(.21,.32,.34),vec3(.048,.079,.097),smoothstep(0.,.98,g));
   vec2 floorP=world-vec2(.22,.21);
   float a=length(floorP*vec2(.72,1.));
   if(finish>2.5)color*=1.-.82*shadow-.36*exp(-a*a*.86);
   else color*=1.-.7*exp(-a*a*.79)-.2*exp(-abs(length(world)-.96)*13.);
  }
  // Tag zero cannot be selected and never receives a mesh outline.
  return color;
 }else{
  // These buffers are nearest-filtered at level zero, including across silhouettes.
  float mid=nmats>1?textureLod(mtex,uv,0.).x:0.;
  vec3 P=plane+eye*data.w;
  vec3 N=normalize(vec3(data.xy,fract(data.z)*5.-1.));
  vec3 baseC=tint[int(clamp(tag-1.,0.,7.))];
  vec3 albedo=(mid>.5&&int(mid+.5)<nmats&&int(mid+.5)<8)?mats[int(mid+.5)]:baseC;
  vec3 L=normalize(vec3(-.52,-.62,1.));
  float ao=0.;
  for(int k=0;k<16;k++){
   float a=2.39996*float(k);
   vec2 off=vec2(cos(a),sin(a))*(2.+float(k)*float(k)*.18);
   vec4 b=texture(tex,uv+off/vec2(960,810));
   if(b.z<1.)continue;
   vec3 diff=(right*off.x-up*off.y)/zoom+eye*(b.w-data.w);
   ao+=max(0.,dot(normalize(diff),N)-.09)*max(0.,1.-length(diff)*1.9);
  }
  float light=.56+.41*max(0.,dot(L,N))+.095*N.z+.05*sin(P.z*1.6-P.x*.76);
  color=albedo*light*(1.-min(.52,ao*.09));
  color+=mix(.34,.055,fabric)*pow(max(0.,dot(normalize(eye+L),N)),mix(34.,7.,fabric))+mix(.13,.022,fabric)*pow(1.-max(0.,dot(N,eye)),4.);
  color*=1.-ground*.24*exp(-abs(P.z)*15.);
  if(finish>1.5 && finish<2.5){
    if(tag==1. && abs(N.z)<.02)N=normalize(vec3(P.xy,0))*sign(dot(N.xy,P.xy));
    vec3 refl=reflect(-eye,N);
    float u=dot(N,normalize(vec3(-.68,-.74,.84)));
    float wall=dot(N.xy,P.xy)<-.3 ? .45+.28*P.z:1.;
    float edge=pow(1.-max(0.,dot(N,eye)),3.);
    color=albedo*(.45+.77*max(0.,u)+.22*N.z+.066*P.z)*wall*(1.-min(.55,ao*.12));
    color+=vec3(.37,.48,.49)*edge;
    color+=vec3(.8,.97,1.)*(.26*exp(-pow(abs(refl.x+.49)*7.,2.))+.33*exp(-pow(abs(refl.x+.66)*45.,2.)))*max(.0,-refl.y);
    color+=vec3(.63,.91,1.)*.38*pow(max(.0,dot(refl,normalize(vec3(.73,.49,.45)))),8.);
    color*=.7+.3*smoothstep(0.,.22,P.z);
  }
  if(tag==selected&&data.z-tag>.37&&selected>32.)color=mix(color,vec3(1.,.56,.18),.6);
 }
 for(int k=0;k<4;k++){
  vec2 off=vec2(cos(1.570796*k),sin(1.570796*k));
  vec4 side=textureLod(tex,uv+off*1.45/vec2(960,810),0.);
  if(selected>0.&&tag==selected&&floor(side.z)!=tag)return vec3(1.,.61,.19);
  if(tag>0.&&floor(side.z)==tag&&length(side.xy-data.xy)>.38&&side.w<data.w)color+=vec3(.092);
 }
 return color;
}
void main(){
 vec2 xy=gl_FragCoord.xy;
 col=vec4((paint(xy+vec2(.25,.25))+paint(xy+vec2(-.25,-.25))+paint(xy+vec2(.25,-.25))+paint(xy+vec2(-.25,.25)))*.25,1.);
}
"""
prog=ctx.program(vertex_shader=_SCENE_VERTEX,fragment_shader=_SCENE_FRAGMENT)
geo.filter=(gl.NEAREST,gl.NEAREST)
vao=ctx.vertex_array(prog,[])
buf=ctx.buffer(reserve=8000000)
mesh=ctx.vertex_array(p,[(buf,'3f 3f 1f','point','normal','idx')])
# 材质槽：单独一趟只写材质索引（8 位），主通道 data.z 的 tag/法线编码完全不变
matgeo=ctx.texture(wh,1,dtype='f4')
matgeo.filter=(gl.NEAREST,gl.NEAREST)
matf=ctx.framebuffer([matgeo],depth)
pmat=ctx.program(vertex_shader="""#version 330
in vec3 point;in float mat;
uniform vec3 right,up,eye;uniform vec2 origin;uniform float zoom;
flat out float m;
void main(){
 vec2 xy=origin+zoom*vec2(dot(point,right),-dot(point,up));
 gl_Position=vec4(xy/vec2(480,405)-1.,-dot(point,eye)*.05,1.);
 m=mat;
}""",fragment_shader="""#version 330
flat in float m;out vec4 t;
void main(){t=vec4(m,0.,0.,1.);}
""")
matbuf=ctx.buffer(reserve=1000000)
matmesh=ctx.vertex_array(pmat,[(matbuf,'3f 1f','point','mat')])
# Last payload uploaded to each buffer; identical geometry (camera-only moves, repeated
# static states) skips the CPU->GL copy while the draw still runs.
_mesh_payload=None
_mat_payload=None
_palette_payload=None
_mat_key=(None,None)
_last_pack=None
_last_render=None
_COLOR_CACHE_ENABLED=os.environ.get("MOTION_STUDIO_COLOR_CACHE","1")!="0"
_OVERLAY_CACHE_ENABLED=os.environ.get("MOTION_STUDIO_OVERLAY_CACHE","1")!="0"
_overlay_scene=None
_last_overlay_layer=None
_TERMINAL_FRAME_ENABLED=os.environ.get("MOTION_STUDIO_TERMINAL_FRAME","0")=="1"
_terminal_depth_closed=False
_OVERLAY_KEY_LIMIT=1<<20
_OVERLAY_SCENE_LIMIT=4<<20

class _FrozenRows(tuple):
 # Only film's owned, immutable geometry entries get this identity contract.
 pass

def _certify_rows(rows):
 # A read-only view can have a writable base. Never use that view's identity
 # as evidence of byte equality; direct caller inputs also take the old path.
 if all(isinstance(r,np.ndarray) and r.flags.owndata and not r.flags.writeable
        and r.dtype in (np.dtype('f'),np.dtype('d')) for r in rows):
  # The owning ndarray can re-enable writes. Snapshot to genuinely immutable
  # backing storage so aliases cannot invalidate identity-based packing.
  return _FrozenRows(np.frombuffer(r.tobytes(),dtype=r.dtype).reshape(r.shape) for r in rows)
 return rows

def _pack_rows(rows,materials):
 global _last_pack
 immutable=isinstance(rows,_FrozenRows) and all(not r.flags.writeable for r in rows)
 # Immutable backing prevents byte edits, but NumPy shape/dtype metadata
 # can still be reassigned. Check these tiny descriptors before identity reuse.
 layout=tuple((r.shape,r.strides,r.dtype.str) for r in rows) if immutable else None
 if immutable and _last_pack is not None and _last_pack[0] is rows and _last_pack[2]==layout:
  packed=_last_pack[1]
  if not materials or packed[2] is not None:
   perf.inc('gpu.mesh_pack_hit')
   return packed
 # No LRU: keep only the current certified geometry's payload, and drop it
 # when switching to mutable/new geometry. GL upload caching remains separate.
 _last_pack=None
 perf.inc('gpu.mesh_pack')
 a=(np.ascontiguousarray(np.vstack(rows,dtype='f')) if immutable
    else np.ascontiguousarray(np.vstack(rows),dtype='f'))
 if a.shape[1]<8:a=np.column_stack([a,np.zeros(len(a),'f')])
 packed=(len(a),a[:,:7].tobytes(),a[:,7].tobytes() if materials else None,
         bool(np.isfinite(a).all()))
 if immutable:_last_pack=(rows,packed,layout)
 return packed

def reset_upload_cache():
 global _mesh_payload,_mat_payload,_palette_payload,_mat_key,_last_pack,_last_render,_overlay_scene,_last_overlay_layer,_terminal_depth_closed
 # Reset retires the current depth generation as well as its cached payloads.
 _terminal_depth_closed=True
 _overlay_scene=_last_overlay_layer=None
 _mesh_payload=_mat_payload=_palette_payload=None
 _mat_key=(None,None)
 _last_pack=None
 _last_render=None
def _write_vertices(buffer,payload):
 # Respecify storage on the same GL buffer, so its VAO binding stays valid.
 # Reserve geometrically only on a new high-water mark, never on warm draws.
 needed=len(payload)
 if needed>buffer.size:
  buffer.orphan(max(needed,buffer.size*2))
 buffer.write(payload)

def _needs_material_pass(palette):
 # Slot 0 is the base tint; only slots 1..7 can override it.
 return len(palette)>1

def _crop_box(crop,width,height,kind):
 x0,y0,x1,y1=crop
 if not (0<=x0<x1<=width and 0<=y0<y1<=height):
  raise ValueError(f"Invalid {kind} crop")
 return x0,y0,x1,y1

def _image_from_pixels(pixels,crop):
 if crop is None:return Image.frombytes('RGB',out.size,pixels)
 x0,y0,x1,y1=crop
 im=Image.new('RGB',out.size)
 im.paste(Image.frombytes('RGB',(x1-x0,y1-y0),pixels),(x0,y0))
 return im

def _prepare_scene(rows,right,up,eye,origin,zoom,base,finish,selected,ground,blobs,tints=None,palette=(),*,crop=None,fabric=False,reuse_live=False):
 # Shared by real rendering and the read-only dependency census.
 global _last_pack
 use_materials=_needs_material_pass(palette)
 if not rows:_last_pack=None
 count,payload,mat_ids,finite=_pack_rows(rows,use_materials) if rows else (0,b'',None,True)
 m=np.zeros((8,3),'f')
 if palette:m[:min(8,len(palette))]=np.array(palette[:8],'f').reshape(-1,3)
 pal=m.tobytes()
 tt=np.empty((8,3),'f');tt[:]=base
 # The shader clamps tag-1 to slots 0..7, so scenes with more than 8 objects must not overrun tt.
 for j,c in enumerate((tints or [])[:8]):tt[j]=c
 tint_bytes=tt.tobytes()
 b=np.zeros((32,4),'f');b[:len(blobs)]=np.array(blobs).reshape(-1,4)
 blob_bytes=b.tobytes()
 key=None
 if reuse_live and finite:
  values=(*right,*up,*eye,*origin,zoom,finish,selected,ground,float(fabric))
  # ModernGL Uniform.value packs float uniforms with native struct.pack.
  # Use that same conversion, not approximate numeric equality or a digest.
  try:inputs=struct.pack(f'{len(values)}f',*values) if all(map(isfinite,values)) else None
  except (OverflowError,struct.error):inputs=None
  if inputs is not None and np.isfinite(m).all() and np.isfinite(tt).all() and np.isfinite(b).all():
   # This is the exact Float32 uniform/attribute stream consumed by GL,
   # including signs of zero, material/crop and the currently live resources.
   key=(id(ctx),id(p),id(pmat),id(prog),id(mesh),id(matmesh),id(vao),id(out),id(f),id(matf),
        id(depth),id(buf),id(matbuf),id(geo),id(matgeo),id(linesbuf),out.size,crop,count,payload,mat_ids,inputs,
        min(8,len(palette)),len(blobs),pal,tint_bytes,blob_bytes)
 return count,payload,mat_ids,pal,tint_bytes,blob_bytes,key

def render(rows,right,up,eye,origin,zoom,base,finish,selected,ground,blobs,tints=None,palette=(),*,crop=None,fabric=False,reuse_live=False,_prepared=None):
 global _mesh_payload,_mat_payload,_palette_payload,_mat_key,_last_render,_last_pack,_overlay_scene,_last_overlay_layer
 global _terminal_depth_closed
 _terminal_depth_closed=True
 previous=_last_render
 previous_overlay=_last_overlay_layer
 _overlay_scene=_last_overlay_layer=None
 # Invalidate before any operation which may change depth/color state. Publish
 # only after a successful readback. Direct callers take the uncached path.
 _last_render=None
 if crop is not None:
  x0,y0,x1,y1=_crop_box(crop,out.width,out.height,"render")
  crop=(x0,y0,x1,y1)
  window=(x0,y0,x1-x0,y1-y0)
 use_materials=_needs_material_pass(palette)
 count,payload,mat_ids,pal,tint_bytes,blob_bytes,key=_prepared if _prepared is not None else _prepare_scene(
  rows,right,up,eye,origin,zoom,base,finish,selected,ground,blobs,tints,palette,crop=crop,fabric=fabric,
  reuse_live=reuse_live and (_COLOR_CACHE_ENABLED or _OVERLAY_CACHE_ENABLED))
 # Overlay shares the depth renderbuffer and can write depth. Always
 # redraw geometry even on an exact color hit; only raw RGB is reusable.
 color_hit=previous[1] if _COLOR_CACHE_ENABLED and key is not None and previous is not None and key==previous[0] else None
 def publish_overlay_scene():
  global _overlay_scene,_last_overlay_layer
  # Admission is limited to the first overlay after a successfully reset depth
  # generation. A different/unkeyed/failed render cannot inherit a layer.
  if _OVERLAY_CACHE_ENABLED and key is not None and len(payload)+len(mat_ids or b'')<=_OVERLAY_SCENE_LIMIT:
   _overlay_scene=key
   if previous_overlay is not None and previous_overlay[0][0]==key:
    _last_overlay_layer=previous_overlay
 perf.inc('gpu.render')
 for pr in (p,prog,pmat) if use_materials else (p,prog):
  for k,v in dict(right=right,up=up,eye=eye,origin=origin,zoom=zoom).items():pr[k].value=tuple(v) if k!='zoom' else v
 perf.inc('gpu.scene_depth_build')
 f.use();f.clear();ctx.enable(gl.DEPTH_TEST)
 if rows:
  if payload!=_mesh_payload:
   perf.inc('gpu.mesh_upload');perf.inc('gpu.mesh_vertices',count)
   _mesh_payload=None
   _write_vertices(buf,payload);_mesh_payload=payload
  mesh.render(vertices=count)
  # Both geometry passes use the same positions and depth transform. The
  # main geometry depth is already available to the overlay if there are no materials.
  if use_materials:
   perf.inc('gpu.material_pass')
   matf.use();matf.clear(depth=1.,color=(0.,0.,0.,0.))
   # A material buffer depends on mesh positions and material IDs, not the camera.
   if _mat_key[0] is not _mesh_payload or _mat_key[1]!=mat_ids:
    perf.inc('gpu.material_pack')
    xyz=np.frombuffer(payload,dtype='f').reshape(count,7)[:,:3]
    matpayload=np.column_stack((xyz,np.frombuffer(mat_ids,dtype='f'))).tobytes()
    if matpayload!=_mat_payload:
     perf.inc('gpu.mat_upload')
     _mat_key=(None,None);_mat_payload=None
     _write_vertices(matbuf,matpayload);_mat_payload=matpayload
    _mat_key=(_mesh_payload,mat_ids)
   matmesh.render(vertices=count)
 ctx.disable(gl.DEPTH_TEST);out.use();geo.use();matgeo.use(location=1)
 for k,v in dict(finish=finish,selected=selected,ground=ground,fabric=float(fabric),count=len(blobs),nmats=min(8,len(palette))).items():prog[k].value=v
 prog['mtex'].value=1
 if pal!=_palette_payload:
  perf.inc('gpu.material_data')
  _palette_payload=None
  prog['mats'].write(pal);_palette_payload=pal
 prog['tint'].write(tint_bytes)
 prog['blobs'].write(blob_bytes)
 if color_hit is not None:
  perf.inc('gpu.fullscreen_cache_hit')
  im=_image_from_pixels(color_hit,crop)
  _last_render=(key,color_hit)
  publish_overlay_scene()
  _terminal_depth_closed=False
  return im
 perf.inc('gpu.fullscreen_draw')
 if crop is None:
  vao.render(vertices=3)
  perf.inc('gpu.fullscreen_pixels',out.width*out.height)
  perf.inc('gpu.readback')
  perf.inc('gpu.readback_bytes',out.width*out.height*3)
  pixels=out.read(components=3,alignment=1)
  im=_image_from_pixels(pixels,crop)
  if _COLOR_CACHE_ENABLED and key is not None:_last_render=(key,pixels)
  publish_overlay_scene()
  _terminal_depth_closed=False
  return im
 # Only the final color pass is clipped. Lighting still samples full geometry,
 # and the overlay still depth-tests against the full-sized depth buffer.
 try:
  out.scissor=window
  vao.render(vertices=3)
 finally:
  out.scissor=None
 w,h=window[2:]
 perf.inc('gpu.fullscreen_pixels',w*h)
 perf.inc('gpu.readback')
 perf.inc('gpu.readback_bytes',w*h*3)
 pixels=out.read(viewport=window,components=3,alignment=1)
 im=_image_from_pixels(pixels,crop)
 if _COLOR_CACHE_ENABLED and key is not None:_last_render=(key,pixels)
 publish_overlay_scene()
 _terminal_depth_closed=False
 return im
overlay_tex=ctx.texture(wh,4)
clearbuf=ctx.framebuffer([overlay_tex])
linesbuf=ctx.framebuffer([overlay_tex],depth)
shader=ctx.program(vertex_shader="""#version 330
in vec3 pt;
uniform vec3 right,up,eye;uniform vec2 origin;uniform float zoom,bias;
void main(){
 vec2 xy=origin+zoom*vec2(dot(pt,right),-dot(pt,up));
 gl_Position=vec4(xy/vec2(480,405)-1.,-dot(pt,eye)*.05-bias,1.);
}""",fragment_shader="""#version 330
uniform vec4 rgba;
uniform int dotmode;
out vec4 col;
void main(){if(dotmode==1&&length(gl_PointCoord-vec2(.5))>.5)discard;col=rgba;}
""")
vbo=ctx.buffer(reserve=800000)
lines=ctx.vertex_array(shader,[(vbo,'3f','pt')])
def _overlay_window(im,points):
 # Project a conservative bound in output pixels; do not change GL's raster or depth.
 if (im.size!=(wh[0]//2,wh[1]//2) or points.dtype!=np.float64
     or points.ndim!=2 or points.shape[1]!=3 or not len(points)
     or not np.isfinite(points).all()):return None
 peak=np.abs(points).max()
 ox,oy=p['origin'].value;z=p['zoom'].value
 right,up=p['right'].value,p['up'].value
 if (peak>10000 or not np.isfinite((ox,oy,z,*right,*up)).all()
     or max(abs(ox),abs(oy),abs(z)*peak)>100000
     or max(map(abs,(*right,*up)))>2):return None
 x=ox+z*np.einsum('ij,j->i',points,right)
 y=oy-z*np.einsum('ij,j->i',points,up)
 # Each projected term is bounded (|zoom|*peak <= 1e5, axis <= 2);
 # even 16 float32 epsilons times 7e5 is < 1.34 output pixels.
 # Add the 7-source-pixel point radius and filtering inside this 12-pixel margin.
 x0,x1=max(0,floor(x.min())-12),min(im.width,ceil(x.max())+12)
 y0,y1=max(0,floor(y.min())-12),min(im.height,ceil(y.max())+12)
 if x0>=x1 or y0>=y1:return None
 viewport=_overlay_read_window((x0,y0,x1,y1))
 if 2*viewport[2]*viewport[3]>=wh[0]*wh[1]:return None
 return viewport,(x0,y0,x1,y1)


def _overlay_read_window(bounds):
 # Preserve the full-frame 2:1 resize phase and bilinear support.
 x0,y0,x1,y1=bounds
 sx,sy=max(0,2*x0-4),max(0,2*y0-4)
 return sx,sy,min(wh[0],2*x1+4)-sx,min(wh[1],2*y1+4)-sy


def _overlay_payload_key(im,points,edges,faces,sel,mode,crop):
 # Use original point precision, not just their uploaded Float32 bytes:
 # sub-ulp changes can shift the conservative crop and bilinear resize phase.
 if (im.size!=(wh[0]//2,wh[1]//2) or im.mode!='RGB' or type(points) is not np.ndarray or points.dtype not in (np.dtype('f'),np.dtype('d'))
     or points.ndim!=2 or points.shape[1]!=3 or type(edges) is not np.ndarray or edges.dtype.kind not in ('i','u') or edges.ndim!=2 or edges.shape[1]!=2
     or type(faces) is not list or type(sel) is not list or len(sel)!=3 or type(mode) is not str or len(mode)>16):return None
 budget=_OVERLAY_KEY_LIMIT-points.nbytes-edges.nbytes
 if budget<0 or not np.isfinite(points).all():return None
 def groups(items):
  nonlocal budget
  result=[]
  for row in items:
   if type(row) is not list:return None
   budget-=64+8*len(row)
   if budget<0 or not all(type(i) is int and -(1<<63)<=i<(1<<63) for i in row):return None
   result.append(struct.pack(f'{len(row)}q',*row))
  return tuple(result)
 polygons=groups(faces);selection=groups(sel)
 if polygons is None or selection is None:return None
 return (im.size,im.mode,points.shape,points.dtype.str,points.strides,points.tobytes(),edges.shape,edges.dtype.str,edges.strides,edges.tobytes(),polygons,selection,mode,crop)

def _overlay_cache_key(scene,im,points,edges,faces,sel,mode,crop):
 if scene is None:return None
 payload=_overlay_payload_key(im,points,edges,faces,sel,mode,crop)
 if payload is None:return None
 return (scene,id(overlay_tex),id(clearbuf),id(linesbuf),id(shader),id(lines),id(vbo),payload)

def _paste_cached_overlay(im,entry):
 _,size,offset,rgba=entry
 layer=Image.frombytes('RGBA',size,rgba)
 im.paste(layer,offset,layer)

def render_terminal(rows,right,up,eye,origin,zoom,base,finish,selected,ground,blobs,tints=None,palette=(),*,crop=None,fabric=False,reuse_live=True,overlay_args=None):
 """Own a complete zero-or-one overlay scene. No live depth escapes this call."""
 global _terminal_depth_closed,_last_render,_last_overlay_layer,_overlay_scene
 args=(rows,right,up,eye,origin,zoom,base,finish,selected,ground,blobs,tints,palette)
 completed=False
 try:
  prepared=None
  if _TERMINAL_FRAME_ENABLED and reuse_live and _COLOR_CACHE_ENABLED:
   if crop is not None:crop=_crop_box(crop,out.width,out.height,'render')
   prepared=_prepare_scene(*args,crop=crop,fabric=fabric,reuse_live=True)
   key=prepared[-1]
   if key is not None and _last_render is not None and key==_last_render[0]:
    im=_image_from_pixels(_last_render[1],crop)
    admitted=_OVERLAY_CACHE_ENABLED and len(prepared[1])+len(prepared[2] or b'')<=_OVERLAY_SCENE_LIMIT
    layer=_last_overlay_layer if admitted else None
    if overlay_args is None or (layer is not None and _overlay_cache_key(key,im,*overlay_args,crop)==layer[0]):
     if overlay_args is not None:
      _paste_cached_overlay(im,layer)
      perf.inc('gpu.overlay');perf.inc('gpu.overlay_cache_hit');perf.inc('gpu.terminal_overlay_hit')
     elif not admitted:_last_overlay_layer=None
     perf.inc('gpu.render');perf.inc('gpu.fullscreen_cache_hit');perf.inc('gpu.terminal_frame_hit')
     completed=True
     return im
  if prepared is None:im=render(*args,crop=crop,fabric=fabric,reuse_live=reuse_live)
  else:im=render(*args,crop=crop,fabric=fabric,reuse_live=reuse_live,_prepared=prepared)
  if overlay_args is not None:overlay(im,*overlay_args,crop=crop)
  completed=True
  return im
 finally:
  _terminal_depth_closed=True
  _overlay_scene=None
  if not completed:_last_render=_last_overlay_layer=None

def _paste_overlay(im,points,crop=None):
 # A known consumer crop bounds the necessary readback without projecting points.
 # Keep the full raster/depth; the halo allows lines crossing the crop to filter normally.
 window=_overlay_window(im,points) if crop is None else (_overlay_read_window(crop),crop)
 perf.inc('gpu.overlay_readback')
 if window is None:
  perf.inc('gpu.overlay_readback_bytes',wh[0]*wh[1]*4)
  layer=Image.frombytes('RGBA',wh,overlay_tex.read()).resize(im.size,Image.Resampling.BILINEAR)
  offset=(0,0)
 else:
  (sx,sy,sw,sh),(x0,y0,x1,y1)=window
  perf.inc('gpu.overlay_readback_bytes',sw*sh*4)
  rgba=linesbuf.read(viewport=(sx,sy,sw,sh),components=4,alignment=1)
  layer=Image.frombytes('RGBA',(sw,sh),rgba).resize(
   (x1-x0,y1-y0),Image.Resampling.BILINEAR,box=(2*x0-sx,2*y0-sy,2*x1-sx,2*y1-sy))
  offset=(x0,y0)
 perf.inc('gpu.overlay_resize')
 im.paste(layer,offset,layer)
 return layer,offset

def _finish_overlay(im,points,crop,cache):
 global _last_overlay_layer
 # The raster and its depth effects have already happened even on a cache
 # hit. Reconstruct only the private straight-alpha layer, not composited RGB.
 if cache is not None:
  key,previous=cache
  if previous is not None and key==previous[0]:
   _paste_cached_overlay(im,previous)
   _last_overlay_layer=previous
   perf.inc('gpu.overlay_cache_hit')
   return
 layer,offset=_paste_overlay(im,points,crop)
 if cache is not None:
  _last_overlay_layer=(cache[0],layer.size,offset,layer.tobytes())

def overlay(im,points,edges,faces,sel,mode,*,crop=None):
 global _last_render,_overlay_scene,_last_overlay_layer,_terminal_depth_closed
 if _terminal_depth_closed:raise RuntimeError("Terminal scene has no live depth; render before overlay")
 # Every overlay consumes this opportunity, including an unkeyed or failed
 # one. A second overlay on the same depth generation may see depth writes.
 scene,previous=_overlay_scene,_last_overlay_layer
 _overlay_scene=_last_overlay_layer=None
 try:return _overlay(im,points,edges,faces,sel,mode,crop=crop,scene=scene,previous=previous)
 except BaseException:
  # An interrupted depth-tested overlay is not an eligible live state.
  _terminal_depth_closed=True
  _last_render=_last_overlay_layer=None
  try:ctx.depth_mask=True;ctx.disable(gl.DEPTH_TEST)
  except Exception:pass
  raise
def _overlay(im,points,edges,faces,sel,mode,*,crop=None,scene=None,previous=None):
 if crop is not None:
  if im.size!=(wh[0]//2,wh[1]//2):raise ValueError("Invalid overlay crop")
  crop=_crop_box(crop,im.width,im.height,"overlay")
 key=_overlay_cache_key(scene,im,points,edges,faces,sel,mode,crop)
 cache=(key,previous) if key is not None else None
 perf.inc('gpu.overlay')
 perf.inc('gpu.overlay_raster')
 clearbuf.use();clearbuf.clear();linesbuf.use();ctx.enable(gl.DEPTH_TEST);ctx.depth_mask=False
 for k in ['right','up','eye','origin','zoom']:shader[k].value=p[k].value
 def draw(lst,kind,col,size,bias):
  if len(lst)==0:return
  shader['bias'].value=bias;shader['rgba'].value=col;shader['dotmode'].value=int(kind==gl.POINTS)
  if kind==gl.LINES:ctx.line_width=size
  if kind==gl.POINTS:ctx.point_size=size
  a=np.array(lst,dtype='f').reshape(-1,3);_write_vertices(vbo,a.tobytes());lines.render(mode=kind,vertices=len(a))
 # 纯线框网格（尚无面）在暗色背景上用浅色线框，避免黑线看不见
 black=(.06,.066,.076,1) if len(faces) else (.66,.72,.80,1);gold=(1.,.54,.095,1) if mode!='PREVIEW' else (1.,.88,.06,1)
 triangles=[]
 if mode!='WIRE':
  for j in sel[2]:
   face=faces[j]
   triangles.extend([[points[face[0]],points[x],points[y]] for x,y in zip(face[1:],face[2:])])
 draw(triangles,gl.TRIANGLES,(1.,.52,.12,.49),1,.00003)
 draw(points[edges],gl.LINES,black,2,.00048)
 if mode=='WIRE':
  # 布线检查：亮色半透明线框直接叠在实体表面上
  draw(points[edges],gl.LINES,(.90,.94,1.,.62),1.5,.0009)
  ctx.disable(gl.DEPTH_TEST);ctx.depth_mask=True
  _finish_overlay(im,points,crop,cache)
  return
 draw(points[edges[sel[1]]],gl.LINES,gold,6 if mode in ('EDGE','PREVIEW') and len(sel[1])<=32 else 2.6,.00085)
 if mode in ('TAB','VERT'):
  draw(points,gl.POINTS,black,10,.0016)
  draw(points[sel[0]],gl.POINTS,gold,14,.002)
 if mode=='FACE':
  draw([points[face].mean(0) for face in faces],gl.POINTS,black,7,.0008)
  draw([points[faces[j]].mean(0) for j in sel[2]],gl.POINTS,gold,10,.001)
 ctx.disable(gl.DEPTH_TEST);ctx.depth_mask=True
 _finish_overlay(im,points,crop,cache)
