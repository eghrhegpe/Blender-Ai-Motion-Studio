// Logic-level JS contract, using video/DOM event doubles. Not a browser rendering test.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const {join}=require('node:path');
class Element {
 constructor(tag='div'){this.tag=tag;this.textContent='';this.value='';this.disabled=false;this.checked=false;this.children=[];this.listeners={};this.attributes={}}
 append(...children){this.children.push(...children)}
 replaceChildren(...children){this.children=children}
 setAttribute(k,v){this.attributes[k]=v}
 addEventListener(n,f,opts={}){(this.listeners[n]??=[]).push({f,once:opts.once})}
 fire(n){const current=[...(this.listeners[n]||[])];for(const x of current){if(x.once)this.listeners[n]=this.listeners[n].filter(y=>y!==x);x.f()}}
 click(){if(!this.disabled)this.onclick?.()}
}
class Video extends Element{
 constructor(n){super('video');this.duration=n;this._time=0;this.readyState=4;this.videoWidth=1280;this.videoHeight=720;this.paused=true;this.seeking=false;this.playbackRate=1;this.src='n19-landscape.mp4';}
 get currentTime(){return this._time}
 set currentTime(t){this._time=t;this.seeking=true;if(!this.deferSeek)this.flushSeek()}
 flushSeek(){this.fire('seeking');this.seeking=false;this.fire('seeked')}
 get ended(){return this._time>=this.duration}
 pause(){this.paused=true;this.fire('pause')}
 play(){this.paused=false;this.fire('play');return Promise.resolve()}
 advance(t){this._time=t;this.fire('timeupdate')}
 load(){const p=this.src.includes('portrait');if(p&&this.failPortrait){this.fire('error');return;}this.videoHeight=p?1280:720;this.videoWidth=p?720:1280;this._time=0;this.fire('loadedmetadata')}
}
const semanticSrc=fs.readFileSync(join(__dirname,'../scripts/arachne_native_route.js'),'utf8');
const src=fs.readFileSync(join(__dirname,'../scripts/media_frame_cursor.js'),'utf8')+'\n'+fs.readFileSync(join(__dirname,'../scripts/arachne_full_player.js'),'utf8');
function load({badDuration=false,both=false,batches=false,observe=false,frameCallback=false,noRepetitions=false,placement=false,variableTiming=false,badTiming=false,bakedTiming=false,scene="n19",total=829}={}){
 const elems={};const video=new Video(badDuration?38.5:total);video.src=scene+"-landscape.mp4";
 if(frameCallback){
  video.requestVideoFrameCallback=f=>{video.frameCallback=f};
  video.present=(t)=>{video.frameCallback(0,{mediaTime:t});};
 }
 const data={totalSteps:total,fps:24,defaultFormat:'landscape',formats:{landscape:{src:scene+'-landscape.mp4',width:1280,height:720,download:'landscape.mp4'}},perPartReplayVerified:true,
 chapters:[{index:1,title:'first',start:0,end:250,cue:''},{index:2,title:'second',start:250,end:500,cue:''},{index:3,title:'last',start:500,end:total,cue:''}],
 parts:Array.from({length:total},(_,i)=>({name:'part'+(i+1),chapter:i<250?1:i<500?2:3,params:{shape:'cube',size:[1,2,3]},gui:{menu:null},cli:'fixture'}))};
 let cursor=variableTiming?12:0;
 const intervals=Array.from({length:total},(_,i)=>{const startFrame=cursor;cursor+=variableTiming&&!(batches&&i===total-1)?([36,12,48,6,1][i%5]):24;return {step:i+1,startFrame,endFrame:cursor};});
 data.timing={fps:24,complete:true,sourceStart:1,sourceEnd:total,totalSteps:total,introFrameCount:variableTiming?12:0,encodedFrameCount:cursor,steps:intervals};
 if(bakedTiming)data.timing.sourceSchema='arachne-native-v8-directed-merged-v1';
 if(variableTiming&&!badDuration)video.duration=cursor/24;
 if(badTiming)data.timing.steps[2].startFrame++;
 if(both)data.formats.portrait={src:scene+'-portrait.mp4',width:720,height:1280,download:'portrait.mp4'};
 if(batches){
  data.batchNavigation={nativeBatchCount:4,units:[
    {index:1,kind:'native-batch',chapter:1,start:0,end:20,count:20,revision:1,repetitions:[]},
    {index:2,kind:'native-batch',chapter:1,start:20,end:250,count:230,revision:2,repetitions:[]},
    {index:3,kind:'native-batch',chapter:2,start:250,end:500,count:250,revision:3,repetitions:[]},
    {index:4,kind:'native-batch',chapter:3,start:500,end:total-1,count:total-501,revision:4,repetitions:[]},
    {index:5,kind:'material-annex',chapter:3,start:total-1,end:total,count:0,revision:null,repetitions:[]}]};
  data.parts[total-1]={name:'derived glass',chapter:3,annex:true,params:{affectedPanels:192,opaqueMaterial:{},derivedMaterial:{}}};
 }
 if(observe){data.observationRates=Array.from({length:total},(_,i)=>!noRepetitions&&i>=1&&i<=3?4:1); data.parts[0].gui={menu:['创建','立方体'],dimensionsXYZ_Zup_m:[1,3,2],positionXYZ_Zup_m:[0,0,0]};
  const cli={kind:'part add',part:'part2',input:'micro/002.json',argv:['--json','part','add','--file','state.json','--from','micro/002.json'],sha256:'a'.repeat(64),shell:'arachne --json part add --file state.json --from micro/002.json'};
  Object.assign(data.parts[1],{params:{shape:'cube',size:[1,2,3],position:[0,0,0],rotation:[0,0,0],material:{}},gui:{status:'candidate-not-executed',menu:['物体模式','Shift+A','网格','立方体'],dimensionsXYZ_Zup_m:[1,3,2],positionXYZ_Zup_m:[0,0,0],rotationXYZ_Zup_deg:[0,0,0]},teaching:{perPartReplayVerified:true,geometry:{sourcePart:{shape:'cube',size:[1,2,3]}},singlePartCLI:cli}});
 }
 if(placement){
  data.guiNotes=['选定对应对象后按 N（仅未打开时），项目→变换；填写精确数值；不猜测鼠标位置。'];
  data.parts[1].guiNoteIds=[0];
  Object.assign(data.parts[1].teaching.geometry.sourcePart,{units:'m',version:1,id:'b'.repeat(64),bevel:null,radius:null});
 }
 const ids=['chapter','prev','next','stepInput','go','play','practice','speed','status','params','counter','partName','evidence','fullDownload'];
 if(observe)ids.push('observe','observeInfo','teachingHUD');
 if(batches)ids.push('batch','batchEnd','pauseUnit');
 for(const id of ids)elems[id]=new Element();
 elems.video=video;
 const buttons=both?Object.keys(data.formats).map(f=>{const b=new Element('button');b.dataset={format:f};return b}):[];
 const doc={getElementById:id=>elems[id],createElement:t=>new Element(t),
 querySelectorAll:()=>buttons,activeElement:null,hidden:false,
 addEventListener(n,cb){this[n]=cb;}};
 const context={ARACHNE_FULL:data,document:doc};
 vm.createContext(context);vm.runInContext(semanticSrc,context);vm.runInContext(src,context);
 return {elems,video,buttons,doc,data};
}
{
 const {elems:e,video:v}=load();
 assert.equal(e.partName.textContent,'part1');assert.equal(e.chapter.children.length,3);assert.equal(e.prev.disabled,true);
 e.chapter.value='2';e.chapter.onchange();
 assert.equal(v.currentTime,250.5);assert.equal(e.partName.textContent,'part251');
 e.next.click();assert.equal(v.currentTime,251.5);e.prev.click();assert.equal(v.currentTime,250.5);
 e.stepInput.value='829';e.go.click();assert.equal(v.currentTime,828.5);assert.equal(e.partName.textContent,'part829');assert.equal(e.next.disabled,true);
 v.currentTime=829;assert.equal(e.partName.textContent,'part829');assert.match(e.counter.textContent,/829\/829/);
 v.currentTime=0;e.practice.checked=true;e.practice.onchange();e.play.click();v.advance(.55);
 assert.equal(v.paused,true);assert.equal(v.currentTime,.5);assert.match(e.status.textContent,/已暂停/);
 e.play.click();v.advance(1.55);assert.equal(v.paused,true);assert.equal(v.currentTime,1.5);
 e.speed.value='1.5';e.speed.onchange();assert.equal(v.playbackRate,1.5);
 e.speed.value='3';e.speed.onchange();assert.equal(v.playbackRate,3);
}
{
 const {elems:e}=load({badDuration:true});assert.equal(e.chapter.disabled,true);assert.match(e.status.textContent,/不匹配/);
}
{
 const {elems:e,video:v,buttons}=load({both:true});
 v.currentTime=501.5;v.playbackRate=1.5;
 buttons.find(b=>b.dataset.format==='portrait').click();
 assert.equal(v.currentTime,501.5);assert.equal(v.videoWidth,720);assert.equal(v.playbackRate,1.5);assert.equal(e.partName.textContent,'part502');
 assert.equal(e.fullDownload.href,'portrait.mp4');
}
{
 const {elems:e,video:v,buttons}=load({both:true});
 v.currentTime=502.5;v.failPortrait=true;buttons.find(b=>b.dataset.format==='portrait').click();
 assert.equal(v.currentTime,502.5);assert.equal(v.videoWidth,1280);assert.equal(e.chapter.disabled,false);assert.match(e.status.textContent,/恢复原画幅/);
}
{
 const {elems:e,video:v}=load();v.deferSeek=true;
 e.practice.checked=true;e.practice.onchange();e.play.click();v.advance(.6);
 assert.equal(v.paused,true);assert.equal(v.currentTime,.5);assert.equal(v.seeking,true);
 v.flushSeek();assert.match(e.status.textContent,/已暂停/);assert.equal(v.seeking,false);
 e.play.click();v.advance(1.6);v.flushSeek();assert.equal(v.currentTime,1.5);assert.match(e.status.textContent,/已暂停/);
}
{
 const {elems:e,video:v}=load({batches:true});v.deferSeek=true;
 assert.equal(e.batch.children.length,5);assert.equal(e.batch.value,'1');
 e.batch.value='2';e.batch.onchange();v.flushSeek();assert.equal(v.currentTime,20.5);
 e.batchEnd.click();v.flushSeek();assert.equal(v.currentTime,249.5);assert.equal(e.partName.textContent,'part250');
 e.pauseUnit.value='batch';e.practice.checked=true;e.pauseUnit.onchange();e.practice.onchange();e.play.click();v.advance(501);
 assert.equal(v.paused,true);assert.equal(v.currentTime,499.5);v.flushSeek();assert.match(e.status.textContent,/原生批次完成态/);
 e.batch.value='4';e.batch.onchange();v.flushSeek();assert.equal(v.currentTime,500.5);
 e.batchEnd.click();v.flushSeek();assert.equal(v.currentTime,827.5);e.play.click();v.advance(829);
 assert.equal(v.currentTime,828.5);v.flushSeek();assert.match(e.status.textContent,/独立材质派生终态/);
 assert.equal(e.partName.textContent,'derived glass');assert.equal(e.batchEnd.textContent,'派生终态');
 e.practice.checked=true;e.pauseUnit.value='part';e.pauseUnit.onchange();e.batch.value='1';e.batch.onchange();v.flushSeek();
 assert.equal(v.currentTime,.5);e.play.click();v.advance(2.01);assert.equal(v.currentTime,1.5);v.flushSeek();assert.match(e.status.textContent,/该件完成状态/);
}
{
 const {elems:e,video:v}=load({observe:true,batches:true});
 assert.equal(e.observe.disabled,false);assert.equal(e.observe.checked,true);assert.match(e.teachingHUD.children.map(x=>x.textContent).join(' '),/尺寸 1 × 2 × 3 m/);assert.equal(e.teachingHUD.children.some(x=>x.className==='semantic-route'),false);
 assert.match(e.teachingHUD.children.map(x=>x.textContent).join(' '),/未核验/);
 assert.equal(v.playbackRate,1);
 e.play.click();v.advance(1.1);assert.equal(v.playbackRate,4);assert.match(e.observeInfo.textContent,/重复件/);
 v.advance(4.01);assert.equal(v.playbackRate,1);assert.match(e.observeInfo.textContent,/代表件/);
 e.stepInput.value='2';e.go.click();assert.equal(v.currentTime,1.5);assert.equal(v.playbackRate,4);
 const route=e.teachingHUD.children.find(x=>x.className==='semantic-route');assert.ok(route);assert.equal(route.children[0].textContent,'形体入口 · 未实测');assert.equal(route.children[1].textContent,'Shift+A');
 e.practice.checked=true;e.practice.onchange();assert.equal(v.playbackRate,1);assert.equal(e.observe.checked,false);assert.equal(e.observe.disabled,true);
 e.play.click();v.advance(2.6);assert.equal(v.currentTime,2.5);assert.equal(v.paused,true);
 e.practice.checked=false;e.practice.onchange();e.observe.checked=true;e.observe.onchange();e.speed.value='1.5';e.speed.onchange();assert.equal(v.playbackRate,1.5);assert.equal(e.observe.checked,false);
 e.stepInput.value='2';e.go.click();assert.equal(e.observe.checked,false);assert.equal(v.playbackRate,1.5);
 e.stepInput.value='829';e.go.click();assert.match(e.teachingHUD.children.map(x=>x.textContent).join(' '),/独立材质派生/);
}

{
 const {elems:e,video:v}=load({observe:true,batches:true,placement:true});
 e.play.click();v.advance(1.1);
 assert.equal(v.playbackRate,4);
 assert.ok(!e.teachingHUD.children.some(x=>x.className==='semantic-placement'||x.className==='semantic-route'));
 v.pause();
 const panel=e.teachingHUD.children.find(x=>x.className==='semantic-placement');
 assert.ok(panel);assert.equal(panel.children[1].textContent,'N');
 assert.match(panel.children[2].textContent,/仅未打开时/);
 const fields=e.teachingHUD.children.filter(x=>x.className==='semantic-dimension').map(x=>x.textContent);
 assert.deepEqual(fields,['候选尺寸 · Z-up XYZ 1 / 3 / 2 m','候选位置 · Z-up XYZ 0 / 0 / 0 m']);
 assert.match(e.evidence.textContent,/GUI 未核验/);
 v.play();assert.ok(!e.teachingHUD.children.some(x=>x.className==='semantic-placement'));
}
// N21's 1505th state is the verified material-import annex, not another
// model part. Exercise the actual per-part pause path as well as batch mode.
{
 const {elems:e,video:v,data}=load({scene:'n21',total:1505,batches:true,observe:true,variableTiming:true,bakedTiming:true});
 e.practice.checked=true;e.pauseUnit.value='part';e.pauseUnit.onchange();e.practice.onchange();
 e.stepInput.value='1504';e.go.click();e.play.click();
 const annex=data.timing.steps.at(-1),mid=(annex.startFrame+annex.endFrame)/48;
 assert.equal(annex.endFrame-annex.startFrame,24);
 v.advance(mid+.05);
 assert.equal(v.paused,true);assert.equal(v.currentTime,mid);
 assert.match(e.status.textContent,/独立材质派生终态/);assert.doesNotMatch(e.status.textContent,/下一件/);
 assert.match(e.observeInfo.textContent,/材质派生态 24 帧/);assert.doesNotMatch(e.observeInfo.textContent,/本件/);
 assert.match(e.evidence.textContent,/独立材质派生 · GUI 未核验/);
 assert.match(e.teachingHUD.children.map(n=>n.textContent).join(' '),/非新增部件/);
 assert.ok(!e.teachingHUD.children.some(n=>n.tag==='kbd'||n.className==='semantic-route'));
 assert.equal(e.next.disabled,true);
}
// At 4×, a 250ms timeupdate can cross a complete 1s source state.
// Only observation mode anticipates the next representative; seeking,
// manual speed and precise practice keep the original one-second timeline.
{
 const {elems:e,video:v,doc}=load({observe:true,batches:true});
 e.observe.checked=true;e.observe.onchange();e.play.click();
 v.advance(2.9);assert.equal(v.playbackRate,4);
 v.advance(3.01);assert.equal(v.playbackRate,1);
 assert.match(e.observeInfo.textContent,/提前减速/);
 assert.match(e.observeInfo.textContent,/原片及步骤不变/);
 v.advance(4.01);assert.equal(v.playbackRate,1);
 e.stepInput.value='2';e.go.click();assert.equal(v.currentTime,1.5);
 assert.equal(v.playbackRate,4);
 doc.hidden=true;doc.visibilitychange();assert.equal(v.playbackRate,1);
 doc.hidden=false;doc.visibilitychange();assert.equal(v.playbackRate,4);
 e.speed.value='1.5';e.speed.onchange();
 doc.hidden=true;doc.visibilitychange();assert.equal(v.playbackRate,1.5);
}
{
 const {elems:e,video:v}=load({observe:true,batches:true,frameCallback:true});
 e.observe.checked=true;e.observe.onchange();e.play.click();
 v.advance(3.6);assert.equal(v.playbackRate,4);
 // A callback may present a newer frame than currentTime and must
 // initiate the early slowdown, rather than waiting for timeupdate.
 v.present(3.76);assert.equal(v.playbackRate,1);
 v.advance(4.01);assert.equal(v.playbackRate,1);
 // Stale callback from a previous seek must never accelerate a representative.
 v.present(2);assert.equal(v.playbackRate,1);
 v.present(20);assert.equal(v.playbackRate,1);
 e.practice.checked=true;e.practice.onchange();assert.equal(e.observe.checked,false);
 v.advance(4.6);assert.equal(v.currentTime,4.5);assert.equal(v.paused,true);
}
{const {elems:e,video:v}=load({observe:true,noRepetitions:true});assert.equal(e.observe.checked,false);assert.equal(e.observe.disabled,true);e.play.click();v.advance(2);assert.equal(v.playbackRate,1);}
{
 const {elems:e,video:v,data,buttons}=load({variableTiming:true,observe:true,batches:true,both:true,frameCallback:true,placement:true});
 assert.match(e.partName.textContent,/片头/);assert.equal(e.prev.disabled,true);assert.equal(e.batchEnd.disabled,true);
 assert.equal(v.playbackRate,1);assert.match(e.observeInfo.textContent,/片头原速/);
 e.next.click();assert.equal(v.currentTime,1.25);assert.equal(e.partName.textContent,'part1');
 e.next.click();assert.equal(v.currentTime,2.25);assert.equal(e.partName.textContent,'part2');
 e.prev.click();assert.equal(v.currentTime,1.25);
 v.currentTime=.5;assert.equal(e.partName.textContent,'part1');
 v.currentTime=2;assert.equal(e.partName.textContent,'part2');
 v.currentTime=2.5;assert.equal(e.partName.textContent,'part3');
 e.play.click();v.advance(2.6);assert.equal(v.playbackRate,4);
 v.advance(4.6);assert.equal(v.playbackRate,1);
 v.pause();v.currentTime=0;e.practice.checked=true;e.practice.onchange();e.play.click();
 v.advance(2.7);assert.equal(v.currentTime,1.25);assert.equal(v.paused,true);
 e.play.click();v.advance(3);assert.equal(v.currentTime,2.25);assert.equal(v.paused,true);
 e.chapter.value='2';e.chapter.onchange();let r=data.timing.steps[250];assert.equal(v.currentTime,(r.startFrame+r.endFrame)/48);
 e.batch.value='1';e.batch.onchange();e.batchEnd.click();r=data.timing.steps[19];assert.equal(v.currentTime,(r.startFrame+r.endFrame)/48);
 buttons[1].click();assert.equal(v.currentTime,(r.startFrame+r.endFrame)/48);assert.equal(v.videoWidth,720);
 assert.match(e.chapter.children[0].textContent,/00:00\.500/);
}
{
 const {elems:e}=load({variableTiming:true,badTiming:true,observe:true,batches:true});
 assert.equal(e.go.disabled,true);assert.match(e.status.textContent,/不一致/);
}
// Director PTS—not 250ms timeupdate—must paint the short state actually
// displayed. Rounded-down CFR boundary timestamps still identify that state.
{
 const {elems:e,video:v,data,buttons}=load({variableTiming:true,bakedTiming:true,observe:true,noRepetitions:true,batches:true,both:true,frameCallback:true});
 assert.equal(e.observe.disabled,true);assert.equal(e.observe.checked,false);
 v.currentTime=4.5;e.play.click();
 v._time=4.77;v.present(4.75-.0000001);
 assert.equal(e.partName.textContent,'part5');assert.match(e.observeInfo.textContent,/1 帧 \/ 24 fps（0.042 秒）/);
 // Continuous playhead has moved to part 6, but decoded frame 114 is
 // still presented: timeupdate cannot steal the frame-indexed HUD.
 v.advance(4.83);assert.equal(e.partName.textContent,'part5');
 assert.equal(v.playbackRate,1);assert.equal(e.observe.checked,false);
 v.present(1);assert.equal(e.partName.textContent,'part5');
 v.present(115/24-.0000001);assert.equal(e.partName.textContent,'part6');
 assert.match(e.observeInfo.textContent,/36 帧/);
 const stale=v.frameCallback;
 e.stepInput.value='5';e.go.click();assert.equal(e.partName.textContent,'part5');
 e.play.click();v._time=115/24+.01;stale(0,{mediaTime:115/24});
 assert.equal(e.partName.textContent,'part5'); // old callback generation
 v.present(115/24);assert.equal(e.partName.textContent,'part6');
 // Navigation targets the frame being shown, not an ahead clock.
 v.advance(7);assert.equal(e.partName.textContent,'part6');e.next.click();
 const part7=data.timing.steps[6];assert.equal(v.currentTime,(part7.startFrame+part7.endFrame)/48);
 // Whole chapter / batch navigation and format switching retain the exact
 // projected midpoint, not a synthetic fixed integer second.
 e.batch.value='2';e.batch.onchange();e.batchEnd.click();
 const last=data.timing.steps[249];assert.equal(v.currentTime,(last.startFrame+last.endFrame)/48);
 buttons[1].click();assert.equal(v.currentTime,(last.startFrame+last.endFrame)/48);assert.equal(v.videoWidth,720);
 e.chapter.value='3';e.chapter.onchange();const ch=data.timing.steps[500];
 assert.equal(v.currentTime,(ch.startFrame+ch.endFrame)/48);
 // Practice pauses at members even if a coarse callback skipped their interval.
 e.stepInput.value='4';e.go.click();e.practice.checked=true;e.practice.onchange();
 e.play.click();v.advance(5.1);
 assert.equal(v.paused,true);const part5=data.timing.steps[4];assert.equal(v.currentTime,(part5.startFrame+part5.endFrame)/48);
 assert.equal(e.partName.textContent,'part5');
}
// Even malformed old rate metadata cannot activate a second fast-forward.
{
 const {elems:e,video:v}=load({variableTiming:true,bakedTiming:true,observe:true});
 assert.equal(e.observe.checked,false);assert.equal(e.observe.disabled,true);
 assert.match(e.observeInfo.textContent,/片头不计入建模步骤/);
 e.play.click();v.advance(2.1);assert.equal(v.playbackRate,1);
}
// No rVFC? Honest coarse fallback still indexes the same encoded frame map.
{
 const {elems:e,video:v}=load({variableTiming:true,bakedTiming:true,observe:true,batches:true});
 e.play.click();v.advance(4.76);assert.equal(e.partName.textContent,'part5');
 assert.match(e.observeInfo.textContent,/1 帧/);assert.equal(v.playbackRate,1);
}
console.log('Full-player runtime: navigation, exact pause, mismatches, format sync, batch/annex, observation boundary guard, frame and coarse fallbacks passed');
