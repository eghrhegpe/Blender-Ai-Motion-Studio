import test from 'node:test';
import assert from 'node:assert/strict';
import {verifyGuiEvidence,isTrustedGuiVerification} from '../scripts/arachne_gui_evidence.mjs';
import {compactHud} from '../scripts/arachne_hud.mjs';
import {fixture,pack} from './gui_fixture.mjs';

// Synthetic contract controls, not real GUI or video evidence.
const a=fixture();
const run1=pack(a.receipt,a.context,a.image);
const second=structuredClone(a.receipt);
second.sessionNonce='schema-fixture-SECOND-SESSION';
second.steps[0].before.nonce=second.sessionNonce;
second.steps[0].after.nonce=second.sessionNonce;
const run2=pack(second,{...a.context,sessionNonce:second.sessionNonce},a.image);
const proof1=verifyGuiEvidence(run1),proof2=verifyGuiEvidence(run2);
assert.ok(proof1&&proof2,'both independent fixtures are valid');
test('complete exact host context accepts only its genuinely validated run',()=>{
  assert.ok(isTrustedGuiVerification(proof1,run1.expected));
  assert.ok(isTrustedGuiVerification(proof2,run2.expected));
  // Same build/case/operation; distinct session and receipt digests.
  assert.notEqual(run1.expected.sessionNonce,run2.expected.sessionNonce);
  assert.notEqual(run1.expected.receiptSha256,run2.expected.receiptSha256);
  assert.equal(isTrustedGuiVerification(proof1,run2.expected),false);
  assert.equal(isTrustedGuiVerification(proof2,run1.expected),false);
  const old={kind:'operation',op:{title:'均匀缩放',keys:[]}};
  const hud=compactHud(old,{trustedVerification:proof1,verificationContext:run2.expected});
  assert.equal(hud.evidence.level,'unknown');
  assert.deepEqual(hud.frame.op.keys,[]);
});
test('individual trusted context anchors cannot be omitted or substituted',()=>{
  for(const k of ['sessionNonce','receiptSha256','beforeSha256','afterSha256','sourceSha256']){
    const absent={...run1.expected};delete absent[k];
    assert.equal(isTrustedGuiVerification(proof1,absent),false,'missing '+k);
    const altered={...run1.expected,[k]:k==='sourceSha256'?{...run1.expected.sourceSha256,'observer.py':'a'.repeat(64)}:k==='sessionNonce'?'schema-fixture-ANOTHER-SESSION':'a'.repeat(64)};
    assert.equal(isTrustedGuiVerification(proof1,altered),false,'substituted '+k);
  }
  // A copied but identical context remains valid; ordering is immaterial.
  const same=structuredClone(run1.expected);
  same.sourceSha256=Object.fromEntries(Object.entries(same.sourceSha256).reverse());
  assert.ok(isTrustedGuiVerification(proof1,same));
});
test('mutable caller context cannot mutate the immutable trust anchor',()=>{
  const setup=fixture(),input=pack(setup.receipt,setup.context,setup.image);
  const saved=structuredClone(input.expected),proof=verifyGuiEvidence(input);
  assert.ok(proof);
  input.expected.sourceSha256['observer.py']='a'.repeat(64);
  input.expected.sessionNonce='schema-fixture-OTHER-AUTHORIZED-SESSION';
  input.expected.receiptSha256='b'.repeat(64);
  assert.equal(isTrustedGuiVerification(proof,input.expected),false);
  assert.ok(isTrustedGuiVerification(proof,saved));
});
