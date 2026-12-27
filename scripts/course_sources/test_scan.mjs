import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {mkdtempSync, rmSync, writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';

const root = mkdtempSync(join(tmpdir(), 'bams-scan-'));
const here = fileURLToPath(new URL('.', import.meta.url));
try {
  const code = [
    'throw Error("do not run"); // width / Math.cos(pitch)',
    'q.setFromAxisAngle(ax,-3*Math.PI*((clock-7)/24));',
    'const a = Math.abs(p[1]-ridge.z)/Math.cos(pitch), b = 3.75/Math.cos(ang);',
    'for (let j=0;j<7;++j) {const angle=j/7*TAU; draw(angle)}',
    'q.setFromAxisAngle(ax,n*Math.PI*((clock-start)/clock));',
    'q.setFromAxisAngle(ax,-3*Math.PI*((clock-7)/0));',
    'width * Math.cos(pitch); width / Math.sin(pitch); width / Math.cos(Math.PI/2);',
    'width / Math.cos(1.5707963267948966); f() / Math.cos(pitch);',
    'for (let j=0;j<7;++j) {const angle=j/8*TAU;}',
    'for (let j=0;j<=7;++j) {const angle=j/7*TAU;}',
    'for (let j=0;j<7;++j) {const angle=j/7*TAU+q();}',
  ];
  const wheel = 'for(let i=0;i<6;i++){const a=i/6*TAU;for(let r=1;r<3;r+=0.1) ' +
    'for(let z=0;z<1;z+=S) m.set(Math.floor(Math.cos(a)*r/S),Math.floor(Math.sin(a)*r/S),Math.floor(z/S),c);} m.cylZ(0,0,0.2,-1,1,c);';
  const fixed = 'for(let k=0;k<5;k++){const a=k/5*TAU,x=Math.cos(a)*2,y=Math.sin(a)*2;}';
  code.push(fixed, fixed.replace('sin(a)*2','sin(a)*3'), wheel,
    wheel.replace('cylZ(0','cylZ(1'), wheel.replace('sin(a)*r/S','sin(a)*r/D'));
  for (const angle of ['TAU*(k/5)', 'TAU*k/5', 'k*TAU/5', 'TAU*k/6', 'TAU/5/k', 'TAU*j/5'])
    code.push(fixed.replace('k/5*TAU', angle).replace('Math.cos(a)*2', '2*Math.cos(a)'));
  writeFileSync(join(root, 'example.js'), code.join('\n'));
  const rows = JSON.parse(execFileSync(process.execPath,
    [join(here, 'scan.mjs'), process.argv[2] || here, root], {input: '["example.js"]'}));
  assert.deepEqual(rows.slice(0,4).map(r => r.kind), ['angular', 'projection', 'projection', 'spacing']);
  assert.equal(rows.length, 12);
  assert.deepEqual(rows.slice(9).map(r => r.start.line), [code.length-5, code.length-4, code.length-3]);
  for (const row of rows.slice(9)) assert.deepEqual(row.parameters, rows[4].parameters);
  const layouts = rows.slice(4, 9).map(row => row.parameters.layout);
  assert.deepEqual(layouts.map(l => l?.mode), ['fixed', undefined, 'radial', 'radial', undefined]);
  assert.equal(layouts[2].shaftRadius, 0.2);
  assert.equal(layouts[3].shaftRadius, null);
  assert.equal(rows[0].parameters.halfTurns, -3);
  assert.equal(rows[3].parameters.stepDegrees, 360 / 7);
  assert.notEqual(rows[1].start.column, rows[2].start.column);
  assert.match(rows[4].excerpt, /Math\.sin\(a\)\*2$/);
  for (const {start, end, excerpt} of rows)
    assert.equal(excerpt, code[start.line - 1].slice(start.column, end.column));
} finally {
  rmSync(root, {recursive: true, force: true});
}
