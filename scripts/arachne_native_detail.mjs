// Pure camera fitting for a second native capture; no GPU/viewport dependencies.
// bounds are measured from actual native world-space meshes, not author parameters.
const add=(a,b)=>a.map((v,i)=>v+b[i]),sub=(a,b)=>a.map((v,i)=>v-b[i]),mul=(a,k)=>a.map(v=>v*k);
const dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0),cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const norm=v=>{const l=Math.hypot(...v);if(!Number.isFinite(l)||l<1e-8)throw Error('degenerate native detail camera');return mul(v,1/l)};
const vec=v=>Array.isArray(v)&&v.length===3&&v.every(Number.isFinite);
export function deriveNativeDetailCamera(camera,bounds,width,height,tight=false){
 const [lo,hi]=bounds;
 if(!vec(lo)||!vec(hi)||lo.some((v,i)=>v>hi[i])||!vec(camera.eye)||!vec(camera.target)||!vec(camera.up)||!(width>0&&height>0))throw Error('invalid native detail bounds/camera');
 const extent=Math.hypot(...sub(hi,lo));if(extent<1e-6)throw Error('empty native detail bounds');
 const target=mul(add(lo,hi),.5),back=norm(sub(camera.eye,camera.target)),right=norm(cross(camera.up,back)),up=cross(back,right),aspect=width/height;
 const corners=[];for(const x of [lo[0],hi[0]])for(const y of [lo[1],hi[1]])for(const z of [lo[2],hi[2]])corners.push(sub([x,y,z],target));
 const margin=.78;
 const tan=Math.tan(camera.fov*Math.PI/360);
 if(!(tan>0))throw Error('invalid native detail FOV');
 let distance=Math.max(.04,extent*.15);
 for(const v of corners)distance=Math.max(distance,dot(v,back)+Math.max(Math.abs(dot(v,right))/(aspect*tan*margin),Math.abs(dot(v,up))/(tan*margin),.04));
 let orthoHeight=camera.orthoHeight;
 if(camera.projection==='orthographic'){
  orthoHeight=2*Math.max(...corners.map(v=>Math.max(Math.abs(dot(v,right))/aspect,Math.abs(dot(v,up)))))/margin;
  distance=Math.max(distance,Math.hypot(...sub(camera.eye,camera.target)));
 }else if(camera.projection!=='perspective')throw Error('unsupported native detail projection');
 return {...camera,eye:add(target,mul(back,distance*(tight?1.02:1.05))),target,up:camera.up.slice(),orthoHeight};
}

/** Reserve right-hand space without changing/cropping the complete native image. */
export const contextTransform=Object.freeze({left:12,top:140,width:832,height:468});
// The automatic reveal policy can keep a larger detail image in its own
// reserved strip. Whole-context resize remains lossless in spatial coverage.
// Wide inclusive context for a dense opaque chapter. Leave the measured
// header untouched, and reserve a right-hand rail for existing V8 glyphs.
export const denseHudContext=Object.freeze({left:12,top:72,width:1024,height:576});
export const denseHudRail=Object.freeze([1052,180,1256,666]);
// Background grid is display decoration: keep its original visible part
// within the full-source affine rectangle; never trim any native pixels.
export function fitContextGrid(lines,t){
 return lines.flatMap(line=>{
  const [x,y,x2,y2]=line,dx=x2-x,dy=y2-y;
  if(line.length!==4||!line.every(Number.isFinite))return [];
  let lo=0,hi=1;
  for(const [p,q] of [[-dx,x],[dx,1280-x],[-dy,y],[dy,720-y]]){
   if(p===0){if(q<0)return [];continue;}
   const v=q/p;if(p<0)lo=Math.max(lo,v);else hi=Math.min(hi,v);
   if(lo>hi)return [];
  }
  return [[...contextPoint([x+lo*dx,y+lo*dy],t),...contextPoint([x+hi*dx,y+hi*dy],t)]];
 });
}
export function denseHudCoverage(raw,w=1280,h=720){
 if(w!==1280||h!==720||raw.length!==w*h*4)throw Error('Dense HUD selection requires original 720p RGBA');
 let occupied=0;
 for(let y=80;y<666;y++)for(let x=24;x<1256;x++)if(raw[(y*w+x)*4+3])occupied++;
 return occupied/(1232*586);
}
export const autoDetailContextTransform=Object.freeze({left:12,top:140,width:752,height:423});
export const autoDetailPanel=Object.freeze({rw:362,rh:204,width:378,height:246});
// Use the existing reserved strip, not a smaller context. At most 10.5% of the frame.
export const tightDetailPanel=Object.freeze({rw:370,rh:208,width:386,height:250});
export const tallDetailPanel=Object.freeze({rw:240,rh:320,width:256,height:362});
export const tallNativeDetail=rect=>(rect[2]-rect[0])/(rect[3]-rect[1])<.85;
export function contextPoint(point,t=contextTransform){return point?[t.left+point[0]*t.width/1280,t.top+point[1]*t.height/720]:null;}
export function contextRect(rect,t=contextTransform){return rect?[...contextPoint(rect.slice(0,2),t),...contextPoint(rect.slice(2),t)]:null;}


// The V8 generic crop reserves abundant context around the object, which can
// defeat magnification for elongated boards. Fit the actual second-camera
// bounding rectangle with 16% total margin and preserve the 16:9 aspect.
export function detailCrop(rect,w=1280,h=720,auto=false,tight=false,portrait=false){
 if(!Array.isArray(rect)||rect.length!==4||!rect.every(Number.isFinite)||w*9!==h*16||w%16)throw Error('invalid detail crop input');
 const [l,t,r,b]=rect;if(!(0<=l&&l<r&&r<=w&&0<=t&&t<b&&b<=h))throw Error('invalid detail projection');
 const cw=portrait?Math.min(Math.floor(Math.min(w/3,h/4))*3,Math.ceil(Math.max(r-l+4,(b-t+4)*.75)/3)*3):Math.min(w,Math.ceil((tight?Math.max(r-l+4,(b-t+4)*w/h):Math.max(r-l,(b-t)*w/h)*(auto?1.08:1.16))/16)*16),ch=portrait?cw*4/3:cw*9/16;
 const x=Math.round(Math.max(0,Math.min(w-cw,(l+r-cw)/2))),y=Math.round(Math.max(0,Math.min(h-ch,(t+b-ch)/2)));
 if(x>l||y>t||x+cw<r||y+ch<b)throw Error('detail crop clips target');
 return [x,y,cw,ch];
}

// Four existing native frames ease into/out of an editorial whole-frame layout.
// The second-camera still never moves, and this does not change camera or source schedule.
const smoothstep=u=>u*u*(3-2*u);
export function detailTransitionForHold(holdIndex,holdCount,auto=false,base=null){
 if(!Number.isInteger(holdIndex)||!Number.isInteger(holdCount)||holdCount<12||holdIndex<0||holdIndex>=holdCount)throw Error('invalid detail hold (requires at least 12 frames)');
 const j=holdIndex,H=holdCount;
 const phase=j<4?'enter':j>=H-4?'exit':'hold';
 const ease=phase==='enter'?smoothstep(j/3):phase==='exit'?smoothstep((H-1-j)/3):1;
 const popupOpacity=phase==='hold'?Math.min(1,(j-3)/2,(H-4-j)/2):0;
 const destination=auto?autoDetailContextTransform:contextTransform;
 const origin=base??{left:0,top:0,width:1280,height:720};
 const width=Math.round((origin.width-(origin.width-destination.width)*ease)/16)*16;
 const transform={left:Math.round(origin.left+(destination.left-origin.left)*ease),top:Math.round(origin.top+(destination.top-origin.top)*ease),width,height:width*9/16};
 if(transform.left+width>1280||transform.top+transform.height>720)throw Error('detail transition clips context');
 return {holdIndex,holdCount,phase,ease,popupOpacity,contextTransform:transform};
}
export function buildDetailTransitionMap(frames,selected,auto=false,base=null){
 const requested=new Set(selected),map=new Map(),seen=new Set();
 if(requested.size!==selected.length)throw Error('duplicate detail hold');
 for(let start=0;start<frames.length;){
  const st=frames[start].sourceStep;let end=start+1;
  while(end<frames.length&&frames[end].sourceStep===st)end++;
  if(requested.has(st)){
   if(seen.has(st)||frames.slice(start,end).some(f=>!f.representative))throw Error('detail holds must be contiguous representatives');
   seen.add(st);for(let index=start;index<end;index++)map.set(index,detailTransitionForHold(index-start,end-start,auto,base));
  }
  start=end;
 }
 if(seen.size!==requested.size)throw Error('requested detail hold missing');
 return map;
}
// Stable V8 grid position in the reserved right strip, with the existing 8 px safety halo.
export const detailPanelPosition=Object.freeze({x:864,y:272});
export function verifyReservedPanel(panel,t=contextTransform,w=1280,h=720){
 const {x,y,width,height}=panel;
 return [x,y,width,height].every(Number.isInteger)&&width>0&&height>0&&x===detailPanelPosition.x&&y===detailPanelPosition.y&&x>=24&&y>=200&&x+width<=w-24&&y+height<=h-50&&width*height<=w*h*.105&&x-8>=t.left+t.width;
}
export function hasOccupiedAlpha(raw){
 if(!raw||raw.length%4)throw Error('RGBA data required');
 for(let i=3;i<raw.length;i+=4)if(raw[i]!==0)return true;
 return false;
}
