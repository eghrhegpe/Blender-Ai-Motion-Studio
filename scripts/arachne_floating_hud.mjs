import nativeRoute from './arachne_native_route.js';
export const {nativeDimensionText,nativeShapeLabel}=nativeRoute;
const {equivalentNativePlacement,nativePlacementText}=nativeRoute;
/** Presentation adapter for exact pinned V8 overlay. Keep emitted glyphs/cards;
 * move only the presentation fragments, never invent an anchor or key event. */
import {nativeCalloutFragment,targetSafeOverlay} from './arachne_target_callout.mjs';
import {equivalentNativeRoute,nativeNarrowPart} from './arachne_hud.mjs';
import {isTrustedGuiVerification} from './arachne_gui_evidence.mjs';
import {isTrustedCompiledBamsEvidence} from './bams_compiled_evidence.mjs';
import {isTrustedHexCupGuiStep9} from './hex_cup_gui_bridge.mjs';
const finite=Number.isFinite;
const box=(x,y,w,h)=>[x,y,x+w,y+h];
const sane=(r,w,h)=>Array.isArray(r)&&r.length===4&&r.every(finite)&&r[0]>=0&&r[1]>=0&&r[2]<=w&&r[3]<=h&&r[0]<r[2]&&r[1]<r[3];
const clear=(a,b,pad=12)=>a[2]+pad<=b[0]||b[2]+pad<=a[0]||a[3]+pad<=b[1]||b[3]+pad<=a[1];
const attr=(s,k)=>Number(s.match(new RegExp('\\b'+k+'="([-+0-9.eE]+)"'))?.[1]);
const insert=(s,extra)=>{const i=s.lastIndexOf('</svg>');if(i<0)throw Error('Missing pinned SVG close');return s.slice(0,i)+extra+s.slice(i);};
const move=(s,x,y)=>'<g transform="translate('+x+' '+y+')">'+s+'</g>';
function delta(a,b){
 const n=a.length-b.length;if(n<=0)throw Error('Missing pinned overlay fragment');
 let i=0;while(a[i]===b[i]&&i<b.length)i++;
 const start=a.lastIndexOf('<',i),fragment=a.slice(start,start+n);
 if(start<0||a!==b.slice(0,start)+fragment+b.slice(start))throw Error('Non-contiguous pinned overlay fragment');
 return fragment;
}
function keyFragment(overlay,f,r,plan,keys,confirmed,focus=-1){
 const base={...f,active:null,source:null,popover:null,extraSvg:'',op:{...f.op,keys:[],cue:'',detail:'',value:''}};
 const a={...base,confirmed,cueIndex:confirmed?keys.length-1:focus,frac:1,op:{...base.op,keys}};
 // Use same confirmed state for diff so existing status color doesn't change.
 const empty={...base,confirmed};
 const fragment=delta(String(overlay(a,r,plan)),String(overlay(empty,r,plan)));
 const rects=[...fragment.matchAll(/<rect [^<>]+\/>/g)].map(m=>m[0]);
 if(rects.length!==keys.length||rects.some(t=>attr(t,'y')!==105||attr(t,'height')!==38))throw Error('Pinned keycap geometry changed');
 const x=attr(rects[0],'x'),last=rects.at(-1),width=attr(last,'x')+attr(last,'width')-x;
 if(!finite(width)||width<=0)throw Error('Invalid pinned keycap width');
 return {fragment,x,y:105,width,height:38};
}
// Reuse exact pinned keycap fragments; break long plans into readable rows
// without converting menu labels or pointer actions into physical keys.
function compiledKeyRows(overlay,f,r,plan,keys,focus,max=250){
 const rows=[];let part=[],offset=0,w=0;
 for(const k of keys){const kw=Math.max(37,k.length*13+18),next=w+(part.length?7:0)+kw;
  if(part.length&&next>max){rows.push({keys:part,offset});offset+=part.length;part=[];w=0;}
  w+=(part.length?7:0)+kw;part.push(k);
 }
 if(part.length)rows.push({keys:part,offset});
 if(!rows.length)return null;
 const groups=rows.map((row,i)=>{const q=keyFragment(overlay,f,r,plan,row.keys,false,focus>=row.offset&&focus<row.offset+row.keys.length?focus-row.offset:-1);return {...q,fragment:move(q.fragment,-q.x,i*44-q.y)};});
 return {fragment:groups.map(q=>q.fragment).join(''),x:0,y:0,width:Math.max(...groups.map(q=>q.width)),height:groups.length*44-6,rows:rows.map(q=>q.keys)};
}
function compiledFocus(ctx){
 const row=ctx.cueIndex;if(!Number.isInteger(row)||row<0||row>=ctx.sequence.length)return -1;
 // The verifier supplies the full course-derived sequence and its physical-key
 // subsequence. Match monotonically so duplicate keys cannot steal a cue.
 const map=[];let cursor=0;
 for(const k of ctx.keys){const at=ctx.sequence.indexOf(k,cursor);if(at<0)throw Error('compiled key is not an ordered subsequence');map.push(at);cursor=at+1;}
 return map.indexOf(row);
}
function cardFragment(overlay,f,r,plan,label,secondary){
 // This is a markup-only point: the exact emitted leader/dot are discarded.
 // No synthetic point ever enters the visible SVG or evidence.
 const point=[plan.W/2,plan.H/2],base={...f,active:null,source:null,popover:null,extraSvg:'',confirmed:true,
  op:{...f.op,keys:[],cue:'',detail:'',value:'',annotation:secondary||null}};
 const rr={...r,anchors:{active:point}};
 const a=String(overlay({...base,active:0,activeLabel:label},rr,plan)),b=String(overlay(base,rr,plan));
 return nativeCalloutFragment(a,b,point);
}
// A dense native scene may have a narrow empty rail but no room for a
// 350-pixel single-line card. Reflow the *same pinned V8 glyphs* into one
// 122-pixel card, without resizing the model or decreasing the text size.
// Numeric tokens are never split, rounded again, or omitted.
function compactNativeDimensionRail(overlay,f,r,plan,label,value,wide=false){
 const width=wide?196:122,chars=wide?11:7,rowHeight=21,pad=10;
 const wrap=(text,numeric)=>{
  const lines=[];let line='';
  for(const word of String(text).trim().split(/\s+/u)){
   if(!word)continue;
   const codepoints=Array.from(word);
   if(codepoints.length>chars){
    if(numeric&&/[0-9]/u.test(word))return null;
    if(line){lines.push(line);line='';}
    while(codepoints.length>chars)lines.push(codepoints.splice(0,chars).join(''));
    line=codepoints.join('');continue;
   }
   const next=line?line+' '+word:word;
   if(Array.from(next).length>chars){lines.push(line);line=word;}else line=next;
  }
  if(line)lines.push(line);
  return lines;
 };
 const title=String(label).split(' · ').flatMap(part=>wrap(part,false)||[]);
 const numeric=String(value).match(/^尺寸 ([^ ]+) × ([^ ]+) × ([^ ]+) m(?: · 圆角 ([^ ]+) m)?(?: · (轮廓半径|内半径) ([^ ]+) m)?$/u);
 const candidate=String(value).match(/^XYZ ([^ ]+) \/ ([^ ]+) \/ ([^ ]+) m$/u);
 let axisBasis=null,values=null;
 if(numeric||candidate){
  const match=numeric||candidate;
  axisBasis=numeric?'native Y-up':'candidate Z-up';
  values=[numeric?'Y-up m':'Z-up m',...'XYZ'.split('').map((axis,i)=>axis+match[i+1])];
  for(const [name,v] of [['圆角',match[4]],[match[5],match[6]]]){
   if(v!==undefined){const combined=name+v;values.push(...(Array.from(combined).length<=chars?[combined]:[name,v]));}
  }
  // A large or very precise numeric token is not silently clipped.
  if(values.some(v=>Array.from(v).length>chars))values=null;
 }
 if(!values){axisBasis=null;values=wrap(value,true);}
 if(!title?.length||!values?.length)return null;
 const lines=[...title,...values],cards=lines.map(line=>cardFragment(overlay,f,r,plan,line,null));
 if(cards.some(c=>c.width>width||c.height!==30))return null;
 const height=pad*2+rowHeight*lines.length;
 const bg=cards[0].card.match(/^<rect [^<>]+\/>/)?.[0];
 if(!bg)return null;
 // Retain the original card material/stroke/corner radius and V8 text
 // fragments. Only reflow the rectangle and row positions.
 const background=bg.replace(/\bheight="[^"]+"/,'height="'+height+'"').replace(/\bwidth="[^"]+"/,'width="'+width+'"');
 const accent=cards[0].card.match(/<path [^<>]+\/>/)?.[0];
 if(!accent)return null;
 let fragment=move(background+accent,-cards[0].x,-cards[0].y);
 for(const [i,card] of cards.entries()){
  const glyph=card.card.match(/<text [^<>]+>[\s\S]*?<\/text>/g);
  if(!glyph||glyph.length!==1||!glyph[0].includes('font-size="15"'))return null;
  fragment+=move(glyph[0],-card.x,pad+i*rowHeight-9-card.y);
 }
 return {width,height,fragment,titleLines:title,valueLines:values,axisBasis,minFontPx:15};
}
// Last-resort layout for a dense compiled frame whose normal panel did not fit.
// Only rearrange authentic V8 fragments: never resize keycaps, scale glyphs,
// cover projected geometry, crop the source or allocate a larger header.
function compactKeyRail(overlay,f,r,plan,opTitle,secondary,keys,focus){
 const width=122,gap=5,characters=7;
 const split=value=>{
  const points=Array.from(value??''),lines=[];
  while(points.length){
   let n=Math.min(characters,points.length);
   // Keep an existing word/separator boundary when possible; do not discard
   // any source text. Long Chinese/object names wrap by codepoint.
   if(n<points.length){for(let j=n-1;j>=3;j--)if(/[ ·›]/u.test(points[j])){n=j+1;break;}}
   lines.push(points.splice(0,n).join(''));
  }
  return lines;
 };
 const title=split(opTitle),context=split(secondary),cards=[];
 for(const [i,line] of title.entries())cards.push(cardFragment(overlay,f,r,plan,line,i===0?'等效推导':null));
 for(const line of context)cards.push(cardFragment(overlay,f,r,plan,line,null));
 const keyRows=compiledKeyRows(overlay,f,r,plan,keys,focus,width);
 if(!keyRows||cards.some(c=>c.width>width)||keyRows.width>width)return null;
 let y=0,fragment='';
 for(const card of cards){fragment+=move(card.card,-card.x,y-card.y);y+=card.height+gap;}
 fragment+=move(keyRows.fragment,-keyRows.x,y-keyRows.y);y+=keyRows.height;
 const sizes=[...fragment.matchAll(/font-size="([0-9.]+)"/g)].map(m=>Number(m[1]));
 // Keep the pinned key fonts (14/19px), card labels (15px), and one
 // trust subtitle at 14px. Refuse a style/fragment that would shrink text.
 if(!sizes.length||sizes.some(n=>!finite(n)||n<14))return null;
 return {width,height:y,fragment,keyRows:keyRows.rows,titleLines:title,secondaryLines:context,minFontPx:Math.min(...sizes),keycapHeightPx:38};
}
function panelPosition(width,height,region,guards,occupied,allowDense=false,preferTop=false){
 if(width<=0||height<=0||region[2]-region[0]<width||region[3]-region[1]<height)return null;
 // Fixed lower left/right first; then conservative grid search. No panel over
 // another popup, true target, assembly, or supplied captured-pixel bounds.
 const [l,t,r,b]=region.map(Math.round),ys=[...(preferTop?[t,b-height]:[b-height,t]),...Array.from({length:8},(_,i)=>Math.round(t+(b-height-t)*i/7))];
 const xs=[l,r-width,...Array.from({length:10},(_,i)=>Math.round(l+(r-width-l)*i/9))];
 const choose=(xx,yy)=>{for(const y of yy)for(const x of xx){
  const p=box(Math.round(x),Math.round(y),width,height);
  if(p[0]<l||p[1]<t||p[2]>r||p[3]>b||!guards.every(g=>clear(p,g))||occupied?.(p))continue;
  return p;
 }return null;};
 const first=choose(xs,ys);if(first||!occupied||!allowDense)return first;
 // Exact source guide may cross all coarse placements. Search the same safe
 // region more closely, without shrinking the panel or ignoring geometry.
 const denseX=Array.from({length:Math.floor((r-l-width)/16)+1},(_,i)=>l+i*16),denseY=Array.from({length:Math.floor((b-t-height)/16)+1},(_,i)=>b-height-i*16);
 return choose([r-width,...denseX],[t,...denseY]);
}
/** Mask only used if projection unavailable: prove full candidate rectangle
 * empty of native alpha, not just one pixel. Coordinates are logical V8 space. */
export function alphaOccupancy(data,width,height,W=width,H=height){
 if(data.length!==width*height*4)throw Error('Expected raw RGBA for occupancy');
 const stride=width+1,ii=new Uint32Array(stride*(height+1));
 for(let y=0;y<height;y++){let n=0;for(let x=0;x<width;x++){n+=data[(y*width+x)*4+3]>0?1:0;ii[(y+1)*stride+x+1]=ii[y*stride+x+1]+n;}}
 return p=>{const x0=Math.max(0,Math.floor((p[0]-12)*width/W)),y0=Math.max(0,Math.floor((p[1]-12)*height/H)),
 x1=Math.min(width,Math.ceil((p[2]+12)*width/W)),y1=Math.min(height,Math.ceil((p[3]+12)*height/H));
 return ii[y1*stride+x1]-ii[y1*stride+x0]-ii[y0*stride+x1]+ii[y0*stride+x0]>0;};
}
/** Region in logical V8 coordinates derived from actual header scrim pixels.
 * Only used by opted-in native observation/director capture. */
export function measuredNativePopupRegion(plan,height,maxY){
 const W=plan?.W,H=plan?.H;
 if(![W,H,height,maxY].every(Number.isInteger)||W<240||H<240||height<1||maxY<0||maxY>=height)
  throw Error('Invalid measured native header popup region');
 const top=Math.max(Math.ceil(80*H/720),Math.ceil((maxY+1)*H/height+12));
 const region=[24,top,W-24,H-54*H/720];
 if(!sane(region,W,H))throw Error('Measured native popup region has no safe extent');
 return region;
}
/** Compact header surface + existing V8 floating fragments. */
export function floatingHudOverlay({overlay,frame,render,plan,hudEvidence,sourceStep=null,dimension='',dimensionBasis=null,targetRect=null,groupRect=null,popoverRect=null,visibilityClose=false,occupied=null,region=null,guiProof=false,guiHeaderOffset=null,verifiedContext=null,verificationContext=null,compiledContext=null,hexGuiProof=null,preferredHorizontalRail=null,recordedUiScreenshotSha256=null,nativePlacementEnabled=false,nativeEntryEnabled=true,nativeDimensionEnabled=true,nativeReservedRail=false,enclosedPartLabel=null,strictNativeOccupancy=false,sourceEventLabel=null}){
 if(sourceEventLabel!==null&&(hudEvidence?.level!=='procedural'||hudEvidence?.basis!=='exact archived recipe prefix, not GUI input'||guiProof||compiledContext||
    typeof sourceEventLabel.name!=='string'||!sourceEventLabel.name.trim()||
    !Number.isInteger(sourceEventLabel.line)||sourceEventLabel.line<1||
    typeof sourceEventLabel.label!=='string'||!sourceEventLabel.label.startsWith('源：')||Array.from(sourceEventLabel.label).length>14))
   throw Error('Source event label requires bound archive recipe context');
 const compiled=isTrustedCompiledBamsEvidence(compiledContext);
 if(compiledContext&&!compiled||compiled&&guiProof)throw Error('Invalid or conflicting compiled route evidence');
 const hexGui=!!hexGuiProof&&isTrustedHexCupGuiStep9(hexGuiProof,compiledContext);
 if(hexGuiProof&&!hexGui)throw Error('Unverified scoped GUI bridge');
 const W=plan.W,H=plan.H,hasTarget=sane(targetRect,W,H),guards=[targetRect,groupRect,popoverRect].filter(r=>sane(r,W,H));
 if(strictNativeOccupancy&&(compiled||guiProof||!sane(region,W,H)||typeof occupied!=='function'))throw Error('Measured native popup requires safe region and actual alpha occupancy');
 const unplaced=strictNativeOccupancy?occupied:compiled?(occupied??null):!guiProof&&(!(frame.active!=null&&render.anchors?.active)||popoverRect||!hasTarget&&!sane(groupRect,W,H))?occupied??(()=>true):null;
 if(guiProof&&!isTrustedGuiVerification(verifiedContext,verificationContext))throw Error('Floating GUI panel requires independently verified receipt');
 const recordedUi=guiProof&&verifiedContext?.software==='Arachne'&&verifiedContext.sourceKind==='recorded-ui';
 if(recordedUi&&(sourceStep||hudEvidence?.level!=='gui-tested'||recordedUiScreenshotSha256!==verifiedContext.screenshotSha256))throw Error('Arachne recorded UI proof must bind its actual screenshot, never a native CLI step');
 if(recordedUiScreenshotSha256&&!recordedUi)throw Error('Arachne recorded screenshot proof missing');
 if(compiled){
  const scale=W/compiledContext.width;
  if(!Number.isFinite(scale)||scale<=0||Math.abs(H/compiledContext.height-scale)>1e-6||frame.active!=null)throw Error('Compiled stage must preserve RGB aspect and embedded detail');
  guards.push(...compiledContext.guards.map(r=>r.map(x=>x*scale)));dimension=compiledContext.dimension;dimensionBasis=compiledContext.dimensionBasis;
 }else if(!guiProof){
  const derived=nativeDimensionText(sourceStep);
  if(dimension&&dimension!==derived)throw Error('Dimension popup does not match source parameters');
  dimension=nativeDimensionEnabled?derived:null;dimensionBasis=dimension?'archived native params.size (m), optional bevel/radius':null;
 }
 const actualKeys=guiProof?verifiedContext.keys:[];
 const mapped=!compiled&&!guiProof&&nativeEntryEnabled&&hudEvidence?.level==='procedural'?equivalentNativeRoute(sourceStep):null;
 const placementRoute=nativePlacementEnabled&&mapped?equivalentNativePlacement(sourceStep):null;
 const placementText=placementRoute?nativePlacementText(sourceStep):null;
 const candidateKeys=mapped?sourceStep.gui.menu.slice(1,2):[];
 const scoped=(compiled?(compiledContext.keys.length?{keys:hexGui?hexGuiProof.keys:compiledContext.keys,scope:hexGui?hexGuiProof.scope:compiledContext.scope,basis:hexGui?hexGuiProof.basis:compiledContext.basis,menu:compiledContext.menu,confirmed:false}:null):actualKeys.length?{keys:actualKeys,scope:recordedUi?verifiedContext.scope:'Blender · 已实测',basis:recordedUi?verifiedContext.basis:'verified GUI receipt',menu:null,confirmed:recordedUi?frame.confirmed===true:true}:candidateKeys.length?{keys:candidateKeys,scope:'形体入口 · 未实测',basis:mapped.basis,menu:sourceStep.gui.menu.slice(2).join(' › '),confirmed:false}:null);
 // Static editorial header: pinned V8 draws empty op strings (no glyphs).
 // The actual operation and credibility remain once in a source-scoped card.
 const opTitle=compiled?compiledContext.title:String(frame.op?.title??'当前操作');
 const opLabel=hexGui?'已实测':compiled?compiledContext.label:guiProof?'已实测':hudEvidence?.level==='procedural'?'程序化操作':'待核验';
 const take=(s,n)=>Array.from(String(s)).slice(0,n).join('');
 const opText=label=>take(opTitle,Math.max(1,23-Array.from(label).length-3))+' · '+label;
 // A free-standing card has no model leader to identify an enclosed part.
 // Preserve the operation scope and put the approved part name on the card.
 const enclosedTitle=enclosedPartLabel&&!nativeReservedRail&&!placementRoute&&!scoped?
  '新增'+enclosedPartLabel+' · '+opLabel:null;
 const operationTitle=enclosedTitle??opText(opLabel);
 const noKeyOperation=!scoped;
 const targetLabel=String(frame.activeLabel??'').replace(/^当前新增 · /,'').split(' · ').at(-1).trim();
 const available=23-Array.from(operationTitle).length-3;
 const activeLabel=noKeyOperation?operationTitle+(targetLabel&&available>0&&!opTitle.includes(targetLabel)?' · '+take(targetLabel,available):''):frame.activeLabel;
 const displayDimension=compiled?dimension.replace(/^倒角 /,'宽度 '):placementText?'候选尺寸 · Z-up '+placementText.dimensions:dimension;
 if(placementRoute)dimensionBasis=placementRoute.basis;
 // Multiple-object courses need a named target even before a planned creation.
 // The verifier binds identity from the real snapshots, not a screen guess.
 const named=compiled&&compiledContext.multipleObjects&&compiledContext.objectName?String(compiledContext.objectName):null;
 const present=named?compiledContext.objectPresent===true:false;
 const objectMeta=named?{objectName:named,objectPresent:present,objectRole:present?'current-object':'planned-target'}:{};
 const kindByOp={ADD:'尺寸',CYL:'尺寸',S:'尺寸',APPLY:'参数',G:'位移',D:'位移',I:'尺寸',BEVEL:'尺寸',FACE:'选区',BOUNDARY:'选区',CLEAR:'选区',ALL:'选区',R:'旋转',E:'位移'};
 const parameterTitle=named?(!present?'目标 · ':((kindByOp[compiledContext.operation]??'参数')+' · '))+named:((recordedUi?(verifiedContext.operationKind==='rotation'?'角度':'位移'):'尺寸')+' · '+(guiProof?'几何读数':'工程参数'));
 const f={...frame,activeLabel,op:{...frame.op,title:'',status:'',keys:[],cue:'',detail:'',value:'',annotation:displayDimension||null}};
 let base,placement=null;
 const active=f.active!=null&&render.anchors?.active;
 if(active){
  // All model callouts, not just visibility-close, use the existing safety path.
  const safe=targetSafeOverlay({overlay,frame:f,render,plan,targetRect,groupRect,floatingDimensions:true,...(strictNativeOccupancy?{region,occupied}:{})});
  base=String(safe.svg);placement=safe.placement;
  if(placement.panelRect)guards.push(placement.panelRect);
 }else base=String(overlay({...f,active:null},render,plan));
 // Actual proof is a still; move existing header within the captured viewport,
 // remove only the synthetic programme time rail which overlaps Blender timeline.
 if(guiProof&&guiHeaderOffset){
  const m=base.match(/^(<svg[^>]+><defs>[\s\S]*?<\/defs>)([\s\S]*?)(<rect width="[^"]+" height="44"[^>]*fill="url\(#fade\)"[\s\S]*)<\/svg>$/);
  if(!m)throw Error('Pinned proof header/footer structure changed');
  const header=m[2].replace('x="'+(W-30)+'" y="33"','x="'+(guiHeaderOffset.right-guiHeaderOffset.x)+'" y="33"');
  base=m[1]+move(header,guiHeaderOffset.x,guiHeaderOffset.y)+'</svg>';
 }
 const popupRegion=region??[24,H*205/720+12,W-24,H-54*H/720];
 let pendingRail=null;
 const popups=[],add=(kind,card,keys=null,meta={})=>{
  const kw=keys?.width??0,ph=card.height+(keys?6+keys.height:0),pw=Math.max(card.width,kw);
  const rect=panelPosition(pw,ph,popupRegion,guards,unplaced,compiled||strictNativeOccupancy,nativeReservedRail);
  if(!rect){popups.push({kind,mode:'suppressed-no-safe-space',rect:null,...meta});return false;}
  const [x,y]=rect;
  let fragment=move(card.card,x-card.x,y-card.y);
  if(keys)fragment+=move(keys.fragment,x-keys.x,y+card.height+6-keys.y);
  base=insert(base,fragment);guards.push(rect);popups.push({kind,mode:'floating-card',rect,...meta});return true;
 };
 if(dimension&&dimensionBasis&&placement?.mode!=='target-safe-card')
  add('dimensions',cardFragment(overlay,f,render,plan,noKeyOperation?operationTitle:placementRoute?'候选尺寸 · Z-up':parameterTitle,placementRoute?placementText.dimensions:displayDimension),null,{value:displayDimension,sourceValue:dimension,basis:dimensionBasis,anchor:null,...(enclosedTitle?{enclosedTitle}:{}),...objectMeta,...(placementRoute?{placementScope:placementRoute.scope,coordinateFrame:placementRoute.coordinateFrame,values:placementRoute.dimensionsXYZ_Zup_m}:{}),...(noKeyOperation?{operation:{title:opTitle,label:opLabel}}:{})});
 else if(dimension&&dimensionBasis&&placement?.mode==='target-safe-card')
  popups.push({kind:'dimensions',mode:'model-callout',rect:placement.panelRect,value:displayDimension,sourceValue:dimension,basis:dimensionBasis,anchor:placement.anchor,...(placementRoute?{placementScope:placementRoute.scope,coordinateFrame:placementRoute.coordinateFrame,values:placementRoute.dimensionsXYZ_Zup_m}:{}),...(noKeyOperation?{operation:{title:opTitle,label:opLabel}}:{})});
 // Compact fallback only after the normal native dimensions card fails.
 // A reserved teaching rail may deliberately omit candidate entry hints while
 // retaining its true native dimensions and operation. Existing callers
 // retain their original layout; no actual native pixel
 // or verified ray anchor is moved, and the full padded rail must be empty.
 if(strictNativeOccupancy&&(nativeEntryEnabled||nativeReservedRail)&&dimension&&popups.at(-1)?.kind==='dimensions'&&popups.at(-1)?.mode==='suppressed-no-safe-space'){
  const narrowPart=!nativeReservedRail&&noKeyOperation&&!placementRoute&&!enclosedTitle&&
   hudEvidence?.level==='procedural'&&hudEvidence.original?.title&&hudEvidence.sourcePart?
   nativeNarrowPart(sourceStep?.name):null;
  const prior=popups.at(-1),label=narrowPart?[hudEvidence.original.title,narrowPart,opLabel].join(' · '):
   nativeReservedRail&&enclosedPartLabel&&!placementRoute?
   enclosedPartLabel+' · 尺寸':nativeReservedRail&&noKeyOperation?
   [hudEvidence?.original?.title||opTitle,hudEvidence?.sourcePart,opLabel].filter(Boolean).join(' · '):
   noKeyOperation?operationTitle:placementRoute?'候选尺寸 · Z-up':parameterTitle;
  const rail=compactNativeDimensionRail(overlay,f,render,plan,label,placementRoute?placementText.dimensions:displayDimension,nativeReservedRail);
  const rect=rail&&panelPosition(rail.width,rail.height,popupRegion,guards,unplaced,true,nativeReservedRail);
  if(rect){
   base=insert(base,move(rail.fragment,rect[0],rect[1]));guards.push(rect);
   popups[popups.length-1]={...prior,mode:'floating-card',rect,layout:'compact-native-dimension-rail',
    compact:{titleLines:rail.titleLines,valueLines:rail.valueLines,axisBasis:rail.axisBasis,minFontPx:rail.minFontPx,sourceScale:1,guardPaddingPx:12,...(nativeReservedRail?{maxCodepoints:11}:narrowPart?{narrowPart}:{})}};
  }
 }
 if(scoped){
  const {keys,scope,basis,menu,confirmed}=scoped;
  // At real 960px width the original 38px keycaps need their full size.
  // The compiled route's one-line scope already says this is not real input;
  // wheel count is text, not fabricated keycap. Keep the full source hint in evidence.
  const label=compiled?opTitle+' · '+(hexGui?'已实测':'等效推导'):operationTitle;
  const secondary=recordedUi?(frame.confirmed?'真实界面 · 操作核验':'真实界面 · 确认前态'):hexGui?'几何回放 · 非GUI录屏':compiled?(['TAB','EXIT'].includes(compiledContext.operation)?(named?('对象 · '+named):null):(named&&compiledContext.operation==='D'&&compiledContext.sourceObjectName?((menu||'复制')+' · 源 '+compiledContext.sourceObjectName):(menu||null))):guiProof?null:'形体入口未实测 · '+menu;
  const focus=compiled?compiledFocus(compiledContext):-1;
  const keyRows=compiled?compiledKeyRows(overlay,f,render,plan,keys,focus):keyFragment(overlay,f,render,plan,keys,confirmed);
  const meta={keys,scope,basis,menu,anchor:null,operation:{title:opTitle,label:opLabel},displayLabel:label,...objectMeta,...(compiled?{compiledSequence:compiledContext.sequence,focusIndex:focus,focusBasis:'original compiled teaching cue, not historical input',cueText:compiledContext.cueText,rows:keyRows?.rows??[]}: {})};
  const placed=add('keys',cardFragment(overlay,f,render,plan,label,secondary),keyRows,meta);
  // Defer the optional recovery until all pre-existing cards have been
  // placed; a new rail may not move a previous dimension or semantic cue.
  if(!placed&&compiled&&!hexGui&&compiledContext.level==='equivalent-derived'&&W===compiledContext.width&&H===compiledContext.height)
   pendingRail={index:popups.length-1,secondary,keys,focus,meta};
 }
 if(placementRoute){
  // Separate absolute position and optional panel toggle. Both use the exact
  // V8 fragments and ordinary occupancy/target guards; no synthetic leaders.
  // An unplaced candidate remains explicit in the popup receipt, never overlapped.
  add('native-position',cardFragment(overlay,f,render,plan,'候选位置 · Z-up',placementText.position),null,
   {scope:placementRoute.scope,basis:placementRoute.basis,coordinateFrame:placementRoute.coordinateFrame,values:placementRoute.positionXYZ_Zup_m,anchor:null,value:placementText.position});
  const panel=placementRoute.transformPanel;
  add('native-transform-panel',cardFragment(overlay,f,render,plan,'项目 › 变换',panel.condition+' · 未实测'),
   keyFragment(overlay,f,render,plan,[panel.key],false),{scope:placementRoute.scope,basis:placementRoute.basis,keys:[panel.key],optional:true,condition:panel.condition,menu:panel.menu,anchor:null});
 }
 if(noKeyOperation&&!dimension&&placement?.mode!=='target-safe-card')add('operation',cardFragment(overlay,f,render,plan,operationTitle,null),null,{operation:{title:opTitle,label:opLabel},anchor:null});
 if(frame.op.cue){
  const heading=sourceEventLabel?.label??'操作提示';
  add('semantic',cardFragment(overlay,f,render,plan,heading,frame.op.cue),null,
      {value:frame.op.cue,basis:'existing verified semantic cue',anchor:null,
       ...(sourceEventLabel?{sourceEvent:{...sourceEventLabel},heading,basisTitle:'bound source event name; not inferred geometry or GUI input'}:{})});
 }
 if(pendingRail){
  const {index,secondary,keys,focus,meta}=pendingRail;
  const rail=compactKeyRail(overlay,f,render,plan,opTitle,secondary,keys,focus);
  let rect=rail&&panelPosition(rail.width,rail.height,popupRegion,guards,unplaced,true);
  // Only the standard BAMS safe region may borrow two pixels of *outer*
  // margin. Keep header/rail limits and all 12px geometry guards unchanged.
  if(!rect&&rail&&popupRegion[0]===24&&popupRegion[2]===W-24){
   const sideRegion=[22,popupRegion[1],W-22,popupRegion[3]];
   rect=panelPosition(rail.width,rail.height,sideRegion,guards,unplaced,true);
  }
  // A large assembly can fill both side rails yet leave a shallow strip
  // beneath it. Reflow exactly the same V8 label and authentic keys in
  // one horizontal row, as a final fallback without changing the source.
  const horizontal=()=>{
   const card=cardFragment(overlay,f,render,plan,meta.displayLabel,secondary);
   const row=compiledKeyRows(overlay,f,render,plan,keys,focus,W);
   const width=card.width+6+(row?.width??0),height=Math.max(card.height,row?.height??0);
   const sizes=[...card.card.matchAll(/font-size="([0-9.]+)"/g),...(row?.fragment.matchAll(/font-size="([0-9.]+)"/g)??[])].map(m=>Number(m[1]));
   if(!row||!sizes.length||sizes.some(n=>!finite(n)||n<14))return false;
   // Continuity is a preference, never a privilege to cover new geometry.
   // Only the previous adjacent frame in this operation may nominate a
   // location, and the full current guard/guide/region check still runs.
   const p=preferredHorizontalRail;
   const fixed=sane(p,W,H)&&p[2]-p[0]===width&&p[3]-p[1]===height&&p[0]>=popupRegion[0]&&p[1]>=popupRegion[1]&&p[2]<=popupRegion[2]&&p[3]<=popupRegion[3]&&guards.every(g=>clear(p,g))&&!unplaced?.(p);
   const shallow=fixed?p:panelPosition(width,height,popupRegion,guards,unplaced,true);
   if(!shallow)return false;
   const fragment=move(card.card,-card.x,(height-card.height)/2-card.y)+move(row.fragment,-row.x+card.width+6,(height-row.height)/2-row.y);
   base=insert(base,move(fragment,shallow[0],shallow[1]));guards.push(shallow);
   popups[index]={kind:'keys',mode:'floating-card',rect:shallow,...meta,rows:row.rows,layout:'compact-horizontal-rail',
    compact:{sourceScale:1,minFontPx:Math.min(...sizes),keycapHeightPx:38,guardPaddingPx:12,outerMarginPx:Math.min(shallow[0],W-shallow[2])}};
   return true;
  };
  if(preferredHorizontalRail&&horizontal()){
   // Keep the already readable rail rather than returning to a side rail
   // during a few transient frames of the same operation.
  }else if(rect){
   const suppressed=popups[index];
   if(suppressed?.kind!=='keys'||suppressed.mode!=='suppressed-no-safe-space')throw Error('Expected suppressed normal key panel');
   base=insert(base,move(rail.fragment,rect[0],rect[1]));guards.push(rect);
   popups[index]={kind:'keys',mode:'floating-card',rect,...meta,rows:rail.keyRows,layout:'compact-side-rail',
    compact:{titleLines:rail.titleLines,secondaryLines:rail.secondaryLines,originalSecondary:secondary??'',minFontPx:rail.minFontPx,keycapHeightPx:rail.keycapHeightPx,sourceScale:1,guardPaddingPx:12,outerMarginPx:Math.min(rect[0],W-rect[2])}};
  }else horizontal();
 }
 return {svg:Buffer.from(base),placement,popups,header:{title:plan.visual.title,credit:plan.visual.credit,theme:plan.visual.theme,operation:'',status:'',keys:[],detail:'',cue:'',value:''},operation:{title:opTitle,label:opLabel,basis:hexGui?hexGuiProof.basis:compiled?compiledContext.basis:guiProof?(recordedUi?verifiedContext.basis:'verified GUI receipt'):hudEvidence?.basis??'native source; no GUI receipt'},frame:f};
}
