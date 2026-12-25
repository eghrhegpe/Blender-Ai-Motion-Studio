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

