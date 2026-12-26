import fs from 'node:fs';import path from 'node:path';import {pathToFileURL} from 'node:url';import http from 'node:http';
if(!process.env.ARACHNE_RESOURCES)throw Error('Set ARACHNE_RESOURCES to the verified official resources directory');
const R=path.resolve(process.env.ARACHNE_RESOURCES),C=R+'/workspace/workbench/console';
const {launchRenderBrowser,hardwareRenderArgs}=await import(pathToFileURL(C+'/render-browser.mjs'));
if(process.argv.length!==3)throw Error('Usage: node native-video-track-test.mjs RECOVERED_OUTPUT_DIRECTORY');
const root=path.resolve(process.argv[2]),proof=JSON.parse(fs.readFileSync(path.join(root,'archive-recovery-proof.json')));
const table={'/movie.mp4':['Sea-Breeze-eyewear-archive-native-motion.mp4','video/mp4'],'/chapters.vtt':['chapters.vtt','text/vtt'],'/captions.vtt':['captions.vtt','text/vtt']};
const html='<!doctype html><html lang="zh"><meta charset="utf-8"><title>Native media track fixture</title><body style="margin:0;background:#101820"><video controls preload="auto" width="960" height="540" src="/movie.mp4"><track kind="chapters" label="开合章节" srclang="zh" src="/chapters.vtt"><track kind="subtitles" label="原生参数" srclang="zh" src="/captions.vtt" default></video></body></html>';
fs.writeFileSync(path.join(root,'native-video-track-fixture.html'),html);
const server=http.createServer((req,res)=>{
 if(req.url==='/'){res.setHeader('Content-Type','text/html; charset=utf-8');res.end(html);return;}
 const row=table[req.url];if(!row){res.writeHead(404);res.end();return;}
 const file=path.join(root,row[0]),stat=fs.statSync(file);res.setHeader('Content-Type',row[1]);res.setHeader('Accept-Ranges','bytes');
 if(req.headers.range&&row[1]==='video/mp4'){
  const match=/^bytes=(\d+)-(\d*)$/.exec(req.headers.range);if(!match){res.writeHead(416);res.end();return;}
  const start=Number(match[1]),end=match[2]?Math.min(Number(match[2]),stat.size-1):stat.size-1;
  res.writeHead(206,{'Content-Range':`bytes ${start}-${end}/${stat.size}`,'Content-Length':end-start+1});fs.createReadStream(file,{start,end}).pipe(res);return;
 }
 res.setHeader('Content-Length',stat.size);fs.createReadStream(file).pipe(res);
});
await new Promise(r=>server.listen(0,'127.0.0.1',r));const port=server.address().port;
const browser=await launchRenderBrowser({executablePath:R+'/runtime/browser/chrome-headless-shell',args:hardwareRenderArgs(),timeout:30000});
const errors=[];try{
 const page=await browser.newPage({viewport:{width:960,height:540}});page.on('pageerror',e=>errors.push(e.message));
 await page.goto('http://127.0.0.1:'+port+'/');await page.waitForFunction(()=>{const v=document.querySelector('video');return v.readyState>=1&&v.textTracks.length===2});
 await page.evaluate(()=>{const v=document.querySelector('video');v.pause();v.textTracks[0].mode='hidden';v.textTracks[1].mode='showing'});
 await page.waitForFunction(()=>{const v=document.querySelector('video');return v.textTracks[0].cues?.length===6&&v.textTracks[1].cues?.length===6});
 const result=[];
 for(const s of proof.segments){
  const time=(s.startFrame+s.endFrame)/48;
  await page.evaluate(t=>new Promise((resolve,reject)=>{const v=document.querySelector('video');v.addEventListener('seeked',resolve,{once:true});v.currentTime=t;setTimeout(()=>reject(Error('seek timeout')),5000)}),time);
  await page.waitForFunction(title=>document.querySelector('video').textTracks[0].activeCues?.[0]?.text===title,s.title);
  const r=await page.evaluate(()=>{const v=document.querySelector('video');return {time:v.currentTime,chapter:v.textTracks[0].activeCues[0].text,caption:v.textTracks[1].activeCues[0].text,readyState:v.readyState}});
  if(r.chapter!==s.title||!r.caption.includes(s.detail)||!r.caption.includes('非键鼠实测'))throw Error('wrong native media cue');
  result.push({segment:s.step,...r});
  if(s.step===3){await page.evaluate(()=>{const v=document.querySelector('video');v.controls=false});await page.waitForTimeout(500);await page.mouse.move(959,1);await page.screenshot({path:path.join(root,'native-webvtt-caption-sample.png')});await page.evaluate(()=>{document.querySelector('video').controls=true})}
 }
 const metadata=await page.evaluate(()=>{const v=document.querySelector('video');return {duration:v.duration,width:v.videoWidth,height:v.videoHeight,tracks:[...v.textTracks].map(t=>({kind:t.kind,count:t.cues.length}))}});
 fs.writeFileSync(path.join(root,'native-webvtt-browser-proof.json'),JSON.stringify({consumer:'unmodified native HTML5 video + textTracks, no custom playback engine',metadata,result,pageErrors:errors},null,2));
 if(errors.length)throw Error(errors.join(';'));console.log('native HTML video consumed all 6 recovered chapter/caption pairs without error');
}finally{await browser.close();server.close()}
