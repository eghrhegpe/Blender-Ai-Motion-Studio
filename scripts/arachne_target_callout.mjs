/**
 * Place the pinned V8 active callout outside a genuine native projection.
 * No replacement card renderer: use the existing overlay's emitted styles and
 * text, move only the emitted card, and keep the authentic native ray anchor.
 */
const finite=v=>typeof v==='number'&&Number.isFinite(v);
const rectValid=(r,w,h)=>Array.isArray(r)&&r.length===4&&r.every(finite)&&r[0]>=0&&r[1]>=0&&r[2]<=w&&r[3]<=h&&r[0]<r[2]&&r[1]<r[3];
const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
const toRect=(x,y,w,h)=>[x,y,x+w,y+h];
const separated=(a,b,pad)=>a[2]+pad<=b[0]||b[2]+pad<=a[0]||a[3]+pad<=b[1]||b[3]+pad<=a[1];
const nearer=(a,rect)=>[clamp(a[0],rect[0],rect[2]),clamp(a[1],rect[1],rect[3])];
const inside=(a,r,tol=1)=>a[0]>=r[0]-tol&&a[0]<=r[2]+tol&&a[1]>=r[1]-tol&&a[1]<=r[3]+tol;
const numberAttr=(tag,name)=>{
 const m=tag.match(new RegExp('\\b'+name+'="([-+0-9.eE]+)"'));
 return m?Number(m[1]):NaN;
};

/** Candidate order prefers lateral panels, then above/below, group safety first. */
export function safeCalloutPanel({targetRect,groupRect,anchor,cardWidth,cardHeight,w,h,padding=12,region=null,occupied=null}){
 if(!rectValid(targetRect,w,h)||!Array.isArray(anchor)||anchor.length!==2||!anchor.every(finite)||!inside(anchor,targetRect)||
    ![cardWidth,cardHeight,w,h,padding].every(finite)||cardWidth<=0||cardHeight<=0||padding<8)return null;
 const guard=rectValid(groupRect,w,h)?groupRect:null;
 if(groupRect!=null&&(!guard||!inside([targetRect[0],targetRect[1]],guard,1e-6)||!inside([targetRect[2],targetRect[3]],guard,1e-6)))return null;
 const frame=region??[24,h*205/720+padding,w-24,h-54*h/720];
 if(!rectValid(frame,w,h)||occupied!==null&&typeof occupied!=='function')return null;
 if(frame[2]-frame[0]<cardWidth||frame[3]-frame[1]<cardHeight)return null;
 const y=clamp(anchor[1]-cardHeight/2,frame[1],frame[3]-cardHeight),
       x=clamp(anchor[0]-cardWidth/2,frame[0],frame[2]-cardWidth);
 const candidates=[];
 const push=(r,scope)=>{
  const options=[
   ['left',r[0]-padding-cardWidth,y],['right',r[2]+padding,y],
   ['bottom',x,r[3]+padding],['top',x,r[1]-padding-cardHeight]
  ];
  for(const [side,a,b] of options){
   const px=side==='left'?Math.floor(a):side==='right'?Math.ceil(a):Math.round(a);
   const py=side==='top'?Math.floor(b):side==='bottom'?Math.ceil(b):Math.round(b);
   const panel=toRect(px,py,cardWidth,cardHeight);
   if(panel[0]<frame[0]||panel[1]<frame[1]||panel[2]>frame[2]||panel[3]>frame[3]||!separated(panel,targetRect,padding)||occupied?.(panel))continue;
   const groupClear=!!guard&&separated(panel,guard,padding);
   if(scope==='group'&&!groupClear)continue;
   const endpoint=nearer(anchor,panel),distance=Math.hypot(endpoint[0]-anchor[0],endpoint[1]-anchor[1]);
   // When a side panel fits, prefer it to a vertical panel because position
   // is less sensitive to additions below/above the same close-up assembly.
   candidates.push({panelRect:panel,endpoint,side,groupClear,rank:(side==='left'||side==='right'?0:1),distance});
  }
 };
 if(guard)push(guard,'group');
 else push(targetRect,'target');
 candidates.sort((a,b)=>Number(b.groupClear)-Number(a.groupClear)||a.rank-b.rank||a.distance-b.distance||
    ['left','right','bottom','top'].indexOf(a.side)-['left','right','bottom','top'].indexOf(b.side));
 const result=candidates[0];if(!result)return null;
 const {panelRect,endpoint,side,groupClear}=result;
 return {panelRect,endpoint,side,groupClear};
}

export function nativeCalloutFragment(activeSvg,inactiveSvg,anchor){
 // V8 is Git-blob verified by the caller. Its active callout is a contiguous
 // insertion into the identical no-active overlay; check that relation and
 // the emitted path/circle/card structure before moving anything.
 const extraLength=activeSvg.length-inactiveSvg.length;
 if(extraLength<=0)throw Error('Pinned V8 callout did not emit a fragment');
 let first=0;while(first<inactiveSvg.length&&activeSvg[first]===inactiveSvg[first])first++;
 const start=activeSvg.lastIndexOf('<',first);
 if(start<0)throw Error('Pinned V8 active callout has no insertion boundary');
 const fragment=activeSvg.slice(start,start+extraLength);
 if(activeSvg!==inactiveSvg.slice(0,start)+fragment+inactiveSvg.slice(start))throw Error('Pinned V8 callout is not a contiguous insertion');
 const pat=/^(<path d="M[-+0-9.eE]+ [-+0-9.eE]+L[-+0-9.eE]+ [-+0-9.eE]+"[^<>]*\/>)(<circle [^<>]*\/>)(<rect [^<>]*\/>)([\s\S]+)$/;
 const m=fragment.match(pat);if(!m)throw Error('Pinned V8 active callout structure changed');
 const leader=m[1],circle=m[2],box=m[3],card=m[3]+m[4];
 if(/<\/?(?:script|g|svg)\b/i.test(card)||!card.includes('</text>'))throw Error('Invalid V8 callout card shape');
 const x=numberAttr(box,'x'),y=numberAttr(box,'y'),width=numberAttr(box,'width'),height=numberAttr(box,'height'),
    cx=numberAttr(circle,'cx'),cy=numberAttr(circle,'cy');
 if(![x,y,width,height,cx,cy].every(finite)||width<=0||height<=0||Math.hypot(cx-anchor[0],cy-anchor[1])>1e-6)
  throw Error('Pinned V8 callout does not share the native ray anchor');
 return {start,leader,circle,card,x,y,width,height};
}

/** Return the same V8 overlay except for the active callout placement. */
export function targetSafeOverlay({overlay,frame,render,plan,targetRect,groupRect,floatingDimensions=false,region=null,occupied=null}){
 const anchor=render.anchors?.active,w=plan.W,h=plan.H;
 if(frame.active==null||!Array.isArray(anchor)||anchor.length!==2||!anchor.every(finite))throw Error('Missing true active ray anchor');
 const active=String(overlay(frame,render,plan)),inactive=String(overlay({...frame,active:null},render,plan));
 const f=nativeCalloutFragment(active,inactive,anchor);
 const placed=safeCalloutPanel({targetRect,groupRect,anchor,cardWidth:f.width,cardHeight:f.height,w,h,region,occupied});
 const basis='native world mesh AABB projected through actual captured camera';
 const evidence={basis,canvas:[w,h],anchor:[...anchor],targetRect:rectValid(targetRect,w,h)?targetRect:null,
   groupRect:rectValid(groupRect,w,h)?groupRect:null,padding:12,...(region?{region,rawAlphaGuard:typeof occupied==='function'}:{}),originalPanelRect:toRect(f.x,f.y,f.width,f.height)};
 if(!placed){
  // No rectangle that fits safely: retain the exact V8 point glyph, move the
  // dimensional line into the existing HUD, and omit any obscuring card.
  const a={...frame,active:null,op:{...frame.op,detail:floatingDimensions?'':frame.op.detail||frame.op.annotation||''},
           extraSvg:(frame.extraSvg||'')+f.circle};
  return {svg:overlay(a,render,plan),placement:{...evidence,mode:'anchor-only',panelRect:null,groupClear:false}};
 }
 const {panelRect,endpoint,side,groupClear}=placed;
 const dx=panelRect[0]-f.x,dy=panelRect[1]-f.y;
 const d='M'+anchor[0].toFixed(1)+' '+anchor[1].toFixed(1)+'L'+endpoint[0].toFixed(1)+' '+endpoint[1].toFixed(1);
 const leader=f.leader.replace(/d="[^"]+"/,'d="'+d+'"');
 const moved=leader+f.circle+'<g transform="translate('+dx+' '+dy+')">'+f.card+'</g>';
 // Insert at exactly the original callout layer, not after the title/rail.
 const svg=Buffer.from(inactive.slice(0,f.start)+moved+inactive.slice(f.start));
 return {svg,placement:{...evidence,mode:'target-safe-card',panelRect,endpoint,side,groupClear}};
}
