# test-suite: unit order=64
import json
import unittest
from pathlib import Path

import numpy as np

from engine.zero_rule_multiscale_consensus import (
    SPLIT_MERGE_POLICIES, consensus_from_observations)
from scripts.zero_rule_consensus_adjudication_study import _synthetic_ground_truth
from scripts.zero_rule_experiment import FORBIDDEN_TOKENS

ROOT = Path(__file__).resolve().parents[1]


def _comp(cid, kind, center, size=(0.2, 0.2, 0.2), points=None):
    if points is None:
        c = np.asarray(center, float)
        points = [c, c + np.array([0.01, 0.0, 0.0])]
    return {"component_id": cid, "component_kind": kind, "role_status": "uniform",
            "region_ids": [cid], "region_count": 1, "triangle_witness_count": 1,
            "witnesses_preserved": True, "center": np.asarray(center, float),
            "size": np.asarray(size, float), "points": np.asarray(points, float)}


def _obs(res, comps):
    return {"resolution": res, "elapsed_ms": 1.0, "components": comps}


class ZeroRuleRound17Tests(unittest.TestCase):
    def test_round17_is_standalone_and_production_untouched(self):
        shadow = (ROOT / "scripts/zero_rule_shadow.py").read_text(encoding="utf-8")
        l2 = (ROOT / "engine/zero_rule_l2.py").read_text(encoding="utf-8")
        self.assertNotIn("zero_rule_multiscale_consensus", shadow)
        self.assertNotIn("zero_rule_multiscale_consensus", l2)
        source = "\n".join((ROOT / p).read_text(encoding="utf-8") for p in (
            "engine/zero_rule_multiscale_consensus.py",
            "scripts/zero_rule_consensus_adjudication_study.py"))
        self.assertEqual([t for t in FORBIDDEN_TOKENS if t in source], [])
        self.assertEqual(SPLIT_MERGE_POLICIES, ("proximity", "evidence"))

    def test_evidence_policy_keeps_parallel_full_support_components(self):
        obs = [_obs(r, [
            _comp(0, "support_column", (0.42, 0.5, 0.5), (0.15, 0.15, 0.4)),
            _comp(1, "support_column", (0.58, 0.5, 0.5), (0.15, 0.15, 0.4)),
        ]) for r in (16, 18, 24, 32)]
        legacy = consensus_from_observations(obs)
        self.assertEqual(legacy["summary"]["unanimous_count"], 0)
        self.assertEqual(legacy["summary"]["withheld_split_merge_count"], 2)
        new = consensus_from_observations(obs, split_merge_policy="evidence")
        self.assertEqual(new["summary"]["unanimous_count"], 2)
        self.assertEqual(new["summary"]["withheld_split_merge_count"], 0)
        self.assertEqual(new["summary"]["adjacent_full_support_pairs"], 1)
        self.assertTrue(all(c["adjacent_full_support_cluster_ids"]
                            for c in new["components"]))
        self.assertTrue(all(c["consensus_kind"] == "support_column"
                            for c in new["components"]))
        # Different kinds also stay separate and confident when fully tracked.
        diff = [_obs(r, [
            _comp(0, "support_column", (0.42, 0.5, 0.5), (0.15, 0.15, 0.4)),
            _comp(1, "auxiliary_attachment", (0.58, 0.5, 0.5), (0.08, 0.08, 0.08)),
        ]) for r in (16, 18, 24, 32)]
        out = consensus_from_observations(diff, split_merge_policy="evidence")
        self.assertEqual(out["summary"]["unanimous_count"], 2)

    def test_evidence_policy_still_withholds_split_and_merge(self):
        split = [
            _obs(16, [_comp(0, "mounted_mass", (0.5, 0.5, 0.5), (0.3, 0.3, 0.3))]),
            _obs(18, [_comp(0, "mounted_mass", (0.42, 0.5, 0.5), (0.12, 0.12, 0.12)),
                      _comp(1, "mounted_mass", (0.58, 0.5, 0.5), (0.12, 0.12, 0.12))]),
            _obs(24, [_comp(0, "mounted_mass", (0.42, 0.5, 0.5), (0.12, 0.12, 0.12)),
                      _comp(1, "mounted_mass", (0.58, 0.5, 0.5), (0.12, 0.12, 0.12))]),
            _obs(32, [_comp(0, "mounted_mass", (0.42, 0.5, 0.5), (0.12, 0.12, 0.12)),
                      _comp(1, "mounted_mass", (0.58, 0.5, 0.5), (0.12, 0.12, 0.12))]),
        ]
        out = consensus_from_observations(split, split_merge_policy="evidence")
        self.assertTrue(all(c["withheld"] for c in out["components"]))
        evidences = {c.get("split_merge_evidence") for c in out["components"]}
        self.assertIn("high_suffix_maybe_split", evidences)
        merge = [
            _obs(16, [_comp(0, "mounted_mass", (0.42, 0.5, 0.5), (0.12, 0.12, 0.12)),
                      _comp(1, "mounted_mass", (0.58, 0.5, 0.5), (0.12, 0.12, 0.12))]),
            _obs(18, [_comp(0, "mounted_mass", (0.42, 0.5, 0.5), (0.12, 0.12, 0.12)),
                      _comp(1, "mounted_mass", (0.58, 0.5, 0.5), (0.12, 0.12, 0.12))]),
            _obs(24, [_comp(0, "mounted_mass", (0.5, 0.5, 0.5), (0.3, 0.3, 0.3))]),
            _obs(32, [_comp(0, "mounted_mass", (0.5, 0.5, 0.5), (0.3, 0.3, 0.3))]),
        ]
        out = consensus_from_observations(merge, split_merge_policy="evidence")
        self.assertTrue(all(c["withheld"] for c in out["components"]))
        evidences = {c.get("split_merge_evidence") for c in out["components"]}
        self.assertIn("low_prefix_maybe_merge", evidences)

    def test_evidence_policy_treats_interior_gap_as_occlusion(self):
        obs = []
        for r in (16, 18, 24, 32):
            comps = [_comp(0, "support_column", (0.42, 0.5, 0.5), (0.15, 0.15, 0.4))]
            if r != 24:
                comps.append(_comp(1, "support_column", (0.58, 0.5, 0.5), (0.15, 0.15, 0.4)))
            obs.append(_obs(r, comps))
        out = consensus_from_observations(obs, split_merge_policy="evidence")
        by_status = {c["status"]: c for c in out["components"]}
        self.assertIn("unanimous", by_status)
        self.assertIn("unanimous_partial", by_status)
        full = by_status["unanimous"]
        self.assertEqual(full["consensus_kind"], "support_column")
        self.assertIsNone(by_status["unanimous_partial"]["consensus_kind"])
        self.assertEqual(out["summary"]["adjacent_full_support_pairs"], 0)
        with self.assertRaises(ValueError):
            consensus_from_observations(obs, split_merge_policy="unknown")

    def test_synthetic_ground_truth_evidence_policy_improves_without_false_confident(self):
        r = _synthetic_ground_truth()
        self.assertEqual(r["summary"]["proximity"]["scenarios_total"], 8)
        self.assertEqual(r["summary"]["evidence"]["scenarios_passed"], 8)
        self.assertGreater(r["summary"]["evidence"]["scenarios_passed"],
                           r["summary"]["proximity"]["scenarios_passed"])
        self.assertEqual(r["summary"]["evidence"]["false_confident_total"], 0)
        self.assertEqual(r["summary"]["proximity"]["false_confident_total"], 0)

    def test_round17_report_contract(self):
        data = json.loads((ROOT / "docs/archive/zero-rule-line/zero-rule-consensus-adjudication-study.json")
                          .read_text(encoding="utf-8"))
        s = data["summary"]
        self.assertEqual(s["synthetic_evidence_passed"], s["synthetic_scenarios_total"])
        self.assertEqual(s["synthetic_evidence_false_confident"], 0)
        self.assertGreaterEqual(s["evidence_unanimous_total"], s["legacy_unanimous_total"])
        self.assertEqual(s["legacy_withheld_total"], s["evidence_withheld_total"])
        self.assertLess(s["evidence_split_merge_withheld_total"],
                        s["legacy_split_merge_withheld_total"])
        goblet = next(r for r in data["real_models"]["rows"] if r["model"] == "goblet")
        goblet_statuses = {c["status"] for c in goblet["evidence_policy"]["statuses"]}
        self.assertIn("withheld_single_scale", goblet_statuses)
        self.assertNotIn("withheld_split_merge", goblet_statuses)
        self.assertEqual(data["forbidden_token_hits"], [])
        self.assertFalse(data["training"])
        self.assertFalse(data["blocking"])
        self.assertFalse(data["production_integration"])
        self.assertFalse(data["production_untouched"]["shadow_imports_module"])
        self.assertFalse(data["production_untouched"]["l2_imports_module"])
        self.assertEqual(data["real_models"]["summary"]["models"], 12)
        self.assertEqual(len(data["synthetic_ground_truth"]["rows"]), 8)


if __name__ == "__main__":
    unittest.main()