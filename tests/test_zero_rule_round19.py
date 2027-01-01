# test-suite: unit order=66
import json
import unittest
from pathlib import Path

from engine.zero_rule_geometry_evidence import _role_threshold_margin
from engine.zero_rule_representation_invariance import analyze_with_canonical_frame
from scripts.zero_rule_experiment import FORBIDDEN_TOKENS
from scripts.zero_rule_geometry_fixtures import build_fixture
from scripts.zero_rule_geometry_identity_stress import voxel_mesh
from scripts.zero_rule_phase_failure_anatomy_study import (
    _hist_drift,
    _match_regions,
    _override_margin,
)

ROOT = Path(__file__).resolve().parents[1]


def _tilted():
    return [voxel_mesh("tilted", build_fixture("tilted_support")["cells"])]


class ZeroRuleRound19Tests(unittest.TestCase):
    def test_round19_is_standalone_and_production_untouched(self):
        shadow = (ROOT / "scripts/zero_rule_shadow.py").read_text(encoding="utf-8")
        l2 = (ROOT / "engine/zero_rule_l2.py").read_text(encoding="utf-8")
        for name in ("zero_rule_geometry_evidence", "zero_rule_phase_failure_anatomy"):
            self.assertNotIn(name, shadow)
            self.assertNotIn(name, l2)
        source = "\n".join((ROOT / p).read_text(encoding="utf-8") for p in (
            "engine/zero_rule_geometry_evidence.py",
            "engine/zero_rule_representation_invariance.py",
            "scripts/zero_rule_phase_failure_anatomy_study.py"))
        self.assertEqual([t for t in FORBIDDEN_TOKENS if t in source], [])

    def test_role_margin_is_opt_in_and_records_pre_margin_role(self):
        parts = _tilted()
        base = analyze_with_canonical_frame(parts, resolution=16)
        again = analyze_with_canonical_frame(parts, resolution=16, role_margin=0.0)
        self.assertNotIn("role_margin", base)
        self.assertEqual([r["role"] for r in base["regions"]],
                         [r["role"] for r in again["regions"]])
        self.assertEqual(base["relations"], again["relations"])

        tight = analyze_with_canonical_frame(parts, resolution=16, role_margin=0.20)
        self.assertEqual(tight["role_margin"]["value"], 0.2)
        self.assertGreater(tight["role_margin"]["changed_regions"], 0)
        base_unresolved = sum(1 for r in base["regions"] if r["role"] == "unresolved")
        tight_unresolved = sum(1 for r in tight["regions"] if r["role"] == "unresolved")
        self.assertGreater(tight_unresolved, base_unresolved)
        overridden = [r for r in tight["regions"] if "pre_margin_role" in r]
        self.assertEqual(len(overridden), tight["role_margin"]["changed_regions"])
        for r in overridden:
            self.assertEqual(r["role"], "unresolved")
            self.assertEqual(r["unresolved_reason"], "near_geometric_decision_threshold")
            self.assertLessEqual(_role_threshold_margin(r), 0.20)
            self.assertNotEqual(r["pre_margin_role"], "unresolved")

    def test_anatomy_helpers_are_order_independent(self):
        self.assertEqual(_hist_drift(["a", "b"], ["b", "a"]), 0.0)
        self.assertEqual(_hist_drift(["a"], ["b"]), 1.0)
        ra = [{"centroid": [0.0, 0.0, 0.0]}, {"centroid": [10.0, 0.0, 0.0]}]
        rb = [{"centroid": [10.1, 0.0, 0.0]}, {"centroid": [0.1, 0.0, 0.0]}]
        pairs = _match_regions(ra, rb, tolerance=1.0)
        self.assertEqual(sorted((a, b) for a, b, _ in pairs), [(0, 1), (1, 0)])
        out = _override_margin({"regions": [{"role": "body", "centroid": [0, 0, 0]}]}, 0.0)
        self.assertNotIn("pre_margin_role", out["regions"][0])

    def test_round19_report_contract_and_degenerate_margin_warning(self):
        path = ROOT / "docs/archive/zero-rule-line/zero-rule-phase-failure-anatomy-study.json"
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
                    "scripts/zero_rule_phase_failure_anatomy_study.py"):
            self.assertIn(key, data["tested_code_sha256"])
        s = data["summary"]
        self.assertEqual(s["models"], 12)
        self.assertEqual(s["resolution_pairs"], 24)
        self.assertIn("corr_occupancy_vs_role_drift", s)
        self.assertGreater(s["role_changed_pairs_total"], 0)
        self.assertEqual(s["role_changed_pairs_total"],
                         s["role_changed_near_threshold_total"]
                         + s["role_changed_context_or_contact_total"])
        # Fundamental guard: a higher margin can inflate raw S only by collapsing
        # confident signatures into unresolved; confident-only S must not improve.
        sweeps = s["margin_sweep_S"]
        self.assertIn("0.0", sweeps)
        high = str(max(float(k) for k in sweeps))
        self.assertGreater(s["margin_sweep_unresolved_ratio"][high], 0.5)
        self.assertLess(s["margin_sweep_confident_only_S"][high],
                        s["margin_sweep_confident_only_S"]["0.0"])
        md = (ROOT / "docs/archive/zero-rule-line/zero-rule-phase-failure-anatomy-study.md").read_text(encoding="utf-8")
        self.assertIn("退化解", md)
        self.assertIn("confident-only S", md)


if __name__ == "__main__":
    unittest.main()