const canvas=document.querySelector('#model'), gl=canvas.getContext('webgl2',{antialias:true,alpha:true})
const axesSvg=document.getElementById('viewAxes')
const axesParts=axesSvg?['X','Y','Z'].map(k=>[k,axesSvg.querySelector('#axis'+k+'Line'),axesSvg.querySelector('#axis'+k+'Label')]).filter(p=>p[1]&&p[2]):[]
let initialized=false
function show(n,pose){
 initialized=true
 canvas.dataset.step=n
 if(!gl){document.querySelector('#help').textContent='请启用 WebGL 2 硬件加速';return}
 viewport.load(n,pose)
}
function drawAxes(s,c,g,t){
 for(const [name,line,label] of axesParts){
  const v=name==='X'?[1,0,0]:name==='Y'?[0,1,0]:[0,0,1]
  const px=v[0]*c+v[1]*s
  const py=-v[0]*s*t+v[1]*c*t+v[2]*g
  const tipx=px*16,tipy=-py*16
  line.setAttribute('x2',tipx.toFixed(2));line.setAttribute('y2',tipy.toFixed(2))
  label.setAttribute('x',(px*24).toFixed(2));label.setAttribute('y',(-py*24).toFixed(2))
 }
}
const viewport=gl&&(()=>{
 const [pieces,frames]=geometry
 let program,uniforms,dynamicIndexBuffer,ready=false
 const bound={buffer:null,index:null}
 function shader(type,source){
  const s=gl.createShader(type)
  gl.shaderSource(s,'#version 300 es\n'+source)
  gl.compileShader(s)
  if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s))
  gl.attachShader(program,s)
 }
 function initGpu(){
  program=gl.createProgram()
  if(!program)throw Error('WebGL program creation failed')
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
  vec3 lit=tint;
  if(solid){
   vec3 n=normalize(cross(dFdx(point),dFdy(point)));
   vec3 v=normalize(eye);
   if(dot(n,v)<0.)n=-n;
   vec3 keyDir=normalize(vec3(-.42,-.46,.82));
   vec3 fillDir=normalize(vec3(.5,-.16,.4));
   vec3 rimDir=normalize(vec3(.58,.3,.5));
   float key=max(dot(n,keyDir),0.);
   float fill=max(dot(n,fillDir),0.);
   float rim=pow(1.-max(dot(n,v),0.),2.4)*(.45+.55*max(dot(n,rimDir),0.));
   float spec=pow(max(dot(reflect(-keyDir,n),v),0.),20.);
   float light=.41+.43*key+.15*fill+.2*rim+.13*spec;
   lit=tint*light+vec3(.11,.18,.2)*rim+vec3(.9,.97,1.)*spec*.07;
  }
  color=vec4(lit,opacity);
 }`)
  gl.linkProgram(program)
  if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program))
  gl.useProgram(program)
  uniforms={}
  dynamicIndexBuffer=gl.createBuffer()
  if(!dynamicIndexBuffer)throw Error('WebGL index buffer creation failed')
  gl.enableVertexAttribArray(0)
  gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LEQUAL);gl.polygonOffset(1,1)
  ready=true
 }
 function canDraw(){return ready&&!gl.isContextLost()}
 const loc=k=>Object.hasOwn(uniforms,k)?uniforms[k]:uniforms[k]=gl.getUniformLocation(program,k)
 function useBuffer(buffer){
  if(buffer===bound.buffer)return
  gl.bindBuffer(gl.ARRAY_BUFFER,buffer)
  gl.vertexAttribPointer(0,3,gl.FLOAT,false,0,0)
  bound.buffer=buffer
 }
 function useIndexBuffer(buffer){
  if(buffer===bound.index)return
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,buffer)
  bound.index=buffer
 }
 let az,el,zoom,pan,frame,center,radius,batches=[],staticPart=null,plan=[],grid=null,gridBuffer=null,ghost=null,ghostBuffer=null,ghostFrame=null,ghostOverride=null,ghostActive=null,wire=false,solo=false,trialVerts=null
 const stats={loads:0,cacheHits:0,builds:0,sceneBuilds:0,sceneHits:0,uploads:0,uploadBytes:0,
  uploadBytesMax:0,staticUploads:0,staticUploadBytes:0,dynamicUploads:0,dynamicUploadBytes:0,
  vertexUploads:0,vertexUploadBytes:0,indexUploads:0,indexUploadBytes:0,
  staticGpuBytes:0,peakStaticGpuBytes:0,vertexCacheBytes:0,peakVertexCacheBytes:0,vertexCacheEvictions:0,
  pieceBoundsBuilds:0,pieceTriBuilds:0,pieceEdgeBuilds:0,pieceFlatBytes:0,pieceBytes:0,
  sceneBytes:0,scratchCapacityBytes:0,indexScratchCapacityBytes:0,evictions:0,peakCacheBytes:0}
 function notePeak(){
  const total=stats.pieceBytes+stats.sceneBytes+stats.scratchCapacityBytes+
   stats.indexScratchCapacityBytes+stats.vertexCacheBytes
  if(total>stats.peakCacheBytes)stats.peakCacheBytes=total
 }
 // Course arrays are immutable and the geometry pool interns equal components.
 // Cache by both coordinates and indices, not by snapshot key or shape alone.
 const positionCache=new WeakMap(),pieceCache=new WeakMap()
 const sceneCache=new Map(),SCENE_CACHE_MAX=4
 const baseCache=[],BASE_CACHE_MAX=8,BASE_CACHE_BYTES=8*1024*1024
 let scratch=null,idxScratch=null,lastIndex=null,lastIndexType=0
 let overrideBuffer=null,overrideVerts=null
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
   pos={lo,hi}
   positionCache.set(base,pos)
  }
  const g={base,edges,tris,pos,lo:pos.lo,hi:pos.hi}
  pieceCache.set(row,g);return g
 }
 function flatPieceData(key){
  const g=pieceData(key)
  if(g.triFlat)return g
  const {base,edges,tris,pos}=g
  pos.tris??=new WeakMap()
  pos.edges??=new WeakMap()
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
  g.triFlat=triFlat;g.edgeFlat=edgeFlat;return g
 }
 function sceneData(key,objects){
  if(!objects.length)return {tri:new Float32Array(0),edge:new Float32Array(0),hasBounds:false,lo:null,hi:null}
  const cached=sceneCache.get(key)
  if(cached){sceneCache.delete(key);sceneCache.set(key,cached);stats.sceneHits++;return cached}
  stats.sceneBuilds++
  const gs=objects.map(([k])=>flatPieceData(k))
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
 function gridScene(lo,hi){
  const span=Math.max(1e-6,hi[0]-lo[0],hi[1]-lo[1],hi[2]-lo[2])
  const rough=span*3/12,mag=10**Math.floor(Math.log10(rough)),norm=rough/mag
  const step=(norm<1.5?1:norm<3.5?2:norm<7.5?5:10)*mag
  const half=step*Math.min(14,Math.max(3,Math.ceil(span*1.7/step)))
  const cx=(lo[0]+hi[0])/2,cy=(lo[1]+hi[1])/2,z=lo[2]-span*.012,n=Math.round(half/step)
  const data=[],px=cx,y=cy
  for(let i=-n;i<=n;i++){
   const off=i*step
   data.push(px-half,y+off,z,px+half,y+off,z,px+off,y-half,z,px+off,y+half,z)
  }
  const verts=new Float32Array(data)
  if(!gridBuffer)gridBuffer=gl.createBuffer()
  useBuffer(gridBuffer)
  gl.bufferData(gl.ARRAY_BUFFER,verts,gl.STATIC_DRAW)
  return {buffer:gridBuffer,count:verts.length/3}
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
 function countedUpload(kind,bytes){
  if(!bytes)return
  if(kind==='vertex'){stats.vertexUploads++;stats.vertexUploadBytes+=bytes}
  else{stats.indexUploads++;stats.indexUploadBytes+=bytes}
  stats.dynamicUploads++;stats.dynamicUploadBytes+=bytes
  stats.uploads++;stats.uploadBytes+=bytes
  if(bytes>stats.uploadBytesMax)stats.uploadBytesMax=bytes
 }
 function baseVertexBuffer(base){
  let at=baseCache.findIndex(e=>e.base===base)
  if(at>=0){const entry=baseCache.splice(at,1)[0];baseCache.push(entry);return entry.buffer}
  const count=base.length*3,data=new Float32Array(count)
  for(let i=0;i<base.length;i++){const p=base[i],o=i*3;data[o]=p[0];data[o+1]=p[1];data[o+2]=p[2]}
  const buffer=gl.createBuffer();useBuffer(buffer)
  if(count)gl.bufferData(gl.ARRAY_BUFFER,data,gl.STATIC_DRAW)
  const bytes=data.byteLength
  countedUpload('vertex',bytes)
  baseCache.push({base,buffer,bytes})
  stats.vertexCacheBytes+=bytes
  if(stats.vertexCacheBytes>stats.peakVertexCacheBytes)stats.peakVertexCacheBytes=stats.vertexCacheBytes
  notePeak()
  while(baseCache.length>BASE_CACHE_MAX||stats.vertexCacheBytes>BASE_CACHE_BYTES&&baseCache.length>1){
   const old=baseCache.shift()
   gl.deleteBuffer(old.buffer)
   stats.vertexCacheBytes-=old.bytes
   stats.vertexCacheEvictions++
  }
  return buffer
 }
 function activeVertexBuffer(verts,g){
  if(verts===g.base)return baseVertexBuffer(verts)
  if(overrideVerts===verts&&overrideBuffer)return overrideBuffer
  const count=verts.length*3
  if(count&&(!scratch||scratch.length<count)){
   scratch=new Float32Array(count)
   stats.scratchCapacityBytes=scratch.byteLength
   notePeak()
  }
  for(let i=0;i<verts.length;i++){const p=verts[i],o=i*3;scratch[o]=p[0];scratch[o+1]=p[1];scratch[o+2]=p[2]}
  if(!overrideBuffer)overrideBuffer=gl.createBuffer()
  useBuffer(overrideBuffer)
  if(count)gl.bufferData(gl.ARRAY_BUFFER,scratch.subarray(0,count),gl.STATIC_DRAW)
  countedUpload('vertex',count*4)
  overrideVerts=verts
  return overrideBuffer
 }
 function uploadIndices(data,total,type){
  let same=!!lastIndex&&lastIndexType===type&&lastIndex.length===total
  if(same)for(let i=0;i<total;i++)if(lastIndex[i]!==data[i]){same=false;break}
  if(same)return
  useIndexBuffer(dynamicIndexBuffer)
  if(total)gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,data.subarray(0,total),gl.STATIC_DRAW)
  lastIndex=new data.constructor(total)
  if(total)lastIndex.set(data.subarray(0,total))
  lastIndexType=type
  countedUpload('index',total*(type===gl.UNSIGNED_SHORT?2:4))
 }
 const btn=id=>document.querySelector('#'+id)
 let auto=true,guide=null,depth=1,manual=false
 const viewState=btn('viewState'),viewStatus=btn('viewStatus')
 const reduced=matchMedia('(prefers-reduced-motion: reduce)')
 const steps=geometry[2].steps
 const assist=createAssist(canvas,btn('help'))
 let surface,targets3d=[],result,assistView
 let wide=0,baseDepth=1,buffered=null
 canvas.addEventListener('webglcontextlost',event=>{
  event.preventDefault()
  ready=false;press=null
  program=null;uniforms={};dynamicIndexBuffer=null
  buffered=null;bound.buffer=null;bound.index=null
  staticPart=null;batches=[];plan=[];trialVerts=null
  for(const scene of sceneCache.values()){scene.buffer=null;scene.gpuBytes=0}
  for(const entry of baseCache)entry.buffer=null
  baseCache.length=0;overrideBuffer=null;overrideVerts=null;lastIndex=null;lastIndexType=0
  stats.staticGpuBytes=0;stats.vertexCacheBytes=0
  assist.clear()
  btn('help').textContent='3D 视图暂不可用，等待恢复'
 })
 canvas.addEventListener('webglcontextrestored',()=>{
  try{initGpu()}
  catch(error){
   ready=false
   if(program){gl.useProgram(null);gl.deleteProgram(program)}
   if(dynamicIndexBuffer)gl.deleteBuffer(dynamicIndexBuffer)
   program=null;dynamicIndexBuffer=null;uniforms={}
   btn('help').textContent='3D 恢复失败，请刷新页面'
   console.warn('Unable to restore Viewer WebGL state',error)
   return
  }
  if(frame)load(...frame)
  else reset()
 })
 function travel(f,force=false){
  if(!canDraw()||!frame)return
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
 function viewSummary(){
  const free=manual||!auto
  const parts=[free?'手动视角':'自动聚焦','缩放 '+Math.round(zoom*100)+'%']
  if(free){
   const yaw=((az*180/Math.PI)%360+360)%360
   parts.splice(1,0,'方位 '+Math.round(yaw)+'°','仰角 '+Math.round(el*180/Math.PI)+'°')
  }
  if(Math.abs(pan[0])>.001||Math.abs(pan[1])>.001)parts.push('已平移')
  return parts.join('，')
 }
 function updateViewState(change){
  const summary=viewSummary()
  if(viewState.textContent!==summary)viewState.textContent=summary
  if(change)viewStatus.textContent=change+'。'+summary
 }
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
 function setGhost(spec){
  const object=spec&&typeof spec==='object'
  const frameIndex=object?Number(spec.frame)||0:Number(spec)||0
  const override=object&&spec.verts?spec.verts:null,activeKey=object?spec.key||'':null
  if(frameIndex===ghostFrame&&(override||null)===ghostOverride&&activeKey===ghostActive)return
  ghostFrame=frameIndex;ghostOverride=override||null;ghostActive=activeKey
  if(!canDraw())return
  if(!frameIndex){ghost=null;draw();return}
  const snap=frames[frameIndex-1]||[],data=[]
  for(const [key] of snap){
   const g=pieceData(key),base=override&&key===activeKey?override:g.base
   for(const [a,b] of g.edges){
    const pa=base[a],pb=base[b]
    data.push(pa[0],pa[1],pa[2],pb[0],pb[1],pb[2])
   }
  }
  if(!data.length){ghost=null;draw();return}
  if(!ghostBuffer)ghostBuffer=gl.createBuffer()
  const verts=new Float32Array(data)
  useBuffer(ghostBuffer);gl.bufferData(gl.ARRAY_BUFFER,verts,gl.STATIC_DRAW)
  ghost={buffer:ghostBuffer,count:verts.length/3}
  draw()
 }
 function load(n,pose){
  stats.loads++
  frame=[n,pose]
  if(!canDraw())return
  targets3d=[];result=null
  assistView=null
  assist.clear()
  const rawAll=pose?(pose[2]?frames[pose[2]-1]:[]):frames.at(-1)
  const all=Array.isArray(rawAll)?rawAll:[]
  const objects=solo?all.slice(-1):all
  const hint=!exercise?.view&&auto&&pose&&cameraAt(steps,n,displayed,reduced.matches)
  guide=hint&&all.at(-1)?.[1]===hint.name?hint:null
  if(!manual)orient()
  wide=0
  if(!all.length){
   buffered=null;center=[0,0,0];radius=1;batches=[];staticPart=null;plan=[];grid=gridScene([-1,-.005,-1],[1,.005,1])
   btn('object').textContent='空场景'
   assist.clear();draw()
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
   staticPart=buffered.staticPart;batches=buffered.batches;plan=buffered.plan;grid=buffered.grid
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
    else{
     staticObjects=objects.slice(0,-1)
     sceneKey=staticObjects.length?'k:'+staticObjects.map(([k])=>k).join('\u0001'):null
    }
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
    if(trialVerts&&trialVerts.length===verts.length)verts=trialVerts
    ;[vs,es,fs]=pose[4]||[[],[],[]]
    const faces=new Set(fs),lines=new Set(es)
    targets=new Set(pose[2]===n+1?targetEdges:[])
    picked=exercise?.picked
    if(targets.size){
     surface=[verts,tris,edges]
     for(const j of targets){
      const edge=edges[j]
      if(!Array.isArray(edge)||edge.length<2)continue
      if(edge.some(k=>!Number.isInteger(k)||!verts[k]))continue
      targets3d.push(edge.map(k=>verts[k]))
     }
    }
    if(verts===g.base){
     for(let k=0;k<3;k++){lo[k]=Math.min(lo[k],g.lo[k]);hi[k]=Math.max(hi[k],g.hi[k])}
    }else{
     for(const p of verts)for(let k=0;k<3;k++){lo[k]=Math.min(lo[k],p[k]);hi[k]=Math.max(hi[k],p[k])}
    }
    for(let i=0;i<tris.length;i++)counts[faces.has(tris[i][3])&&!exercise?2:1]+=3
    for(let j=0;j<edges.length;j++){
     const bin=targets.has(j)?(picked?.has(j)?9:exercise?.round?3:8):!exercise&&lines.has(j)?4:3
     counts[bin]+=2
    }
    if(!exercise)counts[5]+=vs.length
   }
   // Keep translation and uniform scaling visible even for a single object.
   if(pose){
    for(const index of [n-1,n]){
     if(index<0||!frames[index]||!frames[index].length)continue
     const [key,name]=frames[index].at(-1)
     if(solo&&name!==all.at(-1)[1])continue
     const pg=pieceData(key)
     for(let k=0;k<3;k++){lo[k]=Math.min(lo[k],pg.lo[k]);hi[k]=Math.max(hi[k],pg.hi[k])}
    }
   }
   center=lo.map((x,k)=>(x+hi[k])/2)
   radius=Math.max(.00001,Math.hypot(...hi.map((x,k)=>x-lo[k]))/2)
   grid=gridScene(lo,hi)
   const start=new Array(10);let total=0
   for(let k=0;k<10;k++){start[k]=total;total+=counts[k]}
   let activeBuffer=null,indexType=null
   if(active){
    activeBuffer=activeVertexBuffer(verts,g)
    indexType=verts.length>0xFFFF?gl.UNSIGNED_INT:gl.UNSIGNED_SHORT
    if(total){
     const Ctor=indexType===gl.UNSIGNED_SHORT?Uint16Array:Uint32Array
     if(!idxScratch||idxScratch.constructor!==Ctor||idxScratch.length<total){
      idxScratch=new Ctor(total)
      stats.indexScratchCapacityBytes=idxScratch.byteLength
      notePeak()
     }
     const ipos=start.slice(),faces=new Set(fs),lines=new Set(es)
     for(let i=0;i<tris.length;i++){
      const t=tris[i],bin=faces.has(t[3])&&!exercise?2:1,p=ipos[bin]
      idxScratch[p]=t[0];idxScratch[p+1]=t[1];idxScratch[p+2]=t[2];ipos[bin]=p+3
     }
     for(let j=0;j<edges.length;j++){
      const e=edges[j],bin=targets.has(j)?(picked?.has(j)?9:exercise?.round?3:8):!exercise&&lines.has(j)?4:3,p=ipos[bin]
      idxScratch[p]=e[0];idxScratch[p+1]=e[1];ipos[bin]=p+2
     }
     if(!exercise)for(const j of vs){const p=ipos[5];idxScratch[p]=j;ipos[5]=p+1}
     uploadIndices(idxScratch,total,indexType)
    }
   }
   const gpu=sceneBuffer(scene)
   staticPart=gpu?{buffer:gpu.buffer,triLen:gpu.triLen,edgeLen:gpu.edgeLen,ghost:staticGhost}:null
   batches=start.map((f,k)=>[f,counts[k]])
   plan=[]
   for(let k=0;k<10;k++){
    const segs=[]
    if(staticPart){
     if(k===(staticPart.ghost?6:0)&&staticPart.triLen)segs.push({buffer:staticPart.buffer,start:0,count:staticPart.triLen,indexed:false})
     if(k===(staticPart.ghost?7:3)&&staticPart.edgeLen)segs.push({buffer:staticPart.buffer,start:staticPart.triLen,count:staticPart.edgeLen,indexed:false})
    }
    if(batches[k][1])segs.push({buffer:activeBuffer,start:batches[k][0],count:batches[k][1],indexed:true,type:indexType})
    plan.push(segs)
   }
   if(!gl.isContextLost())buffered={key,center,radius,surface,targets3d,staticPart,batches,plan,grid}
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
  if(canDraw())updateViewState()
  if(!canDraw()||!center||!canvas.clientWidth||!canvas.clientHeight)return
  const w=canvas.width,h=canvas.height,s=Math.sin(az),c=Math.cos(az),g=Math.cos(el),t=Math.sin(el)
  drawAxes(s,c,g,t)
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
  if(grid&&grid.count){
   gl.disable(gl.POLYGON_OFFSET_FILL)
   gl.enable(gl.BLEND);gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA)
   gl.depthMask(false)
   gl.uniform1i(loc('solid'),0);gl.uniform3f(loc('tint'),.22,.35,.39);gl.uniform1f(loc('opacity'),.5)
   useBuffer(grid.buffer);gl.drawArrays(gl.LINES,0,grid.count)
   gl.depthMask(true);gl.disable(gl.BLEND)
   gl.enable(gl.POLYGON_OFFSET_FILL)
  }
  const solidTris=(staticPart&&!staticPart.ghost&&staticPart.triLen>0)||batches.slice(0,3).some(b=>b[1])
  plan.forEach((segments,k)=>{
   if(!segments.length||k===3&&!wire&&!exercise?.round&&solidTris)return
   const drawSegments=mode=>segments.forEach(seg=>{
    useBuffer(seg.buffer)
    if(seg.indexed){
     useIndexBuffer(dynamicIndexBuffer)
     gl.drawElements(mode,seg.count,seg.type,seg.start*(seg.type===gl.UNSIGNED_SHORT?2:4))
    }else gl.drawArrays(mode,seg.start,seg.count)
   })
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
  if(ghost&&ghost.count){
   gl.disable(gl.DEPTH_TEST);gl.disable(gl.POLYGON_OFFSET_FILL)
   gl.enable(gl.BLEND);gl.blendFunc(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA)
   gl.uniform1i(loc('solid'),0);gl.uniform3f(loc('tint'),.62,.84,.88);gl.uniform1f(loc('opacity'),.55)
   useBuffer(ghost.buffer);gl.drawArrays(gl.LINES,0,ghost.count)
   gl.disable(gl.BLEND);gl.enable(gl.DEPTH_TEST);gl.enable(gl.POLYGON_OFFSET_FILL)
  }
 }
 new ResizeObserver(()=>{
  const cw=canvas.clientWidth,ch=canvas.clientHeight
  if(!cw||!ch)return
  const d=Math.min(devicePixelRatio,2)
  canvas.width=cw*d;canvas.height=ch*d;draw()
 }).observe(canvas)
 canvas.oncontextmenu=e=>e.preventDefault()
 canvas.onpointerleave=()=>{if(canDraw())assist.leave()}
 let press
 canvas.onpointercancel=()=>{press=null}
 canvas.onpointerup=e=>{
  const click=press&&press.id===e.pointerId&&Math.hypot(e.clientX-press.x,e.clientY-press.y)<5
  press=null
  if(canDraw()&&click&&exercise)answerEdge(assist.pick(e.offsetX,e.offsetY))
 }
 canvas.onpointerdown=e=>{
  if(!canDraw())return
  press=exercise&&e.button===0&&!e.shiftKey?{id:e.pointerId,x:e.clientX,y:e.clientY}:null
  assist.leave();canvas.setPointerCapture(e.pointerId)}
 canvas.onpointermove=e=>{
  if(!canDraw())return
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
 canvas.onkeydown=e=>{
  if(e.altKey||e.ctrlKey||e.metaKey)return
  let change=''
  if(e.key.startsWith('Arrow')){
   if(e.shiftKey){
    const step=.06
    if(e.key==='ArrowLeft'){pan[0]-=step;change='向左平移'}
    else if(e.key==='ArrowRight'){pan[0]+=step;change='向右平移'}
    else if(e.key==='ArrowUp'){pan[1]+=step;change='向上平移'}
    else{pan[1]-=step;change='向下平移'}
   }else{
    const step=.09
    manual=true
    if(e.key==='ArrowLeft'){az+=step;change='向左旋转'}
    else if(e.key==='ArrowRight'){az-=step;change='向右旋转'}
    else if(e.key==='ArrowUp'){el=Math.min(1.56,el+step);change='抬高视角'}
    else{el=Math.max(-1.56,el-step);change='降低视角'}
   }
   e.preventDefault();e.stopPropagation();draw()
  }else if(e.key==='+'||e.key==='='||e.key==='-'||e.key==='_'){
   magnify(e.key==='+'||e.key==='='?1.12:1/1.12)
   change=e.key==='+'||e.key==='='?'放大':'缩小'
   e.preventDefault();e.stopPropagation()
  }else if(e.key==='0'||e.key==='Home'){
   reset();change='视角已复位'
   e.preventDefault();e.stopPropagation()
  }else return
  updateViewState(e.repeat?'':change)
 }
 canvas.ondblclick=()=>{if(!exercise){reset();updateViewState('视角已复位')}}
 btn('home').onclick=()=>{reset();updateViewState('视角已复位')}
 btn('wire').onclick=function(){this.setAttribute('aria-pressed',wire=!wire);draw()}
 btn('isolate').onclick=function(){this.setAttribute('aria-pressed',solo=!solo);load(...frame)}
 btn('focusMode').onclick=function(){
  this.setAttribute('aria-pressed',auto=!auto)
  zoom=1;pan=[0,0];load(...frame)
 }
 initGpu()
 reset()
 function setTrial(verts){trialVerts=verts||null;if(frame)load(...frame)}
 // R8 chunk unloading: drop GPU buffers/static scenes that may reference
 // geometry rows being released, then rebuild the current (resident) frame.
 function dropGeometryCache(){
  buffered=null;staticPart=null;batches=[];plan=[]
  for(const entry of baseCache)if(entry.buffer)gl.deleteBuffer(entry.buffer)
  baseCache.length=0;stats.vertexCacheBytes=0
  for(const scene of sceneCache.values())if(scene.buffer){gl.deleteBuffer(scene.buffer);scene.buffer=null;scene.gpuBytes=0}
  sceneCache.clear();stats.staticGpuBytes=0;stats.sceneBytes=0
  if(overrideBuffer){gl.deleteBuffer(overrideBuffer);overrideBuffer=null;overrideVerts=null}
  if(frame&&canDraw())load(...frame)
 }
 window.__viewerDropGeometryCache=dropGeometryCache
 return {load,travel,reset,replacePiece,setGhost,stats,setTrial,dropGeometryCache}
})()
