// test-suite: unit
import assert from 'node:assert/strict';
import {selectCostFrames,selectScaleFrames,measureNativeCapture} from './capture-cost.mjs';
const frames=Array.from({length:30},(_,i)=>({frame:i,sourceStep:i,representative:i%2===0,mode:i%2===0?'focus':'growth'}));
assert.deepEqual(selectCostFrames(frames),[0,1,4,9,10,16,19,22,28,29].sort((a,b)=>a-b)); 
assert.deepEqual(selectScaleFrames(frames),[0,1,28,29]);
assert.throws(()=>selectCostFrames(frames.slice(0,4)),/8–10/);
const canvas={toDataURL(){return 'data:image/png;base64,original'}};
const original=canvas.toDataURL,view={capture:()=>canvas.toDataURL('image/png')};
const gl={drawingBufferWidth:1280,drawingBufferHeight:720};
let r=measureNativeCapture(view,canvas,gl,'A',1280,720);
assert.equal(r.data,'data:image/png;base64,original');
assert.equal(r.metrics.finishMs,null);assert.equal(r.hookCount,1);
assert.equal(canvas.toDataURL,original);
assert.throws(()=>measureNativeCapture({capture(){throw Error('failure')}},canvas,gl,'A',1280,720),/failure/);
assert.equal(canvas.toDataURL,original);
assert.throws(()=>measureNativeCapture({capture(){return 'data:image/png;base64,original'}},canvas,gl,'A',1280,720),/did not return/);
assert.equal(canvas.toDataURL,original);
console.log('capture cost selection and hook restoration passed');
