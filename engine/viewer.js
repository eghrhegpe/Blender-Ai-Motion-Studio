const canvas=document.querySelector('#model'), gl=canvas.getContext('webgl2',{antialias:true,alpha:true})
let initialized=false
function show(n,pose){
 initialized=true
 canvas.dataset.step=n
 if(!gl){document.querySelector('#help').textContent='请启用 WebGL 2 硬件加速';return}
 viewport.load(n,pose)
}
const viewport=gl&&(()=>{
 const [pieces,frames]=geometry, program=gl.createProgram()
 function shader(type,source){
  const s=gl.createShader(type)
  gl.shaderSource(s,'#version 300 es\n'+source)
  gl.compileShader(s)
  if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s))
  gl.attachShader(program,s)
 }
 shader(gl.VERTEX_SHADER,`
 layout(location=0) in vec3 pos;
 uniform vec3 center,r,u,eye,scale;
 uniform vec2 pan;
 out vec3 point;
 void main(){
   point=pos-center;
   vec3 q=vec3(dot(point,r),dot(point,u),-dot(point,eye))*scale;
   gl_Position=vec4(q.xy+pan,q.z,1.);
   gl_PointSize=6.;
 }`)
 shader(gl.FRAGMENT_SHADER,`
 precision highp float;
 in vec3 point;
 uniform vec3 tint,eye;
 uniform bool solid;
 uniform float opacity;
 out vec4 color;
 void main(){
  float light=1.;
  if(solid){
   vec3 n=normalize(cross(dFdx(point),dFdy(point)));
   light=.57+.4*max(dot(n,normalize(vec3(-.45,-.38,.83))),0.)+.09*abs(dot(n,eye));
  }
  color=vec4(light*tint,opacity);
 }`)
 gl.linkProgram(program)
 if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program))
 gl.useProgram(program)
 const uniforms={}
 const loc=k=>Object.hasOwn(uniforms,k)?uniforms[k]:uniforms[k]=gl.getUniformLocation(program,k)
 const dynamicBuffer=gl.createBuffer(), bound={buffer:null}
 function useBuffer(buffer){
  if(buffer===bound.buffer)return
  gl.bindBuffer(gl.ARRAY_BUFFER,buffer)
  gl.vertexAttribPointer(0,3,gl.FLOAT,false,0,0)
  bound.buffer=buffer
 }
 gl.enableVertexAttribArray(0)
 gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LEQUAL);gl.polygonOffset(1,1)
 let az,el,zoom,pan,frame,center,radius,batches=[],staticPart=null,plan=[],wire=false,solo=false
 const stats={loads:0,cacheHits:0,builds:0,sceneBuilds:0,sceneHits:0,uploads:0,uploadBytes:0,
  uploadBytesMax:0,staticUploads:0,staticUploadBytes:0,dynamicUploads:0,dynamicUploadBytes:0,
  staticGpuBytes:0,peakStaticGpuBytes:0,pieceBoundsBuilds:0,pieceTriBuilds:0,pieceEdgeBuilds:0,
  pieceFlatBytes:0,pieceBytes:0,sceneBytes:0,scratchCapacityBytes:0,evictions:0,peakCacheBytes:0}
 function notePeak(){
  const total=stats.pieceBytes+stats.sceneBytes+stats.scratchCapacityBytes
  if(total>stats.peakCacheBytes)stats.peakCacheBytes=total
 }
 // Course arrays are immutable and the geometry pool interns equal components.
 // Cache by both coordinates and indices, not by snapshot key or shape alone.
 const positionCache=new WeakMap(),pieceCache=new WeakMap()
 const sceneCache=new Map(),SCENE_CACHE_MAX=4
 let scratch=null
 function pieceData(key){
  const row=pieces[key]
  const cached=pieceCache.get(row)
  if(cached)return cached
  const [base,edges,tris]=row
  let pos=positionCache.get(base)
  if(!pos){
   stats.pieceBoundsBuilds++
   const lo=[Infinity,Infinity,Infinity],hi=lo.map(x=>-x)
   for(const p of base)for(let k=0;k<3;k++){lo[k]=Math.min(lo[k],p[k]);hi[k]=Math.max(hi[k],p[k])}
   pos={lo,hi,tris:new WeakMap(),edges:new WeakMap()}
   positionCache.set(base,pos)
  }
  let triFlat=pos.tris.get(tris)
  if(!triFlat){
   stats.pieceTriBuilds++
   triFlat=new Float32Array(tris.length*9)
   for(let f=0;f<tris.length;f++){
    const t=tris[f],a=t[0],b=t[1],c=t[2],av=base[a],bv=base[b],cv=base[c]
    const fi=f*9
    triFlat[fi]=av[0];triFlat[fi+1]=av[1];triFlat[fi+2]=av[2]
    triFlat[fi+3]=bv[0];triFlat[fi+4]=bv[1];triFlat[fi+5]=bv[2]
    triFlat[fi+6]=cv[0];triFlat[fi+7]=cv[1];triFlat[fi+8]=cv[2]
   }
   stats.pieceFlatBytes+=triFlat.byteLength
   stats.pieceBytes+=triFlat.byteLength
   notePeak()
   pos.tris.set(tris,triFlat)
  }
  let edgeFlat=pos.edges.get(edges)
  if(!edgeFlat){
   stats.pieceEdgeBuilds++
   edgeFlat=new Float32Array(edges.length*6)
   for(let j=0;j<edges.length;j++){
    const e=edges[j],a=base[e[0]],b=base[e[1]],fi=j*6
    edgeFlat[fi]=a[0];edgeFlat[fi+1]=a[1];edgeFlat[fi+2]=a[2]
    edgeFlat[fi+3]=b[0];edgeFlat[fi+4]=b[1];edgeFlat[fi+5]=b[2]
   }
   stats.pieceFlatBytes+=edgeFlat.byteLength
   stats.pieceBytes+=edgeFlat.byteLength
   notePeak()
   pos.edges.set(edges,edgeFlat)
  }
  const g={base,edges,tris,triFlat,edgeFlat,lo:pos.lo,hi:pos.hi}
  pieceCache.set(row,g);return g
 }
 function sceneData(key,objects){
  if(!objects.length)return {tri:new Float32Array(0),edge:new Float32Array(0),hasBounds:false,lo:null,hi:null}
  const cached=sceneCache.get(key)
  if(cached){sceneCache.delete(key);sceneCache.set(key,cached);stats.sceneHits++;return cached}
  stats.sceneBuilds++
  const gs=objects.map(([k])=>pieceData(k))
  let triLen=0,edgeLen=0,lo=[Infinity,Infinity,Infinity],hi=lo.map(x=>-x)
  for(const g of gs){
   triLen+=g.triFlat.length;edgeLen+=g.edgeFlat.length
   for(let k=0;k<3;k++){lo[k]=Math.min(lo[k],g.lo[k]);hi[k]=Math.max(hi[k],g.hi[k])}
  }
  const tri=new Float32Array(triLen),edge=new Float32Array(edgeLen)
  let to=0,eo=0
  for(const g of gs){tri.set(g.triFlat,to);to+=g.triFlat.length;edge.set(g.edgeFlat,eo);eo+=g.edgeFlat.length}
  const scene={tri,edge,hasBounds:true,lo,hi,buffer:null,gpuBytes:0}
  sceneCache.set(key,scene)
  stats.sceneBytes+=tri.byteLength+edge.byteLength
  notePeak()
  while(sceneCache.size>SCENE_CACHE_MAX){
   const [oldKey,old]=sceneCache.entries().next().value
   sceneCache.delete(oldKey)
   if(old.buffer){
    gl.deleteBuffer(old.buffer)
    stats.staticGpuBytes-=old.gpuBytes
    old.buffer=null;old.gpuBytes=0
   }
   stats.sceneBytes-=old.tri.byteLength+old.edge.byteLength
   stats.evictions++
  }
  return scene
 }
 function sceneBuffer(scene){
  if(!scene.tri.length&&!scene.edge.length)return null
  if(!scene.buffer){
   const data=new Float32Array(scene.tri.length+scene.edge.length)
   data.set(scene.tri,0);data.set(scene.edge,scene.tri.length)
   const buffer=gl.createBuffer();useBuffer(buffer)
   const bytes=data.byteLength
   gl.bufferData(gl.ARRAY_BUFFER,data,gl.STATIC_DRAW)
   scene.buffer=buffer;scene.gpuBytes=bytes
   stats.staticUploads++;stats.staticUploadBytes+=bytes
   stats.uploads++;stats.uploadBytes+=bytes
   if(bytes>stats.uploadBytesMax)stats.uploadBytesMax=bytes
   stats.staticGpuBytes+=bytes
   if(stats.staticGpuBytes>stats.peakStaticGpuBytes)stats.peakStaticGpuBytes=stats.staticGpuBytes
  }
  return {buffer:scene.buffer,triLen:scene.tri.length/3,edgeLen:scene.edge.length/3}
 }
 const btn=id=>document.querySelector('#'+id)
 let auto=true,guide=null,depth=1,manual=false
 const reduced=matchMedia('(prefers-reduced-motion: reduce)')
 const steps=geometry[2].steps
 const assist=createAssist(canvas,btn('help'))
 let surface,targets3d=[],result,assistView
 let wide=0,baseDepth=1,buffered=null
 canvas.addEventListener('webglcontextlost',event=>{
  if(event?.preventDefault)event.preventDefault()
  buffered=null
  for(const scene of sceneCache.values()){scene.buffer=null;scene.gpuBytes=0}
  stats.staticGpuBytes=0
 })
 function travel(f,force=false){
  const [n,pose]=frame
  if(!auto||!pose||!center)return
  const next=cameraAt(steps,n,f,reduced.matches)
  const change=steps[n].result
  const completed=change&&f>=change.frame&&pose[2]===change.after?change:null
  if(!force&&next===guide&&completed===result&&(!targets3d.length||reduced.matches))return
  result=completed
  guide=next
  center=guide.center;radius=guide.radius
  depth=Math.max(baseDepth,guide.fit||radius)
  wide=guide.context??+!!guide.overview
  if(!manual)orient()
  if(!force)draw()
 }
 function orient(){
  const [a,e]=exercise?.view||guide?.view||[32,26]
  az=a*Math.PI/180;el=e*Math.PI/180
 }
 function reset(){manual=false;orient();zoom=1;pan=[0,0];draw()}
 // Course pieces are immutable; migration questions explicitly replace one piece.
 function replacePiece(key,rows){
  pieces[key]=rows
  for(const scene of sceneCache.values())if(scene.buffer){
   gl.deleteBuffer(scene.buffer)
   scene.buffer=null;scene.gpuBytes=0
  }
  sceneCache.clear()
  stats.sceneBytes=0;stats.staticGpuBytes=0
  buffered=null
 }
 function load(n,pose){
  stats.loads++
  frame=[n,pose]
  targets3d=[];result=null
  assistView=null
  assist.clear()
  const all=pose?(pose[2]?frames[pose[2]-1]:[]):frames.at(-1),objects=solo?all.slice(-1):all
  const hint=!exercise?.view&&auto&&pose&&cameraAt(steps,n,displayed,reduced.matches)
  guide=hint&&all.at(-1)?.[1]===hint.name?hint:null
  if(!manual)orient()
  wide=0
  if(!all.length){
   buffered=null;center=null;batches=[];staticPart=null;plan=[]
   gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT)
   btn('object').textContent='空场景'
   return
  }
  // Keep just the geometry in the current GPU buffer. Wrong/duplicate answers
  // change feedback, but not the pose, guide, isolation or selection bins.
  const targetEdges=exercise?.edges||guide?.edges||[]
  const key=[n,pose,solo,guide,exercise,exercise?.round,
   targetEdges.length,...targetEdges,...(exercise?.picked||[])]
  if(buffered&&key.length===buffered.key.length&&key.every((value,j)=>value===buffered.key[j])){
   stats.cacheHits++
   center=buffered.center;radius=buffered.radius
   surface=buffered.surface;targets3d=buffered.targets3d
   staticPart=buffered.staticPart;batches=buffered.batches;plan=buffered.plan
  }else{
   stats.builds++
   buffered=null
   let lo=[Infinity,Infinity,Infinity],hi=lo.map(x=>-x)
   const active=!!pose
   // Non-active objects are a pure function of the snapshot: compile their
   // flattened triangle/edge payloads once and reuse them across pose changes.
   let sceneKey=null,staticObjects=objects
   if(active){
    if(solo)staticObjects=[]
    else{sceneKey='p:'+pose[2];staticObjects=objects.slice(0,-1)}
   }else sceneKey=(solo?'solo:':'all:')+(pose?pose[2]:'preview')
   const scene=sceneData(sceneKey,staticObjects)
   const staticGhost=active&&!!guide
   const counts=[0,0,0,0,0,0,0,0,0,0]
   if(scene.hasBounds)for(let k=0;k<3;k++){lo[k]=scene.lo[k];hi[k]=scene.hi[k]}
   let verts=null,g=null,tris=null,edges=null,vs=[],es=[],fs=[],targets=new Set(),picked=null
   if(active){
    const [key,name]=objects.at(-1)
    g=pieceData(key)
    tris=g.tris;edges=g.edges
    verts=pose[3]||g.base
    ;[vs,es,fs]=pose[4]||[[],[],[]]
    const faces=new Set(fs),lines=new Set(es)
    targets=new Set(pose[2]===n+1?targetEdges:[])
    picked=exercise?.picked
    if(targets.size){
     surface=[verts,tris,edges]
     for(const j of targets)targets3d.push(edges[j].map(k=>verts[k]))
    }
    if(verts===g.base){
     for(let k=0;k<3;k++){lo[k]=Math.min(lo[k],g.lo[k]);hi[k]=Math.max(hi[k],g.hi[k])}
    }else{
     for(const p of verts)for(let k=0;k<3;k++){lo[k]=Math.min(lo[k],p[k]);hi[k]=Math.max(hi[k],p[k])}
    }
    for(let i=0;i<tris.length;i++)counts[faces.has(tris[i][3])&&!exercise?2:1]+=9
    for(let j=0;j<edges.length;j++){
     const bin=targets.has(j)?(picked?.has(j)?9:exercise?.round?3:8):!exercise&&lines.has(j)?4:3
     counts[bin]+=6
    }
    if(!exercise)counts[5]+=vs.length*3
   }
   // Keep translation and uniform scaling visible even for a single object.
   if(pose){
    for(const index of [n-1,n]){
     if(index<0)continue
     const [key,name]=frames[index].at(-1)
     if(solo&&name!==all.at(-1)[1])continue
     const pg=pieceData(key)
     for(let k=0;k<3;k++){lo[k]=Math.min(lo[k],pg.lo[k]);hi[k]=Math.max(hi[k],pg.hi[k])}
    }
   }
   center=lo.map((x,k)=>(x+hi[k])/2)
   radius=Math.max(.00001,Math.hypot(...hi.map((x,k)=>x-lo[k]))/2)
   const start=new Array(10);let total=0
   for(let k=0;k<10;k++){start[k]=total;total+=counts[k]}
   if(total&&(!scratch||scratch.length<total)){
    scratch=new Float32Array(total)
    stats.scratchCapacityBytes=scratch.byteLength
    notePeak()
   }
   const pos=start.slice()
   if(active){
    const faces=new Set(fs),lines=new Set(es)
    if(verts===g.base&&(exercise||!faces.size)){
     scratch.set(g.triFlat,pos[1]);pos[1]+=g.triFlat.length
    }else{
     const base=g.triFlat
     for(let i=0;i<tris.length;i++){
      const bin=faces.has(tris[i][3])&&!exercise?2:1,p=pos[bin]
      if(verts===g.base){const fi=i*9
       scratch[p]=base[fi];scratch[p+1]=base[fi+1];scratch[p+2]=base[fi+2]
       scratch[p+3]=base[fi+3];scratch[p+4]=base[fi+4];scratch[p+5]=base[fi+5]
       scratch[p+6]=base[fi+6];scratch[p+7]=base[fi+7];scratch[p+8]=base[fi+8]
      }else{
       const t=tris[i],a=verts[t[0]],b=verts[t[1]],c=verts[t[2]]
       scratch[p]=a[0];scratch[p+1]=a[1];scratch[p+2]=a[2]
       scratch[p+3]=b[0];scratch[p+4]=b[1];scratch[p+5]=b[2]
       scratch[p+6]=c[0];scratch[p+7]=c[1];scratch[p+8]=c[2]
      }
      pos[bin]=p+9
     }
    }
    if(verts===g.base&&!targets.size&&(exercise||!lines.size)){
     scratch.set(g.edgeFlat,pos[3]);pos[3]+=g.edgeFlat.length
    }else{
     const base=g.edgeFlat
     for(let j=0;j<edges.length;j++){
      const bin=targets.has(j)?(picked?.has(j)?9:exercise?.round?3:8):!exercise&&lines.has(j)?4:3,p=pos[bin]
      if(verts===g.base){const fi=j*6
       scratch[p]=base[fi];scratch[p+1]=base[fi+1];scratch[p+2]=base[fi+2]
       scratch[p+3]=base[fi+3];scratch[p+4]=base[fi+4];scratch[p+5]=base[fi+5]
      }else{
       const e=edges[j],a=verts[e[0]],b=verts[e[1]]
       scratch[p]=a[0];scratch[p+1]=a[1];scratch[p+2]=a[2]
       scratch[p+3]=b[0];scratch[p+4]=b[1];scratch[p+5]=b[2]
      }
      pos[bin]=p+6
     }
    }
    if(!exercise)for(const j of vs){
     const p=pos[5],v=verts[j]
     scratch[p]=v[0];scratch[p+1]=v[1];scratch[p+2]=v[2];pos[5]=p+3
    }
   }
   const gpu=sceneBuffer(scene)
   staticPart=gpu?{buffer:gpu.buffer,triLen:gpu.triLen,edgeLen:gpu.edgeLen,ghost:staticGhost}:null
   if(total){
    const data=scratch.subarray(0,total),bytes=total*4
    useBuffer(dynamicBuffer)
    stats.dynamicUploads++;stats.dynamicUploadBytes+=bytes
    stats.uploads++;stats.uploadBytes+=bytes
    if(bytes>stats.uploadBytesMax)stats.uploadBytesMax=bytes
    gl.bufferData(gl.ARRAY_BUFFER,data,gl.STATIC_DRAW)
   }
   batches=start.map((f,k)=>[f/3,counts[k]/3])
   plan=[]
   for(let k=0;k<10;k++){
    const segs=[]
    if(staticPart){
     if(k===(staticPart.ghost?6:0)&&staticPart.triLen)segs.push([staticPart.buffer,0,staticPart.triLen])
     if(k===(staticPart.ghost?7:3)&&staticPart.edgeLen)segs.push([staticPart.buffer,staticPart.triLen,staticPart.edgeLen])
    }
    if(batches[k][1])segs.push([dynamicBuffer,batches[k][0],batches[k][1]])
    plan.push(segs)
   }
   if(!gl.isContextLost())buffered={key,center,radius,surface,targets3d,staticPart,batches,plan}
  }
  depth=radius
  baseDepth=depth*2
  if(guide)travel(displayed,true)
  canvas.dataset.focus=guide?.label||''
  btn('object').textContent=(!pose&&!solo?'整体':all.at(-1)[1])+'　·　'+(guide?.label||objects.length+' 件')
  draw()
 }
 const colors=[[.76,.83,.87],[.48,.93,.85],[1,.65,.27],[.08,.16,.19],[1,.54,.13],[1,.74,.32],[.68,.81,.89],[.67,.85,.94],[1,.92,.28],[.08,.97,.72]]
 function draw(){
  if(!center)return
  const w=canvas.width,h=canvas.height,s=Math.sin(az),c=Math.cos(az),g=Math.cos(el),t=Math.sin(el)
  gl.viewport(0,0,w,h);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT)
  gl.uniform3fv(loc('center'),center);gl.uniform2fv(loc('pan'),pan)
  gl.uniform3f(loc('r'),c,s,0);gl.uniform3f(loc('u'),-s*t,c*t,g);gl.uniform3f(loc('eye'),s*g,-c*g,t)
  const fit=guide?.fit||radius
  const scale=.85*zoom*Math.min(w,h)/fit
  gl.uniform3f(loc('scale'),scale/w,scale/h,.8/depth)
  const pulse=reduced.matches?1:.5-.5*Math.cos(displayed*Math.PI/21)
  const cw=canvas.clientWidth,ch=canvas.clientHeight
  const view=[targets3d,surface,result,center,az,el,pan[0],pan[1],scale,w,h,cw,ch]
  // Animated yellow edges still redraw in GL. Outside drills the coach only
  // changes with its geometry or projection; hover and leave paint directly.
  if(exercise||!assistView||view.some((value,i)=>value!==assistView[i])){
   const origin=center,[px,py]=pan
   assist.update(targets3d,surface,result,p=>{
    const [x,y,z]=p.map((v,k)=>v-origin[k])
    return [(1+px+(x*c+y*s)*scale/w)*canvas.clientWidth/2,
     (1-py-(-x*s*t+y*c*t+z*g)*scale/h)*canvas.clientHeight/2,x*s*g-y*c*g+z*t]
   })
   assistView=exercise?null:view
  }
  const solidTris=(staticPart&&!staticPart.ghost&&staticPart.triLen>0)||batches.slice(0,3).some(b=>b[1])
  plan.forEach((segments,k)=>{
   if(!segments.length||k===3&&!wire&&!exercise?.round&&solidTris)return
   const drawSegments=mode=>segments.forEach(([buffer,start,count])=>{useBuffer(buffer);gl.drawArrays(mode,start,count)})
   const solid=k<3||k===6
   gl.uniform1f(loc('opacity'),1)
   if(solid)gl.enable(gl.POLYGON_OFFSET_FILL);else gl.disable(gl.POLYGON_OFFSET_FILL)
   gl.uniform1i(loc('solid'),solid?1:0);gl.uniform3fv(loc('tint'),colors[k])
   if((result||exercise)&&k===1)gl.uniform3f(loc('tint'),.35,.57,.62)
   if(result&&k===5)gl.uniform3f(loc('tint'),.83,1,.94)
   if(k===6||k===7){
    // Depth prepass keeps overlapping transparent shells at uniform opacity.
    if(k===6){
     gl.colorMask(false,false,false,false)
     drawSegments(gl.TRIANGLES)
     gl.colorMask(true,true,true,true)
    }
    gl.enable(gl.BLEND)
    gl.blendFuncSeparate(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA,gl.ONE,gl.ONE_MINUS_SRC_ALPHA)
    gl.uniform1f(loc('opacity'),k===6?.22+.78*wide:wire?.42:.17*(1-wide))
    gl.depthMask(false)
    drawSegments(solid?gl.TRIANGLES:gl.LINES)
    gl.depthMask(true);gl.disable(gl.BLEND)
   }else if(k===8||k===4||k===9){
    const width=k===8?(exercise?2.2:1.5+2.4*pulse):k===9?2.4:1.6
    if(k===8)gl.uniform3f(loc('tint'),1,.66+.32*pulse,.07+.42*pulse)
    if(k===4&&result)gl.uniform3f(loc('tint'),.26,1,.82)
    for(const [x,y] of [[0,0],[1,0],[-1,0],[0,1],[0,-1]]){
     gl.uniform2f(loc('pan'),pan[0]+x*width/w,pan[1]+y*width/h)
     drawSegments(gl.LINES)
    }
    gl.uniform2fv(loc('pan'),pan)
   }else drawSegments(solid?gl.TRIANGLES:k===5?gl.POINTS:gl.LINES)
  })
 }
 new ResizeObserver(()=>{
  const d=Math.min(devicePixelRatio,2)
  canvas.width=canvas.clientWidth*d;canvas.height=canvas.clientHeight*d;draw()
 }).observe(canvas)
 canvas.oncontextmenu=e=>e.preventDefault()
 canvas.onpointerleave=()=>assist.leave()
 let press
 canvas.onpointercancel=()=>{press=null}
 canvas.onpointerup=e=>{
  const click=press&&press.id===e.pointerId&&Math.hypot(e.clientX-press.x,e.clientY-press.y)<5
  press=null
  if(click&&exercise)answerEdge(assist.pick(e.offsetX,e.offsetY))
 }
 canvas.onpointerdown=e=>{
  press=exercise&&e.button===0&&!e.shiftKey?{id:e.pointerId,x:e.clientX,y:e.clientY}:null
  assist.leave();canvas.setPointerCapture(e.pointerId)}
 canvas.onpointermove=e=>{
  if(!canvas.hasPointerCapture(e.pointerId)){
   if(e.pointerType==='mouse'&&!e.buttons)assist.hover(e.offsetX,e.offsetY)
   return
  }
  if(press&&Math.hypot(e.clientX-press.x,e.clientY-press.y)<5)return
  press=null
  if(e.buttons!==1||e.shiftKey){pan[0]+=2*e.movementX/canvas.clientWidth;pan[1]-=2*e.movementY/canvas.clientHeight}
  else{manual=true;az-=e.movementX*.009;el=Math.max(-1.56,Math.min(1.56,el+e.movementY*.009))}
  draw()
 }
 function magnify(factor){zoom=Math.min(16,Math.max(.22,zoom*factor));draw()}
 canvas.onwheel=e=>{e.preventDefault();magnify(Math.exp(-e.deltaY*.0015))}
 canvas.ondblclick=()=>{if(!exercise)reset()}
 btn('home').onclick=reset
 btn('wire').onclick=function(){this.setAttribute('aria-pressed',wire=!wire);draw()}
 btn('isolate').onclick=function(){this.setAttribute('aria-pressed',solo=!solo);load(...frame)}
 btn('focusMode').onclick=function(){
  this.setAttribute('aria-pressed',auto=!auto)
  zoom=1;pan=[0,0];load(...frame)
 }
 reset()
 return {load,travel,reset,replacePiece,stats}
})()
