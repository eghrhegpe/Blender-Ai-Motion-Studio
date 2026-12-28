/** Archive prefix GLB capture experiment. Official Arachne viewport and camera
 * readback only; never a historical GUI recording. */
import fs from 'node:fs/promises';
import path from 'node:path';
import net from 'node:net';
import {spawn} from 'node:child_process';
import {createHash} from 'node:crypto';
import {launchNativeBrowser} from '../../scripts/arachne_native_browser.mjs';
import {deriveNativeDetailCamera} from '../../scripts/arachne_native_detail.mjs';
import {archivePrefixRuntimeAllowed} from '../../scripts/arachne_native_intro_runtime.mjs';

const args=process.argv.slice(2);
let sampleIndices=null;
const sampleAt=args.indexOf('--sample-states');
if(sampleAt!==-1){
 if(sampleAt===args.length-1||args.lastIndexOf('--sample-states')!==sampleAt)throw Error('one explicit --sample-states list required');
 const raw=args.splice(sampleAt,2)[1];
 if(!/^[1-9][0-9]*(,[1-9][0-9]*)*$/.test(raw))throw Error('invalid sample state list');
 sampleIndices=raw.split(',').map(Number);
 if(!sampleIndices.every(Number.isSafeInteger)||sampleIndices.some((v,i)=>i>0&&v<=sampleIndices[i-1]))throw Error('sample states must be strictly increasing');
}
let focusBounds=null;
const focusAt=args.indexOf('--focus-bounds');
if(focusAt!==-1){
 if(!sampleIndices||focusAt===args.length-1||args.lastIndexOf('--focus-bounds')!==focusAt)throw Error('focus bounds require explicit selected-state proof');
 const segments=args.splice(focusAt,2)[1].split(',');
 if(segments.some(v=>!v.trim()))throw Error('empty focus coordinate');
 const raw=segments.map(Number);
 if(raw.length!==6||!raw.every(Number.isFinite)||raw.slice(0,3).some((v,i)=>v>=raw[i+3]))throw Error('invalid explicit focus bounds');
 focusBounds=[raw.slice(0,3),raw.slice(3)];
}
const descriptorAt=args.indexOf('--runtime-descriptor');
let desc=null;
if(descriptorAt!==-1){
 if(descriptorAt!==args.length-2)throw Error('Expected trailing --runtime-descriptor FILE');
 desc=JSON.parse(await fs.readFile(args.pop(),'utf8'));args.pop();
}
let recoveryDir=null;
const recoveryAt=args.indexOf('--recovered-native-evidence');
if(recoveryAt!==-1){
 if(recoveryAt!==args.length-2||args.lastIndexOf('--recovered-native-evidence')!==recoveryAt)throw Error('Expected trailing --recovered-native-evidence DIR');
 recoveryDir=path.resolve(args.pop());args.pop();
}
const [runtime,root,profile='cardcase',sourceCourse,sourceArchive]=args;
const windows=process.platform==='win32',platforms=windows?['windows-x64','win32-x64']:['linux-x64'];
if(windows&&!desc)throw Error('Windows requires --runtime-descriptor produced by arachne_runtime.py');
if(desc&&(path.resolve(desc.resources)!==path.resolve(runtime)||desc.version!=='0.4.0'||!platforms.includes(desc.platform)))throw Error('Runtime descriptor must identify the same pinned 0.4.0 resource directory');
const c=desc?path.resolve(desc.console):path.join(runtime,'workspace/workbench/console');
const node=desc?path.resolve(desc.node):path.join(runtime,'runtime/node/bin/node');
const browserPath=desc?path.resolve(desc.browser):path.join(runtime,'runtime/browser/chrome-headless-shell');
const nativeCLI=desc?path.resolve(desc.cli):path.join(c,'arachne');
const inside=(p)=>{const rel=path.relative(runtime,p);return rel!==''&&rel!=='..'&&!rel.startsWith('..'+path.sep)&&!path.isAbsolute(rel)};
if(![c,browserPath,nativeCLI].every(inside))throw Error('Runtime descriptor paths escape native resources');
const sha=b=>createHash('sha256').update(b).digest('hex');
const check=(v,e)=>{if(!v)throw Error(e)};
const archiveCamera=profile==='archive-camera-report';
check(['cardcase','fitted-oblique','fitted-low-oblique','source-camera','archive-camera-report'].includes(profile)&&Boolean(sourceCourse)===(profile==='source-camera'||archiveCamera)&&Boolean(sourceArchive)===archiveCamera,'unknown camera profile or missing explicit source archive/report');
check(!recoveryDir||(profile==='source-camera'&&sourceCourse&&!sourceArchive),'recovery requires original course camera profile');
const build=JSON.parse(await fs.readFile(path.join(runtime,'build-info.json')));
check(build.version==='0.4.0'&&build.sourceDirty===false,'official clean 0.4.0');
if(desc)check(desc.sourceCommit===build.sourceCommit,'runtime descriptor/build commit mismatch');
if(windows)check(archivePrefixRuntimeAllowed(build,sha(await fs.readFile(nativeCLI)),desc,process.platform),'wrong official Windows archive-prefix runtime');
const replay=JSON.parse(await fs.readFile(path.join(root,'replay.json')));
check(replay.finalByteExact===true,'exact prefix reconstruction required');
if(sampleIndices)check(sampleIndices.every(i=>replay.rows.filter(r=>r.index===i).length===1),'sample state absent or ambiguous');
// Reuse the source course's explicitly bound native camera, not a new
// fitted angle which may expose backface-culled interiors of thin shells.
let sourceCapture=null;
if(profile==='source-camera'){
 const courseBytes=await fs.readFile(sourceCourse),course=JSON.parse(courseBytes),base=path.dirname(sourceCourse);
 const bytes=await fs.readFile(path.join(recoveryDir||base,'native-report.json'));
 const eventsBytes=await fs.readFile(path.join(base,'events.json')),timelineBytes=await fs.readFile(path.join(base,'timeline.json'));
 const events=JSON.parse(eventsBytes),timeline=JSON.parse(timelineBytes),native=JSON.parse(bytes);
 let evidence=events.nativeEvidence,recoverySha=null;
 if(recoveryDir){
  const manifestBytes=await fs.readFile(path.join(recoveryDir,'recovery-manifest.json')),m=JSON.parse(manifestBytes);
  recoverySha=sha(manifestBytes);
  const pins=JSON.parse(await fs.readFile(new URL('../../scripts/native_recovery_pins.json',import.meta.url)));
  const cid=path.basename(sourceCourse,'.json'),pin=Object.hasOwn(pins,cid)?pins[cid]:null;
  check(pin&&path.basename(base)===cid&&path.basename(path.dirname(base))==='courses'&&!Object.hasOwn(events,'nativeEvidence')&&recoverySha===pin.manifestSha256&&m.schema==='bams-private-historical-recovery-v1'&&m.course===cid&&m.historicalRelease===pin.tag&&m.historicalCourseSha256===sha(courseBytes)&&m.historicalEventsSha256===sha(eventsBytes)&&m.historicalTimelineSha256===sha(timelineBytes)&&m.historicalAssets?.['lesson.mp4']?.sha256===course.evidence?.film?.sha256&&m.historicalAssets?.['lesson.mp4']?.size===course.evidence?.film?.bytes&&m.recovered?.['native-report.json']?.sha256===sha(bytes)&&m.recovered?.['native-report.json']?.size===bytes.length&&events.events.length===pin.operations&&timeline.frames===pin.encodedFrames,'historical source camera recovery identity differs');
  evidence=m.nativeEvidence;
  if(pin.evidenceShape==='n26-legacy-aliases'){
   check(evidence?.checkpoints===pin.operations+1&&evidence?.nativeReportSha256===sha(bytes)&&!Object.hasOwn(evidence,'captureReportSha256')&&!Object.hasOwn(evidence,'checkpointCount')&&!Object.hasOwn(evidence,'checkpointComparisonSha256'),'legacy native evidence shape differs');
   evidence={...evidence,captureReportSha256:evidence.nativeReportSha256};
  }else check(pin.evidenceShape==='native-evidence-v1'&&evidence?.checkpointCount===pin.operations+1,'native evidence shape differs');
  check(evidence&&evidence.archiveSha256===events.sourceArchiveSha256,'native evidence must bind the original archive');
 }
 check(course.kind==='procedural'&&sha(eventsBytes)===course.evidence.events.sha256&&sha(timelineBytes)===course.evidence.timeline.sha256&&
       sha(bytes)===timeline.nativeReportSha256&&sha(bytes)===evidence.captureReportSha256&&
       native.status==='passed'&&native.sourceOnly===true&&native.sourceGLBSha256===replay.sourceGLBSha256&&
       evidence.registeredGlbSha256===replay.sourceGLBSha256&&native.sourceArchiveSha256===evidence.archiveSha256&&
       native.frames.length===replay.rows.length+1&&native.frames[0].empty===true&&
       events.events.length===replay.rows.length&&native.width===960&&native.height===540,
       'original native camera report is not bound to the reconstructed course');
 const rows=native.frames.slice(1);
 for(const [i,r] of rows.entries()){
  const recorded=events.events[i],actual=replay.rows[i],camera=r.camera;
  check(r.index===actual.index&&r.inputSha256===actual.sha256&&recorded.checkpointSha256===actual.sha256&&
        recorded.nativeType===actual.operation.type&&r.nativeTriangleInventoryMatchesReplay===true&&
        camera?.projection==='orthographic'&&[camera.eye,camera.target,camera.up].every(v=>Array.isArray(v)&&v.length===3&&v.every(Number.isFinite))&&
        Number.isFinite(camera.orthoHeight)&&camera.orthoHeight>0&&Number.isFinite(camera.fov),
        'recorded source camera/state identity differs');
 }
 sourceCapture={nativeReportSha256:sha(bytes),cameras:rows.map(r=>r.camera),...(recoverySha?{historicalRecoveryManifestSha256:recoverySha}:{})};
}

if(archiveCamera){
 // The archive-only input has no procedural course sidecars. Bind the
 // preserved native camera report to the exact archive and all reconstructed
 // native prefix bytes; use the cameras only, never its old rendered pixels.
 const bytes=await fs.readFile(sourceCourse),native=JSON.parse(bytes),sourceBytes=await fs.readFile(sourceArchive);
 check(native.status==='passed'&&native.sourceOnly===true&&native.sourceArchiveSha256===sha(sourceBytes)&&
       native.sourceGLBSha256===replay.sourceGLBSha256&&native.frames.length===replay.rows.length+1&&native.frames[0].empty===true,
       'original archive camera report does not bind exact reconstructed source');
 const rows=native.frames.slice(1);
 for(const [i,r] of rows.entries()){
  const actual=replay.rows[i],camera=r.camera;
  check(r.index===actual.index&&r.inputSha256===actual.sha256&&r.nativeTriangleInventoryMatchesReplay===true&&
        camera?.projection==='orthographic'&&[camera.eye,camera.target,camera.up].every(v=>Array.isArray(v)&&v.length===3&&v.every(Number.isFinite))&&
        Number.isFinite(camera.orthoHeight)&&camera.orthoHeight>0&&Number.isFinite(camera.fov),'archive source camera/state identity differs');
 }
 sourceCapture={nativeReportSha256:sha(bytes),sourceArchiveSha256:native.sourceArchiveSha256,cameras:rows.map(r=>r.camera)};
}

const width=960,height=540,dir=path.join(root,'native');
await fs.mkdir(dir);
const port=await new Promise((ok,err)=>{const s=net.createServer();s.on('error',err);s.listen(0,'127.0.0.1',()=>{const p=s.address().port;s.close(()=>ok(p));});});
const base='http://127.0.0.1:'+port,log=await fs.open(path.join(dir,'service.log'),'w');
const svc=spawn(node,[path.join(c,'server.mjs'),'--port',String(port)],{
  env:{...process.env,ARACHNE_DATA_DIR:path.join(dir,'data'),ARACHNE_ALLOW_EXTERNAL_DATA:'1',ARACHNE_BROWSER:browserPath,ARACHNE_LINUX_BROWSER_FALLBACK:'chromium',NO_PROXY:'127.0.0.1,localhost',no_proxy:'127.0.0.1,localhost'},stdio:['ignore',log.fd,log.fd]});
let browser;const rows=[],t=performance.now();
try{
  let ready=false;
  for(let i=0;i<150;i++){
    if(svc.exitCode!==null)throw Error('service died');
    try{if((await fetch(base+'/')).ok){ready=true;break}}catch{}
    await new Promise(r=>setTimeout(r,200));
  }
  check(ready,'native service timeout');
  browser=await launchNativeBrowser(c,browserPath);
  const page=await browser.newPage({viewport:{width,height},deviceScaleFactor:1,serviceWorkers:'block'});
  const map=(await fs.readFile(path.join(c,'public/paint.html'),'utf8')).match(/<script type="importmap">.*?<\/script>/s)?.[0];
  check(map,'missing importmap');const models=new Map();
  for(const r of replay.rows){
    const b=await fs.readFile(path.join(root,'states',r.file));check(sha(b)===r.sha256,'state bytes changed');models.set('/'+r.file,b);
  }
  await page.route('**/*',route=>{
    const u=new URL(route.request().url());if(u.origin!==base)return route.abort();
    if(u.pathname==='/prefix')return route.fulfill({contentType:'text/html',body:map+'<style>html,body{margin:0;width:100%;height:100%;overflow:hidden}</style><body></body>'});
    if(models.has(u.pathname))return route.fulfill({contentType:'model/gltf-binary',body:models.get(u.pathname)});
    return route.continue();
  });
  await page.goto(base+'/prefix');
  // Preserve the earlier cardcase framing. The opt-in fitted camera derives
  // one common frame from real loader geometry for every stored prefix,
  // including the intermediate rigid frame; no crop or fabricated pose.
  const cameraPlan=sourceCapture?{camera:sourceCapture.cameras.at(-1),basis:'verified original source camera readbacks',sourceNativeReportSha256:sourceCapture.nativeReportSha256,...(sourceCapture.sourceArchiveSha256?{sourceArchiveSha256:sourceCapture.sourceArchiveSha256}:{}),...(sourceCapture.historicalRecoveryManifestSha256?{historicalRecoveryManifestSha256:sourceCapture.historicalRecoveryManifestSha256}:{})}:await page.evaluate(async ({profile,files,width,height})=>{
    const T=await import('three');
    if(profile==='cardcase'){
      const target=new T.Vector3(0,0,-.031),eye=target.clone().add(new T.Vector3(.09,.20,-.11)),z=eye.clone().sub(target).normalize();
      const right=new T.Vector3().crossVectors(new T.Vector3(0,0,-1),z).normalize(),up=new T.Vector3().crossVectors(z,right);
      return {camera:{eye:eye.toArray(),target:target.toArray(),up:up.toArray(),projection:'orthographic',fov:35,orthoHeight:.113},basis:'preserved cardcase camera'};
    }
    const {createViewportModelLoader}=await import('/viewport-model-loader.mjs');
    const loader=createViewportModelLoader({embeddedOnly:true}),bounds=new T.Box3();let smallestRadius=Infinity;
    for(const file of files){
      const {scene}=await loader.parseAsync(await(await fetch('/'+file)).arrayBuffer(),'');
      scene.updateMatrixWorld(true);const stateBounds=new T.Box3().setFromObject(scene);bounds.union(stateBounds);smallestRadius=Math.min(smallestRadius,Math.max(stateBounds.getSize(new T.Vector3()).length()*.5,.001));
      scene.traverse(o=>{if(o.isMesh){o.geometry.dispose();for(const m of [].concat(o.material??[]))m.dispose();}});
    }
    if(bounds.isEmpty())throw Error('empty prefix bounds');
    const target=bounds.getCenter(new T.Vector3());
    // An explicit low front three-quarter profile for open thin shells.
    // It is newly fitted to these actual states, never a historical camera.
    const back=(profile==='fitted-low-oblique'?new T.Vector3(.8,.10,-1.2):new T.Vector3(.8,.85,1.35)).normalize();
    const right=new T.Vector3().crossVectors(new T.Vector3(0,1,0),back).normalize(),up=new T.Vector3().crossVectors(back,right);
    const corners=[];for(const x of [bounds.min.x,bounds.max.x])for(const y of [bounds.min.y,bounds.max.y])for(const z of [bounds.min.z,bounds.max.z])corners.push(new T.Vector3(x,y,z).sub(target));
    const maxX=Math.max(...corners.map(v=>Math.abs(v.dot(right)))),maxY=Math.max(...corners.map(v=>Math.abs(v.dot(up))));
    const orthoHeight=2*Math.max(maxY,maxX*height/width)/.72,maxDepth=Math.max(...corners.map(v=>v.dot(back))),requestedDistance=Math.max(.2,bounds.getSize(new T.Vector3()).length()*3),distance=Math.min(requestedDistance,smallestRadius*35);
    if(!(distance>maxDepth+.002))throw Error('native camera distance cannot fit all prefix geometry within control bound');
    const eye=target.clone().addScaledVector(back,distance);
    return {camera:{eye:eye.toArray(),target:target.toArray(),up:up.toArray(),projection:'orthographic',fov:35,orthoHeight},basis:(profile==='fitted-low-oblique'?'low frontal view; ':'')+'common camera fitted to real union of prefix model bounds, eye distance within every native radius control bound',smallestRadius,requestedDistance,distance,maxDepth,bounds:{min:bounds.min.toArray(),max:bounds.max.toArray()}};
  },{profile,files:replay.rows.map(r=>r.file),width,height});
  for(const row of replay.rows){
    if(sampleIndices&&!sampleIndices.includes(row.index))continue;
    const feature=row.cornerFeature?.status==='verified'?row.cornerFeature:null;
    if(feature)check(feature.beforeSha256===row.before&&feature.afterSha256===row.sha256,'corner feature state binding');
    const requestedCamera=sourceCapture?sourceCapture.cameras[row.index-1]:cameraPlan.camera;
    check(!(feature&&focusBounds),'explicit focus and verified corner detail are distinct');
    const detailBounds=feature?.worldBounds??focusBounds;
    const detailCamera=detailBounds?deriveNativeDetailCamera(requestedCamera,detailBounds,width,height):null;
    const result=await page.evaluate(async ({file,camera,detailCamera})=>{
      const [{createViewport},{createViewportModelLoader}]=await Promise.all([import('/viewport3d.mjs'),import('/viewport-model-loader.mjs')]);
      const loader=createViewportModelLoader({embeddedOnly:true}),{scene}=await loader.parseAsync(await(await fetch('/'+file)).arrayBuffer(),'');
      const host=document.createElement('div');host.style.cssText='position:fixed;inset:0';document.body.append(host);
      const messages=[],view=createViewport({host,previewOnly:true,localUI:true,onStatus(m,k){messages.push([m,k]);}});
      try{
        view.showPreviewModel(scene);if(host.dataset.state!=='ready')throw Error('native preview not ready '+JSON.stringify(messages));
        view.setDisplay('material',false,false);view.setOverlays(false);
        view.setEnvironment({environment:'soft',environmentStrength:.65,lightStrength:1,ground:false,grid:false,background:'transparent',backgroundColor:'#E5E9DF',exposure:0});
        function captureCamera(requested){
          view.applyCamera(requested);const png=view.capture(),actual=view.readCamera();
          if(actual.projection!==requested.projection||actual.eye.some((x,k)=>Math.abs(x-requested.eye[k])>1e-6)||actual.target.some((x,k)=>Math.abs(x-requested.target[k])>1e-6)||Math.abs(actual.orthoHeight-requested.orthoHeight)>1e-6||actual.up.some((x,k)=>Math.abs(x-requested.up[k])>1e-6))throw Error('native camera mismatch '+JSON.stringify({actual,requested}));
          return {png,camera:actual};
        }
        const {png,camera:actual}=captureCamera(camera);
        const detail=detailCamera?captureCamera(detailCamera):null;
        const restored=detail?captureCamera(camera):null;
        let meshes=0,triangles=0;scene.updateMatrixWorld(true);
        scene.traverse(o=>{if(o.isMesh){meshes++;triangles+=(o.geometry.index?.count??o.geometry.attributes.position.count)/3;}});
        return {png,camera:actual,meshCount:meshes,triangleCount:triangles,detail,restored};
      }finally{view.dispose();host.remove();}
    },{file:row.file,camera:requestedCamera,detailCamera});
    const png=Buffer.from(result.png.split(',')[1],'base64');
    check(png.readUInt32BE(16)===width&&png.readUInt32BE(20)===height&&png[25]===6,'native RGBA dimensions');
    const file=`state-${String(row.index).padStart(3,'0')}.png`;await fs.writeFile(path.join(dir,file),png,{flag:'wx'});
    const detail=result.detail,restored=result.restored;
    delete result.png;delete result.detail;delete result.restored;
    if(detail){
      const dpng=Buffer.from(detail.png.split(',')[1],'base64'),rpng=Buffer.from(restored.png.split(',')[1],'base64');
      check(dpng.readUInt32BE(16)===width&&dpng.readUInt32BE(20)===height&&dpng[25]===6,'detail native RGBA dimensions');
      check(rpng.equals(png),'restoring detail camera changed main PNG bytes');
      const detailFile=`detail-${String(row.index).padStart(3,'0')}.png`;
      await fs.writeFile(path.join(dir,detailFile),dpng,{flag:'wx'});
      result[feature?"cornerDetail":"focusDetail"]={file:detailFile,sha256:sha(dpng),inputSha256:row.sha256,camera:detail.camera,restoredSha256:sha(rpng),worldBounds:detailBounds};
    }
    rows.push({...result,index:row.index,nativeCaptureSha256:sha(png),inputSha256:row.sha256,file});
    console.log(row.index,result.meshCount,result.triangleCount);
  }
  await fs.writeFile(path.join(dir,'capture.json'),JSON.stringify({status:'passed',runtime:build,sourceGLBSha256:replay.sourceGLBSha256,width,height,profile,cameraPlan,rows,...(sampleIndices?{sampleIndices,scope:"selected real states only; full replay retained"}:{}),...(focusBounds?{focusBounds,focusBasis:"explicit measured world bounds; not a historical camera"}:{}),wallMs:performance.now()-t},null,2),{flag:'wx'});
}finally{if(browser)await browser.close();svc.kill();await log.close()}
