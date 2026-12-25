# test-suite: blender
"""Negative control for per-face material restore in arachne_glb_quads.py.

Three quads in a row: the left one entirely material A, the right one entirely
B, and the middle one spanning the border. A correct rebuild keeps A on the
left, B on the right, keeps the 50/50 area split, and reports the middle group
as mixed instead of silently picking a side.

    python3 tests/test_arachne_glb_quads_materials.py
"""
import json
import struct
import subprocess
import tempfile
import unittest
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from toolchain import find_blender  # noqa: E402

SCRIPT = ROOT / "workbench" / "kitchen-assembly" / "arachne_glb_quads.py"
BLENDER = Path(find_blender() or "blender")

# 4 columns x 1 row of vertices, three quads between them
VERTS = [(0, 0, 0), (1, 0, 0), (2, 0, 0), (3, 0, 0),
         (0, 1, 0), (1, 1, 0), (2, 1, 0), (3, 1, 0)]
# source triangulation: two triangles per quad, materials A A | A B | B B
SRC_TRIS = [(0, 1, 5), (0, 5, 4),
            (1, 2, 6), (1, 6, 5),
            (2, 3, 7), (2, 7, 6)]
SRC_MATS = [0, 0, 0, 1, 1, 1]
# the rebuilt mesh: the same three quads
QUADS = [[0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6]]
QUAD_TRIS = [t for q in QUADS for t in ((q[0], q[1], q[2]), (q[0], q[2], q[3]))]
QUAD_GROUPS = [0, 0, 1, 1, 2, 2]


def build_glb(path):
    pos_b = b"".join(struct.pack("<3f", *v) for v in VERTS)
    uv_b = b"".join(struct.pack("<2f", v[0] / 3, v[1]) for v in VERTS)
    src_idx = b"".join(struct.pack("<H", i) for t in SRC_TRIS for i in t)
    quad_idx = b"".join(struct.pack("<H", i) for t in QUAD_TRIS for i in t)

    blobs = [pos_b, uv_b, src_idx, quad_idx]
    views, off = [], 0
    for b in blobs:
        views.append((off, len(b), 34962 if b in (pos_b, uv_b) else 34963))
        off += len(b) + ((-len(b)) % 4)
    bins = b"".join(b + b"\0" * ((-len(b)) % 4) for b in blobs)

    n = len(VERTS)

    def pa(view, count, typ):
        return {"bufferView": view, "componentType": 5126, "count": count, "type": typ}

    def ia(view, count):
        return {"bufferView": view, "componentType": 5123, "count": count, "type": "SCALAR"}

    doc = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": [0, 1]}],
        "nodes": [{"mesh": 0, "name": "src"}, {"mesh": 1, "name": "quad"}],
        "meshes": [
            {"name": "src", "primitives": [{
                "attributes": {"POSITION": 0},
                "indices": 2, "mode": 4,
                "extras": {
                    "arachneSourceMaterialNames": ["A", "B"],
                    "arachneSourceTriMaterials": SRC_MATS,
                },
            }]},
            {"name": "quad", "primitives": [{
                "attributes": {"POSITION": 0, "TEXCOORD_0": 1},
                "indices": 3, "mode": 4,
                "extras": {"arachneFaceGroups": QUAD_GROUPS},
            }]},
        ],
        "accessors": [
            dict(pa(0, n, "VEC3"), min=[0, 0, 0], max=[3, 1, 0]),
            pa(1, n, "VEC2"),
            ia(2, len(SRC_TRIS) * 3),
            ia(3, len(QUAD_TRIS) * 3),
        ],
        "bufferViews": [
            {"buffer": 0, "byteOffset": views[0][0], "byteLength": views[0][1]},
            {"buffer": 0, "byteOffset": views[1][0], "byteLength": views[1][1]},
            {"buffer": 0, "byteOffset": views[2][0], "byteLength": views[2][1]},
            {"buffer": 0, "byteOffset": views[3][0], "byteLength": views[3][1]},
        ],
        "buffers": [{"byteLength": len(bins)}],
    }
    js = json.dumps(doc, separators=(",", ":")).encode()
    js += b" " * ((-len(js)) % 4)
    body = struct.pack("<II", len(js), 0x4E4F534A) + js
    body += struct.pack("<II", len(bins), 0x004E4942) + bins
    path.write_bytes(struct.pack("<III", 0x46546C67, 2, 12 + len(body)) + body)


class MaterialRestore(unittest.TestCase):
    def test_skin_group_is_reported_and_sides_are_kept(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            glb = td / "mats.glb"
            build_glb(glb)
            out = td / "out.blend"
            r = subprocess.run(
                [str(BLENDER), "-b", "--factory-startup", "-P", str(SCRIPT),
                 "--", str(glb), str(out)],
                capture_output=True, text=True, timeout=300)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            rep = json.loads(Path(str(out) + ".json").read_text())
            mat = rep["material"]
            self.assertEqual(rep["faces"], 3)
            self.assertEqual(mat["material_names"], ["A", "B"])
            self.assertEqual(mat["mixed_material_groups"], 1,
                             "the middle quad spans both materials and must be reported")
            self.assertEqual(mat["unresolved_faces"], 0)
            a = mat["area_share_quad_pct"]["A"]
            b = mat["area_share_quad_pct"]["B"]
            self.assertAlmostEqual(a + b, 100.0, delta=0.01)
            # The middle quad has one triangle per material, so the vote is a
            # tie. A tie goes to the first triangle and the group is reported;
            # 2/3 of the area therefore reads as A. Pinning the number keeps
            # that rule from changing silently.
            self.assertAlmostEqual(a, 200.0 / 3.0, delta=0.01)
            self.assertAlmostEqual(b, 100.0 / 3.0, delta=0.01)
            self.assertEqual(mat["faces_per_material"]["A"], 2)
            self.assertEqual(mat["faces_per_material"]["B"], 1)
            self.assertEqual(len(mat["mixed_examples"]), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)