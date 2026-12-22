# test-suite: unit order=30
"""Unit coverage for the native replay calibration helpers (no Blender needed)."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("calibrate_native_replay", ROOT / "scripts/calibrate_native_replay.py")
cal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cal)


class CalibrationHelperTests(unittest.TestCase):
    def test_point_matching_reports_deltas_and_unmatched(self):
        a = [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0]]
        b = [[0.0, 0.0, 1e-9], [1.1, 0.0, 0.0]]
        deltas, unmatched = cal.match_point_sets(__import__("numpy").asarray(a), __import__("numpy").asarray(b))
        self.assertEqual(len(deltas), 1)
        self.assertAlmostEqual(deltas[0], 1e-9, places=15)
        self.assertEqual(unmatched, 1)

    def test_summarize_empty_and_populated(self):
        empty = cal.summarize([])
        self.assertEqual(empty["count"], 0)
        self.assertEqual(empty["max"], 0.0)
        s = cal.summarize([0.0, 1e-8, 3.3e-8, 1e-5])
        self.assertEqual(s["count"], 4)
        self.assertAlmostEqual(s["max"], 1e-5)
        self.assertEqual(s["above_1e-8"], 2)
        self.assertEqual(s["above_5e-6"], 1)
        self.assertAlmostEqual(s["above_5e-7"], 1)

    def test_compare_replays_separates_discrete_mismatch_from_coordinate_jitter(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outs = []
            for i, y in enumerate((0.0, 1e-8)):
                d = root / f"r{i}"
                d.mkdir()
                record = {"mode": "FACE", "target": [0.0, 0.0, 1.0],
                          "v": [[0.0, 0.0, 0.0], [1.0, y, 0.0], [0.0, 1.0, 0.0]],
                          "e": [[0, 1], [1, 2], [2, 0]], "f": [[0, 1, 2]], "sel": [[0], [], [0]]}
                (d / "topology.json").write_text(json.dumps([record]), encoding="utf-8")
                (d / "mesh.json").write_text(json.dumps([{}, []]), encoding="utf-8")
                (d / "wire.json").write_text(json.dumps({}), encoding="utf-8")
                (d / "stacks.json").write_text(json.dumps([[["obj", ["SUBSURF"]]]]), encoding="utf-8")
                outs.append(d)
            report = cal.compare_replays(outs[0], outs[1])
            self.assertEqual(report["discrete_mismatches"], 0)
            self.assertEqual(report["unmatched_points"], 0)
            self.assertAlmostEqual(report["point_deltas"]["max"], 1e-8, places=15)
            self.assertTrue(report["stacks_equal"])
            self.assertTrue(report["signature_same"])
            # A changed selection count is a discrete failure, never absorbed by tolerance.
            rec = json.loads((outs[1] / "topology.json").read_text(encoding="utf-8"))
            rec[0]["sel"] = [[0, 1], [], []]
            (outs[1] / "topology.json").write_text(json.dumps(rec), encoding="utf-8")
            report2 = cal.compare_replays(outs[0], outs[1])
            self.assertEqual(report2["discrete_mismatches"], 1)
            self.assertFalse(report2["signature_same"])


if __name__ == "__main__":
    unittest.main()
