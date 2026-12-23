import importlib.util
import json
import unittest
from pathlib import Path

P = Path(__file__).resolve().parents[1] / "workbench/r-experiments/vroid_expression_bindings.py"
spec = importlib.util.spec_from_file_location("bindings", P)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class ExpressionBindings(unittest.TestCase):
    def test_simple_and_composite(self):
        groups = [{"name": "Blink", "binds": [{"mesh": 0, "index": 13, "weight": 100}]},
                  {"name": "Extra", "binds": [{"mesh": 0, "index": 25, "weight": 100},
                                              {"mesh": 0, "index": 55, "weight": 100}]}]
        self.assertEqual(m.single_target_names(groups, 0, 56), {13: "Blink (target_13)"})

    def test_invalid_index_is_rejected(self):
        with self.assertRaises(ValueError):
            m.single_target_names([{"name":"bad","binds":[{"mesh":0,"index":56,"weight":100}]}], 0, 56)

    def test_no_false_single_alias(self):
        groups = [{"name":"half", "binds":[{"mesh":0,"index":1,"weight":50}]},
                  {"name":"other", "binds":[{"mesh":1,"index":2,"weight":100}]}]
        self.assertEqual(m.single_target_names(groups, 0, 56), {})

    def test_archived_native_evidence(self):
        report = json.loads((P.parents[2] / "docs/media/evidence/r2-vroid/v04-performance.json").read_text())
        self.assertEqual(report["face_keys"], 57)
        self.assertEqual(len(report["renamed_indices"]), 14)
        self.assertEqual(report["renamed_indices"]["13"], "Blink (target_13)")
        self.assertTrue(report["old_action_preserved"])
        self.assertLess(report["reopen_max_coordinate_error_m"], 1e-6)
        self.assertGreater(report["independent_hair_motion_mm"], 1)
        self.assertTrue(all(x > 1 for x in report["expression_motion_mm"].values()))
        self.assertEqual(len(report["rows"]), 8)
        self.assertTrue(all(x["bow_skin_pairs"] == 0 for x in report["rows"]))

if __name__ == "__main__": unittest.main()
