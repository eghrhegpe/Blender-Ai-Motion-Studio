import test from 'node:test';
import assert from 'node:assert/strict';
import {deriveCornerFeature} from '../workbench/arachne-course/corner_feature.mjs';

function glb(points,{translation=[0,0,0],groups,vertexGroups}={}){
 const indices=[];for(let i=1;i<points.length-1;i++)indices.push(0,i,i+1);
 const pos=Buffer.alloc(points.length*12),idx=Buffer.alloc(indices.length*4);
 points.flat().forEach((x,i)=>pos.writeFloatLE(x,i*4));indices.forEach((x,i)=>idx.writeUInt32LE(x,i*4));
 const data=Buffer.concat([pos,idx]);
 const json=Buffer.from(JSON.stringify({asset:{version:'2.0'},scene:0,scenes:[{nodes:[0]}],nodes:[{mesh:0,translation}],
  meshes:[{primitives:[{attributes:{POSITION:0},indices:1,extras:{arachneFaceGroups:groups??Array(indices.length/3).fill(0)}}]}],
  buffers:[{byteLength:data.length}],bufferViews:[{buffer:0,byteOffset:0,byteLength:pos.length},{buffer:0,byteOffset:pos.length,byteLength:idx.length}],
  accessors:[{bufferView:0,componentType:5126,count:points.length,type:'VEC3',extras:{arachneVertexGroups:vertexGroups??points.map((_,i)=>i)}},{bufferView:1,componentType:5125,count:indices.length,type:'SCALAR'}]}));
 const padded=Buffer.concat([json,Buffer.alloc((4-json.length%4)%4,32)]),header=Buffer.alloc(20),bh=Buffer.alloc(8);
 header.write('glTF');header.writeUInt32LE(2,4);header.writeUInt32LE(28+padded.length+data.length,8);header.writeUInt32LE(padded.length,12);header.writeUInt32LE(0x4e4f534a,16);bh.writeUInt32LE(data.length);bh.writeUInt32LE(0x004e4942,4);
 return Buffer.concat([header,padded,bh,data]);
}
const w=.012,beforePoints=[[0,0,0],[0,0,.12],[.18,0,.12],[.18,0,0]],afterPoints=[...Array.from({length:7},(_,i)=>[w-w*Math.sin(i*Math.PI/12),0,w-w*Math.cos(i*Math.PI/12)]),...beforePoints.slice(1)];
const op={type:'vertexBevel',node:0,primitive:0,vertices:[0],mm:12,segments:6,roundCorners:true},sel={node:0,primitive:0,triangles:[],vertices:[6,5,4,3,2,1,0]};
function proof(pre=beforePoints,post=afterPoints,operation=op,selection=sel,opt1={},opt2={}){
 return deriveCornerFeature(glb(pre,opt1),glb(post,opt2),operation,selection);
}
test('single native corner has six independently verified exterior arc edges and a world anchor',()=>{
 const p=proof();assert.equal(p.status,'verified');assert.equal(p.segmentCount,6);assert.equal(p.generatedWorld.length,7);assert.equal(p.arcWorldEdges.length,6);assert.deepEqual(p.sourceWorld,[0,0,0]);assert.equal(p.retainedVertices,3);assert.ok(p.maxRadiusErrorMm<.0001);
 const offset={translation:[.4,.2,-.1]};const shifted=proof(beforePoints,afterPoints,op,sel,offset,offset);
 assert.equal(shifted.status,'verified');assert.deepEqual(shifted.sourceWorld,offset.translation);assert.equal(shifted.afterSha256.length,64);
});
test('reject fake selection, multiple corners and segment count mismatch',()=>{
 for(const [operation,selection] of [[op,{...sel,vertices:[0,1,2,3,4,5,7]}],[{...op,vertices:[0,1]},sel],[{...op,segments:5},sel],[op,{...sel,node:1}],[{...op,mm:13},sel]]){
  assert.equal(proof(beforePoints,afterPoints,operation,selection).status,'unsupported');
 }
});
test('reject moved bystander, off-circle point, changed transform, and lossy groups',()=>{
 let moved=structuredClone(afterPoints);moved[7][2]+=.0001;assert.equal(proof(beforePoints,moved).status,'unsupported');
 let distorted=structuredClone(afterPoints);distorted[3][0]+=.0001;assert.equal(proof(beforePoints,distorted).status,'unsupported');
 assert.equal(proof(beforePoints,afterPoints,op,sel,{}, {translation:[.01,0,0]}).status,'unsupported');
 assert.equal(proof(beforePoints,afterPoints,op,sel,{}, {groups:[0,0]}).status,'unsupported');
 const vertexGroups=afterPoints.map((_,i)=>i);vertexGroups[1]=vertexGroups[0];
 assert.equal(proof(beforePoints,afterPoints,op,sel,{}, {vertexGroups}).status,'unsupported');
});
