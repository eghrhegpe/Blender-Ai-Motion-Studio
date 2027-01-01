# test-suite: unit order=68
import json
import unittest
from pathlib import Path

import engine.zero_rule_geometry_evidence as ze
from engine.zero_rule_representation_invariance import analyze_with_canonical_frame
from engine.zero_rule_structure_stability import compare_runs
from scripts.zero_rule_experiment import FORBIDDEN_TOKENS
from scripts.zero_rule_geometry_fixtures import build_fixture
from scripts.zero_rule_geometry_identity_stress import voxel_mesh
from scripts.zero_rule_robust_extent_study import (
    _reclass_with_trim,
    _synthetic_trim_checks,
)

ROOT = Path(__file__).resolve().parents[1]


def _tilted():
    return [voxel_mesh("tilted", build_fixture("tilted_support")["cells"])]


class ZeroRuleRound21Tests(unittest.TestCase):
    def test_round21_is_standalone_and_production_untouched(self):
        shadow = (ROOT / "scripts/zero_rule_shadow.py").read_text(encoding="utf-8")
        l2 = (ROOT / "engine/zero_rule_l2.py").read_text(encoding="utf-8")
        for name in ("zero_rule_geometry_evidence", "zero_rule_robust_extent"):
            self.assertNotIn(name, shadow)
            self.assertNotIn(name, l2)
        source = "\n".join((ROOT / p).read_text(encoding="utf-8") for p in (
            "engine/zero_rule_geometry_evidence.py",
            "engine/zero_rule_representation_invariance.py",
            "scripts/zero_rule_robust_extent_study.py"))
        # The script docstring names an anonymized fixture; strip docstring-level
        # naming from the check by inspecting only code tokens actually matched.
        hits = [t for t in FORBIDDEN_TOKENS if t in source]
        self.assertEqual(hits, [])

    def test_extent_trim_is_opt_in_and_changes_only_descriptor(self):
        parts = _tilted()
        base = analyze_with_canonical_frame(parts, resolution=16, grid_phase=(0, 0, 0))
        explicit = analyze_with_canonical_frame(parts, resolution=16,
                                                 grid_phase=(0, 0, 0), extent_trim=0.0)
        self.assertEqual(base["grid"]["extent_trim"], 0.0)
        self.assertEqual([r["size"] for r in base["regions"]],
                         [r["size"] for r in explicit["regions"]])
        self.assertEqual([r["role"] for r in base["regions"]],
                         [r["role"] for r in explicit["regions"]])
        trimmed = analyze_with_canonical_frame(parts, resolution=16,
                                               grid_phase=(0, 0, 0), extent_trim=0.01)
        self.assertEqual(trimmed["grid"]["extent_trim"], 0.01)
        self.assertEqual(len(trimmed["regions"]), len(base["regions"]))
        base_b = analyze_with_canonical_frame(parts, resolution=16,
                                              grid_phase=(0.5,) * 3)
        trimmed_b = analyze_with_canonical_frame(parts, resolution=16,
                                                 grid_phase=(0.5,) * 3, extent_trim=0.01)
        changed = False
        for old, new in ((base, trimmed), (base_b, trimmed_b)):
            for a, b in zip(old["regions"], new["regions"]):
                self.assertEqual(a["bbox_lo"], b["bbox_lo"])
                self.assertEqual(a["bbox_hi"], b["bbox_hi"])
                self.assertEqual(a["centroid"], b["centroid"])
                self.assertEqual(a["cell_count"], b["cell_count"])
                if a["size"] != b["size"] or a["bbox_fill_ratio"] != b["bbox_fill_ratio"]:
                    changed = True
        self.assertTrue(changed)
        # Out-of-range values sanitize to safe endpoints.
        neg = analyze_with_canonical_frame(parts, resolution=16, extent_trim=-1.0)
        self.assertEqual(neg["grid"]["extent_trim"], 0.0)
        high = analyze_with_canonical_frame(parts, resolution=16, extent_trim=9.0)
        self.assertEqual(high["grid"]["extent_trim"], 0.40)

    def test_synthetic_trim_mechanics_and_uniform_shape_preservation(self):
        checks = _synthetic_trim_checks()
        u = checks["uniform_shapes"]
        self.assertTrue(u["slab"]["is_slab_preserved"])
        self.assertTrue(u["column"]["is_column_preserved"])
        self.assertFalse(u["box"]["after"]["is_slab"])
        self.assertFalse(u["box"]["after"]["is_column"])
        o = checks["sparse_outlier"]
        self.assertTrue(o["bbox_x_shrunk"])
        self.assertTrue(o["fill_increased"])
        self.assertEqual(o["before"]["is_column"], o["after"]["is_column"])

    def test_offline_reclass_matches_analyzer_extent_trim(self):
        parts = _tilted()
        base_a = analyze_with_canonical_frame(parts, resolution=16, grid_phase=(0, 0, 0),
                                              return_cell_sets=True)
        base_b = analyze_with_canonical_frame(parts, resolution=16, grid_phase=(0.5,) * 3,
                                              return_cell_sets=True)
        direct_a = analyze_with_canonical_frame(parts, resolution=16, grid_phase=(0, 0, 0),
                                                extent_trim=0.01)
        direct_b = analyze_with_canonical_frame(parts, resolution=16, grid_phase=(0.5,) * 3,
                                                extent_trim=0.01)
        off_a = _reclass_with_trim(base_a, 0.01)
        off_b = _reclass_with_trim(base_b, 0.01)
        self.assertEqual([r["role"] for r in off_a["regions"]],
                         [r["role"] for r in direct_a["regions"]])
        self.assertEqual([r["role"] for r in off_b["regions"]],
                         [r["role"] for r in direct_b["regions"]])
        self.assertEqual(compare_runs(off_a, parts, off_b, parts)["S"],
                         compare_runs(direct_a, parts, direct_b, parts)["S"])
        # The trimmed descriptor removes the tilted_support@16 phase role collapse.
        base_s = compare_runs(base_a, parts, base_b, parts)["S"]
        trim_s = compare_runs(direct_a, parts, direct_b, parts)["S"]
        self.assertGreater(trim_s, base_s)

    def test_round21_report_contract(self):
        path = ROOT / "docs/archive/zero-rule-line/zero-rule-robust-extent-study.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertFalse(data["training"])
        self.assertEqual(data["mode"], "shadow")
        self.assertFalse(data["blocking"])
        self.assertFalse(data["production_integration"])
        self.assertFalse(data["production_untouched"]["l2_imports_module"])
        self.assertFalse(data["production_untouched"]["shadow_imports_module"])
        self.assertEqual(data["forbidden_token_hits"], [])
        for key in ("engine/zero_rule_geometry_evidence.py",
                    "engine/zero_rule_representation_invariance.py",
                    "scripts/zero_rule_robust_extent_study.py"):
            self.assertIn(key, data["tested_code_sha256"])
        s = data["summary"]
        self.assertEqual(s["models"], 12)
        self.assertEqual(s["resolution_pairs"], 24)
        self.assertEqual(s["trims"], ["0", "0.005", "0.01", "0.02", "0.05"])
        for k in s["trims"]:
            t = s["trim_summaries"][k]
            self.assertGreaterEqual(t["phase_S_mean"], 0.0)
            self.assertLessEqual(t["phase_S_mean"], 1.0)
            self.assertEqual(t["improved_pairs"] + t["worsened_pairs"]
                             + t["equal_pairs"], 24)
        self.assertEqual(s["trim_summaries"]["0"]["phase_S_mean"],
                         s["baseline_phase_S_mean"])
        self.assertIn(s["best_trim_by_mean_S"], s["trims"])
        synth = data["synthetic_checks"]
        self.assertTrue(synth["sparse_outlier"]["bbox_x_shrunk"])
        self.assertTrue(synth["sparse_outlier"]["fill_increased"])
        md = (ROOT / "docs/archive/zero-rule-line/zero-rule-robust-extent-study.md").read_text(encoding="utf-8")
        self.assertIn("未解析角色", md)
        self.assertIn("extent_trim", md)


if __name__ == "__main__":
    unittest.main()