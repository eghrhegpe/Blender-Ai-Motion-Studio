import test from 'node:test';
import assert from 'node:assert/strict';
import {pathToFileURL} from 'node:url';
import {floatingHudOverlay,nativeDimensionText,nativeShapeLabel,alphaOccupancy} from '../scripts/arachne_floating_hud.mjs';
import {compactHud,nativeReadableName,nativeNarrowPart} from '../scripts/arachne_hud.mjs';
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
test('all native surfaces share actual ring inner radius and shape terminology',()=>{
 const ring={params:{shape:'ring',size:[.087,.012,.087],radius:.033}};
 assert.equal(nativeShapeLabel(ring),'圆环件');
 assert.equal(nativeDimensionText(ring),'尺寸 0.087 × 0.012 × 0.087 m · 内半径 0.033 m');
 const knob={params:{shape:'knob',size:[.1,.1,.1],radius:.03,bevel:.001}};
 assert.equal(nativeShapeLabel(knob),'圆角旋钮轮廓');
 assert.equal(nativeDimensionText(knob),'尺寸 0.1 × 0.1 × 0.1 m · 圆角 0.001 m · 轮廓半径 0.03 m');
 assert.equal(nativeShapeLabel(null),'');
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

test('narrow native labels identify the archived object within a single seven-character row',()=>{
 for(const [name,part] of [
  ['Bookshop | Checkout lamp shade lip','灯罩口沿'],
  ['Bookshop | Checkout walnut structural cabinet','收银柜体'],
  ['Bookshop | Reading loveseat brass shoe 1.1','黄铜脚套1.1'],
  ['雨夜书店 | 后左书柜 / 格1 层3 册2 · 书脊','册2·书脊'],
  ['雨夜书店 | 左侧双格书柜 / 格1 层4 平放书 1 · 横书脊','平放1·横书脊']
 ]){
  assert.equal(nativeNarrowPart(name),part);
  assert.equal(nativeNarrowPart(name+' copy'),null);
 }
 for(const name of [null,'Other | Checkout lamp shade lip','雨夜书店 | 后右书柜 / 格1 层2 册10 · 烫金题签'])
  assert.equal(nativeNarrowPart(name),null);
});

test('dense native dimensions reflow in a 122px rail with unchanged model scale and truthful axis values', {skip:!process.env.V8_OVERLAY_TEST},async()=>{
 const {overlay}=await import(pathToFileURL(process.env.V8_OVERLAY_TEST));
 const plan={W:1280,H:720,fps:24,frames:{length:2},chapters:[],visual:{title:'Test',credit:'Arachne',theme:'Fixture'}};
 const sourceStep={...step,params:{...step.params,size:[.133,.278,.2119],bevel:.001}};
 const frame={kind:'operation',index:0,phase:1,confirmed:true,active:null,op:{title:'新增 圆角立方体',keys:[],detail:''}};
 const compact=compactHud(frame,{nativeSource:true,sourceStep});
 const raw=Buffer.alloc(1280*720*4);
 // Real alpha guard: dense model begins x=160, leaving only a narrow 122px
 // left rail after 12px halo and x=24 outer margin.
 for(let y=80;y<720;y++)for(let x=160;x<1280;x++)raw[(y*1280+x)*4+3]=255;
 const occupied=alphaOccupancy(raw,1280,720);
 const opts={overlay,frame:compact.frame,render:{anchors:{},grid:[]},plan,hudEvidence:compact.evidence,sourceStep,occupied,
  region:[24,80,1256,666],nativePlacementEnabled:true,nativeEntryEnabled:true,strictNativeOccupancy:true};
 const result=floatingHudOverlay(opts),d=result.popups.find(p=>p.kind==='dimensions');
 assert.equal(d.mode,'floating-card');assert.equal(d.layout,'compact-native-dimension-rail');
 assert.equal(d.sourceValue,'尺寸 0.133 × 0.278 × 0.2119 m · 圆角 0.001 m');
 assert.deepEqual(d.compact.valueLines,['Y-up m','X0.133','Y0.278','Z0.2119','圆角0.001']);
 assert.equal(d.compact.sourceScale,1);assert.equal(d.compact.minFontPx,15);assert.equal(d.compact.axisBasis,'native Y-up');
 assert.equal(d.rect[2]-d.rect[0],122);assert.equal(occupied(d.rect),false);
 const name='Bookshop | Checkout panel brass lozenge 1',part=name.split(' | ')[1];
 const labeled={...sourceStep,name};
 const op=compactHud(frame,{nativeSource:true,sourceStep:labeled,part,usePartInTitle:true});
 const card=floatingHudOverlay({...opts,frame:op.frame,hudEvidence:op.evidence,sourceStep:labeled}).popups.find(p=>p.kind==='dimensions');
 assert.deepEqual(card.compact.titleLines,['新增','圆角立方体','黄铜菱饰1','程序化操作']);
 assert.equal(card.compact.narrowPart,'黄铜菱饰1');
 assert.equal(card.operation.title,'新增 圆角立方体 · '+part);
 assert.deepEqual(card.compact.valueLines,d.compact.valueLines);
 assert.equal(occupied(card.rect),false);
 assert.equal(d.anchor,null);assert(!String(result.svg).includes('<circle'));
 assert.equal(result.header.operation,'');assert.equal(result.header.status,'');
 assert(!String(result.svg).includes('>G</text>'));
 const noRoom=floatingHudOverlay({...opts,occupied:()=>true});
 assert.equal(noRoom.popups.find(p=>p.kind==='dimensions').mode,'suppressed-no-safe-space');
 const open=floatingHudOverlay({...opts,occupied:()=>false});
 assert.notEqual(open.popups.find(p=>p.kind==='dimensions').layout,'compact-native-dimension-rail');
 assert.equal(open.popups.find(p=>p.kind==='dimensions').sourceValue,d.sourceValue);
});

test('unscaled enclosed crown supports keep their name and dimensions without a leader', {skip:!process.env.V8_OVERLAY_TEST},async()=>{
 const {overlay}=await import(pathToFileURL(process.env.V8_OVERLAY_TEST));
 const plan={W:1280,H:720,fps:24,frames:{length:2},chapters:[],visual:{title:'Test',credit:'Arachne',theme:'Fixture'}};
 const sourceStep={name:'N20 | 座钟外壳 / 左黄铜冠托',params:{size:[.064,.075,.064],bevel:.007}};
 const compact=compactHud({kind:'operation',index:0,phase:1,confirmed:true,active:null,op:{title:'新增 圆角圆柱体 · 座钟外壳 / 左黄铜冠托',keys:[],detail:''}},{nativeSource:true,sourceStep});
 const result=floatingHudOverlay({overlay,frame:compact.frame,render:{anchors:{},grid:[]},plan,hudEvidence:compact.evidence,
  sourceStep,enclosedPartLabel:'左黄铜冠托 · 圆顶内藏',occupied:()=>false,region:[24,180,1256,666],strictNativeOccupancy:true});
 const d=result.popups.find(p=>p.kind==='dimensions');
 assert.equal(d.mode,'floating-card');
 assert.equal(d.anchor,null);
 assert.equal(d.enclosedTitle,'新增左黄铜冠托 · 圆顶内藏 · 程序化操作');
 assert.ok(String(result.svg).includes(d.enclosedTitle));
 assert.ok(String(result.svg).includes('尺寸 0.064 × 0.075 × 0.064 m'));
});

test('reserved dense chapter rail reuses pinned glyphs and suppresses only repeated dimensions', {skip:!process.env.V8_OVERLAY_TEST},async()=>{
 const {overlay}=await import(pathToFileURL(process.env.V8_OVERLAY_TEST));
 const plan={W:1280,H:720,fps:24,frames:{length:2},chapters:[],visual:{title:'Test',credit:'Arachne',theme:'Fixture'}};
 const sourceStep={...step,params:{...step.params,size:[.86,.105,.046],bevel:.006}};
 const compact=compactHud({kind:'operation',index:0,phase:1,confirmed:true,active:null,op:{title:'新增 圆角立方体 · 陈列桌',keys:[],detail:''}},{nativeSource:true,sourceStep});
 const raw=Buffer.alloc(1280*720*4);for(let y=72;y<648;y++)for(let x=12;x<1036;x++)raw[(y*1280+x)*4+3]=255;
 const occupied=alphaOccupancy(raw,1280,720);
 const opts={overlay,frame:compact.frame,render:{anchors:{},grid:[]},plan,hudEvidence:compact.evidence,sourceStep,occupied,region:[1052,180,1256,666],nativeReservedRail:true,nativeEntryEnabled:true,strictNativeOccupancy:true};
 const result=floatingHudOverlay(opts),d=result.popups.find(p=>p.kind==='dimensions');
 assert.equal(d.layout,'compact-native-dimension-rail');assert.equal(d.rect[2]-d.rect[0],196);assert.equal(d.rect[1],180);assert.equal(d.compact.maxCodepoints,11);assert.equal(occupied(d.rect),false);
 assert.ok(String(result.svg).includes('width="196"'));
 const hidden=floatingHudOverlay({...opts,enclosedPartLabel:'咖啡液面 · 杯内遮挡'});
 const cup=hidden.popups.find(p=>p.kind==='dimensions');
 assert.deepEqual(cup.compact.titleLines,['咖啡液面','杯内遮挡','尺寸']);
 assert.deepEqual(cup.compact.valueLines,d.compact.valueLines);
 assert.equal(cup.anchor,null);
 assert.match(String(hidden.svg),/杯内遮挡/);
 const ring={name:'真实咖啡杯圆环',params:{shape:'ring',size:[.087,.012,.087],radius:.033}};
 const ringOverlay=floatingHudOverlay({...opts,sourceStep:ring});
 const rd=ringOverlay.popups.find(p=>p.kind==='dimensions');
 assert.equal(rd.layout,'compact-native-dimension-rail');
 assert.deepEqual(rd.compact.valueLines,['Y-up m','X0.087','Y0.012','Z0.087','内半径0.033']);
 assert.ok(String(ringOverlay.svg).includes('内半径0.033'));
 assert.equal(floatingHudOverlay({...opts,nativeDimensionEnabled:false,nativeEntryEnabled:false}).popups.some(p=>p.kind==='dimensions'),false);
});

// Full-frame teaching uses a WIDE fit beat before the unscaled close. A
// 204px rail may not accommodate an archived *candidate* key entry; retain
// actual native operation/dimensions rather than claim a nonexistent replay.
test('reserved teaching rail retains native source operation even when candidate entry hints are not shown', {skip:!process.env.V8_OVERLAY_TEST},async()=>{
 const {overlay}=await import(pathToFileURL(process.env.V8_OVERLAY_TEST));
 const plan={W:1280,H:720,fps:24,frames:{length:18},chapters:[],visual:{title:'Test',credit:'Arachne',theme:'Fixture'}};
 const frame={kind:'operation',index:1,phase:1,confirmed:true,active:null,op:{title:'新增 立方体',keys:[],detail:''}};
 const compact=compactHud(frame,{nativeSource:true,sourceStep:step,part:'真实构件'});
 const raw=Buffer.alloc(1280*720*4);for(let y=72;y<648;y++)for(let x=12;x<1036;x++)raw[(y*1280+x)*4+3]=255;
 const occupied=alphaOccupancy(raw,1280,720);
 const result=floatingHudOverlay({overlay,frame:compact.frame,render:{anchors:{},grid:[]},plan,hudEvidence:compact.evidence,sourceStep:step,occupied,
  region:[1052,180,1256,666],nativeReservedRail:true,nativeEntryEnabled:false,strictNativeOccupancy:true});
 const d=result.popups.find(p=>p.kind==='dimensions');assert.ok(d.rect);
 assert.equal(d.sourceValue,'尺寸 1 × 2 × 3 m');assert.equal(d.value,d.sourceValue);assert.equal(d.operation.label,'程序化操作');
 assert.ok(d.operation.title.includes('新增'));assert.equal(occupied(d.rect),false);
 assert.equal(result.popups.some(p=>p.kind==='keys'),false);assert.ok(compact.evidence.scopedRoute.route.includes('Shift+A'));
 assert.equal(floatingHudOverlay({overlay,frame:compact.frame,render:{anchors:{},grid:[]},plan,hudEvidence:compact.evidence,sourceStep:step,occupied:()=>false}).popups.some(p=>p.kind==='keys'),true);
});


// Same factual native dimensions and protected geometry as the reading
// loveseat plinth source. Only the exact noun alias should alter rail height.
test('readable native part alias shortens the reserved teaching rail without changing dimensions', {skip:!process.env.V8_OVERLAY_TEST},async()=>{
 const {overlay}=await import(pathToFileURL(process.env.V8_OVERLAY_TEST));
 const plan={W:1280,H:720,fps:24,frames:{length:18},chapters:[],visual:{title:'Test',credit:'Arachne',theme:'Fixture'}};
 const sourceStep={name:'Bookshop | Reading loveseat wooden plinth',params:{shape:'cube',size:[1.58,.12,.7],bevel:.025}};
 const frame={kind:'operation',index:1,phase:1,confirmed:true,active:null,op:{title:'新增 圆角立方体',keys:[],detail:''}};
 const raw=Buffer.alloc(1280*720*4);
 for(let y=72;y<648;y++)for(let x=12;x<1036;x++)raw[(y*1280+x)*4+3]=255;
 const occupied=alphaOccupancy(raw,1280,720);
 const renderRail=part=>{
  const compact=compactHud(frame,{nativeSource:true,sourceStep,part});
  return floatingHudOverlay({overlay,frame:compact.frame,render:{anchors:{},grid:[]},plan,hudEvidence:compact.evidence,sourceStep,occupied,
   region:[1052,180,1256,666],nativeReservedRail:true,nativeEntryEnabled:false,strictNativeOccupancy:true}).popups.find(p=>p.kind==='dimensions');
 };
 const {source,human}=nativeReadableName(sourceStep,{directed:true});
 const original=renderRail(source),alias=renderRail(human);
 assert.equal(original.layout,'compact-native-dimension-rail');assert.equal(alias.layout,original.layout);
 assert.equal(alias.sourceValue,original.sourceValue);assert.deepEqual(alias.compact.valueLines,original.compact.valueLines);
 assert.equal(alias.compact.titleLines.includes('双人沙发木底座'),true);
 assert.ok(alias.rect[3]-alias.rect[1]<original.rect[3]-original.rect[1]);
 assert.equal(occupied(alias.rect),false);
});

test('bound source event label reuses one semantic card without changing numeric cue or trust', {skip:!process.env.V8_OVERLAY_TEST},async()=>{
 const {overlay}=await import(pathToFileURL(process.env.V8_OVERLAY_TEST));
 const plan={W:1280,H:720,fps:24,frames:{length:2},chapters:[],visual:{title:'Test',credit:'Arachne',theme:'Fixture'}};
 const frame={kind:'operation',index:0,phase:1,confirmed:true,active:null,op:{title:'调整顶点',cue:'704 个顶点位置',keys:[]}};
 const sourceEventLabel={name:'加深16个真实折返 · 腰部释放至展开下摆',line:102,label:'源：加深16个真实折返'};
 const args={overlay,frame,render:{anchors:{},grid:[]},plan,hudEvidence:{level:'procedural',basis:'exact archived recipe prefix, not GUI input'},occupied:()=>false};
 const normal=floatingHudOverlay(args),bound=floatingHudOverlay({...args,sourceEventLabel});
 const base=normal.popups.find(p=>p.kind==='semantic'),label=bound.popups.find(p=>p.kind==='semantic');
 assert.equal(bound.popups.length,normal.popups.length);
 assert.equal(label.value,base.value);assert.equal(label.mode,'floating-card');
 assert.equal(label.heading,sourceEventLabel.label);assert.deepEqual(label.sourceEvent,sourceEventLabel);
 assert.ok(bound.svg.toString().includes(sourceEventLabel.label));
 assert.equal(bound.operation.label,'程序化操作');assert.deepEqual(bound.header.keys,[]);
 for(const invalid of [{...args,hudEvidence:{level:'procedural',basis:'unbound source'}},{...args,sourceEventLabel:{...sourceEventLabel,line:0}}])
  assert.throws(()=>floatingHudOverlay({...args,sourceEventLabel,...invalid}),/bound archive recipe context/);
});
