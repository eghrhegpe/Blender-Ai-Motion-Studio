// Pure camera fitting for a second native capture; no GPU/viewport dependencies.
// bounds are measured from actual native world-space meshes, not author parameters.
const add=(a,b)=>a.map((v,i)=>v+b[i]),sub=(a,b)=>a.map((v,i)=>v-b[i]),mul=(a,k)=>a.map(v=>v*k);
const dot=(a,b)=>a.reduce((s,v,i)=>s+v*b[i],0),cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const norm=v=>{const l=Math.hypot(...v);if(!Number.isFinite(l)||l<1e-8)throw Error('degenerate native detail camera');return mul(v,1/l)};
const vec=v=>Array.isArray(v)&&v.length===3&&v.every(Number.isFinite);
export function deriveNativeDetailCamera(camera,bounds,width,height){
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
 return {...camera,eye:add(target,mul(back,distance*1.05)),target,up:camera.up.slice(),orthoHeight};
}

/** Reserve right-hand space without changing/cropping the complete native image. */
export const contextTransform=Object.freeze({left:12,top:140,width:832,height:468});
export function contextPoint(point,t=contextTransform){return point?[t.left+point[0]*t.width/1280,t.top+point[1]*t.height/720]:null;}
export function contextRect(rect,t=contextTransform){return rect?[...contextPoint(rect.slice(0,2),t),...contextPoint(rect.slice(2),t)]:null;}

