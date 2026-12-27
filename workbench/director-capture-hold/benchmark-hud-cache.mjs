import fs from 'node:fs/promises';import {createRequire} from 'node:module';import {createHash} from 'node:crypto';import {performance} from 'node:perf_hooks';
import path from 'node:path';import {pathToFileURL} from 'node:url';
import {makeMeasuredHudBackdrop} from '../../scripts/arachne_hud_backdrop.mjs';
import {alphaOccupancy} from '../../scripts/arachne_floating_hud.mjs';
// This isolates exact header/background/alpha reuse, not the complete
// teaching overlay or the native viewport. The background is intentionally
// grid-free; cross-key background hit rates will differ in production.
const [proofDir,v8File]=process.argv.slice(2);
if(!proofDir||!v8File)throw Error('usage: node benchmark-hud-cache.mjs <dense proof directory> <pinned lesson-visuals.mjs>');
const pinned=await fs.readFile(v8File);
if(createHash('sha1').update(Buffer.from('blob '+pinned.length+'\0')).update(pinned).digest('hex')!=='590ad52aaef95db5e66cc5150ce9d190803174a6')throw Error('Pinned V8 mismatch');
const {overlay,background}=await import(pathToFileURL(path.resolve(v8File)));
const sharp=createRequire(import.meta.url)('sharp');
const dir=path.resolve(proofDir)+path.sep,m=JSON.parse(await fs.readFile(dir+'frame-manifest.json')),h=m.staticHeader;
const plan={W:1280,H:720,fps:24,frames:{length:m.presentationClock.totalFrames},chapters:[],visual:{title:h.header.title,credit:h.header.credit,creditX:h.layout.creditX,theme:h.header.theme}};
const sha=x=>createHash('sha256').update(x).digest('hex');
const holdKeys=new Set(m.frames.filter(f=>f.captureKind==='hold').map(f=>f.captureRef));
const rows=[];
for(const f of m.frames){if(!holdKeys.has(f.captureRef))continue;
 const image=await fs.readFile(dir+f.hudFit.layoutFile);if(sha(image)!==f.hudFit.layoutSha256)throw Error('Source fitted PNG hash differs');
 rows.push({f,image});
}
async function run(cached){
 let hdr=null,raster=null,mask=null,bg=null,bgSvg=null,priorKey=null,occupied=null,results=[],hostMs=0,headerMs=0,occMs=0,backgroundMs=0;
 let t0=performance.now();
 for(const {f,image} of rows){
 const t=performance.now(),frame={kind:'operation',index:f.startFrame+m.presentationClock.startFrame,phase:9,confirmed:true,op:{title:'',status:'',keys:[],cue:'',detail:'',value:''}},render={grid:[],anchors:{}},floating={frame,svg:overlay(frame,render,plan)};
 let t1=performance.now();
 hdr=await makeMeasuredHudBackdrop({sharp,overlay,floating,render,plan,width:1280,height:720,previous:cached?hdr:null});
 if(!cached||!raster){raster=await sharp(hdr.headerSvg).resize(1280,720).png().toBuffer();mask=await sharp(hdr.layer.input,{raw:hdr.layer.raw}).png().toBuffer();}
 headerMs+=performance.now()-t1;t1=performance.now();
 if(!cached||priorKey!==f.captureRef)occupied=alphaOccupancy(await sharp(image).ensureAlpha().raw().toBuffer(),1280,720);
 occMs+=performance.now()-t1;t1=performance.now();
 const svg=Buffer.from(background(frame,render,1280,720));
 if(!cached||!bgSvg?.equals(svg)){bg=await sharp(svg).resize(1280,720).png().toBuffer();bgSvg=svg;}
 backgroundMs+=performance.now()-t1;
 const d=f.hud.popups.find(p=>p.kind==='dimensions'&&p.rect);
 if(d&&occupied(d.rect))throw Error('Actual source popup overlaps fit');
 // Compare entire composed RGB/PNG, not just matching cache keys.
 const hud=await sharp(floating.svg).resize(1280,720).png().toBuffer(),png=await sharp(bg).composite([{input:image},hdr.layer,{input:hud}]).png().toBuffer();
 results.push([sha(png),sha(raster),sha(mask),sha(hdr.headerSvg),d?occupied(d.rect):null]);priorKey=f.captureRef;hostMs+=performance.now()-t;
 }
 return {cached,headerMs,occMs,backgroundMs,totalMs:performance.now()-t0,hostMs,results};
}
if(!rows.length)throw Error('No verified retained hold rows');
// Two alternating passes per mode over the identical real 118 logical key/hold rows.
const all=[];for(const c of [false,true,true,false]){const v=await run(c);if(all.length&&JSON.stringify(v.results)!==JSON.stringify(all[0].results))throw Error('cached pixels or evidence differ');all.push(v);console.log(JSON.stringify({...v,results:undefined,logicalRows:rows.length,hash:sha(JSON.stringify(v.results))}));}
