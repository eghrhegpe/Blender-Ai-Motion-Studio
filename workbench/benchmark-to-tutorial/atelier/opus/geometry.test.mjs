import test from 'node:test';
import assert from 'node:assert/strict';
import {auditor} from './geometry.mjs';

test('exact position comparisons separate reversed winding and zero area',()=>{
  const run=auditor();
  const p=[0,0,0, 1,0,0, 0,1,0, 0,0,0, 0,1,.000001];
  const indices=[0,1,2, 1,2,3, 2,1,3, 0,3,2, 0,1,4];
  assert.equal(run(p,indices,0,3,0).checked,1);
  const next=run(p,indices,3,15,1);
  assert.equal(next.repeated,2);
  assert.equal(next.opposite,1);
  assert.equal(next.degenerate,1);
  assert.equal(next.samples[0].first.stage,0);
  assert.equal(auditor()(p,indices,3,6,0).repeated,0);
});

test('reject invalid index buffers',()=>{
  assert.throws(()=>auditor()([],null,0,2,0));
  assert.throws(()=>auditor()([0,0,0],[0,0,1],0,3,0));
});
