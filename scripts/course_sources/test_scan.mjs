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
  writeFileSync(join(root, 'example.js'), code.join('\n'));
  const rows = JSON.parse(execFileSync(process.execPath,
    [join(here, 'scan.mjs'), process.argv[2] || here, root], {input: '["example.js"]'}));
  assert.deepEqual(rows.map(r => r.kind), ['angular', 'projection', 'projection', 'spacing']);
  assert.equal(rows[0].parameters.halfTurns, -3);
  assert.equal(rows[3].parameters.stepDegrees, 360 / 7);
  assert.notEqual(rows[1].start.column, rows[2].start.column);
  for (const {start, end, excerpt} of rows)
    assert.equal(excerpt, code[start.line - 1].slice(start.column, end.column));
} finally {
  rmSync(root, {recursive: true, force: true});
}
