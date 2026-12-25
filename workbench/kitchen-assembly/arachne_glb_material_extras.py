"""Attach per-triangle material identity to the exported GLB.

`--single` merges three material slots into one because autoQuad only accepts a
single-material node. The merge is a transport requirement, not an edit, so the
material label has to survive as data. Counts per material are not enough to
rebuild the spatial split: the rebuild needs to know which face is which.

The label is written into the source primitive's extras, next to the
arachneFaceGroups that Arachne already keeps there. The rebuild reads it back
and assigns face-level material_index; a face group whose triangles disagree is
reported instead of being silently assigned.
"""
import json
import struct
from collections import Counter

import bpy
from mathutils.bvhtree import BVHTree


def _read_glb(path):
    raw = path.read_bytes()
    off, doc, binc = 12, None, b''
    while off < len(raw):
        clen, ctype = struct.unpack('<II', raw[off:off + 8])
        chunk = raw[off + 8:off + 8 + clen]
        if ctype == 0x4E4F534A:
            doc = json.loads(chunk)
        elif ctype == 0x004E4942:
            binc = chunk
        off += 8 + clen
    return doc, binc


def _write_glb(path, doc, binc):
    js = json.dumps(doc, separators=(',', ':')).encode()
    js += b' ' * ((-len(js)) % 4)
    body = struct.pack('<II', len(js), 0x4E4F534A) + js
    if binc:
        body += struct.pack('<II', len(binc), 0x004E4942) + binc
    path.write_bytes(struct.pack('<III', 0x46546C67, 2, 12 + len(body)) + body)


MS = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}
FMT = {5121: ('B', 1), 5123: ('H', 2), 5125: ('I', 4), 5126: ('f', 4)}


def _accessor(doc, binc, i):
    a = doc['accessors'][i]
    n = MS[a['type']]
    fmt, size = FMT[a['componentType']]
    bv = doc['bufferViews'][a['bufferView']]
    start = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    stride = bv.get('byteStride') or n * size
    return [struct.unpack_from('<' + fmt * n, binc, start + k * stride) for k in range(a['count'])]


def annotate_materials(glb_path, mesh, mat_names, face_mat):
    """Write per-triangle material names into mesh 0's primitive extras.

    The polygon material is looked up by projecting each exported triangle's
    centroid onto the pre-export mesh, not by index: the glTF exporter decides
    its own triangle order and may split polygons.
    """
    pts = [tuple(v.co) for v in mesh.vertices]
    polys = [tuple(p.vertices) for p in mesh.polygons]
    if not polys:
        return None
    bvh = BVHTree.FromPolygons(pts, polys, all_triangles=False)

    doc, binc = _read_glb(glb_path)
    prim = doc['meshes'][0]['primitives'][0]
    pos = _accessor(doc, binc, prim['attributes']['POSITION'])
    idx = [v[0] for v in _accessor(doc, binc, prim['indices'])] if 'indices' in prim else list(range(len(pos)))

    labels = []
    misses = 0
    for t in range(0, len(idx), 3):
        gx = (pos[idx[t]][0] + pos[idx[t + 1]][0] + pos[idx[t + 2]][0]) / 3
        gy = (pos[idx[t]][1] + pos[idx[t + 1]][1] + pos[idx[t + 2]][1]) / 3
        gz = (pos[idx[t]][2] + pos[idx[t + 1]][2] + pos[idx[t + 2]][2]) / 3
        # glTF is Y-up; brush the centroid back into Blender's Z-up frame,
        # otherwise every lookup lands on the wrong part of the mesh
        c = (gx, -gz, gy)
        hit = bvh.find_nearest(c)
        if hit is None or hit[2] is None:
            misses += 1
            labels.append(0)
        else:
            labels.append(face_mat[hit[2]])

    extras = prim.setdefault('extras', {})
    extras['arachneSourceMaterialNames'] = list(mat_names)
    extras['arachneSourceTriMaterials'] = labels
    doc['meshes'][0]['extras'] = {'arachneSourceMaterials': True}
    _write_glb(glb_path, doc, binc)
    return {
        'triangles_labelled': len(labels),
        'material_histogram': {mat_names[k]: v for k, v in Counter(labels).items()},
        'unresolved_triangles': misses,
    }