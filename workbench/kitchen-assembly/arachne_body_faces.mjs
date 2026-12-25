// Dump the face topology Arachne itself resolves, so Blender can rebuild the
// same polygons instead of re-deriving them from face groups with a different
// welding rule.
//
//   node workbench/kitchen-assembly/arachne_body_faces.mjs <arachne-root> <glb> <node> <out.json>
//
// Geometry and UV live in separate domains, as they do in Blender:
//   vertices[i]        one entry per Arachne vertex id (loadPart welds by
//                      position through editVertexIds), so a UV seam is not a
//                      geometric split here.
//   faces[].indices    polygon rings over that vertex list.
//   faces[].corner_uvs UV per face corner, applied to mesh loops in Blender.
// Keeping the seam out of the vertex list is the point: keying corners by
// id+uv (the previous version) turned every UV seam into an open edge.
import fs from 'node:fs';
import path from 'node:path';
import {pathToFileURL} from 'node:url';

const [root, glbPath, nodeArg, outPath] = process.argv.slice(2);
const src = path.join(path.resolve(root), 'workbench', 'console');
const {unpack, loadPart, boundary} = await import(pathToFileURL(path.join(src, 'mesh-glb.mjs')));

const file = unpack(fs.readFileSync(glbPath));
const node = Number(nodeArg);
const part = loadPart(file, node, 0);

const vid = new Map();
const verts = [];
const faces = [];
const kinds = {};
const uv_of_id = new Map();
let seam_corners = 0;
for (const [gid, corners] of part.faces) {
  kinds[corners.length] = (kinds[corners.length] ?? 0) + 1;
  const indices = corners.map(c => {
    if (!vid.has(c.id)) {
      vid.set(c.id, verts.length);
      // gltf is Y-up; blender is Z-up
      verts.push([c.p.x, -c.p.z, c.p.y]);
    }
    const seen = uv_of_id.get(c.id);
    const uv = `${c.uv.x.toFixed(6)}|${c.uv.y.toFixed(6)}`;
    if (seen == null) uv_of_id.set(c.id, uv);
    else if (seen !== uv) seam_corners++;
    return vid.get(c.id);
  });
  faces.push({group: gid, indices, corner_uvs: corners.map(c => [c.uv.x, c.uv.y])});
}

const out = {
  source_glb: path.basename(glbPath),
  node,
  vertices: verts,
  faces,
  face_kinds: kinds,
  boundary_edges_arachne: boundary([...part.faces.values()]).length,
  vertex_ids: vid.size,
  seam_corners,
};
fs.writeFileSync(outPath, JSON.stringify(out));
console.log(JSON.stringify({
  faces: faces.length, face_kinds: kinds, vertex_ids: vid.size,
  seam_corners, boundary_edges_arachne: out.boundary_edges_arachne,
  bytes: fs.statSync(outPath).size,
}));