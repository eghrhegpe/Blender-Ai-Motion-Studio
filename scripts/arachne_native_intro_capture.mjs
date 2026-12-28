#!/usr/bin/env node
/** Actual native Arachne viewport hero orbit from one verified final archived GLB.
 * Reuse the native document-free viewport capture entry point used by transaction
 * lessons. No mutation, no generated mesh, no animation interpolation of geometry.
 */
import fs from 'node:fs/promises';
import path from 'node:path';
import net from 'node:net';
import {spawn,execFile} from 'node:child_process';
import {promisify} from 'node:util';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import {pathToFileURL} from 'node:url';
import {introRuntimeAllowed,registeredIntroRuntimeAllowed,archivePrefixRuntimeAllowed,publishedIntroCommit} from './arachne_native_intro_runtime.mjs';
import {registeredIntroSource} from './arachne_registered_intro_source.mjs';

const run=promisify(execFile);
const arg=Object.fromEntries(Array.from({length:Math.floor((process.argv.length-2)/2)},(_,i)=>[process.argv[2+i*2],process.argv[3+i*2]]));
for(const k of ['--runtime','--glb','--archive','--out'])if(!arg[k])throw Error('Missing '+k);
const registered=!!arg['--registered-scene-input'];
if(registered?(arg['--native-report']||arg['--archive-prefix-plan']||arg['--replay-report']):!arg['--native-report'])throw Error('Choose exactly one registered-scene or native transaction source');
const runtime=path.resolve(arg['--runtime']),glb=path.resolve(arg['--glb']),archive=path.resolve(arg['--archive']),nativeReport=registered?null:path.resolve(arg['--native-report']),out=path.resolve(arg['--out']);
const desc=arg['--runtime-descriptor']?JSON.parse(await fs.readFile(arg['--runtime-descriptor'],'utf8')):null;
const windows=process.platform==='win32';
const archivePrefix=!!arg['--archive-prefix-plan'];
if(windows&&((!registered&&!archivePrefix)||!desc))throw Error('Windows registered-scene or archive-prefix capture requires the verified runtime descriptor');
const inside=(root,p)=>{const rel=path.relative(root,p);return rel!==''&&!rel.startsWith('..'+path.sep)&&rel!=='..'&&!path.isAbsolute(rel);};
const expectedPlatforms=windows?['windows-x64','win32-x64']:['linux-x64'];
if(desc&&(path.resolve(desc.resources)!==runtime||desc.version!=='0.4.0'||!expectedPlatforms.includes(desc.platform)))throw Error('Runtime descriptor must identify the same pinned 0.4.0 resource directory');
const c=desc?path.resolve(desc.console):path.join(runtime,'workspace/workbench/console'),
 node=desc?path.resolve(desc.node):path.join(runtime,'runtime/node/bin/node'),
 nativeCLI=desc?path.resolve(desc.cli):path.join(c,'arachne'),
 browserPath=desc?path.resolve(desc.browser):path.join(runtime,'runtime/browser/chrome-headless-shell');
if(![c,nativeCLI,browserPath].every(p=>inside(runtime,p)))throw Error('Runtime descriptor executable paths escape native resources');
const sha=b=>createHash('sha256').update(b).digest('hex');
const check=(v,e)=>{if(!v)throw Error(e)};
const reportBytes=registered?null:await fs.readFile(nativeReport),source=registered?null:JSON.parse(reportBytes),raw=await fs.readFile(glb),ab=await fs.readFile(archive),build=JSON.parse(await fs.readFile(path.join(runtime,'build-info.json'),'utf8'));
if(desc&&desc.sourceCommit!==build.sourceCommit)throw Error('Runtime descriptor source commit differs from build-info');
const cliSha256=sha(await fs.readFile(nativeCLI));
let prefixPlan=null,final,registeredSource=null;
// Windows portable runners do not have Info-ZIP on PATH. Use the same
// Python standard library that derives the registered archive, with no extract.
const python=process.env.BAMS_ARCHIVE_PYTHON||'python';
const archiveInfo=windows?await run(python,['-c','import json,sys,zipfile;print(json.dumps(zipfile.ZipFile(sys.argv[1]).namelist()))',archive],{maxBuffer:1024*1024}):await run('unzip',['-Z1',archive],{maxBuffer:1024*1024});
const members=windows?JSON.parse(archiveInfo.stdout):archiveInfo.stdout.trim().split('\n');
const readArchive=async entry=>{
 check(members.filter(x=>x===entry).length===1,'missing or ambiguous archived member '+entry);
 const argv=windows?['-c','import sys,zipfile;z=zipfile.ZipFile(sys.argv[1]);i=z.getinfo(sys.argv[2]);assert i.file_size<=100*1024*1024;sys.stdout.buffer.write(z.read(i))',archive,entry]:['-p',archive,entry];
 return (await run(windows?python:'unzip',argv,{encoding:'buffer',maxBuffer:100*1024*1024})).stdout;
};
if(registered){
  check(registeredIntroRuntimeAllowed(build,cliSha256,desc,process.platform),'wrong pinned registered-scene runtime');
  const input=path.resolve(arg['--registered-scene-input']);
  final=registeredIntroSource({proofBytes:await fs.readFile(path.join(input,'proof.json')),stepsBytes:await fs.readFile(path.join(input,'steps.json')),archiveBytes:ab,glbBytes:raw,editableBytes:await readArchive('editable/manifest.json'),registrationBytes:await readArchive('registration/registration.json'),archivedGlbBytes:await readArchive('registration/model.glb')});
  registeredSource=final.source;
}else if(archivePrefix){
  // Only exact opt-in CI tuples; the published-course pin is unchanged.
  check(archivePrefixRuntimeAllowed(build,cliSha256,desc,process.platform),'wrong archive-prefix runtime');
  check(arg['--replay-report'],'archive prefix replay report required');
  const planBytes=await fs.readFile(path.resolve(arg['--archive-prefix-plan'])),replayBytes=await fs.readFile(path.resolve(arg['--replay-report'])),plan=JSON.parse(planBytes),replay=JSON.parse(replayBytes);
  check(plan.schema==='bams-native-archive-prefix-v1'&&plan.status==='passed'&&plan.sourceArchiveSha256===sha(ab)&&plan.sourceGLBSha256===sha(raw)&&plan.nativeReportSha256===sha(reportBytes)&&plan.replayReportSha256===sha(replayBytes),'archive prefix source proof mismatch');
  check(replay.finalByteExact&&replay.sourceGLBSha256===sha(raw)&&source.status==='passed'&&source.sourceGLBSha256===sha(raw)&&JSON.stringify(source.runtime)===JSON.stringify(build)&&plan.rows.length===source.rows.length&&source.rows.length===replay.rows.length&&replay.rows.at(-1).sha256===sha(raw),'archive prefix native/replay chain mismatch');
  const row=source.rows.at(-1);check(plan.rows.at(-1).checkpointSha256===sha(raw)&&plan.rows.at(-1).nativeCaptureSha256===row.nativeCaptureSha256,'archive prefix final row mismatch');
  final={camera:row.camera,inputSha256:row.inputSha256,geometry:{meshCount:row.meshCount,triangles:row.triangleCount}};
  prefixPlan={sha256:sha(planBytes),replaySha256:sha(replayBytes)};
}else{
  check(introRuntimeAllowed(build,cliSha256,false),'wrong native runtime');
  check(source.status==='passed'&&source.sourceOnly===true&&source.runtimeCommit===publishedIntroCommit&&source.sourceArchiveSha256===sha(ab)&&source.sourceGLBSha256===sha(raw)&&source.finalReferenceSha256===sha(raw),'source archive / GLB / native report not bound');
  final=source.frames.at(-1);
}
const entry=members.includes('registration/model.glb')?'registration/model.glb':'model.glb';
check((await readArchive(entry)).equals(raw),'ARCD final model bytes differ');
check((registered?['perspective','orthographic'].includes(final.camera?.projection):final.camera?.projection==='orthographic')&&final.inputSha256===sha(raw)&&final.geometry.meshCount>0&&final.geometry.triangles>0,'missing final native frame camera or verified geometry');
check([runtime,glb,archive,nativeReport,...(registered?[path.resolve(arg['--registered-scene-input'])]:[])].filter(Boolean).every(p=>{const r=path.relative(out,p);return path.isAbsolute(r)||r.startsWith('..'+path.sep)||r==='..'}),'output overlaps source');
const fps=24,frames=72,angleDegrees=15,width=640,height=540;
const orbitAxis=archivePrefix&&source.profile==='cardcase'?[0,0,-1]:[0,1,0];
await fs.mkdir(out,{recursive:false});await fs.mkdir(path.join(out,'raw'));await fs.mkdir(path.join(out,'native-data'));
const log=await fs.open(path.join(out,'service.log'),'w'),port=await new Promise((ok,err)=>{const s=net.createServer();s.on('error',err);s.listen(0,'127.0.0.1',()=>{const a=s.address().port;s.close(()=>ok(a));});});
const base='http://127.0.0.1:'+port,began=performance.now();
const env={...process.env,ARACHNE_DATA_DIR:path.join(out,'native-data'),ARACHNE_ALLOW_EXTERNAL_DATA:'1',ARACHNE_BROWSER:browserPath,NO_PROXY:'127.0.0.1,localhost',no_proxy:'127.0.0.1,localhost',ARACHNE_LINUX_BROWSER_FALLBACK:'chromium'};
const service=spawn(node,[path.join(c,'server.mjs'),'--port',String(port)],{env,stdio:['ignore',log.fd,log.fd]});
const report={schema:'bams-arachne-native-intro-capture-v1',status:'running',scope:'actual native final GLB viewport capture, camera only; intro separate from source teaching timeline',nativeRuntime:build,nativeCliSha256:cliSha256,sourceArchiveSha256:sha(ab),sourceGLBSha256:sha(raw),...(windows?{nativePackage:{archiveSha256:desc.archiveSha256,manifestSha256:desc.manifestSha256}}:{}),...(registered?{sourceKind:'registered-scene',...registeredSource}:{sourceNativeReportSha256:sha(reportBytes)}),fps,frames,seconds:frames/fps,width,height,angleDegrees,rows:[],...(archivePrefix?{archivePrefix:true,sourcePlanSha256:prefixPlan.sha256,sourceReplaySha256:prefixPlan.replaySha256}:{})};
const write=()=>fs.writeFile(path.join(out,'capture-report.json'),JSON.stringify(report,null,2)+'\n');
let browser;
try{
  await write();let ready=false;
  for(let i=0;i<150;i++){if(service.exitCode!==null)throw Error('Native service exited');try{if((await fetch(base+'/')).ok){ready=true;break;}}catch{}await new Promise(r=>setTimeout(r,200));}
  check(ready,'Native service startup timeout');
  const require=createRequire(path.join(c,'package.json')),{chromium}=require('playwright-core');
  const { launchRenderBrowser, hardwareRenderArgs }=await import(pathToFileURL(path.join(c,'render-browser.mjs')));
  if(typeof launchRenderBrowser==='function') browser=await launchRenderBrowser({executablePath:browserPath,args:['--disable-background-networking',...hardwareRenderArgs()]});
  else browser=await chromium.launch({headless:true,executablePath:browserPath,chromiumSandbox:true,args:['--disable-background-networking','--enable-gpu']});
  const page=await browser.newPage({viewport:{width,height},deviceScaleFactor:1,serviceWorkers:'block'});
  const html=await fs.readFile(path.join(c,'public/paint.html'),'utf8'),map=html.match(/<script type="importmap">.*?<\/script>/s)?.[0];check(map,'missing native importmap');
  await page.route('**/*',route=>{const u=new URL(route.request().url());if(u.origin!==base)return route.abort();if(u.pathname==='/native-hero')return route.fulfill({contentType:'text/html',body:map+'<style>html,body{margin:0;width:100%;height:100%;overflow:hidden}</style><body></body>'});if(u.pathname==='/final.glb')return route.fulfill({contentType:'model/gltf-binary',body:raw});return route.continue();});
  await page.exposeFunction('saveHeroFrame',async row=>{
    check(row.index===report.rows.length,'non-contiguous native camera captures');
    const pixels=Buffer.from(row.png.split(',')[1],'base64');check(pixels.toString('hex',0,8)==='89504e470d0a1a0a'&&pixels.readUInt32BE(16)===width&&pixels.readUInt32BE(20)===height&&pixels[25]===6,'expected native RGBA PNG');
    const file='raw/'+String(row.index).padStart(4,'0')+'.png',digest=sha(pixels);
    check(!report.rows.some(r=>r.sha256===digest),'duplicate native orbit capture');
    await fs.writeFile(path.join(out,file),pixels);delete row.png;report.rows.push({...row,file,sha256:digest});
    if(row.index%12===0){await write();console.log('native camera frame',row.index,'/',frames);}
  });
  await page.goto(base+'/native-hero');
  const result=await page.evaluate(async({camera:original,frames,angleDegrees,geometry,archivePrefix,registered,width,height,orbitAxis})=>{
      const [{createViewport},{createViewportModelLoader},T]=await Promise.all([import('/viewport3d.mjs'),import('/viewport-model-loader.mjs'),import('three')]);
      const loader=createViewportModelLoader({embeddedOnly:true}),g=await loader.parseAsync(await(await fetch('/final.glb')).arrayBuffer(),'');
      const host=document.createElement('div');host.style.cssText='position:fixed;inset:0';document.body.append(host);
      const messages=[],view=createViewport({host,previewOnly:true,localUI:true,onStatus(m,k){messages.push([m,k]);}});
      const vec=x=>new T.Vector3(...x),worldUp=new T.Vector3(...orbitAxis).normalize(),startAngle=-angleDegrees/2*Math.PI/180;
      const scene=g.scene;scene.updateMatrixWorld(true);
      const bounds=new T.Box3().setFromObject(scene),target=archivePrefix||registered?bounds.getCenter(new T.Vector3()):vec(original.target),offset=vec(original.eye).sub(vec(original.target));
      const z=(registered?offset.clone():vec(original.eye).sub(target)).normalize(),r=new T.Vector3().crossVectors(worldUp,z).normalize(),up=new T.Vector3().crossVectors(z,r);
      let orbitHeight=original.orthoHeight;
      if(archivePrefix||registered){
        const corners=[];for(const x of [bounds.min.x,bounds.max.x])for(const y of [bounds.min.y,bounds.max.y])for(const z of [bounds.min.z,bounds.max.z])corners.push(new T.Vector3(x,y,z).sub(target));
        let maxX=0,maxY=0;for(const yaw of [startAngle,0,-startAngle]){const rr=r.clone().applyAxisAngle(worldUp,yaw),uu=up.clone().applyAxisAngle(worldUp,yaw);for(const q of corners){maxX=Math.max(maxX,Math.abs(q.dot(rr)));maxY=Math.max(maxY,Math.abs(q.dot(uu)));}}
        orbitHeight=2*Math.max(maxY,maxX*height/width)/.77;
        if(!Number.isFinite(orbitHeight)||orbitHeight<=0)throw Error('invalid fitted hero camera');
        if(registered&&original.projection==='perspective'){
          // Preserve the registered FOV and orientation. Solve one constant
          // standoff from the full source AABB at EVERY actual orbit angle.
          const tangent=Math.tan(original.fov*Math.PI/360)*.77;
          let distance=offset.length();
          for(let i=0;i<frames;i++){
            const yaw=startAngle+angleDegrees*Math.PI/180*i/(frames-1);
            const rr=r.clone().applyAxisAngle(worldUp,yaw),uu=up.clone().applyAxisAngle(worldUp,yaw),zz=z.clone().applyAxisAngle(worldUp,yaw);
            for(const q of corners)distance=Math.max(distance,q.dot(zz)+Math.abs(q.dot(rr))/(tangent*width/height),q.dot(zz)+Math.abs(q.dot(uu))/tangent);
          }
          if(!Number.isFinite(distance)||distance<=0)throw Error('invalid perspective hero fit');
          offset.setLength(distance);
        }
      }
      function inventory(){
        let meshes=0,triangles=0;const geometryRows=[];scene.updateMatrixWorld(true);
        scene.traverse(o=>{if(!o.isMesh)return;meshes++;const p=o.geometry.attributes.position.array,i=o.geometry.index?.array;triangles+=(i?.length??p.length/3)/3;geometryRows.push({position:[...p],indices:i?[...i]:null,matrix:o.matrixWorld.toArray(),material:o.material?.uuid??null});});
        return {meshes,triangles,geometryRows};
      }
      async function signature(){
        const all=inventory(),b=new TextEncoder().encode(JSON.stringify(all.geometryRows)),sha=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',b)),x=>x.toString(16).padStart(2,'0')).join('');
        return{meshes:all.meshes,triangles:all.triangles,sha256:sha};
      }
      try{
        view.showPreviewModel(scene);if(host.dataset.state!=='ready')throw Error('Native preview not ready '+messages);
        view.setDisplay('material',false,false);view.setOverlays(false);
        view.setEnvironment({environment:'soft',environmentStrength:.65,lightStrength:1,ground:false,grid:false,background:'transparent',backgroundColor:'#E5E9DF',exposure:0});
        const before=await signature();
        if(before.meshes!==geometry.meshCount||before.triangles!==geometry.triangles)throw Error('archive geometry inventory differs from capture report '+JSON.stringify(before));
        for(let i=0;i<frames;i++){
          // Linear turn ensures each rendered frame conveys real camera motion.
          const fraction=i/(frames-1),radians=startAngle+angleDegrees*Math.PI/180*fraction;
          const eye=offset.clone().applyAxisAngle(worldUp,radians).add(target);
          const camera={...original,eye:eye.toArray(),target:target.toArray(),up:up.clone().applyAxisAngle(worldUp,radians).toArray(),orthoHeight:orbitHeight};
          view.applyCamera(camera);
          const png=view.capture(),actual=view.readCamera();
          if(actual.projection!==camera.projection||actual.eye.some((v,k)=>Math.abs(v-camera.eye[k])>1e-7)||actual.target.some((v,k)=>Math.abs(v-camera.target[k])>1e-7)||Math.abs(actual.fov-camera.fov)>1e-7||(camera.projection==='orthographic'&&Math.abs(actual.orthoHeight-camera.orthoHeight)>1e-7))throw Error('native camera differs from intended orbit');
          const actualOffset=vec(actual.eye).sub(target),a0=offset.clone();a0.addScaledVector(worldUp,-a0.dot(worldUp));actualOffset.addScaledVector(worldUp,-actualOffset.dot(worldUp));
          const degree=Math.atan2(worldUp.dot(new T.Vector3().crossVectors(a0,actualOffset)),a0.dot(actualOffset))*180/Math.PI;
          if(Math.abs(degree-radians*180/Math.PI)>1e-6)throw Error('camera yaw readback mismatch');
          await window.saveHeroFrame({index:i,angleDegrees:degree,camera:actual,png});
        }
        const after=await signature();
        if(JSON.stringify(before)!==JSON.stringify(after))throw Error('hero geometry changed during orbit');
        return {before,after,geometryUnchanged:true};
      }finally{view.dispose();host.remove();}
    },{camera:final.camera,frames,angleDegrees,geometry:final.geometry,archivePrefix,registered,width,height,orbitAxis});
  check(report.rows.length===frames&&Math.abs(report.rows.at(-1).angleDegrees-report.rows[0].angleDegrees-angleDegrees)<1e-6,'incomplete or wrong orbit angle');
  report.geometry=result;report.wallSeconds=(performance.now()-began)/1000;report.status='passed';await write();
  console.log(JSON.stringify({status:'passed',frames,angleDegrees,wallSeconds:report.wallSeconds,geometry:result.before}));
}catch(e){report.status='failed';report.error=String(e);await write();throw e;}finally{if(browser)await browser.close();service.kill();await log.close();}
