import test from 'node:test';
import assert from 'node:assert/strict';
import {introRuntimeAllowed} from '../scripts/arachne_native_intro_runtime.mjs';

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
