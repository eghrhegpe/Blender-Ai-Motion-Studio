/** Presentation-only captions for verified native source states. No keyboard replay. */
import {isTrustedGuiVerification} from './arachne_gui_evidence.mjs';
const finite=v=>typeof v==='number'&&Number.isFinite(v);
const short=(value,max)=>{const a=Array.from(String(value??''));return a.length>max?a.slice(0,max-1).join('')+'…':a.join('');};
const mm=v=>String(Number((v*1000).toFixed(3)))+'mm';
export function chapterHeading(spec,index,fallback='',portrait=false){
 const chapters=(spec.chapters||[]).filter(c=>Number.isInteger(c.index)&&c.index>0);
 const ids=new Set(chapters.map(c=>c.index));
 if(spec.glassAnnex&&Number.isInteger(spec.glassAnnex.chapter))ids.add(spec.glassAnnex.chapter);
 const original=chapters.find(c=>c.index===index)?.title||fallback||'章节';
 const title=String(original).replace(/^\s*\d+\s*[·．.、]\s*/,'');
 const n=ids.size||index,prefix=String(index).padStart(2,'0')+'/'+String(n).padStart(2,'0')+' · ';
 return short(prefix+title,portrait?19:32);
}
export function archivedCandidate(s){
 const g=s?.gui,p=s?.params;
 if(!p||g?.status!=='candidate-not-executed'||Object.hasOwn(g,'keys')||p.bevel||p.radius||
    !Array.isArray(g.menu)||!g.menu.length||!g.menu.every(x=>typeof x==='string'&&x.trim()))return null;
 return '候选路径（未核验） '+g.menu.join(' › ');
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
 'chapter span entry':'章节起点','first rotated primitive':'首次旋转部件','first primitive shape':'新几何类型','geometry growth':'连续装配'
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
export function equivalentNativeRoute(s){
 const p=s?.params,g=s?.gui,t=s?.teaching,sp=t?.geometry?.sourcePart,cli=t?.singlePartCLI;
 const names={cube:'立方体',cylinder:'圆柱体',sphere:'UV 球体',cone:'圆锥体'};
 const shape=names[p?.shape];
 const vec=v=>Array.isArray(v)&&v.length===3&&v.every(finite);
 const eq=(a,b)=>vec(a)&&vec(b)&&a.every((v,i)=>Math.abs(v-b[i])<1e-8);
 const input=cli?.input,argv=['--json','part','add','--file','state.json','--from',input];
 const cliShape=typeof input==='string'&&/^micro\/[0-9]+\.json$/.test(input)&&
   JSON.stringify(cli.argv)===JSON.stringify(argv)&&cli.shell==='arachne '+argv.join(' ');
 if(!shape||!archivedCandidate(s)||!p.material||t?.perPartReplayVerified!==true||cli?.kind!=='part add'||cli.part!==s.name||!cliShape||
   !/^[a-f0-9]{64}$/.test(cli.sha256??'')||sp?.shape!==p.shape||sp.bevel||sp.radius||!eq(sp.size,p.size)||
   !vec(p.size)||p.size.some(v=>v<=0)||!vec(p.position)||!eq(p.rotation,[0,0,0])||
   !eq(g.rotationXYZ_Zup_deg,[0,0,0])||!eq(g.positionXYZ_Zup_m,[p.position[0],-p.position[2],p.position[1]])||
   !eq(g.dimensionsXYZ_Zup_m,[p.size[0],p.size[2],p.size[1]])||
   JSON.stringify(g.menu)!==JSON.stringify(['物体模式','Shift+A','网格',shape]))return null;
 return {route:g.menu.slice(1).join(' › '),basis:'archived primitive + dimensions/position axis mapping; no GUI, UV or material equivalence proof'};
}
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
