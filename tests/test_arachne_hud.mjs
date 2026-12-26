import test from 'node:test';
import assert from 'node:assert/strict';
import {chapterHeading,archivedCandidate,layoutCue,directorReason} from '../scripts/arachne_hud.mjs';
const g={start:6,end:71,count:66,layout:{rows:18,gapM:.003,period:3,staggerFirstJointVerified:true,rowCounts:Array.from({length:18},(_,i)=>[4,4,3][i%3]),firstLengthsM:Array.from({length:18},(_,i)=>[.447,1.047,1.647][i%3])}};
const a={params:{shape:'cube'},gui:{status:'candidate-not-executed',menu:['物体模式','Shift+A','网格','立方体']}};
test('source chapter replaces hard-coded theme',()=>{
 const spec={chapters:[{index:0,title:'空工程'},{index:1,title:'01 · 任意新章节'},{index:2,title:'02 · 另一章'}],glassAnnex:{chapter:3}};
 assert.equal(chapterHeading(spec,1),'01/03 · 任意新章节');
 assert.equal(chapterHeading(spec,3,'材质派生'),'03/03 · 材质派生');
 assert(Array.from(chapterHeading({...spec,chapters:[{index:1,title:'很长'.repeat(20)}]},1,'',true)).length<=19);
});
test('only evidence-supported members/periods display the numerical pattern',()=>{
 assert.equal(layoutCue(g,6),'布局观察 · 间隙 3mm · 首件级差 600mm · 每排 4/4/3 件');
 assert.equal(layoutCue(g,5),'');assert.equal(layoutCue(g,72),'');
 let q=structuredClone(g);q.layout.staggerFirstJointVerified=false;assert(!layoutCue(q,6).includes('600mm'));
 q=structuredClone(g);q.layout.firstLengthsM[4]+=.05;assert(!layoutCue(q,6).includes('600mm'));
 q=structuredClone(g);q.layout.rowCounts[2]++;assert.equal(layoutCue(q,6),'');
 q=structuredClone(g);q.layout.rowCounts[2]++;q.layout.rowCounts[5]--;assert(!layoutCue(q,6).includes('每排'));
});
test('candidate is explicitly unverified and never keys',()=>{
 assert(archivedCandidate(a).startsWith('候选路径（未核验）'));
 for(const gui of [{...a.gui,keys:[]},{...a.gui,status:'unsupported'},{...a.gui,status:'equivalent'},{...a.gui,menu:[]}])assert.equal(archivedCandidate({...a,gui}),null);
 assert.equal(archivedCandidate({...a,params:{shape:'cube',bevel:.001}}),null);
 assert.equal(archivedCandidate({...a,params:{shape:'ring',radius:.02}}),null);
 assert.equal(directorReason('boundary primitive'),'前序构件');
});

import {hudTrust,compactHud,compactHudText,equivalentNativeRoute} from '../scripts/arachne_hud.mjs';
const fixture={
 name:'LampBulb',params:{shape:'sphere',size:[.068,.07,.08],position:[.06,1.222,1.02],rotation:[0,0,0],material:{color:'#E6D7AA'}},
 gui:{status:'candidate-not-executed',menu:['物体模式','Shift+A','网格','UV 球体'],positionXYZ_Zup_m:[.06,-1.02,1.222],dimensionsXYZ_Zup_m:[.068,.08,.07],rotationXYZ_Zup_deg:[0,0,0]},
 teaching:{perPartReplayVerified:true,geometry:{sourcePart:{shape:'sphere',size:[.068,.07,.08],radius:null,bevel:null}},singlePartCLI:{kind:'part add',part:'LampBulb',sha256:'a'.repeat(64)}},
};
test('credible primitive route requires full source recipe and exact axis mapping; never GUI or UV proof',()=>{
 assert.equal(hudTrust({nativeSource:true,sourceStep:fixture}).label,'程序化操作');
 assert.equal(equivalentNativeRoute(fixture).route,'Shift+A › 网格 › UV 球体');
 assert.equal(hudTrust({nativeSource:true,sourceStep:a}).label,'程序化操作'); // old menu-only
 for(const mutate of [
  s=>s.params.bevel=.001,s=>s.params.rotation=[0,1,0],s=>s.gui.positionXYZ_Zup_m[1]*=-1,
  s=>s.gui.menu[3]='立方体',s=>s.teaching.geometry.sourcePart.size.reverse(),
  s=>s.teaching.perPartReplayVerified=false,s=>s.gui.keys=['G'],s=>s.teaching.singlePartCLI.part='another'
 ]){const s=structuredClone(fixture);mutate(s);assert.equal(hudTrust({nativeSource:true,sourceStep:s}).label,'程序化操作');}
});
test('unknown source is not promoted by old status; isolated trusted verification contexts distinguish all levels',()=>{
 const old={kind:'operation',confirmed:true,op:{title:'新增 圆柱体',status:'真实操作 · GUI 已核验',keys:['G','Z'],cue:'原生首交核验',value:'候选路径（未核验）',annotation:'尺寸 1m'}};
 let c=compactHud({...old,trustedVerification:{checked:true,kind:'gui-replayed'}});assert.equal(c.frame.op.status,'待核验');assert.deepEqual(c.frame.op.keys,[]);
 c=compactHud(old,{nativeSource:true,sourceStep:fixture,showRoute:true});assert.equal(c.frame.op.status,'程序化操作');assert.equal(c.frame.op.cue,'');assert.equal(c.evidence.scopedRoute.route,'Shift+A › 网格 › UV 球体');assert.deepEqual(c.frame.op.keys,[]);
 const trusted={evidenceSha256:'b'.repeat(64),checked:true,sameOperation:true,sameState:true,kind:'gui-replayed',actualInput:true,keys:['G','Z','1','Enter']};
 c=compactHud(old,{trustedVerification:trusted});assert.equal(c.frame.op.status,'已实测');assert.deepEqual(c.frame.op.keys,trusted.keys);
 c=compactHud(old,{trustedVerification:{...trusted,actualInput:false}});assert.equal(c.frame.op.status,'待核验');
 c=compactHud(old,{trustedVerification:{...trusted,kind:'equivalence-proven',operationMappingVerified:true}});assert.equal(c.frame.op.status,'等效推导');
 assert.deepEqual(c.evidence.original, {title:old.op.title,status:old.op.status,keys:old.op.keys,cue:old.op.cue,detail:'',value:old.op.value,annotation:old.op.annotation});
 assert.equal(old.op.status,'真实操作 · GUI 已核验');
 assert.equal(c.frame.op.value,'');
});
test('long metadata stays in evidence; visible lines truncated and over-budget sequence omitted, not partially shown',()=>{
 const old={op:{title:'超长操作'.repeat(40),detail:'非常长的数值信息'.repeat(20),keys:[]}};
 const trusted={evidenceSha256:'b'.repeat(64),checked:true,sameOperation:true,sameState:true,kind:'gui-replayed',actualInput:true,keys:Array(20).fill('Shift+D')};
 const c=compactHud(old,{width:800,trustedVerification:trusted,semanticCue:'间隙 3mm · 首件级差 600mm · 每排 4/4/3 件'});
 assert(c.frame.op.title.endsWith('…'));assert(c.frame.op.detail.endsWith('…'));assert.deepEqual(c.frame.op.keys,[]);
 assert.equal(c.evidence.original.title,old.op.title);assert.equal(c.evidence.original.detail,old.op.detail);
 assert.equal(compactHudText('字'.repeat(50),24).length,24);
 assert.equal(compactHudText('😀'.repeat(50),24).length,47); // no surrogate split
});
test('part title is not duplicated in HUD when already named or visible in a real callout',()=>{
 const old={active:0,op:{title:'新增球体 · 灯泡'}};
 assert.equal(compactHud(old,{part:'灯泡',nativeSource:true}).frame.op.title,'新增球体');
 assert.equal(compactHud({...old,active:null},{part:'灯泡',nativeSource:true,usePartInTitle:true}).frame.op.title,'新增球体 · 灯泡');
 assert.equal(compactHud({op:{title:'新增球体'}},{part:'灯泡',nativeSource:true,usePartInTitle:true}).frame.op.title,'新增球体 · 灯泡');
});
