# test-suite: unit order=25
import json
from pathlib import Path
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
from geometry_pool import (HYDRATE_JS, choose_geometry, compact_selection_pool,
                           compact_vertex_pool, decode_pool, encode_pool, read_geometry)


class GeometryPoolTest(unittest.TestCase):
    def test_lossless_pooling_preserves_signed_zero_names_and_ir(self):
        geometry = [{"__proto__": [[[1e-7, -0.0, 7]], [[0,1]], []],
                     "</script>裙": [[[1e-7, 0.0, 7]], [[0,1]], []]},
                    [[["__proto__", "test __NAME__"]]], {"track": [[1,0,1,None,[[],[],[]]]]}]
        packed = encode_pool(*geometry)
        self.assertNotIn("</script>", packed)
        sections = json.loads(packed)
        self.assertNotEqual(sections[0]["__proto__"][0], sections[0]["</script>裙"][0])
        self.assertEqual(sections[0]["__proto__"][1:], sections[0]["</script>裙"][1:])
        self.assertEqual(json.dumps(decode_pool(sections)), json.dumps(geometry))
        subprocess.run(["node", "-e", HYDRATE_JS +
                       "require('node:assert/strict').deepEqual(restoreGeometry(JSON.parse(process.argv[1])),JSON.parse(process.argv[2]))",
                        packed, json.dumps(geometry, ensure_ascii=False)], check=True)

    def test_select_only_when_smaller_and_decode_both_paths(self):
        geom = [{"sample": [[[0,1,2]], [], []]}, [], {"track": []}]
        plain = json.dumps(geom, separators=(",", ":"))
        block, script = choose_geometry(*geom)
        self.assertEqual(block, "")
        self.assertEqual(script, "const geometry=" + plain)
        self.assertEqual(read_geometry("<script>" + script + "</script>"), geom)
        large = [{str(k): [[[k,0,1]], [[1,2]] * 5000, []] for k in range(12)}, [], {"track": []}]
        plain = json.dumps(large, separators=(",", ":"))
        block, script = choose_geometry(*large)
        self.assertLess(len(block + script), len(plain) / 2)
        self.assertEqual(read_geometry(block + "<script>" + script + "</script>"), large)

    def test_non_json_numbers_keep_the_legacy_script(self):
        pieces = {"x": [[[float("nan"),0,0]] * 13000, [], []]}
        for ir in ({"track":[]}, {"track":[[float("inf")]]}):
            block, script = choose_geometry(pieces, [], ir)
            self.assertFalse(block)
            self.assertIn("NaN", script)

    def test_repeated_frame_selections_are_interned_and_restored(self):
        selection = [[1, 2, 3], [4, 5], []]
        original_ir = {"track": [[i, 0, 0, None, [*selection]] for i in range(12)]}
        ir = json.loads(json.dumps(original_ir))
        self.assertTrue(compact_selection_pool(ir))
        self.assertIn("selection_pool", ir)
        self.assertEqual(ir["selection_pool"], [selection])
        self.assertTrue(all(pose[4] == 0 for pose in ir["track"]))
        pieces = {"a": [[[0, 1, 2]], [[0, 1]], []]}
        packed = encode_pool(pieces, [], ir)
        self.assertEqual(decode_pool(json.loads(packed)), [pieces, [], original_ir])
        subprocess.run(["node", "-e", HYDRATE_JS +
                        "require('node:assert/strict').deepEqual(restoreGeometry(JSON.parse(process.argv[1])),JSON.parse(process.argv[2]))",
                        packed, json.dumps([pieces, [], original_ir], ensure_ascii=False)], check=True)
        self.assertFalse(compact_selection_pool(ir))

    def test_repeated_vertex_frames_use_coordinate_pool_and_delta_rows(self):
        base = [[-0.0, 0.0, float(i)] for i in range(12)]
        changed = [list(p) for p in base]
        changed[5] = [1.0, 2.5, 3.0]
        rows = [
            base,
            changed,
            base[:2],
            base,
        ]
        track = [[i, 0, 0, row, []] for i, row in enumerate(rows)]
        track.append([9, 0, 0, None, []])
        original_ir = {"track": track}
        ir = json.loads(json.dumps(original_ir))
        self.assertTrue(compact_vertex_pool(ir))
        self.assertEqual(len(ir["vertex_pool"]) % 3, 0)
        self.assertEqual(len(ir["vertex_frames"]), 4)
        self.assertTrue(any(enc and enc[0] < 0 for enc in ir["vertex_frames"]))
        self.assertEqual([pose[3] for pose in ir["track"][:4]], [0, 1, 2, 3])
        self.assertIsNone(ir["track"][4][3])
        pieces = {"a": [[[0.0, 0.0, 0.0]], [[0, 1]], []]}
        packed = encode_pool(pieces, [], ir)
        self.assertEqual(decode_pool(json.loads(packed)), [pieces, [], original_ir])
        subprocess.run(["node", "-e", HYDRATE_JS +
                        "require('node:assert/strict').deepEqual(restoreGeometry(JSON.parse(process.argv[1])),JSON.parse(process.argv[2]))",
                        packed, json.dumps([pieces, [], original_ir], ensure_ascii=False)], check=True)
        self.assertFalse(compact_vertex_pool(ir))

    def test_vertex_pool_skips_tiny_or_unique_payloads(self):
        track = [[0, 0, 0, [[0.0, 1.0, 2.0], [3.0, 4.0, 5.0]], []]]
        ir = {"track": track}
        self.assertFalse(compact_vertex_pool(ir))
        self.assertEqual(ir, {"track": track})

    def test_invalid_vertex_pool_references_are_rejected(self):
        pieces, frames, pool = {"a": [[[0, 0, 0]], [], []]}, [], [[0, 0, 0]]
        cases = [
            {"track": [[0, 0, 0, 0, []]], "vertex_pool": [0, 0], "vertex_frames": [[0]]},
            {"track": [[0, 0, 0, 0, []]], "vertex_pool": [0, 0, 0], "vertex_frames": [[5]]},
            {"track": [[0, 0, 0, 0, []]], "vertex_pool": [0, 0, 0], "vertex_frames": [[-2, 0, 0]]},
            {"track": [[0, 0, 0, 1, []]], "vertex_pool": [0, 0, 0], "vertex_frames": [[0]]},
            {"track": [[0, 0, 0, 0, []]], "vertex_pool": [0, float("nan"), 0], "vertex_frames": [[0]]},
        ]
        for ir in cases:
            with self.subTest(ir=ir), self.assertRaisesRegex(ValueError, "vertex"):
                decode_pool([pieces, frames, ir, pool])

    def test_invalid_references_do_not_silently_select_another_piece(self):
        for ref in (-1, 1, True, None):
            with self.subTest(ref=ref), self.assertRaises(ValueError):
                decode_pool([{"bad": [ref]}, [], {}, [[]]])


if __name__ == "__main__":
    unittest.main()
