#!/usr/bin/env node
/** Fixed 24fps silent videos from one independently captured native GLB state
 * per real recipe part. No generated/fabricated historical UI or key presses. */
import fs from 'node:fs/promises';
import {createReadStream} from 'node:fs';
import path from 'node:path';
import http from 'node:http';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import {spawn} from 'node:child_process';
const here=path.dirname(fileURLToPath(import.meta.url)),require=createRequire(import.meta.url);
const {chromium}=require('playwright');
const args=Object.fromEntries(Array.from({length:Math.floor((process.argv.length-2)/2)},(_,i)=>[process.argv[2+2*i],process.argv[3+2*i]]));
const input=path.resolve(args['--input']||''),out=path.resolve(args['--out']||'');
const seconds=Number(args['--seconds-per-part']||1),limit=Number(args['--limit']||0),width=Number(args['--width']||960),height=Number(args['--height']||540);
if(!args['--input']||!args['--out']||!Number.isFinite(seconds)||seconds<=0||!Number.isInteger(seconds*24)||!Number.isInteger(limit)||limit<0||![width,height].every(x=>Number.isInteger(x)&&x>=240&&x%2===0))throw Error('Usage: --input <dir> --out <different-dir> --seconds-per-part <24fps multiple> --limit <0=all> [--width 960 --height 540]');
const within=(d,f)=>f===d||f.startsWith(d+path.sep);
if(within(input,out)||within(out,input))throw Error('Output must be separate from source input');
const sha=b=>createHash('sha256').update(b).digest('hex');
const stepsBytes=await fs.readFile(path.join(input,'steps.json')),sourceBytes=await fs.readFile(path.join(input,'model.glb')),data=JSON.parse(stepsBytes);
if(!Array.isArray(data.steps)||!data.steps.length)throw Error('steps.json has no steps');
let threeDir;
if(args['--three-dir']||process.env.ARACHNE_THREE_DIR)threeDir=path.resolve(args['--three-dir']||process.env.ARACHNE_THREE_DIR);
else threeDir=path.dirname(path.dirname(require.resolve('three')));
await fs.access(path.join(threeDir,'build/three.module.min.js'));
await fs.mkdir(out,{recursive:true});const frameDir=path.join(out,'frames');await fs.mkdir(frameDir,{recursive:false});
const mime={'.html':'text/html;charset=utf-8','.js':'text/javascript;charset=utf-8','.mjs':'text/javascript;charset=utf-8','.json':'application/json','.glb':'model/gltf-binary'};
const server=http.createServer(async(req,res)=>{try{const u=new URL(req.url,'http://localhost').pathname;let file;
if(u==='/'||u==='/index.html')file=path.join(here,'arachne_full_viewer.html');
else if(u==='/steps.json'||u==='/model.glb')file=path.join(input,u.slice(1));
else if(u.startsWith('/vendor/three/')){file=path.resolve(threeDir,decodeURIComponent(u.slice(14)));if(!within(threeDir,file))throw Error('path outside vendor');}
else {res.writeHead(404);res.end();return;}
const stat=await fs.stat(file);if(!stat.isFile())throw Error('missing');
res.writeHead(200,{'Content-Type':mime[path.extname(file)]||'application/octet-stream','Content-Length':stat.size,'Cache-Control':'no-store'});createReadStream(file).pipe(res);
}catch{res.writeHead(404);res.end();}});
await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
let browser,manifest;const started=performance.now();
const launchArgs={headless:true,args:['--no-sandbox','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-dev-shm-usage']};
if(args['--chromium']||process.env.ARACHNE_CHROMIUM)launchArgs.executablePath=path.resolve(args['--chromium']||process.env.ARACHNE_CHROMIUM);
const writeManifest=()=>fs.writeFile(path.join(out,'frame-manifest.json'),JSON.stringify(manifest,null,2)+'\n');
try{
 browser=await chromium.launch(launchArgs);
 const page=await browser.newPage({viewport:{width,height},deviceScaleFactor:1});
 const errors=[];page.on('pageerror',e=>errors.push(String(e)));await page.goto('http://127.0.0.1:'+server.address().port+'/?capture',{timeout:90000});
 await page.waitForFunction(()=>window.viewerReady||window.viewerError,{timeout:90000});const ready=await page.evaluate(()=>window.viewerReady||{error:window.viewerError});if(ready.error)throw Error(ready.error);
 const total=ready.steps,count=limit?Math.min(limit,total):total;
 manifest={schema:'arachne-fixed-part-render-v1',status:'rendering',title:data.title,source:{stepsSha256:sha(stepsBytes),glbSha256:sha(sourceBytes)},totalParts:ready.parts,totalSteps:total,renderedSteps:count,complete:count===total,width,height,fps:24,secondsPerPart:seconds,frameCount:0,renderedDistinctStates:0,encodedFrameCount:count*seconds*24,durationSeconds:count*seconds,glassDerivedStep:ready.glass?total:null,glassObjects:ready.glass,visualType:'stored native GLB nodes rendered in actual recipe order; not historical GUI capture',frames:[]};
 const t=performance.now();for(let n=1;n<=count;n++){
  const r=await page.evaluate(n=>window.viewer.apply(n),n);
  if(r.step!==n||r.visible!==Math.min(n,ready.parts)||(!r.glassApplied&&r.node!==(data.steps[n-1]?.node??data.steps[n-1]?.geometry?.node)))throw Error('visibility/node mismatch at '+n);
  const file='frames/'+String(n).padStart(6,'0')+'.png';
  // clip is viewport-sized and contains the actual WebGL scene plus compact factual HUD.
  const b=await page.screenshot({path:path.join(out,file),type:'png',timeout:120000,animations:'disabled'});
  const hsh=sha(b);if(manifest.frames.some(f=>f.sha256===hsh))throw Error('duplicate image capture at step '+n);
  manifest.frames.push({step:n,file,sha256:hsh,...r});manifest.frameCount=n;manifest.renderedDistinctStates=n;
  if(n%25===0){await writeManifest();console.log('capture',n,'/',count,((performance.now()-t)/1000/n).toFixed(3),'s/state');}
 }
 if(errors.length)throw Error('browser errors: '+errors.join('\n'));
 manifest.renderSeconds=(performance.now()-t)/1000;manifest.captureSecondsPerState=manifest.renderSeconds/count;await writeManifest();await browser.close();browser=null;
 const enc=performance.now(),video=path.join(out,'lesson.mp4'),ff=['-hide_banner','-loglevel','error','-y','-framerate',String(1/seconds),'-start_number','1','-i',path.join(frameDir,'%06d.png'),'-vf','fps=24','-c:v','libx264','-preset','veryfast','-crf','20','-pix_fmt','yuv420p','-an','-movflags','+faststart','-frames:v',String(manifest.encodedFrameCount),video];
 await new Promise((resolve,reject)=>{const p=spawn('ffmpeg',ff,{stdio:'inherit'});p.on('error',reject);p.on('close',c=>c===0?resolve():reject(Error('ffmpeg exit '+c)));});
 manifest.encodeSeconds=(performance.now()-enc)/1000;manifest.wallSeconds=(performance.now()-started)/1000;manifest.video={file:'lesson.mp4',sha256:sha(await fs.readFile(video)),bytes:(await fs.stat(video)).size};manifest.status='passed';await writeManifest();
 console.log(JSON.stringify({status:manifest.status,renderedSteps:count,wallSeconds:manifest.wallSeconds,captureSecondsPerState:manifest.captureSecondsPerState,video:manifest.video}));
}catch(e){if(manifest){manifest.status='failed';manifest.error=String(e);await writeManifest();}throw e;}finally{if(browser)await browser.close();server.close();}
