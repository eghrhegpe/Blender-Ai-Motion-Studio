import test from 'node:test';
import assert from 'node:assert/strict';
import {sampleGap} from './audit.mjs';

const model={vs:.125,i(v){return Math.round(v/this.vs);}};

test('a missed vertical cylinder needs a radius strictly beyond a cell centre',()=>{
  const gap=sampleGap(model,'cyl',[0,0,.07,0,2,1]);
  assert.equal(gap.args[2],.09);
  assert.ok(gap.args[2]>gap.distance);
  assert.equal(sampleGap(model,'cyl',gap.args),undefined);
  assert.equal(sampleGap(model,'cyl',[.0625,.0625,.07,0,2,1]),undefined);
});

test('a box keeps its centre and length while collapsed axes gain cells',()=>{
  const input=[-.6,-.06,-.06,.6,.06,.06,1];
  const {axes,args}=sampleGap(model,'box',input);
  assert.deepEqual(axes,['Y','Z']);
  assert.equal(args[0],input[0]);
  assert.equal(args[3],input[3]);
  assert.equal(args[1]+args[4],0);
  assert.equal(sampleGap(model,'box',args),undefined);
});

test('do not propose widening a clearing operation or a procedural mask',()=>{
  for(const color of [0,()=>null]){
    assert.equal(sampleGap(model,'box',[-.6,-.06,-.06,.6,.06,.06,color]),undefined);
    assert.equal(sampleGap(model,'cyl',[0,0,.07,0,2,color]),undefined);
  }
});
