# test-suite: unit order=62
"""R7-B: geometry codec primitives round-trip and reject malformed payloads."""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
import geometry_codec as gc  # noqa: E402


def sample_frames():
    return [
        [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]],
        [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [1.0, 1.0, 0.0]],
        [[0.0, 0.0, 0.0], [2.0, 0.0, 0.0], [0.0, 1.0, 0.0]],
    ]


class TestVarint(unittest.TestCase):
    def test_zigzag_roundtrip(self):
        for n in (-1, 0, 1, 63, -64, 1 << 30, -(1 << 30)):
            self.assertEqual(gc.zigzag_decode(gc.zigzag_encode(n)), n)

    def test_pack_unpack(self):
        values = [0, -1, 7, -1234, 99999, -5]
        packed = gc.pack_varints(values)
        self.assertEqual(gc.unpack_varints(packed, len(values)), values)

    def test_truncated_raises(self):
        with self.assertRaises(ValueError):
            gc.decode_varint(b"\x80", 0)


class TestPoolJson(unittest.TestCase):
    def test_plain_roundtrip_strict(self):
        frames = sample_frames()
        payload = gc.encode_pool_json(frames, row_delta=False)
        self.assertEqual(gc.decode_pool_json(payload), frames)
        self.assertEqual(gc.max_abs_diff(frames, gc.decode_pool_json(payload)), 0.0)

    def test_delta_roundtrip_strict(self):
        frames = sample_frames()
        payload = gc.encode_pool_json(frames, row_delta=True)
        self.assertEqual(gc.decode_pool_json(payload), frames)

    def test_delta_without_base_raises(self):
        payload = {"pool": [0.0, 0.0, 0.0], "rows": [[-3, 0, 0]]}
        with self.assertRaises(ValueError):
            gc.decode_pool_json(payload)

    def test_index_out_of_range_raises(self):
        payload = {"pool": [0.0, 0.0, 0.0], "rows": [[9]]}
        with self.assertRaises(ValueError):
            gc.decode_pool_json(payload)


class TestPoolBinary(unittest.TestCase):
    def test_f64_lossless_roundtrip(self):
        frames = sample_frames()
        payload = gc.encode_pool_binary(frames, precision="f64")
        decoded = gc.decode_pool_binary(payload)
        self.assertEqual(decoded, frames)
        self.assertEqual(gc.max_abs_diff(frames, decoded), 0.0)

    def test_f32_within_tolerance(self):
        frames = sample_frames()
        payload = gc.encode_pool_binary(frames, precision="f32")
        decoded = gc.decode_pool_binary(payload)
        self.assertLess(gc.max_abs_diff(frames, decoded), 1e-6)

    def test_f32_is_not_exact(self):
        # Guard the documented limitation: f32 is rounded, not lossless.
        frames = [[[0.1 + 0.2, 0.0, 0.0]]]
        payload = gc.encode_pool_binary(frames, precision="f32")
        self.assertGreater(gc.max_abs_diff(frames, gc.decode_pool_binary(payload)), 0.0)

    def test_unknown_precision_raises(self):
        with self.assertRaises(ValueError):
            gc.encode_pool_binary(sample_frames(), precision="f16")


class TestFixedPoint(unittest.TestCase):
    def test_quantize_within_scale(self):
        frames = sample_frames()
        payload = gc.encode_fixed_point(frames, 1_000_000.0)
        decoded = gc.decode_fixed_point(payload)
        self.assertLess(gc.max_abs_diff(frames, decoded), 1e-6)


class TestEvidenceReport(unittest.TestCase):
    def test_benchmark_evidence_present_and_consistent(self):
        evidence = Path(__file__).resolve().parents[1] / "docs" / "media" / "evidence" / "r7-codec-bench.json"
        if not evidence.exists():
            self.skipTest("run tools/geometry_codec_bench.py to generate evidence")
        report = json.loads(evidence.read_text(encoding="utf-8"))
        goblet = report["lessons"]["goblet"]
        self.assertEqual(goblet["baseline"]["raw_bytes"], 3_699_961)
        self.assertEqual(goblet["baseline"]["gzip_bytes"], 691_456)
        for row in goblet["codecs"]:
            if row["codec"] in ("pool_json", "pool_json_delta", "f64_bin"):
                self.assertTrue(row["strict_equal"], row["codec"])


if __name__ == "__main__":
    unittest.main()
