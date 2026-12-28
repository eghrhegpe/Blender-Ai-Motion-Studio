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
// Camera ranges select a raycast strategy. The dense card rail belongs to these complete chapters.
export function usesDenseChapterHud(cut,step){
 return ['n19-checkout-v1','n19-checkout-v2','n19-rug-plant-stool-v1','n19-reading-corner-v1','n19-window-rail-v1','n19-trial-table-v1','n19-dense-teaching-v1','n20-dense-teaching-v1','n20-lamp-underside-v1'].includes(cut?.policy)&&cut.start<=step&&step<=cut.end;
}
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
export function denseHudCoverage(raw,w=1280,h=720,region=[24,80,1256,666]){
 if(w!==1280||h!==720||raw.length!==w*h*4)throw Error('Dense HUD selection requires original 720p RGBA');
 const [left,top,right,bottom]=region;
 if(region.length!==4||!region.every(Number.isInteger)||left<0||top<0||right>w||bottom>h||left>=right||top>=bottom)throw Error('Invalid dense HUD coverage region');
 let occupied=0;
 for(let y=top;y<bottom;y++)for(let x=left;x<right;x++)if(raw[(y*w+x)*4+3])occupied++;
 return occupied/((right-left)*(bottom-top));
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

// Predict the real world-box projection, never infer detail size by object
// name or shrink the wide context to pass a ratio. The native first-hit and
// projected rectangle readback are still authoritative after camera choice.
export function nativeDetailProjectedRect(camera,bounds,w=1280,h=720){
 if(camera.projection!=='perspective'||!vec(camera.eye)||!vec(camera.target)||!vec(camera.up)||!bounds.every(vec)||!(w>0&&h>0))return null;
 const forward=norm(sub(camera.target,camera.eye)),right=norm(cross(forward,camera.up)),up=cross(right,forward);
 const tan=Math.tan(camera.fov*Math.PI/360);if(!(tan>0))return null;
 const [lo,hi]=bounds,r=[];
 for(const x of [lo[0],hi[0]])for(const y of [lo[1],hi[1]])for(const z of [lo[2],hi[2]]){
  const v=sub([x,y,z],camera.eye),depth=dot(v,forward);if(!(depth>0))return null;
  r.push([w/2+dot(v,right)*h/(2*depth*tan),h/2-dot(v,up)*h/(2*depth*tan)]);
 }
 const rect=[Math.min(...r.map(p=>p[0])),Math.min(...r.map(p=>p[1])),Math.max(...r.map(p=>p[0])),Math.max(...r.map(p=>p[1]))];
 return rect.every(Number.isFinite)&&rect[0]>=0&&rect[1]>=0&&rect[2]<=w&&rect[3]<=h&&rect[2]>rect[0]&&rect[3]>rect[1]?rect:null;
}
// Retreat only along the existing coaxial view ray when a perspective detail
// camera puts any measured corner in front of the near plane. Refuse invalid
// inputs and cases that cannot fit within the wide camera's 80% distance.
export function retreatClippedDetailCamera(camera,bounds,near,wideCamera){
 const valid=c=>c?.projection==='perspective'&&Number.isFinite(c.fov)&&c.fov>0&&c.fov<180&&
  vec(c.eye)&&vec(c.target)&&vec(c.up)&&Math.hypot(...cross(c.up,sub(c.eye,c.target)))>1e-8;
 if(!valid(camera)||!valid(wideCamera)||
    !Array.isArray(bounds)||bounds.length!==2||!bounds.every(vec)||
    bounds[0].some((v,i)=>v>bounds[1][i])||!Number.isFinite(near)||!(near>0))return null;
 const originalDistance=Math.hypot(...sub(camera.eye,camera.target));
 const wideDistance=Math.hypot(...sub(wideCamera.eye,wideCamera.target));
 const distanceLimit=wideDistance*.8;
 if(!(originalDistance>1e-8)||!(wideDistance>0)||!Number.isFinite(distanceLimit)||
    !(originalDistance<distanceLimit))return null;
 const toTarget=sub(camera.target,camera.eye),forward=mul(toTarget,1/originalDistance);
 const [lo,hi]=bounds,depths=[];
 for(const x of [lo[0],hi[0]])for(const y of [lo[1],hi[1]])for(const z of [lo[2],hi[2]]){
  const depth=dot(sub([x,y,z],camera.eye),forward);
  if(!Number.isFinite(depth))return null;
  depths.push(depth);
 }
 const minDepth=Math.min(...depths);
 if(!(minDepth<near))return null;
 const retreat=near-minDepth+Math.max(.001,near*.10);
 if(!Number.isFinite(retreat)||!(retreat>0)||!(originalDistance+retreat<distanceLimit))return null;
 return {...camera,eye:add(camera.eye,mul(forward,-retreat)),target:camera.target.slice(),up:camera.up.slice()};
}
function projectedCardMagnification(close,wideRects,w,h){
 if(!close||!wideRects.length)return null;
 const tall=tallNativeDetail(close),panel=tall?tallDetailPanel:tightDetailPanel;
 // An independently decoded native crop must preserve the WHOLE target.
 let crop;try{crop=detailCrop(close,w,h,true,true,tall);}catch{return null;}
 const scale=autoDetailContextTransform.width/w,dx=(close[2]-close[0])*panel.rw/crop[2],dy=(close[3]-close[1])*panel.rh/crop[3];
 return Math.min(...wideRects.map(r=>Math.min(dx/((r[2]-r[0])*scale),dy/((r[3]-r[1])*scale))));
}
export function nativeDetailMagnificationFromRect(close,bounds,w=1280,h=720,wideCameras=[]){
 const rects=wideCameras.map(c=>nativeDetailProjectedRect(c,bounds,w,h));
 return rects.length&&rects.every(Boolean)?projectedCardMagnification(close,rects,w,h):null;
}
export function nativeDetailMagnification(candidate,bounds,w=1280,h=720,wideCameras=[]){
 return nativeDetailMagnificationFromRect(nativeDetailProjectedRect(candidate,bounds,w,h),bounds,w,h,wideCameras);
}
export function deriveNativeDetailCandidates(camera,bounds,w,h,wideCameras=[],{searchAlternates=false,allowEmpty=false}={}){
 if(camera.projection!=='perspective')throw Error('Adaptive native detail requires perspective projection');
 const original=deriveNativeDetailCamera(camera,bounds,w,h,true);
 const wideRects=wideCameras.map(c=>nativeDetailProjectedRect(c,bounds,w,h));
 if(!wideRects.length||!wideRects.every(Boolean))throw Error('Adaptive native detail requires every shown wide projection');
 const ratio=c=>projectedCardMagnification(nativeDetailProjectedRect(c,bounds,w,h),wideRects,w,h);
 const originalRatio=ratio(original),wideDistance=Math.hypot(...sub(camera.eye,camera.target));
 const trulyCloser=c=>Math.hypot(...sub(c.eye,c.target))<wideDistance*.8;
 // Preserve the original camera only if the same closer-distance and
 // projected-size conditions used by the independent verifier both pass.
 const originalOK=originalRatio!==null&&originalRatio>=1.25&&trulyCloser(original);
 if(originalOK&&!searchAlternates)return [original];
 if(camera.up.some((v,i)=>Math.abs(v-[0,1,0][i])>1e-8))throw Error('Adaptive detail angular search requires Y-up projection');
 const sourceDirection=norm(sub(camera.eye,camera.target));
 const yaw=Math.atan2(sourceDirection[0],sourceDirection[2]),elev=Math.asin(sourceDirection[1]),rad=Math.PI/180;
 const viable=[];
 // Deterministic finite relative stencil. More elevated views can reveal
 // the depth of a long thin vertical jamb instead of magnifying only its
 // height. No course-, object-, or step-specific rule.
 for(let da=-90;da<=90;da+=5)for(let de=-40;de<=40;de+=5){
  if(!da&&!de)continue;
  const a=yaw+da*rad,e=elev+de*rad;if(Math.abs(e)>75*rad)continue;
  const back=[Math.sin(a)*Math.cos(e),Math.sin(e),Math.cos(a)*Math.cos(e)];
  const candidate=deriveNativeDetailCamera({...camera,eye:add(camera.target,mul(back,wideDistance))},bounds,w,h,true);
  if(!trulyCloser(candidate))continue;
  const projected=ratio(candidate);
  if(projected===null||projected<1.25)continue;
  const angle=Math.acos(Math.max(-1,Math.min(1,dot(back,sourceDirection))));
  viable.push({camera:candidate,angle,projected,da,de});
 }
 // Prefer extra headroom (1.35x) only when a candidate is at most
 // eight degrees farther from the original view than the nearest viable
 // one. The actual verification threshold stays 1.25x.
 if(!viable.length){if(originalOK)return [original];if(allowEmpty)return [];throw Error('No native detail camera meets closer-distance and projected magnification; original '+(originalRatio===null?'unprojectable':originalRatio.toFixed(4)));}
 const near=Math.min(...viable.map(v=>v.angle))+8*rad;
 const priority=v=>v.angle<=near&&v.projected>=1.35?0:1;
 viable.sort((a,b)=>priority(a)-priority(b)||a.angle-b.angle||b.projected-a.projected||a.da-b.da||a.de-b.de);
 // Evaluated against the complete native prefix in the viewport, without
 // changing visibility. Bound attempted camera readbacks on blocked views.
 return [...(originalOK?[original]:[]),...viable.map(row=>row.camera)].slice(0,48);
}

// A full-frame cut is a temporal second-camera reveal, not a larger inset.
// Compare against the unscaled wide image, never the editorial context fit.
export const fullframeDetailSafe=Object.freeze([26,82,1254,664]);
export function nativeFullframeMagnificationFromRect(close,bounds,w=1280,h=720,wideCameras=[]){
 if(w!==1280||h!==720||!close||close.length!==4||!close.every(Number.isFinite))return null;
 const [l,t,r,b]=close,[sl,st,sr,sb]=fullframeDetailSafe;
 if(!(sl<=l&&l<r&&r<=sr&&st<=t&&t<b&&b<=sb))return null;
 const rects=wideCameras.map(c=>nativeDetailProjectedRect(c,bounds,w,h));
 return rects.length&&rects.every(Boolean)?Math.min(...rects.map(q=>Math.min((r-l)/(q[2]-q[0]),(b-t)/(q[3]-q[1])))):null;
}
export function nativeFullframeMagnification(camera,bounds,w=1280,h=720,wideCameras=[]){
 return nativeFullframeMagnificationFromRect(nativeDetailProjectedRect(camera,bounds,w,h),bounds,w,h,wideCameras);
}
function fitFullframeCamera(camera,bounds,w,h){
 const back=norm(sub(camera.eye,camera.target)),at=d=>({...camera,eye:add(camera.target,mul(back,d))});
 const safe=c=>{const r=nativeDetailProjectedRect(c,bounds,w,h),[l,t,right,bottom]=fullframeDetailSafe;return r&&r[0]>=l&&r[1]>=t&&r[2]<=right&&r[3]<=bottom;};
 let lo=0,hi=Math.hypot(...sub(camera.eye,camera.target));
 for(let k=0;k<20&&!safe(at(hi));k++)hi*=2;
 if(!safe(at(hi)))throw Error('Unable to fit full-frame native detail bounds');
 for(let k=0;k<44;k++){const mid=(lo+hi)/2;if(safe(at(mid)))hi=mid;else lo=mid;}
 return at(hi*1.001);
}
export function deriveNativeFullframeCandidates(camera,bounds,w,h,wideCameras=[]){
 if(camera.projection!=='perspective'||w!==1280||h!==720)throw Error('Full-frame detail requires 720p perspective projection');
 if(!wideCameras.length||!wideCameras.every(c=>nativeDetailProjectedRect(c,bounds,w,h)))throw Error('Full-frame detail requires every shown wide projection');
 if(camera.up.some((v,i)=>Math.abs(v-[0,1,0][i])>1e-8))throw Error('Adaptive detail angular search requires Y-up projection');
 const sourceDirection=norm(sub(camera.eye,camera.target)),wideDistance=Math.hypot(...sub(camera.eye,camera.target));
 const closestWide=Math.min(wideDistance,...wideCameras.map(c=>Math.hypot(...sub(c.eye,c.target))));
 const yaw=Math.atan2(sourceDirection[0],sourceDirection[2]),elev=Math.asin(sourceDirection[1]),rad=Math.PI/180,viable=[];
 for(let da=-90;da<=90;da+=5)for(let de=-40;de<=40;de+=5){
  const a=yaw+da*rad,e=elev+de*rad;if(Math.abs(e)>75*rad)continue;
  const back=[Math.sin(a)*Math.cos(e),Math.sin(e),Math.cos(a)*Math.cos(e)];
  const original=deriveNativeDetailCamera({...camera,eye:add(camera.target,mul(back,wideDistance))},bounds,w,h,true);
  const angle=Math.acos(Math.max(-1,Math.min(1,dot(back,sourceDirection))));
  // Preserve the existing fit where possible. A tight safe fit is the
  // fallback, with 0.1% distance margin before native readback.
  for(const [fit,candidate] of [[0,original],[1,fitFullframeCamera(original,bounds,w,h)]]){
   const projected=nativeFullframeMagnification(candidate,bounds,w,h,wideCameras);
   if(projected===null||projected<1.25||Math.hypot(...sub(candidate.eye,candidate.target))>=closestWide*.8)continue;
   viable.push({camera:candidate,angle,projected,da,de,fit});
  }
 }
 viable.sort((a,b)=>a.angle-b.angle||a.fit-b.fit||b.projected-a.projected||a.da-b.da||a.de-b.de);
 return viable.slice(0,48).map(row=>row.camera);
}

// Full-frame fallback keeps a true close and the original wide endpoints.
// Allocate the same H-8 close samples, and expose a readable contiguous
// teaching beat by fitting the complete original WIDE pixels into the
// existing rail layout. No source state, camera schedule or length changes.
export const fullframeTeachingPolicy='native-wide-teaching-rail-v1';
export function fullframeDetailPhaseForHold(holdIndex,holdCount){
 if(!Number.isInteger(holdIndex)||!Number.isInteger(holdCount)||holdCount<12||holdIndex<0||holdIndex>=holdCount)throw Error('invalid full-frame detail hold (requires at least 12 frames)');
 return holdIndex===0||holdIndex===holdCount-1?'wide':holdIndex<=6?'teaching':'close';
}
export function fullframeDetailWideCameras(heldFrames){
 if(!Array.isArray(heldFrames)||heldFrames.length<12||heldFrames.some(f=>!f?.camera))throw Error('invalid full-frame detail camera hold');
 return heldFrames.filter((_,j)=>fullframeDetailPhaseForHold(j,heldFrames.length)==='close').map(f=>f.camera);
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
