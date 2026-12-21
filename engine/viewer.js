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
 gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer())
 gl.enableVertexAttribArray(0);gl.vertexAttribPointer(0,3,gl.FLOAT,false,0,0)
 gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LEQUAL);gl.polygonOffset(1,1)
 let az,el,zoom,pan,frame,center,radius,batches=[],wire=false,solo=false
 const btn=id=>document.querySelector('#'+id)
 let auto=true,guide=null,depth=1,manual=false
 const reduced=matchMedia('(prefers-reduced-motion: reduce)')
 const steps=geometry[2].steps
 const assist=createAssist(canvas,btn('help'))
 let surface,targets3d=[],result,assistView
 let wide=0,baseDepth=1,buffered=null
 canvas.addEventListener('webglcontextlost',()=>{buffered=null})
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
 function load(n,pose){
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
   buffered=null;center=null;batches=[];gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT)
   btn('object').textContent='空场景'
   return
  }
  // Keep just the geometry in the current GPU buffer. Wrong/duplicate answers
  // change feedback, but not the pose, guide, isolation or selection bins.
  const targetEdges=exercise?.edges||guide?.edges||[]
  const key=[n,pose,solo,guide,exercise,exercise?.round,
   targetEdges.length,...targetEdges,...(exercise?.picked||[])]
  if(buffered&&key.length===buffered.key.length&&key.every((value,j)=>value===buffered.key[j])){
   center=buffered.center;radius=buffered.radius
   surface=buffered.surface;targets3d=buffered.targets3d
  }else{
   buffered=null
   let lo=[Infinity,Infinity,Infinity],hi=lo.map(x=>-x)
   const bins=Array.from({length:10},()=>[])
   objects.forEach(([key,name],idx)=>{
    const [base,edges,tris]=pieces[key],active=idx===objects.length-1&&!!pose
    const verts=active&&pose[3]||base,[vs,es,fs]=active?pose[4]:[[],[],[]]
    const faces=new Set(fs),lines=new Set(es)
    const targets=new Set(active&&pose[2]===n+1?targetEdges:[])
    if(targets.size){
     surface=[verts,tris,edges]
     for(const j of targets)targets3d.push(edges[j].map(k=>verts[k]))
    }
    const ghost=guide&&!active
    for(const p of verts)for(let k=0;k<3;k++){lo[k]=Math.min(lo[k],p[k]);hi[k]=Math.max(hi[k],p[k])}
    for(const [a,b,c,f] of tris) bins[ghost?6:active?faces.has(f)&&!exercise?2:1:0].push(...verts[a],...verts[b],...verts[c])
    edges.forEach(([a,b],j)=>bins[ghost?7:targets.has(j)?(exercise?.picked.has(j)?9:exercise?.round?3:8):active&&!exercise&&lines.has(j)?4:3].push(...verts[a],...verts[b]))
    if(active&&!exercise)for(const j of vs)bins[5].push(...verts[j])
   })
   // Keep translation and uniform scaling visible even for a single object.
   if(pose){
    for(const index of [n-1,n]){
     if(index<0)continue
     const [key,name]=frames[index].at(-1)
     if(solo&&name!==all.at(-1)[1])continue
     for(const p of pieces[key][0])for(let k=0;k<3;k++){
      lo[k]=Math.min(lo[k],p[k]);hi[k]=Math.max(hi[k],p[k])
     }
    }
   }
   center=lo.map((x,k)=>(x+hi[k])/2)
   radius=Math.max(.00001,Math.hypot(...hi.map((x,k)=>x-lo[k]))/2)
   const data=new Float32Array(bins.flat())
   gl.bufferData(gl.ARRAY_BUFFER,data,gl.STATIC_DRAW)
   let offset=0
   batches=bins.map(b=>{const start=offset;offset+=b.length/3;return [start,b.length/3]})
   if(!gl.isContextLost())buffered={key,center,radius,surface,targets3d}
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
  batches.forEach(([start,count],k)=>{
   if(!count||k===3&&!wire&&!exercise?.round&&batches.slice(0,3).some(b=>b[1]))return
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
     gl.drawArrays(gl.TRIANGLES,start,count)
     gl.colorMask(true,true,true,true)
    }
    gl.enable(gl.BLEND)
    gl.blendFuncSeparate(gl.SRC_ALPHA,gl.ONE_MINUS_SRC_ALPHA,gl.ONE,gl.ONE_MINUS_SRC_ALPHA)
    gl.uniform1f(loc('opacity'),k===6?.22+.78*wide:wire?.42:.17*(1-wide))
    gl.depthMask(false)
    gl.drawArrays(solid?gl.TRIANGLES:gl.LINES,start,count)
    gl.depthMask(true);gl.disable(gl.BLEND)
   }else if(k===8||k===4||k===9){
    const width=k===8?(exercise?2.2:1.5+2.4*pulse):k===9?2.4:1.6
    if(k===8)gl.uniform3f(loc('tint'),1,.66+.32*pulse,.07+.42*pulse)
    if(k===4&&result)gl.uniform3f(loc('tint'),.26,1,.82)
    for(const [x,y] of [[0,0],[1,0],[-1,0],[0,1],[0,-1]]){
     gl.uniform2f(loc('pan'),pan[0]+x*width/w,pan[1]+y*width/h)
     gl.drawArrays(gl.LINES,start,count)
    }
    gl.uniform2fv(loc('pan'),pan)
   }else gl.drawArrays(solid?gl.TRIANGLES:k===5?gl.POINTS:gl.LINES,start,count)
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
 return {load,travel,reset}
})()
