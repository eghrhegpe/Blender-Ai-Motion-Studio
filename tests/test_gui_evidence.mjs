import test from 'node:test';
import assert from 'node:assert/strict';
import {verifyGuiEvidence,isTrustedGuiVerification} from '../scripts/arachne_gui_evidence.mjs';
import {fixture,pack,bytes} from './gui_fixture.mjs';
const {receipt,context,image}=fixture();
const good=pack(receipt,context,image);
test('synthetic contract control ONLY, not a real GUI proof',()=>{
 const result=verifyGuiEvidence(good);assert.ok(result);
 assert.ok(isTrustedGuiVerification(result,good.expected));assert.deepEqual(result.keys,['S','0.25','Enter']);
 assert.ok(!isTrustedGuiVerification(JSON.parse(JSON.stringify(result)),good.expected));
 assert.ok(!isTrustedGuiVerification(result,{...good.expected,software:'Arachne'}));
 for(const k of ['blenderVersion','buildHash','case','step','operation'])assert.ok(!isTrustedGuiVerification(result,{...good.expected,[k]:'wrong'}));
});
test('format correct fake digest, missing raw and tampered bytes rejected',()=>{
 assert.equal(verifyGuiEvidence({...good,expected:{...good.expected,receiptSha256:'a'.repeat(64)}}),null);
 assert.equal(verifyGuiEvidence({...good,evidenceFiles:{...good.evidenceFiles,'after.png':Buffer.from('fake')}}),null);
 assert.equal(verifyGuiEvidence({...good,evidenceFiles:{...good.evidenceFiles,'after.json':bytes({fake:true})}}),null);
 assert.equal(verifyGuiEvidence({...good,evidenceFiles:{}}),null);
});
test('self rehashed wrong receipt content fails independent checks',()=>{
 for(const mutate of [
 r=>r.blenderVersion='wrong',r=>r.sessionNonce='not-authorized',
 r=>r.sourceSha256['observer.py']='a'.repeat(64),r=>r.steps[0].command='S 0.50',
 r=>r.steps[0].id=2,r=>r.steps[0].inputEvents[1].argv=['xdotool','type','--delay','70','0.50'],
 r=>r.steps[0].inputEvents[1].completedNs=200,
 r=>r.steps[0].after.objects[0].worldVertices[0][0]=.123,
 r=>r.steps[0].after.objects[0].faces[0]=[0,2,3,1],
 r=>r.steps[0].after.objects[0].selectedFaces=[1,2],
 r=>r.steps[0].after.background=true,
 r=>r.steps[0].expected.objects[0].matrix[1][1]=.5,
 r=>r.steps[0].images.after.sha256='a'.repeat(64),
 ]){
  const copy=structuredClone(receipt);mutate(copy);
  assert.equal(verifyGuiEvidence(pack(copy,context,image)),null,mutate.toString());
 }
});
