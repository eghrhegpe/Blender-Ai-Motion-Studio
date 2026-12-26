// Cross-check the side walls using the same planner as modeling-knowledge/probe_bridge.mjs.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';

const {planMeshFaces} = await import(pathToFileURL(resolve(process.argv[2], 'public/uv-selection-geometry.mjs')));
const {vertices_mm, faces: [base, top, ...walls]} = JSON.parse(readFileSync(new URL('./trace.json', import.meta.url)));
const faces = [base, top].map(loop => loop.map(id => {
  const [x,y,z] = vertices_mm[id];
  return [id, [x/1000,z/1000,-y/1000], [0,0]];
}));
const picked = faces.flatMap(f => f.flatMap(([id],i) => [id,f[(i+1)%4][0]]));
const plan = planMeshFaces({mode:'bridgeEdges', picked, selected:[], faces, segments:1, bridgeUV:true, nextVertex:8});
function canonical(f) {
  const i = f.indexOf(Math.min(...f));
  return f.slice(i).concat(f.slice(0,i)).join(',');
}
assert.deepEqual(plan.faces.map(canonical).sort(), walls.map(canonical).sort());
console.log('Arachne bridgeEdges: 4 oriented walls match Blender');
