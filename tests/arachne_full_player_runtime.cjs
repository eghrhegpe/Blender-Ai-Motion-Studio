// Logic-level JS contract, using video/DOM event doubles. Not a browser rendering test.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const {join}=require('node:path');
class Element {
 constructor(tag='div'){this.tag=tag;this.textContent='';this.value='';this.disabled=false;this.children=[];this.listeners={};this.attributes={}}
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
const src=fs.readFileSync(join(__dirname,'../scripts/arachne_full_player.js'),'utf8');
function load({badDuration=false,both=false}={}){
 const elems={},total=829;const video=new Video(badDuration?38.5:total);
 const data={totalSteps:total,fps:24,defaultFormat:'landscape',formats:{landscape:{src:'n19-landscape.mp4',width:1280,height:720,download:'landscape.mp4'}},perPartReplayVerified:true,
 chapters:[{index:1,title:'first',start:0,end:250,cue:''},{index:2,title:'second',start:250,end:500,cue:''},{index:3,title:'last',start:500,end:829,cue:''}],
 parts:Array.from({length:total},(_,i)=>({name:'part'+(i+1),chapter:i<250?1:i<500?2:3,params:{shape:'cube',size:[1,2,3]},gui:{menu:null},cli:'fixture'}))};
 if(both)data.formats.portrait={src:'n19-portrait.mp4',width:720,height:1280,download:'portrait.mp4'};
 const ids=['chapter','prev','next','stepInput','go','play','practice','speed','status','params','counter','partName','evidence','fullDownload'];
 for(const id of ids)elems[id]=new Element();
 elems.video=video;
 const buttons=both?Object.keys(data.formats).map(f=>{const b=new Element('button');b.dataset={format:f};return b}):[];
 const context={ARACHNE_FULL:data,document:{getElementById:id=>elems[id],createElement:t=>new Element(t),
 querySelectorAll:()=>buttons,activeElement:null}};
 vm.runInNewContext(src,context);
 return {elems,video,buttons};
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
console.log('Full-player runtime: chapter/step/terminal clamp, exact pause, speed, 38.5s mismatch, two-format state sync passed');
