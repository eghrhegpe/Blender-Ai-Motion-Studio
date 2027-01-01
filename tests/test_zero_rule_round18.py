# test-suite: unit order=65
import json
import unittest
from pathlib import Path

from engine.zero_rule_representation_invariance import analyze_with_canonical_frame
from scripts.zero_rule_experiment import FORBIDDEN_TOKENS
from scripts.zero_rule_geometry_fixtures import build_fixture
from scripts.zero_rule_geometry_identity_stress import voxel_mesh
from scripts.zero_rule_phase_stratified_study import _synthetic_phase_check

ROOT = Path(__file__).resolve().parents[1]


def _tilted():
    return [voxel_mesh("tilted", build_fixture("tilted_support")["cells"])]


class ZeroRuleRound18Tests(unittest.TestCase):
    def test_round18_is_standalone_and_production_untouched(self):
        shadow = (ROOT / "scripts/zero_rule_shadow.py").read_text(encoding="utf-8")
        l2 = (ROOT / "engine/zero_rule_l2.py").read_text(encoding="utf-8")
        for name in ("zero_rule_multiscale_consensus", "zero_rule_phase_stratified"):
            self.assertNotIn(name, shadow)
            self.assertNotIn(name, l2)
        source = "\n".join((ROOT / p).read_text(encoding="utf-8") for p in (
            "engine/zero_rule_geometry_evidence.py",
            "engine/zero_rule_representation_invariance.py",
            "scripts/zero_rule_phase_stratified_study.py"))
        self.assertEqual([t for t in FORBIDDEN_TOKENS if t in source], [])

    def test_grid_supersample_is_opt_in_and_recorded(self):
        parts = _tilted()
        base = analyze_with_canonical_frame(parts, resolution=8)
        ss2 = analyze_with_canonical_frame(parts, resolution=8, grid_supersample=2)
        self.assertEqual(base["grid"]["grid_supersample"], 1)
        self.assertEqual(ss2["grid"]["grid_supersample"], 2)
        self.assertGreater(base["grid"]["occupied_cells"], 0)
        self.assertGreaterEqual(ss2["grid"]["occupied_cells"],
                                base["grid"]["occupied_cells"])
        # Explicit default 1 remains behaviorally identical to omitted argument.
        again = analyze_with_canonical_frame(parts, resolution=8, grid_supersample=1)
        self.assertEqual(again["grid"]["occupied_cells"],
                         base["grid"]["occupied_cells"])
        # Invalid values degrade safely to 1 rather than crashing.
        low = analyze_with_canonical_frame(parts, resolution=8, grid_supersample=0)
        self.assertEqual(low["grid"]["grid_supersample"], 1)

    def test_synthetic_phase_stratified_catches_unstable_components(self):
        r = _synthetic_phase_check()
        a, b = r["summary"]["single_phase"], r["summary"]["phase_stratified"]
        self.assertEqual(a["scenarios_total"], 3)
        self.assertEqual(b["scenarios_passed"], 3)
        self.assertLess(a["scenarios_passed"], b["scenarios_passed"])
        self.assertGreater(a["unstable_confident_total"], 0)
        self.assertEqual(b["unstable_confident_total"], 0)
        self.assertEqual(b["false_confident_total"], 0)

    def test_round18_report_contract(self):
        data = json.loads((ROOT / "docs/archive/zero-rule-line/zero-rule-phase-stratified-study.json")
                          .read_text(encoding="utf-8"))
        s = data["summary"]
        self.assertEqual(s["synthetic_phase_stratified_passed"],
                         s["synthetic_scenarios_total"])
        self.assertEqual(s["synthetic_phase_stratified_unstable_confident"], 0)
        self.assertEqual(s["real_models_with_zero_stratified_confident"] >= 0, True)
        self.assertEqual(data["forbidden_token_hits"], [])
        self.assertFalse(data["training"])
        self.assertFalse(data["blocking"])
        self.assertFalse(data["production_integration"])
        self.assertFalse(data["production_untouched"]["shadow_imports_module"])
        self.assertFalse(data["production_untouched"]["l2_imports_module"])
        self.assertEqual(data["real_phase_stratified"]["summary"]["models"], 12)
        self.assertEqual(data["grid_supersample_check"]["summary"]["models"], 6)
        self.assertIn("grid_supersample", data["method"])


if __name__ == "__main__":
    unittest.main()