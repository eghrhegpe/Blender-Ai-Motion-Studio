import test from 'node:test';
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {floatingHudOverlay,nativeDimensionText,alphaOccupancy} from '../scripts/arachne_floating_hud.mjs';
import {compactHud} from '../scripts/arachne_hud.mjs';
const step={name:'real fixture',params:{shape:'cube',size:[1,2,3],position:[1,2,3],rotation:[0,0,0],material:{color:'#aaccee'}},
 gui:{status:'candidate-not-executed',menu:['物体模式','Shift+A','网格','立方体'],positionXYZ_Zup_m:[1,-3,2],dimensionsXYZ_Zup_m:[1,3,2],rotationXYZ_Zup_deg:[0,0,0]},
 teaching:{perPartReplayVerified:true,geometry:{sourcePart:{shape:'cube',size:[1,2,3]}},singlePartCLI:{kind:'part add',part:'real fixture',input:'micro/1.json',argv:['--json','part','add','--file','state.json','--from','micro/1.json'],shell:'arachne --json part add --file state.json --from micro/1.json',sha256:'a'.repeat(64)}}};
test('native dimensions are finite, positive and sourced, occupancy checks entire padded rectangle',()=>{
 assert.equal(nativeDimensionText(step),'尺寸 1 × 2 × 3 m');
 for(const size of [null,[],[0,1,2],[1,2,NaN],[1,2,'3']])assert.equal(nativeDimensionText({...step,params:{...step.params,size}}),'');
 const data=Buffer.alloc(80*80*4);data[(50*80+50)*4+3]=255;
 const occupied=alphaOccupancy(data,80,80);
 assert.equal(occupied([0,0,20,20]),false);assert.equal(occupied([25,25,40,40]),true);
});
test('floating native popup routes are explicit, never confirmed; true no-anchor has no synthetic leader', {skip:!process.env.V8_OVERLAY_TEST},async()=>{
 const {overlay}=await import(pathToFileURL(process.env.V8_OVERLAY_TEST));
 const plan={W:1280,H:720,fps:24,frames:{length:2},chapters:[],visual:{title:'Test',credit:'Arachne',theme:'Fixture'}};
 const frame={kind:'operation',index:0,phase:1,confirmed:true,active:null,op:{title:'新增',keys:['G'],detail:'尺寸 1 × 2 × 3 m'}};
 const compact=compactHud(frame,{nativeSource:true,sourceStep:step});
 const options={overlay,frame:compact.frame,render:{anchors:{},grid:[]},plan,hudEvidence:compact.evidence,sourceStep:step,occupied:()=>false,dimension:nativeDimensionText(step)};
 const result=floatingHudOverlay(options);
 assert.deepEqual(result.header,{title:'Test',credit:'Arachne',theme:'Fixture',operation:'',status:'',keys:[],cue:'',detail:'',value:''});
 assert.equal(result.popups[0].mode,'floating-card');assert.equal(result.popups[0].anchor,null);
 assert.equal(result.popups[1].scope,'形体入口 · 未实测');assert.deepEqual(result.popups[1].keys,['Shift+A']);
 const svg=String(result.svg);
 const prefix=xml=>xml.slice(0,xml.indexOf('<rect width="1280" height="44" x="0" y="676"'));
 const second=floatingHudOverlay({...options,frame:{...compact.frame,index:1,phase:2,op:{...compact.frame.op,title:'另一步操作'}},hudEvidence:{...compact.evidence,label:'程序化操作'}});
 assert.equal(prefix(svg),prefix(String(second.svg)),'static top must be identical across changing operation and stage');
 assert(!prefix(svg).includes('新增')&&!prefix(svg).includes('程序化操作'));
 assert(String(result.svg).includes('新增 · 程序化操作'));
 assert(String(second.svg).includes('另一步操作 · 程序化操作'));assert.equal((svg.match(/尺寸 1 × 2 × 3 m/g)||[]).length,1);
 assert(!svg.includes('>G</text>'));assert(!svg.includes('<circle'));assert(!svg.includes('fill="#99f0dc"'));assert(!svg.includes('fill="#78dcc5"'));
 assert(svg.includes('fill="#152731"')); // candidate keycap inactive
 assert.throws(()=>floatingHudOverlay({...options,dimension:'尺寸 9 × 9 × 9 m'}),/does not match/);
 assert.throws(()=>floatingHudOverlay({...options,guiProof:true}),/independently verified/);
 const hidden=floatingHudOverlay({...options,occupied:()=>true});
 assert(hidden.popups.every(p=>p.mode==='suppressed-no-safe-space'&&p.rect===null));
 assert(!String(hidden.svg).includes('尺寸 1 × 2 × 3 m'));
 const bad=structuredClone(step);bad.gui.menu[3]='圆柱体';
 const rejected=floatingHudOverlay({...options,sourceStep:bad});
 assert(!rejected.popups.some(p=>p.kind==='keys'));
 const noDim=floatingHudOverlay({...options,sourceStep:null,dimension:''});
 assert(!noDim.popups.some(p=>p.kind==='dimensions'));
});
