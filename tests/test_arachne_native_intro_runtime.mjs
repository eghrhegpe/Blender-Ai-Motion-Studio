import test from 'node:test';
import assert from 'node:assert/strict';
import {introRuntimeAllowed,registeredIntroRuntimeAllowed,archivePrefixRuntimeAllowed} from '../scripts/arachne_native_intro_runtime.mjs';

const pins=[
 {commit:'9b5084f59ce06e45e129710192a976996c4f2f61',cli:'bb0eb8c4604c41898e68c60eead2d24fc43152a7bb79542beb6dcade09c58852',archive:false},
 {commit:'fefa56c33d593cef0d112ed7af4baac38e156b97',cli:'4efec3282f57abc967b613489c4b1a29265c3161030920e7fa0f262362e71d61',archive:true},
 {commit:'33470d940a1320e71ec06b82cf1d9b911e504a4d',cli:'12145fec7310932343bb18101501071d2fd2ee3d21b5321cbd77c932eb7b68cf',archive:true},
];
const build=sourceCommit=>({version:'0.4.0',sourceCommit,sourceDirty:false});
test('only paired runtime commits and CLI digests pass their assigned mode',()=>{
 for(const pin of pins){
  assert.equal(introRuntimeAllowed(build(pin.commit),pin.cli,pin.archive),true);
  assert.equal(introRuntimeAllowed(build(pin.commit),pin.cli,!pin.archive),false);
  assert.equal(introRuntimeAllowed(build(pin.commit),pin.cli,undefined),false);
  for(const other of pins){
   if(other===pin)continue;
   for(const mode of [true,false])assert.equal(introRuntimeAllowed(build(pin.commit),other.cli,mode),false);
  }
 }
});
test('wrong build version, dirty/missing source claims and unknown digests are rejected',()=>{
 for(const pin of pins){
  const data=build(pin.commit);
  for(const bad of [{...data,version:'0.4.1'},{...data,sourceCommit:'a'.repeat(40)},{...data,sourceDirty:true},{...data,sourceDirty:null},{...data,sourceDirty:undefined},null])assert.equal(introRuntimeAllowed(bad,pin.cli,pin.archive),false);
  for(const bad of ['a'.repeat(64),'',undefined,pin.cli.toUpperCase()])assert.equal(introRuntimeAllowed(data,bad,pin.archive),false);
 }
});

test('official Windows registered scene accepts only exact installed package and measured CLI',()=>{
 const b={...build(pins[0].commit),platform:'win32-x64'};
 const cli='9005106c7e91d6506f4c9f87a3594907fca5bb7971872ec8ad10e15b60963b4f';
 const d={version:'0.4.0',platform:'windows-x64',sourceCommit:b.sourceCommit,
  archiveSha256:'a9ff0df6effb02dc69975e332644b166ce869364c379c1bd087f1a75eff395a2',
  manifestSha256:'dec295dd2e670ed8a66b25d4c3c794be03949f6a932b4ab809494a0d75c03106'};
 assert.equal(registeredIntroRuntimeAllowed(b,cli,d,'win32'),true);
 assert.equal(archivePrefixRuntimeAllowed(b,cli,d,'win32'),true);
 assert.equal(archivePrefixRuntimeAllowed(b,cli,d,'linux'),false);
 assert.equal(introRuntimeAllowed(b,cli,true),false);
 assert.equal(introRuntimeAllowed(b,cli,false),false);
 for(const key of Object.keys(d)){assert.equal(registeredIntroRuntimeAllowed(b,cli,{...d,[key]:'wrong'},'win32'),false);assert.equal(archivePrefixRuntimeAllowed(b,cli,{...d,[key]:'wrong'},'win32'),false);}
 for(const bad of [null,{...b,platform:'linux-x64'},{...b,sourceDirty:true},{...b,sourceCommit:pins[2].commit}])assert.equal(registeredIntroRuntimeAllowed(bad,cli,d,'win32'),false);
 assert.equal(registeredIntroRuntimeAllowed(b,pins[0].cli,d,'win32'),false);
 assert.equal(registeredIntroRuntimeAllowed(b,cli,null,'win32'),false);
 assert.equal(archivePrefixRuntimeAllowed(b,cli,null,'win32'),false);
 assert.equal(archivePrefixRuntimeAllowed(b,pins[0].cli,d,'win32'),false);
 for(const p of pins){assert.equal(registeredIntroRuntimeAllowed(build(p.commit),p.cli,null,'linux'),p.archive);assert.equal(archivePrefixRuntimeAllowed(build(p.commit),p.cli,null,'linux'),p.archive);}
});
