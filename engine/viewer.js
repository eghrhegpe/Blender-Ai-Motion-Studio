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
 out vec4 color;
 void main(){
  float light=1.;
  if(solid){
   vec3 n=normalize(cross(dFdx(point),dFdy(point)));
   light=.57+.4*max(dot(n,normalize(vec3(-.45,-.38,.83))),0.)+.09*abs(dot(n,eye));
  }
  color=vec4(light*tint,1.);
 }`)
 gl.linkProgram(program)
 if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program))
 gl.useProgram(program)
 const loc=k=>gl.getUniformLocation(program,k)
 gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer())
 gl.enableVertexAttribArray(0);gl.vertexAttribPointer(0,3,gl.FLOAT,false,0,0)
 gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LEQUAL);gl.polygonOffset(1,1)
 let az,el,zoom,pan,frame,center,radius,batches=[],wire=false,solo=false
 const btn=id=>document.querySelector('#'+id)
 function reset(){az=.57;el=.46;zoom=1;pan=[0,0];draw()}
 function load(n,pose){
  frame=[n,pose]
  const all=pose?(pose[2]?frames[pose[2]-1]:[]):frames.at(-1),objects=solo?all.slice(-1):all
  if(!all.length){
   center=null;batches=[];gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT)
   btn('object').textContent='空场景'
   return
  }
  let lo=[Infinity,Infinity,Infinity],hi=lo.map(x=>-x)
  const bins=Array.from({length:6},()=>[])
  objects.forEach(([key,name],idx)=>{
   const [base,edges,tris]=pieces[key],active=idx===objects.length-1&&!!pose
   const verts=active&&pose[3]||base,[vs,es,fs]=active?pose[4]:[[],[],[]]
   const faces=new Set(fs),lines=new Set(es)
   for(const p of verts)for(let k=0;k<3;k++){lo[k]=Math.min(lo[k],p[k]);hi[k]=Math.max(hi[k],p[k])}
   for(const [a,b,c,f] of tris) bins[active?faces.has(f)?2:1:0].push(...verts[a],...verts[b],...verts[c])
   edges.forEach(([a,b],j)=>bins[active&&lines.has(j)?4:3].push(...verts[a],...verts[b]))
   if(active)for(const j of vs)bins[5].push(...verts[j])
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
  btn('object').textContent=(!pose&&!solo?'整体':all.at(-1)[1])+'　·　'+objects.length+' 件'
  draw()
 }
 const colors=[[.76,.83,.87],[.48,.93,.85],[1,.65,.27],[.08,.16,.19],[1,.54,.13],[1,.74,.32]]
 function draw(){
  if(!center)return
  const w=canvas.width,h=canvas.height,s=Math.sin(az),c=Math.cos(az),g=Math.cos(el),t=Math.sin(el)
  gl.viewport(0,0,w,h);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT)
  gl.uniform3fv(loc('center'),center);gl.uniform2fv(loc('pan'),pan)
  gl.uniform3f(loc('r'),c,s,0);gl.uniform3f(loc('u'),-s*t,c*t,g);gl.uniform3f(loc('eye'),s*g,-c*g,t)
  const scale=.85*zoom*Math.min(w,h)/radius
  gl.uniform3f(loc('scale'),scale/w,scale/h,.8/radius)
  batches.forEach(([start,count],k)=>{
   if(!count||k===3&&!wire&&batches.slice(0,3).some(b=>b[1]))return
   if(k<3)gl.enable(gl.POLYGON_OFFSET_FILL);else gl.disable(gl.POLYGON_OFFSET_FILL)
   gl.uniform1i(loc('solid'),k<3?1:0);gl.uniform3fv(loc('tint'),colors[k])
   gl.drawArrays(k<3?gl.TRIANGLES:k<5?gl.LINES:gl.POINTS,start,count)
  })
 }
 new ResizeObserver(()=>{
  const d=Math.min(devicePixelRatio,2)
  canvas.width=canvas.clientWidth*d;canvas.height=canvas.clientHeight*d;draw()
 }).observe(canvas)
 canvas.oncontextmenu=e=>e.preventDefault()
 canvas.onpointerdown=e=>canvas.setPointerCapture(e.pointerId)
 canvas.onpointermove=e=>{
  if(!canvas.hasPointerCapture(e.pointerId))return
  if(e.buttons!==1||e.shiftKey){pan[0]+=2*e.movementX/canvas.clientWidth;pan[1]-=2*e.movementY/canvas.clientHeight}
  else{az-=e.movementX*.009;el=Math.max(-1.56,Math.min(1.56,el+e.movementY*.009))}
  draw()
 }
 function magnify(factor){zoom=Math.min(16,Math.max(.22,zoom*factor));draw()}
 canvas.onwheel=e=>{e.preventDefault();magnify(Math.exp(-e.deltaY*.0015))}
 canvas.ondblclick=btn('home').onclick=reset
 btn('wire').onclick=function(){this.setAttribute('aria-pressed',wire=!wire);draw()}
 btn('isolate').onclick=function(){this.setAttribute('aria-pressed',solo=!solo);reset();load(...frame)}
 reset()
 return {load}
})()
