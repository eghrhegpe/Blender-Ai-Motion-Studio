// Logic-level tests of the actual procedural template and shared frame clock.
// No claim of real decoded/browser frames: rounded metadata is injected.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const {join}=require('node:path');
const root=join(__dirname,'..');
const template=fs.readFileSync(join(root,'tools/procedural_player_template.html'),'utf8');
const cursorCode=fs.readFileSync(join(root,'scripts/media_frame_cursor.js'),'utf8');
const d=JSON.parse(fs.readFileSync(join(root,'courses/quarry-procedural/timeline.json'),'utf8'));
const browserCode=template.slice(template.indexOf('function sampleAt(t)'),template.indexOf('// A cut may have'));
const calls=[];
let nextId=0,requests=new Map(),cancelled=[];
const v={currentTime:0,seeking:false,paused:false,playbackRate:1,
 requestVideoFrameCallback(f){requests.set(++nextId,f);return nextId;},
 cancelVideoFrameCallback(id){cancelled.push(id);requests.delete(id);}};
const context=vm.createContext({d,video:v,shots:d.shots,calls,ready:true,pending:-1,videoLeadFrames:0});
vm.runInContext(cursorCode+'\n'+browserCode+`
 function leadFrames(){return videoLeadFrames;}
 function render(i,intro){calls.push({i,intro});}
 const cursor=createPresentedFrameCursor(video,{fps:d.fps,frameCount:()=>d.frames+leadFrames(),
  isActive:()=>ready,onFrame:t=>sync(t),onUnaligned:t=>sync(t)});
 cursor.queue();
`,context);
const reset=()=>vm.runInContext('cursor.reset()',context);
const queue=()=>vm.runInContext('cursor.queue()',context);
function callback(){return requests.get(nextId);}
function present(t){const id=nextId,f=callback();assert.ok(f);requests.delete(id);f(0,{mediaTime:t});}
const near=d.shots.map((s,i)=>({i,s,pts:Math.floor(s.frame*1e6/d.fps)/1e6})).map(x=>({...x,oldFrame:Math.floor(x.pts*d.fps+1e-5)}));
const wrong=near.filter(x=>x.oldFrame!==x.s.frame);
assert.equal(d.shots.length,281);
assert.equal(wrong.length,36);
assert.equal(wrong[0].s.frame,20);
for(const {i,s,pts} of near){
 v.currentTime=s.frame/d.fps;
 present(pts);
 assert.equal(calls.at(-1).i,i);
}
const old=callback(),oldId=nextId,count=calls.length;
reset();
assert.ok(cancelled.includes(oldId));
v.seeking=true;queue();assert.equal(requests.size,0);
v.seeking=false;v.currentTime=2;queue();
old(0,{mediaTime:2}); // stale callback runs even after cancellation
assert.equal(calls.length,count);
assert.equal(requests.size,1);
present(2);assert.equal(calls.length,count+1);
const live=callback();
v.paused=true;present(2.066666);assert.equal(calls.length,count+1);
v.paused=false;reset();queue();
live(0,{mediaTime:2.066666});assert.equal(calls.length,count+1);
present(1000);present(NaN);assert.equal(calls.length,count+1);
v.currentTime=2.066666;present(2.066666);assert.equal(calls.at(-1).i,5);
present(2);assert.equal(calls.at(-1).i,5); // no regression on stale lower PTS
v.currentTime=2.1;present(2.105); // off-grid PTS remains media-time fallback
assert.equal(calls.at(-1).i,5);
reset();
context.videoLeadFrames=90;
v.currentTime=(20+90)/d.fps;queue();present(3.666666);
assert.deepEqual({...calls.at(-1)},{i:2,intro:false});
reset();v.currentTime=1;queue();present(1);
assert.deepEqual({...calls.at(-1)},{i:-1,intro:true});
console.log('quarry: 281/281 sampled PTS, 36 previous errors, seek/cut/pause generation and off-grid negative controls passed');
