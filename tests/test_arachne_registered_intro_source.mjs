import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {registeredIntroSource} from '../scripts/arachne_registered_intro_source.mjs';
const sha=b=>createHash('sha256').update(b).digest('hex');
const json=x=>Buffer.from(JSON.stringify(x));
const actual=process.env.BAMS_REGISTERED_INTRO_INPUT;
const archive=process.env.BAMS_REGISTERED_INTRO_ARCHIVE;
test('registered scene source validates literal archive GLB and camera, never transaction evidence',
 {skip:!(actual&&archive)},()=>{
 const get=n=>fs.readFileSync(path.join(actual,n));
 const extract=n=>execFileSync('unzip',['-p',archive,n],{maxBuffer:100*1024*1024});
 const source={proofBytes:get('proof.json'),stepsBytes:get('steps.json'),archiveBytes:fs.readFileSync(archive),
  glbBytes:get('model.glb'),editableBytes:extract('editable/manifest.json'),registrationBytes:extract('registration/registration.json'),archivedGlbBytes:extract('registration/model.glb')};
 const got=registeredIntroSource(source);
 assert.deepEqual(got.geometry,{meshCount:1195,triangles:188398});
 assert.equal(got.camera.projection,'perspective');
 assert.equal(got.source.registeredScene,'n20');
 // Source/replay-only claims must not be fabricated.
 assert(!('sourceNativeReportSha256' in got.source));
 assert.throws(()=>registeredIntroSource({...source,archivedGlbBytes:Buffer.from('wrong')}),/archive members/);
 const changed=mutate=>{const spec=JSON.parse(source.stepsBytes);mutate(spec);const stepsBytes=json(spec),proof=JSON.parse(source.proofBytes);proof.stepsSha256=sha(stepsBytes);return {...source,stepsBytes,proofBytes:json(proof)}};
 assert.throws(()=>registeredIntroSource(changed(x=>x.renderCamera.fov+=1)),/camera\/registration/);
 assert.throws(()=>registeredIntroSource(changed(x=>x.steps[0].node=x.steps[1].node)),/unique node inventory/);
 assert.throws(()=>registeredIntroSource(changed(x=>x.steps[0].teaching.geometry.triangles+=1)),/triangle count mismatch/);
});

test('small registration contract rejects bad source flags, bytes and camera with no browser',()=>{
 const camera={projection:'perspective',eye:[3,4,5],target:[0,0,0],up:[0,1,0],fov:40,orthoHeight:1};
 const body=json({nodes:[{mesh:0,name:'part'}],meshes:[{primitives:[{indices:0}]}],accessors:[{count:3}]});
 const pad=Buffer.alloc((4-body.length%4)%4,32),gb=Buffer.concat([Buffer.alloc(20),body,pad]);
 gb.writeUInt32LE(0x46546c67,0);gb.writeUInt32LE(2,4);gb.writeUInt32LE(gb.length,8);gb.writeUInt32LE(body.length+pad.length,12);gb.writeUInt32LE(0x4e4f534a,16);
 const ab=Buffer.from('fixture archive bytes'),rb=json({cameras:{}}),eb=json({geometry:{modelSha256:sha(gb)},paint:{renderCamera:camera}});
 const spec={scene:'fixture',sourceArchive:{sha256:sha(ab)},registration:JSON.parse(rb),renderCamera:camera,steps:[{node:0,name:'part',teaching:{geometry:{mesh:0,triangles:1}}}],chapters:[{index:0,partCount:0},{index:1,partCount:1}]};
 const sb=json(spec);
 const proof={schema:'arachne-full-derived-v1',scene:'fixture',allOriginalNodeMappingsVerified:true,allNonDerivedNumericPBRVerified:true,snapshotFallback:false,individualHistoricalFramesAvailable:false,parts:1,chapters:1,stepsSha256:sha(sb),glbSha256:sha(gb),catalogInputs:{'scene.arcd':{sha256:sha(ab)}},nativeRenderMetadata:{editableManifestSha256:sha(eb),registrationSha256:sha(rb)}};
 const source={proofBytes:json(proof),stepsBytes:sb,archiveBytes:ab,glbBytes:gb,editableBytes:eb,registrationBytes:rb,archivedGlbBytes:gb};
 assert.deepEqual(registeredIntroSource(source).geometry,{meshCount:1,triangles:1});
 assert.throws(()=>registeredIntroSource({...source,proofBytes:json({...proof,individualHistoricalFramesAvailable:true})}),/unverified registered scene source/);
 assert.throws(()=>registeredIntroSource({...source,archiveBytes:Buffer.from('wrong')}),/source hash mismatch/);
 assert.throws(()=>registeredIntroSource({...source,editableBytes:json({geometry:{modelSha256:sha(gb)},paint:{renderCamera:{...camera,fov:65}}})}),/archive members mismatch/);
});

test('registered tutorial fallback is bound to each verified source snapshot', {skip:!process.env.BAMS_N19_INTRO_INPUT},()=>{
 const root=process.env.BAMS_N19_INTRO_INPUT,arc=process.env.BAMS_N19_INTRO_ARCHIVE;
 const get=n=>fs.readFileSync(path.join(root,n));
 const extract=n=>execFileSync('unzip',['-p',arc,n],{maxBuffer:100*1024*1024});
 const source={proofBytes:get('proof.json'),stepsBytes:get('steps.json'),archiveBytes:fs.readFileSync(arc),
  glbBytes:get('model.glb'),editableBytes:extract('editable/manifest.json'),registrationBytes:extract('registration/registration.json'),archivedGlbBytes:extract('registration/model.glb')};
 const valid=registeredIntroSource(source);
 assert.equal(valid.source.registeredScene,'n19');
 assert.equal(valid.source.registeredSnapshotFallback,true);
 assert.equal(valid.source.registeredParts,829);
 for(const mutate of [p=>p.sourceSnapshotsVerified--,p=>delete p.catalogInputs['tutorial.zip']]){
  const p=JSON.parse(source.proofBytes);mutate(p);
  assert.throws(()=>registeredIntroSource({...source,proofBytes:json(p)}),/unverified registered scene source/);
 }
 const spec=JSON.parse(source.stepsBytes);spec.chapters[1].sourceSnapshotSha256='bad';
 const sb=json(spec),proof=JSON.parse(source.proofBytes);proof.stepsSha256=sha(sb);
 assert.throws(()=>registeredIntroSource({...source,stepsBytes:sb,proofBytes:json(proof)}),/unverified registered scene source/);
});
