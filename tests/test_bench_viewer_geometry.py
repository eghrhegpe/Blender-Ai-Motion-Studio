# test-suite: unit order=61
"""The offline geometry estimate must preserve Float32 bytes and GL index limits."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "perf"))
from bench_viewer_geometry import estimate_geometry, static_index_width


class TestGeometryBudget(unittest.TestCase):
    def test_minimal_span_bytes_and_same_shape_repeats(self):
        a = [[0., 0., 0.] for _ in range(4)]
        b = [[1., 0., 0.], *a[1:3], [-0., 0., 0.]]
        geom = ({}, [[], []], {"track": [[0, 0, 1, a, None], [1, 0, 1, b, None],
                                         [2, 0, 1, None, None], [3, 0, 1, b, None]]})
        report = estimate_geometry(geom)["override"]
        self.assertEqual(report["full_bytes"], 144)
        self.assertEqual(report["spans"][1], {"bytes": 88, "calls": 2})
        self.assertEqual(report["spans"][2], {"bytes": 56, "calls": 3})

    def test_static_scene_lru_and_restart_index(self):
        pos = [[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]]
        piece = [pos, [[0, 1]], [[0, 1, 2, 0]]]
        frames = [[[key, key], ["active", "active"]] for key in ("a", "b", "a")]
        geom = ({"a": piece, "b": piece}, frames,
                {"track": [[i, i, i+1, None, None] for i in range(3)]})
        report = estimate_geometry(geom, static_limit=1)["inactive"]
        self.assertEqual(report, {"cold_scenes": 3, "expanded_bytes": 180,
                                  "indexed_bytes": 138, "peak_expanded_bytes": 60,
                                  "peak_indexed_bytes": 46})
        self.assertEqual(static_index_width(65535), 2)
        self.assertEqual(static_index_width(65536), 4)
