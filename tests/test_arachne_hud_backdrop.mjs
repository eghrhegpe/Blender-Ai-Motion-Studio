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

import {createRequire} from 'node:module';
import {makeMeasuredHudBackdrop,MEASURED_HUD_SCRIM} from '../scripts/arachne_hud_backdrop.mjs';
const sharp=createRequire(import.meta.url)('sharp');
// Controlled shape fixture isolates raster-mask rules without font/GUI setup.
// Real pinned text and native image regressions live in the separate evidence.
const plan={W:1280,H:720},frame={kind:'operation',op:{keys:[],cue:'',detail:'',value:''}};
function maskOverlay(f,r,p){
 const head='<svg xmlns="http://www.w3.org/2000/svg" width="'+p.W+'" height="'+p.H+'"><defs><linearGradient id="fade"><stop stop-color="#000"/></linearGradient></defs><rect x="18" y="12" width="360" height="80" fill="#8da2a6"/><rect x="1075" y="18" width="174" height="17" fill="#d7b77c"/>';
 return Buffer.from(head+'<rect width="'+p.W+'" height="44" x="0" y="'+(p.H-44)+'" fill="url(#fade)"/>'+(f.extraSvg||'')+'</svg>');
}
const floating={frame,svg:maskOverlay({...frame,extraSvg:'<rect x="700" y="500" width="100" height="80" fill="#fff"/>'},{},plan)};
const args={sharp,overlay:maskOverlay,floating,render:{},plan,width:1280,height:720};

test('measured mask covers actual compact header but not footer or floating cards; legacy remains unchanged',async()=>{
 const m=await makeMeasuredHudBackdrop(args),{input}=m.layer,{evidence}=m;
 assert.deepEqual(evidence.boxes,[[18,12,377,91],[1075,18,1248,34]]);
 assert.equal(evidence.glyphMaxY,91);assert.equal(evidence.minGlyphAlpha,237);
 assert.equal(evidence.maxY,112);
 assert(evidence.affectedPixels<1280*205*.3);
 const glyph=await sharp(m.headerSvg).ensureAlpha().raw().toBuffer();
 for(let i=3;i<input.length;i+=4)if(glyph[i])assert.equal(input[i],237);
 assert(input.subarray(113*1280*4).every(x=>x===0));
 assert.equal(input[(90*1280+640)*4+3],0);
 assert.equal(input[(510*1280+720)*4+3],0);
 assert.equal(makeHudBackdrop(1280,720).input[(170*1280+640)*4+3],230);
 const colors=['#d7b77c','#f1e7d3','#9bf1dd','#d2c2fc','#8da2a6'].map(parse);
 const surfaces=['#ffffff','#f8e7d1','#ead4b8','#ffffcc','#000000'].map(parse);
 for(const c of colors)for(const surface of surfaces)
  assert(contrast(c,paint(MEASURED_HUD_SCRIM.rgb,evidence.minGlyphAlpha,surface))>=4.5);
});

test('measured header rendering validates actual prefix, compact source, and physical aspect',async()=>{
 await assert.rejects(makeMeasuredHudBackdrop({...args,floating:{...floating,svg:Buffer.from(String(floating.svg).replace('width="360"','width="350"'))}}),/differs from actual/);
 await assert.rejects(makeMeasuredHudBackdrop({...args,floating:{...floating,frame:{...frame,op:{...frame.op,keys:['G']}}}}),/compact operation/);
 await assert.rejects(makeMeasuredHudBackdrop({...args,floating:{...floating,frame:{...frame,kind:'hero'}}}),/compact operation/);
 await assert.rejects(makeMeasuredHudBackdrop({...args,width:1280,height:719}),/extent/);
 const small=await makeMeasuredHudBackdrop({...args,width:640,height:360});
 assert.equal(small.evidence.minGlyphAlpha,237);
 assert(small.evidence.maxY<=Math.ceil(112/2)+2);
});

test('render-local measured header cache rechecks live SVG and rejects changed fixed header',async()=>{
 const first=await makeMeasuredHudBackdrop(args);
 let calls=0;const countedSharp=(...a)=>{calls++;return sharp(...a);};
 const result=await makeMeasuredHudBackdrop({...args,sharp:countedSharp,previous:first});
 assert.strictEqual(result,first);assert.equal(calls,0);
 const changedOverlay=(f,r,p)=>Buffer.from(String(maskOverlay(f,r,p)).replace('width="360"','width="359"'));
 await assert.rejects(makeMeasuredHudBackdrop({...args,overlay:changedOverlay,
  floating:{...floating,svg:changedOverlay({...frame,extraSvg:'<rect x="700" y="500" width="100" height="80" fill="#fff"/>'},{},plan)},previous:first}),/changed/);
 await assert.rejects(makeMeasuredHudBackdrop({...args,width:640,height:360,previous:first}),/changed/);
 await assert.rejects(makeMeasuredHudBackdrop({...args,floating:{...floating,svg:Buffer.from(String(floating.svg).replace('width="360"','width="350"'))},previous:first}),/differs from actual/);
});
