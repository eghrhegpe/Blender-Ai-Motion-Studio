// Dump the face topology Arachne itself resolves, so Blender can rebuild the
// same polygons instead of re-deriving them from face groups with a different
// welding rule.
//
//   node workbench/kitchen-assembly/arachne_body_faces.mjs <arachne-root> <glb> <node> <out.json>
import fs from 'node:fs';
import path from 'node:path';
import {pathToFileURL} from 'node:url';

const [root, glbPath, nodeArg, outPath] = process.argv.slice(2);
const src = path.join(path.resolve(root), 'workbench', 'console');
const {unpack, loadPart, boundary} = await import(pathToFileURL(path.join(src, 'mesh-glb.mjs')));

const file = unpack(fs.readFileSync(glbPath));
const node = Number(nodeArg);
const part = loadPart(file, node, 0);

const index = new Map();
const verts = [], uvs = [];
const faces = [];
const kinds = {};
for (const [gid, corners] of part.faces) {
  kinds[corners.length] = (kinds[corners.length] ?? 0) + 1;
  const face = corners.map(c => {
    if (!index.has(c.id)) {
      index.set(c.id, verts.length);
      // gltf is Y-up; blender is Z-up
      verts.push([c.p.x, -c.p.z, c.p.y]);
      uvs.push([c.uv.x, c.uv.y]);
    }
    return index.get(c.id);
  });
  faces.push({group: gid, indices: face});
}

const out = {
  source_glb: path.basename(glbPath),
  node,
  vertices: verts,
  uvs,
  faces,
  face_kinds: kinds,
  boundary_edges: boundary([...part.faces.values()]).length,
};
fs.writeFileSync(outPath, JSON.stringify(out));
console.log(JSON.stringify({faces: faces.length, face_kinds: kinds, vertices: verts.length,
  boundary_edges: out.boundary_edges, bytes: fs.statSync(outPath).size}));