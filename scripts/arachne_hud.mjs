import nativeRoute from './arachne_native_route.js';
export const {archivedCandidate,equivalentNativeRoute}=nativeRoute;
/** Presentation-only captions for verified native source states. No keyboard replay. */
import {isTrustedGuiVerification} from './arachne_gui_evidence.mjs';
const finite=v=>typeof v==='number'&&Number.isFinite(v);
const short=(value,max)=>{const a=Array.from(String(value??''));return a.length>max?a.slice(0,max-1).join('')+'…':a.join('');};
const mm=v=>String(Number((v*1000).toFixed(3)))+'mm';
// Presentation-only literal part-name glossary. Exact noun matches avoid
// inferring material, shape or function from geometry or unrelated labels.
export function nativeReadablePartAlias(name){
 if(typeof name!=='string')return null;
 const noun=name.split(' | ').at(-1).trim().toLowerCase();
 const fixed=noun==='checkout walnut structural cabinet'?'收银柜体':
  noun==='reading loveseat wooden plinth'?'双人沙发木底座':noun==='reading loveseat lower rail'?'双人沙发下横档':null;
 const foot=noun.match(/^reading loveseat solid foot ([0-9]+\.[0-9]+)$/);
 const displayName=fixed||(foot?'双人沙发实心脚 '+foot[1]:null);
 return displayName?{policy:'native-readable-part-v1',sourceName:name,displayName}:null;
}
// In the 122 px native rail a clipped operation often names only the
// cabinet, or the first letters of the English room name. Keep the authored
// object and operation in the receipt. Fit its distinguishing noun in one row.
const narrowNouns=new Map([
 ['Bookshop | Checkout walnut structural cabinet','收银柜体'],
 ['Architecture | window west reveal / jamb','西侧窗洞立边'],
 ['Architecture | pane 1 rainfall streak 01','窗1雨痕01'],
 ['雨夜书店 | 陈列桌 / 桌面','陈列桌面'],
 ['雨夜书店 | 陈列桌 / 斜放插画集 下封面','斜放画集下封面'],
 ['Bookshop | Reading loveseat solid foot 1.1','实心脚1.1'],
 ['Bookshop | Reading loveseat brass shoe 1.1','黄铜脚套1.1'],
 ['Bookshop | Reading loveseat solid foot 1.2','实心脚1.2'],
 ['Bookshop | Checkout panel brass lozenge 1','黄铜菱饰1'],
 ['Bookshop | Checkout lamp shade lip','灯罩口沿'],
 ['Bookshop | Reading woven rug foundation','地毯底布'],
 ['Bookshop | Reading rug small woven diamond 1','地毯小菱纹1'],
 ['Bookshop | Window-side plant saucer','花盆托盘'],
]);
export function nativeNarrowPart(name){
 if(typeof name!=='string')return null;
 const book=name.match(/^雨夜书店 \| (?:后[左右]书柜|左侧双格书柜) \/ 格[0-9]+ 层[0-9]+ (册|平放书 )([0-9]+) · (书脊|左封皮|右封皮|烫金题签|纸页|封面|纸芯|封底|横书脊)$/u);
 if(!book)return narrowNouns.get(name)??null;
 const noun=(book[1]==='册'?'册':'平放')+book[2]+'·'+book[3];
 return Array.from(noun).length<=7?noun:null;
}
export function nativeReadableName(s,{directed=false}={}){
 const n=String(s.name).split(' | ').at(-1).trim(),low=n.toLowerCase();
 const known=s.teaching?.displayName||s.teaching?.label||s.displayName;
 if(known&&/[\u4e00-\u9fff]/.test(known))return {human:String(known),source:n};
 if(/[\u4e00-\u9fff]/.test(n))return {human:n,source:n};
 const partAlias=directed?nativeReadablePartAlias(s.name):null;
 if(partAlias)return {human:partAlias.displayName,source:n,partAlias};
 const direction={west:'西',east:'东',left:'左',right:'右',front:'前',back:'后',rear:'后'};
 const side=Object.keys(direction).find(x=>new RegExp('\\b'+x+'\\b').test(low));let human=null;
 const bench=low.match(/^garden bench (seat slat|leg|lateral frame|back upright|back slat) ([0-9]+(?:-[0-9]+)?)$/);
 if(low.includes('open cutaway floor'))human='开放剖面地板';
 else if(low.includes('rear')&&low.includes('jamb')){const d=['west','east','left','right'].find(x=>low.includes(x));if(d)human='后墙'+direction[d]+'侧窗洞边墙';}
 else if(low.includes('plaster wall')&&side)human=direction[side]+'侧抹灰墙';
 else if(low==='floor foundation')human='地板承托底板';
 else if(low.startsWith('floor border')&&side)human='地板'+direction[side]+'侧收边';
 else if(!directed)return {human,source:n};
 else if(/^floorboard [0-9]+-[0-9]+$/.test(low)){const [,r,c]=low.match(/^floorboard ([0-9]+)-([0-9]+)$/);human='木地板 '+r+'-'+c;}
 else if(/(?:^|[_ ])lampweightedfoot$/.test(low))human='灯具配重底座';
 else if(/(?:^|[_ ])lampfootbrasscap$/.test(low))human='底座黄铜盖';
 else if(/(?:^|[_ ])lampswivel$/.test(low))human='转动底座';
 else if(/(?:^|[_ ])lamparmjoint\d+$/.test(low))human='灯臂连接球 '+low.match(/\d+$/)[0];
 else if(/(?:^|[_ ])lamparm\d+$/.test(low))human='灯臂杆 '+low.match(/\d+$/)[0];
 else if(/(?:^|[_ ])lamphinge$/.test(low))human='灯罩铰接球';
 else if(/(?:^|[_ ])lampshade$/.test(low))human='灯罩';
 else if(/(?:^|[_ ])lampshadelip$/.test(low))human='灯罩收边';
 else if(/(?:^|[_ ])lampreflector$/.test(low))human='反光罩';
 else if(/(?:^|[_ ])lampbulb$/.test(low))human='灯泡';
 else if(bench)human='花园长椅 · '+({'seat slat':'座面木条',leg:'椅腿','lateral frame':'侧框','back upright':'靠背立杆','back slat':'靠背板条'})[bench[1]]+' '+bench[2];
 else if(low==='garden bench low central stretcher')human='花园长椅 · 底部横撑';
 return {human,source:n};
}
export function chapterHeading(spec,index,fallback='',portrait=false){
 const chapters=(spec.chapters||[]).filter(c=>Number.isInteger(c.index)&&c.index>0);
 const ids=new Set(chapters.map(c=>c.index));
 if(spec.glassAnnex&&Number.isInteger(spec.glassAnnex.chapter))ids.add(spec.glassAnnex.chapter);
 const original=chapters.find(c=>c.index===index)?.title||fallback||'章节';
 const title=String(original).replace(/^\s*\d+\s*[·．.、]\s*/,'');
 const n=ids.size||index,prefix=String(index).padStart(2,'0')+'/'+String(n).padStart(2,'0')+' · ';
 return short(prefix+title,portrait?19:32);
}
export function layoutCue(group,step){
 const l=group?.layout,p=l?.period,rows=l?.rowCounts,first=l?.firstLengthsM;
 if(!l||!Number.isInteger(step)||step<group.start||step>group.end||
    !finite(l.gapM)||l.gapM<0||!Number.isInteger(l.rows)||l.rows<3||
    !Array.isArray(rows)||rows.length!==l.rows||!rows.every(x=>Number.isInteger(x)&&x>=2)||
    rows.reduce((a,b)=>a+b,0)!==group.count)return '';
 const result=['间隙 '+mm(l.gapM)];
 const periodic=Number.isInteger(p)&&p>=2&&p*2<=l.rows;
 if(periodic&&l.staggerFirstJointVerified===true&&Array.isArray(first)&&first.length===l.rows&&
    first.every((v,j)=>finite(v)&&v>0&&Math.abs(v-first[j%p])<2e-6)){
  const deltas=first.slice(1,p).map((v,j)=>v-first[j]);
  if(deltas.length&&Math.abs(deltas[0])>2e-6&&deltas.every(v=>Math.abs(v-deltas[0])<2e-6))
    result.push('首件级差 '+mm(Math.abs(deltas[0])));
 }
 if(periodic&&rows.every((v,j)=>v===rows[j%p]))result.push('每排 '+rows.slice(0,p).join('/')+' 件');
 return '布局观察 · '+result.join(' · ');
}
export const directorReason=why=>({
 'boundary primitive':'前序构件','first cross-section':'截面代表件',
 'layout representative':'布局代表件','dimension extreme':'尺寸极值',
 'first material variant':'首次材质变体','batch completion':'原生批次完成',
 'chapter span entry':'章节起点','first rotated primitive':'首次旋转部件','first primitive shape':'新几何类型','geometry growth':'连续装配',
 'family construction representative':'同族代表件','verified repeated parameter pattern':'重复参数构造',
 'unclassified operation: preserve':'独立构造','verified layout representative':'布局代表件',
 'first repeated member':'重复构造首件','repeat group completion':'重复构造完成',
 'family dimension extreme':'尺寸极值','first family material variant':'首次材质变体',
 'first chapter material variant':'本章首种材质','detail representative':'细节代表件',
 'chapter entry':'章节起点','chapter completion':'章节完成','batch entry':'原生批次开始'
})[why]||'当前原生状态';



// Presentation labels are determined by trusted *verification context*, not
// strings such as gui.status, frame.confirmed or CLI replay success. The native
// scene renderer has no GUI verification adapter and supplies no such context.
const trustLevels=Object.freeze({
 'gui-tested':'已实测',
 'equivalent-derived':'等效推导',
 'procedural':'程序化操作',
 'unknown':'待核验',
});
const keyWidth=k=>Math.max(37,k.length*13+18)+7; // existing V8 keycaps rule
function verifiedKeys(keys,budget){
 if(!Array.isArray(keys)||!keys.length||keys.some(k=>typeof k!=='string'||!k.trim()||/[\r\n\t]/.test(k)))return [];
 // Do not silently display a truncated sequence as a full executable command.
 return keys.reduce((sum,k)=>sum+keyWidth(k),0)<=budget?[...keys]:[];
}
// Deterministic candidate operation mapping, NOT a GUI or topology replay.
// For these simple axis-aligned primitives only, confirm source kind, exact
// archived menu, source dimensions and position mapped from Y-up to Z-up,
// no modifiers or inferred Euler conversion. Material/UV remain unverified.
/**
 * Trusted-verifier adapter boundary, not a GUI receipt validator. A caller
 * may provide trustedVerification only as output of its independent verifier.
 * Never populate it from a course JSON, frame fields or a user-supplied flag.
 * Current native render entrypoint intentionally supplies NONE (all procedural).
 */
export function hudTrust({nativeSource=false,trustedVerification=null,verificationContext=null,width=1280,sourceStep=null}={}){
 const verification=nativeSource?null:trustedVerification;
 const proven=!nativeSource&&isTrustedGuiVerification(verification,verificationContext);
 let level=nativeSource?'procedural':'unknown',keys=[],verificationSha256=null,basis=nativeSource?'original native recipe or derived material state; no GUI receipt':'no verified operation source',route='';
 const mapped=nativeSource?equivalentNativeRoute(sourceStep):null;
 if(mapped)route=mapped.route; // scoped base-shape route, never a whole-transaction upgrade
 if(proven&&verification.kind==='gui-replayed'&&verification.actualInput===true){
  level='gui-tested';basis='independently checked GUI execution receipt';verificationSha256=verification.evidenceSha256;keys=verifiedKeys(verification.keys,Math.max(0,width-62));
 } // No equivalence verifier is wired yet; unauthenticated claims stay unknown.
 return {level,label:trustLevels[level],keys,basis,route,verificationSha256};
}
const textWidth=s=>/[\u0000-\u00ff]/u.test(s)?0.65:1;
export function compactHudText(value,budget){
 const chars=Array.from(String(value??'').replace(/\s+/gu,' ').trim());
 const cost=chars.reduce((n,c)=>n+textWidth(c),0);
 if(cost<=budget)return chars.join('');
 let n=0,i=0;
 while(i<chars.length&&n+textWidth(chars[i])+1<=budget)n+=textWidth(chars[i++]);
 return chars.slice(0,i).join('').trimEnd()+'…';
}
/** V9 keeps the exact V8 title, text rows, keycaps and callout pipeline.
 * Prior verbose teaching metadata remains in evidence, never lost or silently
 * upgraded. Only independent, actionable numerics survive on the surface.
 */
export function compactHud(frame,{nativeSource=false,trustedVerification=null,verificationContext=null,width=1280,part='',usePartInTitle=false,semanticCue='',sourceStep=null,step=null}={}){
 if(!frame.op)return {frame,evidence:null};
 const old=frame.op,trust=hudTrust({nativeSource,trustedVerification,verificationContext,width,sourceStep});
 const narrow=width<1000,titleBudget=narrow?24:35,lineBudget=narrow?32:51;
 const originalTitle=String(old.title??'');
 const suffix=part?' · '+part:'';
 const coreTitle=!usePartInTitle&&suffix&&(frame.active!=null||frame.popover)&&originalTitle.endsWith(suffix)?originalTitle.slice(0,-suffix.length):originalTitle;
 const title=compactHudText([coreTitle,usePartInTitle&&part&&!coreTitle.endsWith(suffix)?part:''].filter(Boolean).join(' · '),titleBudget);
 // Cue supplied by the existing verified layout/material logic; never forward
 // opaque status/provenance strings or archived unexecuted candidate paths.
 const cue=trust.keys.length?'':compactHudText(semanticCue,lineBudget);
 const detail=compactHudText(old.detail,lineBudget);
 const compact={...frame,op:{...old,title,status:trust.label,keys:trust.keys,cue,detail,value:''}};
 return {frame:compact,evidence:{schema:'compact-hud-v1',level:trust.level,label:trust.label,basis:trust.basis,sourceStep:step,
  visible:{title,keys:trust.keys,cue,detail},original:{title:old.title??'',status:old.status??'',keys:old.keys??[],cue:old.cue??'',detail:old.detail??'',value:old.value??'',annotation:old.annotation??''},
  sourcePart:part,scopedRoute:trust.route?{scope:'primitive shape and placement only',route:trust.route,basis:equivalentNativeRoute(sourceStep)?.basis??null}:null,verificationSha256:trust.verificationSha256}};
}
