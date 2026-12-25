import test from 'node:test';
import assert from 'node:assert/strict';
import {HUD_SCRIM,makeHudBackdrop,hudBackdropAlpha} from '../scripts/arachne_hud_backdrop.mjs';

const parse=h=>h.slice(1).match(/../g).map(v=>parseInt(v,16));
const luminance=rgb=>rgb.map(x=>x/255).map(x=>x<=.04045?x/12.92:((x+.055)/1.055)**2.4)
 .reduce((sum,x,i)=>sum+x*[.2126,.7152,.0722][i],0);
const contrast=(a,b)=>{const p=luminance(a),q=luminance(b);return (Math.max(p,q)+.05)/(Math.min(p,q)+.05);};
const paint=(foreground,a,background)=>foreground.map((v,i)=>Math.round((v*a+background[i]*(255-a))/255));

test('pinned V8 palette remains at least WCAG 4.5 over worst white/cream including y171',()=>{
 const {input}=makeHudBackdrop(1280,720);
 const colors=['#d7b77c','#f1e7d3','#9bf1dd','#d2c2fc','#8da2a6'].map(parse);
 const surfaces=['#ffffff','#f8e7d1','#ead4b8','#ffffcc','#000000'].map(parse);
 let minimum=Infinity;
 for(let y=0;y<=171;y++){
  const [r,g,b,a]=input.subarray(y*1280*4,y*1280*4+4);
  for(const c of colors)for(const surface of surfaces)
   minimum=Math.min(minimum,contrast(c,paint([r,g,b],a,surface)));
 }
 assert(minimum>=4.5,`minimum contrast ${minimum}`);
 assert.equal(hudBackdropAlpha(171),230);
 assert.equal(hudBackdropAlpha(205),0);
});

test('translucent only, no opaque or nonzero pixels outside compact header band',()=>{
 const w=1280,h=720,{input,raw,blend}=makeHudBackdrop(w,h);
 assert.deepEqual(raw,{width:w,height:h,channels:4});assert.equal(blend,'over');
 assert.equal(input.length,w*h*4);
 for(let y=0;y<h;y++){
  const a=hudBackdropAlpha(y,h);
  assert(a<255);
  for(const x of [0,41,640,w-1]){
   const k=(y*w+x)*4;
   assert.equal(input[k+3],a);
   assert.deepEqual([...input.subarray(k,k+3)],a?HUD_SCRIM.rgb:[0,0,0]);
  }
 }
 assert(input.subarray(205*w*4).every(x=>x===0));
 assert(hudBackdropAlpha(189)>0&&hudBackdropAlpha(189)<115+1);
});

test('normalized smooth fade is monotone and zero at corresponding scaled lower region',()=>{
 for(const h of [360,720,1080]){
  let p=Infinity;
  for(let y=0;y<h;y++){
   const a=hudBackdropAlpha(y,h);
   assert(a<=p);p=a;
   if(y>=Math.ceil(205*h/720))assert.equal(a,0);
  }
 }
 const small=makeHudBackdrop(640,360),large=makeHudBackdrop(1280,720);
 assert.equal(small.input[(90*640)*4+3],large.input[(180*1280)*4+3]);
 assert.throws(()=>makeHudBackdrop(0,720),RangeError);
 assert.throws(()=>hudBackdropAlpha(720),RangeError);
});
