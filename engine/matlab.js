// R7-C material lab: shared PBR preview + roughness/metallic trial.
// Pure math is exported on globalThis.motionMatLab so Node tests can verify the
// BRDF response without a browser; the WebGL fragment shader mirrors the same
// Cook-Torrance GGX formulation used by the 2D fallback.
;(function(){
 const clamp=(x,lo,hi)=>Math.max(lo,Math.min(hi,x))
 function srgbToLinear(c){
  c=clamp(Number(c)||0,0,1)
  return c<=0.04045?c/12.92:Math.pow((c+0.055)/1.055,2.4)
 }
 function linearToSrgb(c){
  c=clamp(Number(c)||0,0,1)
  return c<=0.0031308?c*12.92:1.055*Math.pow(c,1/2.4)-0.055
 }
 function norm3(v){
  const l=Math.hypot(v[0],v[1],v[2])||1
  return [v[0]/l,v[1]/l,v[2]/l]
 }
 const dot3=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2]
 function pbrRadiance(opts){
  const base=opts.base||[0.5,0.5,0.5]
  const rough=clamp(Number(opts.roughness),0.02,1)
  const metal=clamp(Number(opts.metallic),0,1)
  const n=norm3(opts.normal||[0,0,1]),v=norm3(opts.view||[0,0,1]),l=norm3(opts.lightDir||[0,0,1])
  const nv=Math.max(dot3(n,v),0),nl=Math.max(dot3(n,l),0)
  if(nl<=0||nv<=0)return [0,0,0]
  const h=norm3([v[0]+l[0],v[1]+l[1],v[2]+l[2]])
  const nh=Math.max(dot3(n,h),0),vh=Math.max(dot3(v,h),0)
  const a=rough*rough,a2=a*a
  const denom=nh*nh*(a2-1)+1
  const D=a2/(Math.PI*denom*denom+1e-9)
  const k=(rough+1)*(rough+1)/8
  const G=(nv/(nv*(1-k)+k))*(nl/(nl*(1-k)+k))
  const f0=base.map(c=>0.04+(c-0.04)*metal)
  const fresnel=f0.map(f=>f+(1-f)*Math.pow(1-vh,5))
  const specScale=D*G/(4*nv*nl+1e-9)
  const kd=(1-metal)
  const out=[0,0,0]
  for(let i=0;i<3;i++){
   const spec=fresnel[i]*specScale
   const diffuse=kd*(1-fresnel[i])*base[i]/Math.PI
   out[i]=(diffuse+spec)*nl
  }
  return out
 }
 function blendedRadiance(opts,lights){
  const out=[0,0,0]
  for(const light of lights||[]){
   const term=pbrRadiance(Object.assign({},opts,{lightDir:light.dir}))
   const gain=Number(light.gain)||1
   for(let i=0;i<3;i++)out[i]+=term[i]*gain*(light.color?light.color[i]:1)
  }
  const base=opts.base||[0.5,0.5,0.5]
  const metal=clamp(Number(opts.metallic),0,1)
  for(let i=0;i<3;i++)out[i]+=base[i]*(1-metal)*0.045
  return out
 }
 const api={srgbToLinear,linearToSrgb,pbrRadiance,blendedRadiance}
 globalThis.motionMatLab=api
 if(typeof document==='undefined')return

 function hexOf(color){
  return '#'+color.map(c=>Math.round(clamp(c,0,1)*255).toString(16).padStart(2,'0')).join('').toUpperCase()
 }
 function shortName(name){return String(name||'').replace(/^M_/,'').replace(/_/g,' ')||'材质'}
 function eligible(materials,stepMaterials){
  const rows=Array.isArray(materials)?materials.filter(m=>m&&typeof m==='object'&&typeof m.name==='string'&&Array.isArray(m.color)&&m.color.length===3):[]
  const used=new Set(stepMaterials.filter(Boolean))
  const picked=rows.filter((m,i)=>used.has(m.name)||('roughness'in m)||('metallic'in m)||rows.length===1)
  return (picked.length?picked:rows.slice(1).length?rows.slice(1):rows).map((m,i)=>({
   index:rows.indexOf(m),name:m.name,color:m.color.map(c=>clamp(+c||0,0,1)),
   roughness:Number.isFinite(+m.roughness)?clamp(+m.roughness,0,1):0.5,
   metallic:Number.isFinite(+m.metallic)?clamp(+m.metallic,0,1):0
  }))
 }

 const VERT=`#version 300 es
 layout(location=0) in vec3 pos;
 layout(location=1) in vec3 nrm;
 out vec3 vpos;out vec3 vnrm;
 void main(){vpos=pos;vnrm=nrm;gl_Position=vec4(pos.xy*.82,-pos.z*.08,1.);}`
 const FRAG=`#version 300 es
 precision highp float;
 in vec3 vpos;in vec3 vnrm;out vec4 outColor;
 uniform vec3 uBase;uniform float uRough;uniform float uMetal;
 const float PI=3.14159265;
 vec3 norm3(vec3 v){return v/max(length(v),1e-6);}
 vec3 brdf(vec3 N,vec3 V,vec3 L,vec3 base,float rough,float metal){
  float nv=max(dot(N,V),0.),nl=max(dot(N,L),0.);
  if(nl<=0.||nv<=0.)return vec3(0.);
  vec3 H=norm3(V+L);
  float nh=max(dot(N,H),0.),vh=max(dot(V,H),0.);
  float a=max(rough,0.02);a*=a;float a2=a*a;
  float den=nh*nh*(a2-1.)+1.;
  float D=a2/(PI*den*den+1e-9);
  float k=(rough+1.);k=k*k/8.;
  float G=(nv/(nv*(1.-k)+k))*(nl/(nl*(1.-k)+k));
  vec3 F0=mix(vec3(0.04),base,metal);
  vec3 F=F0+(1.-F0)*pow(1.-vh,5.);
  vec3 spec=F*(D*G/(4.*nv*nl+1e-9));
  vec3 diff=(1.-metal)*(1.-F)*base/PI;
  return (diff+spec)*nl;
 }
 void main(){
  vec3 N=norm3(vnrm),V=vec3(0.,0.,1.),base=uBase;
  vec3 c=vec3(0.);
  c+=brdf(N,V,norm3(vec3(-0.5,-0.45,0.8)),base,uRough,uMetal)*1.05;
  c+=brdf(N,V,norm3(vec3(0.55,-0.2,0.55)),base,uRough,uMetal)*0.38*vec3(0.72,0.84,1.0);
  c+=brdf(N,V,norm3(vec3(0.35,0.6,0.6)),base,uRough,uMetal)*0.28;
  c+=base*(1.-uMetal)*0.045;
  c=pow(clamp(c,0.,1.),vec3(1./2.2));
  outColor=vec4(c,1.);
 }`

 function makeWebGL(canvas){
  const gl=canvas.getContext('webgl2',{antialias:true,alpha:true})
  if(!gl)return null
  function sh(type,src){
   const s=gl.createShader(type);gl.shaderSource(s,src);gl.compileShader(s)
   if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s)||'shader compile')
   return s
  }
  const prog=gl.createProgram()
  gl.attachShader(prog,sh(gl.VERTEX_SHADER,VERT));gl.attachShader(prog,sh(gl.FRAGMENT_SHADER,FRAG));gl.linkProgram(prog)
  if(!gl.getProgramParameter(prog,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(prog)||'program link')
  gl.useProgram(prog)
  const vao=gl.createVertexArray();gl.bindVertexArray(vao)
  const SEG=36,RING=24,verts=[],idx=[]
  for(let y=0;y<=RING;y++){
   const th=y/RING*Math.PI
   for(let x=0;x<=SEG;x++){
    const ph=x/SEG*Math.PI*2
    const nx=Math.sin(th)*Math.cos(ph),ny=Math.cos(th),nz=Math.sin(th)*Math.sin(ph)
    verts.push(nx,ny,nz,nx,ny,nz)
   }
  }
  for(let y=0;y<RING;y++)for(let x=0;x<SEG;x++){
   const a=y*(SEG+1)+x,b=a+SEG+1
   idx.push(a,b,a+1,a+1,b,b+1)
  }
  const vb=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,vb);gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(verts),gl.STATIC_DRAW)
  const ib=gl.createBuffer();gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,ib);gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,new Uint16Array(idx),gl.STATIC_DRAW)
  gl.enableVertexAttribArray(0);gl.vertexAttribPointer(0,3,gl.FLOAT,false,24,0)
  gl.enableVertexAttribArray(1);gl.vertexAttribPointer(1,3,gl.FLOAT,false,24,12)
  gl.enable(gl.DEPTH_TEST);gl.clearColor(0,0,0,0)
  const uBase=gl.getUniformLocation(prog,'uBase'),uRough=gl.getUniformLocation(prog,'uRough'),uMetal=gl.getUniformLocation(prog,'uMetal')
  return function draw(state){
   if(gl.isContextLost())return false
   gl.viewport(0,0,canvas.width,canvas.height);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT)
   gl.uniform3fv(uBase,state.base);gl.uniform1f(uRough,state.roughness);gl.uniform1f(uMetal,state.metallic)
   gl.drawElements(gl.TRIANGLES,idx.length,gl.UNSIGNED_SHORT,0)
   return true
  }
 }

 function make2D(canvas){
  const ctx=canvas.getContext('2d')
  if(!ctx)return null
  const lights=[{dir:[-0.5,-0.45,0.8],gain:1.05}, {dir:[0.55,-0.2,0.55],gain:0.38,color:[0.72,0.84,1]}, {dir:[0.35,0.6,0.6],gain:0.28}]
  return function draw(state){
   const w=canvas.width,h=canvas.height,img=ctx.createImageData(w,h)
   for(let y=0;y<h;y++)for(let x=0;x<w;x++){
    const px=(x+.5)/w*2-1,py=1-(y+.5)/h*2,r2=px*px+py*py,off=(y*w+x)*4
    if(r2>0.82*0.82){img.data[off+3]=0;continue}
    const nz=Math.sqrt(Math.max(0,0.82*0.82-r2))/0.82,n=norm3([px/0.82,py/0.82,nz])
    const lin=blendedRadiance({base:state.base,roughness:state.roughness,metallic:state.metallic,normal:n,view:[0,0,1]},lights)
    img.data[off]=Math.round(linearToSrgb(lin[0])*255)
    img.data[off+1]=Math.round(linearToSrgb(lin[1])*255)
    img.data[off+2]=Math.round(linearToSrgb(lin[2])*255)
    img.data[off+3]=255
   }
   ctx.putImageData(img,0,0);return true
  }
 }

 function mount(host,opts){
  const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
  const stepMaterial=typeof opts.stepMaterial==='function'?opts.stepMaterial:()=>null
  const stepMaterials=[]
  for(let i=0;i<(opts.stepCount||0);i++){const m=stepMaterial(i);if(m&&m.name)stepMaterials.push(m.name)}
  const mats=eligible(opts.materials||[],stepMaterials)
  if(!mats.length){host.innerHTML='<p class="lab-note">本科目未声明材质，暂无材质参数可试。</p>';return {sync(){},get materials(){return []}}}
  const state={active:0,values:mats.map(m=>({roughness:m.roughness,metallic:m.metallic}))}
  host.innerHTML=
   '<div class="mat-tabs" role="tablist" aria-label="课程材质"></div>'+
   '<div class="mat-preview-wrap"><canvas class="mat-preview" width="360" height="220" aria-label="GGX PBR 材质预览"></canvas></div>'+
   '<label class="mat-slider"><span class="mat-slider-head"><span>粗糙度 Roughness</span><output id="matRoughOut"></output></span>'+
   '<input type="range" id="matRough" min="0" max="1" step="0.01" aria-label="粗糙度"></label>'+
   '<div class="mat-scale"><span>光滑</span><span>粗糙</span></div>'+
   '<label class="mat-slider"><span class="mat-slider-head"><span>金属度 Metallic</span><output id="matMetalOut"></output></span>'+
   '<input type="range" id="matMetal" min="0" max="1" step="0.01" aria-label="金属度"></label>'+
   '<div class="mat-scale"><span>非金属</span><span>金属</span></div>'+
   '<p class="mat-standard" id="matStandard"></p>'+
   '<div class="lab-trial-actions"><button type="button" id="matReset">复原</button><span class="lab-trial-hint">GGX PBR 响应；只作临时对比，不改课程参数。</span></div>'
  const canvas=host.querySelector('.mat-preview')
  let drawGL=null
  try{drawGL=makeWebGL(canvas)}catch(error){drawGL=null}
  if(drawGL){canvas.dataset.backend='webgl2'}
  else{
   canvas.width=220;canvas.height=140
   drawGL=make2D(canvas)
   if(drawGL)canvas.dataset.backend='canvas2d';else canvas.style.display='none'
  }
  const tabsEl=host.querySelector('.mat-tabs'),roughEl=host.querySelector('#matRough'),metalEl=host.querySelector('#matMetal')
  const roughOut=host.querySelector('#matRoughOut'),metalOut=host.querySelector('#matMetalOut')
  const standardEl=host.querySelector('#matStandard')
  const draw=()=>{
   const m=mats[state.active],v=state.values[state.active],lin=m.color.map(srgbToLinear)
   if(drawGL)drawGL({base:lin,roughness:v.roughness,metallic:v.metallic})
  }
  function renderTabs(){
   tabsEl.replaceChildren()
   mats.forEach((m,i)=>{
    const b=document.createElement('button')
    b.type='button';b.className='mat-tab';b.setAttribute('role','tab')
    b.setAttribute('aria-selected',i===state.active?'true':'false')
    b.title=m.name
    b.innerHTML='<i style="background:'+hexOf(m.color)+'"></i><span>'+esc(shortName(m.name))+'</span>'
    b.onclick=()=>{state.active=i;renderTabs();render()}
    tabsEl.appendChild(b)
   })
  }
  function render(){
   const m=mats[state.active],v=state.values[state.active]
   roughEl.value=v.roughness;metalEl.value=v.metallic
   roughOut.textContent=v.roughness.toFixed(2);metalOut.textContent=v.metallic.toFixed(2)
   standardEl.textContent='课程标准：'+hexOf(m.color)+' · 粗糙度 '+m.roughness.toFixed(2)+' · 金属度 '+m.metallic.toFixed(2)
   draw()
  }
  roughEl.addEventListener('input',()=>{state.values[state.active].roughness=clamp(parseFloat(roughEl.value)||0,0,1);render()})
  metalEl.addEventListener('input',()=>{state.values[state.active].metallic=clamp(parseFloat(metalEl.value)||0,0,1);render()})
  host.querySelector('#matReset').onclick=()=>{state.values[state.active]={roughness:mats[state.active].roughness,metallic:mats[state.active].metallic};render()}
  renderTabs();render()
  const api={get materials(){return mats},sync(step){
   const target=step>=0?stepMaterial(step):null
   const at=target?mats.findIndex(m=>m.name===target.name||m.index===target.palette||m.index===target.slot):-1
   if(at>=0&&at!==state.active){state.active=at;renderTabs();render()}
  }}
  return api
 }

 api.mount=mount
 api.eligible=eligible
 api.shortName=shortName
})()