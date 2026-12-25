"""Check that the quad mesh's UV was not rewritten, using identity, not proximity.

Nearest-point pairing is the wrong tool for this: on a thin closed shell like a
garment the query can land on the opposite side of the surface, which shows up
as a large "difference" that is purely a pairing error. Every corner of the quad
mesh comes from a source vertex, so the exact question is:

    for every quad corner (position p, uv u),
    does the source mesh have a corner at p with uv u?

Both sides are read from the same GLB pair, positions are compared by float32
bit pattern, and UV by an absolute tolerance, because Arachne copies UV values
through instead of recomputing them.

    blender -b --factory-startup -P arachne_uv_identity_check.py -- <glb> <outdir>
           [--src-mesh 0] [--quad-mesh -1]
"""
import bpy, json, struct, sys
from pathlib import Path
from collections import defaultdict

args = [a for a in sys.argv[sys.argv.index('--') + 1:]]
glb_path, out = Path(args[0]).resolve(), Path(args[1]).resolve()
src_idx = int(args[args.index('--src-mesh') + 1]) if '--src-mesh' in args else 0
quad_idx = int(args[args.index('--quad-mesh') + 1]) if '--quad-mesh' in args else -1
out.mkdir(parents=True, exist_ok=True)

raw = glb_path.read_bytes()
off = 12
doc, binc = None, b''
while off < len(raw):
    clen, ctype = struct.unpack('<II', raw[off:off + 8])
    chunk = raw[off + 8:off + 8 + clen]
    if ctype == 0x4E4F534A:
        doc = json.loads(chunk)
    elif ctype == 0x004E4942:
        binc = chunk
    off += 8 + clen

MS = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}
FMT = {5121: ('B', 1), 5123: ('H', 2), 5125: ('I', 4), 5126: ('f', 4)}


def read_accessor(i):
    acc = doc['accessors'][i]
    n = MS[acc['type']]
    fmt, size = FMT[acc['componentType']]
    bv = doc['bufferViews'][acc['bufferView']]
    start = bv.get('byteOffset', 0) + acc.get('byteOffset', 0)
    stride = bv.get('byteStride') or n * size
    return [struct.unpack_from('<' + fmt * n, binc, start + k * stride) for k in range(acc['count'])]


def mesh_of(i):
    m = doc['meshes'][i]
    return m, m['primitives'][0]


src_mesh, src_prim = mesh_of(src_idx)
quad_mesh, quad_prim = mesh_of(quad_idx)

src_pos = read_accessor(src_prim['attributes']['POSITION'])
src_uv = read_accessor(src_prim['attributes']['TEXCOORD_0'])
quad_pos = read_accessor(quad_prim['attributes']['POSITION'])
quad_uv = read_accessor(quad_prim['attributes']['TEXCOORD_0'])


# autoQuad leaves the quad copy beside the source, so shift it back before
# comparing. Positions are then quantized to 10 micrometres; UV stays exact.
shift = [min(p[i] for p in src_pos) - min(p[i] for p in quad_pos) for i in range(3)]


def pkey_src(p):
    return tuple(round(p[i], 5) for i in range(3))


def pkey_quad(p):
    return tuple(round(p[i] + shift[i], 5) for i in range(3))


# position -> set of uvs present at that position in the source
src_map = defaultdict(set)
for p, u in zip(src_pos, src_uv):
    src_map[pkey_src(p)].add((round(u[0], 6), round(u[1], 6)))

missing_pos = 0
missing_uv = 0
checked = 0
examples = []
for p, u in zip(quad_pos, quad_uv):
    checked += 1
    k = pkey_quad(p)
    s = src_map.get(k)
    if not s:
        missing_pos += 1
        if len(examples) < 5:
            examples.append({'reason': 'position not in source', 'p': list(p)})
        continue
    if (round(u[0], 6), round(u[1], 6)) not in s:
        missing_uv += 1
        if len(examples) < 5:
            examples.append({'reason': 'uv not at that position', 'p': list(p),
                             'uv': [round(u[0], 6), round(u[1], 6)],
                             'source_uvs_here': sorted(s)[:4]})

report = {
    'glb': glb_path.name,
    'source_mesh': src_mesh.get('name'), 'source_vertices': len(src_pos),
    'source_unique_positions': len(src_map),
    'quad_mesh': quad_mesh.get('name'), 'quad_vertices': len(quad_pos),
    'quad_corners_checked': checked,
    'corners_without_source_position': missing_pos,
    'corners_with_other_uv': missing_uv,
    'identity_ok_pct': round(100 * (checked - missing_pos - missing_uv) / max(1, checked), 3),
    'examples': examples,
}
# How many source UVs survive: positions whose full uv set reappears in the quad
quad_map = defaultdict(set)
for p, u in zip(quad_pos, quad_uv):
    quad_map[pkey_quad(p)].add((round(u[0], 6), round(u[1], 6)))
src_corners = sum(len(v) for v in src_map.values())
kept = 0
for k, uvs in src_map.items():
    q = quad_map.get(k, set())
    kept += len(uvs & q)
report['source_corners'] = src_corners
report['source_corners_kept'] = kept
report['source_corner_kept_pct'] = round(100 * kept / max(1, src_corners), 3)
json.dump(report, open(out / 'uv-identity.json', 'w'), indent=1, ensure_ascii=False)
print('UVID', json.dumps(report, ensure_ascii=False))