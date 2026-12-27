import test from 'node:test';
import assert from 'node:assert/strict';
import {anchorProbeShots} from '../scripts/arachne_anchor_probe.mjs';
const plan={sourceGroup:{kind:'verified-native-chapter-span'},frames:[
 {frame:0,sourceStep:20,representative:true,mode:'focus'},
 {frame:1,sourceStep:20,representative:true,mode:'focus'},
 {frame:2,sourceStep:20,representative:true,mode:'visibility-close'},
 {frame:3,sourceStep:21,representative:false,mode:'growth'},
 {frame:4,sourceStep:22,representative:true,mode:'focus'}
]};
test('samples original wide representative frame identities without retiming',()=>{
 assert.deepEqual(anchorProbeShots(plan,'20,22'),[plan.frames[1],plan.frames[4]]);
});
test('reject missing, unordered, duplicate, non-representative and out-of-scope steps',()=>{
 for(const bad of ['','22,20','20,20','21','19','20,23','20;22','0','1e2',Array.from({length:33},(_,i)=>i+1).join(',')])
  assert.throws(()=>anchorProbeShots(plan,bad));
 assert.throws(()=>anchorProbeShots({...plan,sourceGroup:{}},'20'));
});
