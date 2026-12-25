/** Presentation-only captions for verified native source states. No keyboard replay. */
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


