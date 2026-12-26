// Registered scene source contract, not a transaction or prefix replay report.
import {createHash} from 'node:crypto';
const sha=b=>createHash('sha256').update(b).digest('hex');
const check=(v,e)=>{if(!v)throw Error(e)};
const digest=v=>typeof v==='string'&&/^[0-9a-f]{64}$/.test(v);
const integer=n=>Number.isInteger(n)&&n>0;
const vector=v=>Array.isArray(v)&&v.length===3&&v.every(Number.isFinite);
export function registeredIntroSource({proofBytes,stepsBytes,archiveBytes,glbBytes,editableBytes,registrationBytes,archivedGlbBytes}){
 const proof=JSON.parse(proofBytes),spec=JSON.parse(stepsBytes),editable=JSON.parse(editableBytes);
 const archiveSha=sha(archiveBytes),glbSha=sha(glbBytes);
 // The N19 source archive lacks some *historical checkpoint JSONs*; the
 // derivation verifies the bound tutorial ZIP fallback against every receipt
 // and cumulative payload. This is not a fallback final GLB or camera.
 const verifiedTutorialFallback=proof.snapshotFallback===true&&
   proof.sourceSnapshotsVerified===proof.chapters+1&&digest(proof.catalogInputs?.['tutorial.zip']?.sha256)&&
   Array.isArray(spec.chapters)&&spec.chapters.length===proof.sourceSnapshotsVerified&&
   spec.chapters.some(c=>c.sourceSnapshot?.startsWith('tutorial.zip:'))&&
   spec.chapters.every(c=>/^(source|tutorial)\.zip:/.test(c.sourceSnapshot)&&digest(c.sourceSnapshotSha256));
 check(proof.schema==='arachne-full-derived-v1'&&spec.scene===proof.scene&&proof.allOriginalNodeMappingsVerified===true&&proof.allNonDerivedNumericPBRVerified===true&&(proof.snapshotFallback===false||verifiedTutorialFallback)&&proof.individualHistoricalFramesAvailable===false,'unverified registered scene source');
 check(proof.stepsSha256===sha(stepsBytes)&&proof.glbSha256===glbSha&&proof.catalogInputs?.['scene.arcd']?.sha256===archiveSha&&spec.sourceArchive?.sha256===archiveSha,'registered scene source hash mismatch');
 check(archivedGlbBytes.equals(glbBytes)&&proof.nativeRenderMetadata?.editableManifestSha256===sha(editableBytes)&&proof.nativeRenderMetadata?.registrationSha256===sha(registrationBytes)&&editable.geometry?.modelSha256===glbSha,'registered scene archive members mismatch');
 check(JSON.stringify(spec.registration)===JSON.stringify(JSON.parse(registrationBytes))&&JSON.stringify(spec.renderCamera)===JSON.stringify(editable.paint?.renderCamera),'registered scene camera/registration mismatch');
 const camera=editable.paint.renderCamera;
 check(['orthographic','perspective'].includes(camera?.projection)&&vector(camera.eye)&&vector(camera.target)&&vector(camera.up)&&Math.hypot(...camera.eye.map((v,i)=>v-camera.target[i]))>1e-6&&Number.isFinite(camera.fov)&&camera.fov>5&&camera.fov<120&&Number.isFinite(camera.orthoHeight)&&camera.orthoHeight>0,'invalid registered scene camera');
 check(glbBytes.readUInt32LE(0)===0x46546c67&&glbBytes.readUInt32LE(4)===2&&glbBytes.readUInt32LE(8)===glbBytes.length&&glbBytes.readUInt32LE(16)===0x4e4f534a,'invalid binary GLB');
 const scene=JSON.parse(glbBytes.subarray(20,20+glbBytes.readUInt32LE(12)));
 const nodes=scene.nodes,meshes=scene.meshes,accessors=scene.accessors,steps=spec.steps;
 check(Array.isArray(steps)&&steps.length===proof.parts&&integer(proof.parts)&&Array.isArray(spec.chapters)&&spec.chapters[0]?.index===0&&spec.chapters[0]?.partCount===0&&spec.chapters.length===proof.chapters+1,'registered scene inventory mismatch');
 check(Array.isArray(nodes)&&Array.isArray(meshes)&&Array.isArray(accessors)&&new Set(steps.map(s=>s.node)).size===steps.length&&new Set(steps.map(s=>s.name)).size===steps.length,'invalid unique node inventory');
 const drawable=nodes.filter(n=>Number.isInteger(n.mesh));
 check(drawable.length===steps.length,'unmapped drawable GLB nodes');
 let triangleCount=0,primitiveCount=0;
 for(const step of steps){
  const node=nodes[step.node],mesh=meshes[node?.mesh];
  check(node?.name===step.name&&mesh&&node.mesh===step.teaching?.geometry?.mesh&&Array.isArray(mesh.primitives)&&mesh.primitives.length>0,'registered node mapping mismatch');
  let triangles=0;
  for(const p of mesh.primitives){
   const count=accessors[p.indices??p.attributes?.POSITION]?.count;
   check((p.mode??4)===4&&integer(count)&&count%3===0,'registered primitive is not triangles');
   triangles+=count/3;primitiveCount++;
  }
  check(triangles===step.teaching?.geometry?.triangles,'registered primitive triangle count mismatch');
  triangleCount+=triangles;
 }
 check(integer(primitiveCount)&&integer(triangleCount),'empty registered scene');
 return {camera,inputSha256:glbSha,geometry:{meshCount:primitiveCount,triangles:triangleCount},
  source:{sourceDerivedProofSha256:sha(proofBytes),sourceStepsSha256:sha(stepsBytes),sourceEditableManifestSha256:sha(editableBytes),sourceRegistrationSha256:sha(registrationBytes),registeredScene:proof.scene,registeredParts:steps.length,registeredChapters:proof.chapters,registeredSnapshotFallback:verifiedTutorialFallback,sourceCamera:camera}};
}
