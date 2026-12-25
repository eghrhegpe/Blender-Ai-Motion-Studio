// Export-only probe: load the cleaned body GLB into Arachne, run autoQuad on it
// and report what came back. No production dependency; run from a checkout of
// Arachne at 98fadbc.
//
//   node workbench/kitchen-assembly/arachne_body_quad.mjs <arachne-root> <dir> [targetFaces]
//
// targetFaces defaults to 0 (fewest quads). A positive target makes Arachne
// refine past quadPatch until the face count reaches it, which yields smaller,
// less warped quads.
//
// <dir> must contain body-export.glb written by arachne_body_export.py --single.
import fs from 'node:fs';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';

const root = path.resolve(process.argv[2]);
const dir = path.resolve(process.argv[3]) + path.sep;
const targetFaces = Number(process.argv[4] ?? 0);
const src = path.join(root, 'workbench', 'console');
const {unpack, loadPart, boundary} = await import(pathToFileURL(path.join(src, 'mesh-glb.mjs')));
const {evaluateMesh, meshHistory} = await import(pathToFileURL(path.join(src, 'hard-surface.mjs')));

const input = dir + 'body-export.glb';
const sha = p => createHash('sha256').update(fs.readFileSync(p)).digest('hex');
const before = sha(input);
const buf = fs.readFileSync(input);
const file = unpack(buf);
const out = {input_sha256: before};

for (const [ni, node] of file.doc.nodes.entries()) {
  if (node.mesh == null) continue;
  for (const [pi, prim] of file.doc.meshes[node.mesh].primitives.entries()) {
    const tag = `n${ni}p${pi}`;
    const row = {
      name: node.name, primitive: pi,
      material: file.doc.materials[prim.material]?.name,
      triangles: file.doc.accessors[prim.indices].count / 3,
    };
    try {
      const t0 = performance.now();
      const part = loadPart(file, ni, pi);
      row.load_ms = +(performance.now() - t0).toFixed(2);
      row.faces_before = part.faces.size;
      row.boundary_before = boundary([...part.faces.values()]).length;
      const t1 = performance.now();
      const r = await evaluateMesh(buf, {operation: {type: 'autoQuad', node: ni, primitive: pi, targetFaces, curvature: 0, protect: true, symmetry: false}});
      row.quad_ms = +(performance.now() - t1).toFixed(2);
      row.target_faces = targetFaces;
      out[tag] = row;
      fs.writeFileSync(dir + `${tag}-quad.glb`, r.bytes);
      const back = unpack(r.bytes);
      for (const [bi, bn] of back.doc.nodes.entries()) {
        if (bn.mesh == null) continue;
        const bp = back.doc.meshes[bn.mesh].primitives[0];
        const part2 = loadPart(back, bi, 0);
        const kinds = {};
        for (const f of part2.faces.values()) kinds[f.length] = (kinds[f.length] ?? 0) + 1;
        (row.output ??= []).push({
          node: bi, name: bn.name,
          triangles: back.doc.accessors[bp.indices].count / 3,
          faces: part2.faces.size, face_kinds: kinds,
          quad_share_pct: +(((kinds[4] ?? 0) / part2.faces.size) * 100).toFixed(2),
          boundary: boundary([...part2.faces.values()]).length,
        });
      }
      row.history = meshHistory(r.bytes);
    } catch (e) {
      row.error = e.message;
      out[tag] = row;
    }
  }
}
out.input_unchanged = sha(input) === before;
fs.writeFileSync(dir + 'body-quad.json', JSON.stringify(out, null, 1));
console.log(JSON.stringify(out, null, 1));