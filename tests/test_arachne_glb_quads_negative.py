# test-suite: blender
"""Negative control for arachne_glb_quads.py face-group assembly.

The audit and the rebuild both report "0 refused groups" on the real assets.
That number only means something if the checks can refuse a bad group. This
builds four synthetic groups inside one GLB - one legal quad and three broken
ones - then asserts that exactly the broken three are refused, each under its
own failure class.

    python3 tests/test_arachne_glb_quads_negative.py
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

# 4 vertices per group, flat z=0 except where a shape needs depth
GROUPS = {
    # legal quad: triangles share edge 0-1 in opposite directions
    "legal": ([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)],
              [(0, 1, 2), (0, 2, 3)]),
    # both triangles traverse the shared edge 0-1 the same way
    "same_direction": ([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, -1, 0)],
                       [(0, 1, 2), (0, 1, 3)]),
    # two triangles meeting at a single vertex: no shared edge at all, so two
    # triangles cannot form one polygon
    "no_shared_edge": ([(0, 0, 0), (1, 0, 0), (1, 1, 0), (2, 0, 0), (2, 1, 0)],
                       [(0, 1, 2), (3, 4, 2)]),
    # bow-tie: ring 0-1-2-3 crosses itself
    "self_intersect": ([(0, 0, 0), (1, 1, 0), (1, 0, 0), (0, 1, 0)],
                       [(0, 1, 2), (0, 2, 3)]),
}


def build_glb(path):
    pos, uv, idx, groups, weld = [], [], [], [], []
    base_v = base_i = 0
    for gi, (verts, tris) in enumerate(GROUPS.values()):
        for v in verts:
            pos.append(v)
            uv.append((v[0] * 0.5, v[1] * 0.5))
        weld = list(range(len(pos)))
        for t in tris:
            idx.extend([base_v + t[0], base_v + t[1], base_v + t[2]])
            groups.append(gi)
        base_v = len(pos)

    pos_b = b"".join(struct.pack("<3f", *p) for p in pos)
    uv_b = b"".join(struct.pack("<2f", *u) for u in uv)
    idx_b = b"".join(struct.pack("<H", i) for i in idx)
    off = 0
    views = []
    for blob in (pos_b, uv_b, idx_b):
        pad = (-len(blob)) % 4
        views.append((off, len(blob)))
        off += len(blob) + pad
    bins = b""
    for blob in (pos_b, uv_b, idx_b):
        bins += blob + b"\0" * ((-len(blob)) % 4)

    doc = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": [0, 1]}],
        "nodes": [{"mesh": 0, "name": "src"}, {"mesh": 1, "name": "quad"}],
        "meshes": [
            {"name": "src", "primitives": [{"attributes": {"POSITION": 0}, "indices": 2, "mode": 4}]},
            {"name": "quad", "primitives": [{
                "attributes": {"POSITION": 3, "TEXCOORD_0": 4},
                "indices": 5, "mode": 4,
                "extras": {"arachneFaceGroups": groups},
            }]},
        ],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": len(pos), "type": "VEC3",
             "min": [min(p[0] for p in pos), min(p[1] for p in pos), min(p[2] for p in pos)],
             "max": [max(p[0] for p in pos), max(p[1] for p in pos), max(p[2] for p in pos)]},
            {"bufferView": 1, "componentType": 5126, "count": len(uv), "type": "VEC2"},
            {"bufferView": 2, "componentType": 5123, "count": len(idx), "type": "SCALAR"},
            {"bufferView": 0, "componentType": 5126, "count": len(pos), "type": "VEC3",
             "extras": {"arachneVertexGroups": weld},
             "min": [min(p[0] for p in pos), min(p[1] for p in pos), min(p[2] for p in pos)],
             "max": [max(p[0] for p in pos), max(p[1] for p in pos), max(p[2] for p in pos)]},
            {"bufferView": 1, "componentType": 5126, "count": len(uv), "type": "VEC2"},
            {"bufferView": 2, "componentType": 5123, "count": len(idx), "type": "SCALAR"},
        ],
        "bufferViews": [
            {"buffer": 0, "byteOffset": views[0][0], "byteLength": views[0][1]},
            {"buffer": 0, "byteOffset": views[1][0], "byteLength": views[1][1]},
            {"buffer": 0, "byteOffset": views[2][0], "byteLength": views[2][1]},
        ],
        "buffers": [{"byteLength": len(bins)}],
    }
    js = json.dumps(doc, separators=(",", ":")).encode()
    js += b" " * ((-len(js)) % 4)
    body = struct.pack("<II", len(js), 0x4E4F534A) + js
    body += struct.pack("<II", len(bins), 0x004E4942) + bins
    path.write_bytes(struct.pack("<III", 0x46546C67, 2, 12 + len(body)) + body)


class NegativeControl(unittest.TestCase):
    def test_broken_groups_are_refused_with_their_own_class(self):
        with tempfile.TemporaryDirectory() as td:
            td = Path(td)
            glb = td / "bad.glb"
            build_glb(glb)
            out = td / "out.blend"
            r = subprocess.run(
                [str(BLENDER), "-b", "--factory-startup", "-P", str(SCRIPT),
                 "--", str(glb), str(out)],
                capture_output=True, text=True, timeout=300)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])
            report = json.loads(Path(str(out) + ".json").read_text())
            refused = report["refused_groups"]
            self.assertEqual(report["faces"], 1, "only the legal group may be built")
            self.assertEqual(report["refused_groups_total"], 3)
            self.assertIn("edge_used_twice_same_direction", refused)
            self.assertIn("two_triangles_without_one_shared_edge", refused)
            self.assertIn("boundary_self_intersects", refused)
            self.assertEqual(report["quad_share_pct"], 100.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)