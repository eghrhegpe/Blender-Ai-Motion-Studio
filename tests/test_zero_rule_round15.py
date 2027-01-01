# test-suite: unit order=62
import json
import unittest
from pathlib import Path

import numpy as np

from engine.zero_rule_geometry_evidence import analyze_geometry_evidence
from engine.zero_rule_mesh_expressions import EXPRESSIONS, apply_expression
from engine.zero_rule_multiscale_consensus import (
    compare_consensus, consensus_from_observations)
from engine.zero_rule_representation_invariance import (
    alternative_frames, analyze_with_canonical_frame)
from engine.zero_rule_structure_stability import compare_runs
from scripts.zero_rule_experiment import FORBIDDEN_TOKENS
from scripts.zero_rule_geometry_fixtures import build_fixture
from scripts.zero_rule_geometry_identity_stress import voxel_mesh

ROOT = Path(__file__).resolve().parents[1]


def _tilted():
    return [voxel_mesh("tilted", build_fixture("tilted_support")["cells"])]


class ZeroRuleRound15Tests(unittest.TestCase):
    def test_study_is_standalone_and_production_untouched(self):
        shadow = (ROOT / "scripts/zero_rule_shadow.py").read_text(encoding="utf-8")
        l2 = (ROOT / "engine/zero_rule_l2.py").read_text(encoding="utf-8")
        for name in ("zero_rule_multiscale_consensus", "zero_rule_mesh_expressions"):
            self.assertNotIn(name, shadow)
            self.assertNotIn(name, l2)
        source = "\n".join((ROOT / p).read_text(encoding="utf-8") for p in (
            "engine/zero_rule_multiscale_consensus.py",
            "engine/zero_rule_mesh_expressions.py"))
        self.assertEqual([t for t in FORBIDDEN_TOKENS if t in source], [])

    def test_mesh_expressions_preserve_geometry_identity_on_tilted(self):
        parts = _tilted()
        base = analyze_with_canonical_frame(parts, resolution=10)
        for name in EXPRESSIONS:
            if name == "original":
                continue
            variant = apply_expression(parts, name)
            vres = analyze_with_canonical_frame(variant, resolution=10)
            cmp = compare_runs(base, parts, vres, variant)
            self.assertGreaterEqual(cmp["S"], 0.75, name)
            self.assertEqual(cmp["role_changes"], 0, name)

    def test_consensus_preserves_conflicts_missing_scales_and_singles(self):
        def comp(cid, kind, center=(0.5, 0.5, 0.5)):
            return {"component_id": cid, "component_kind": kind,
                    "role_status": "uniform", "region_ids": [cid], "region_count": 1,
                    "triangle_witness_count": 1, "witnesses_preserved": True,
                    "center": np.array(center, float), "size": np.array([0.1] * 3)}
        observations = [
            {"resolution": 16, "elapsed_ms": 1.0,
             "components": [comp(0, "bearing_surface", (0.2, 0.5, 0.5)),
                            comp(1, "support_column", (0.5, 0.5, 0.5)),
                            comp(2, "support_column", (0.8, 0.5, 0.5))]},
            {"resolution": 24, "elapsed_ms": 2.0,
             "components": [comp(0, "bearing_surface", (0.2, 0.5, 0.5)),
                            comp(1, "body", (0.5, 0.5, 0.5)),
                            comp(2, "support_column", (0.8, 0.5, 0.5))]},
            {"resolution": 32, "elapsed_ms": 3.0,
             "components": [comp(0, "bearing_surface", (0.2, 0.5, 0.5)),
                            comp(2, "support_column", (0.8, 0.5, 0.5))]},
        ]
        out = consensus_from_observations(observations)
        s = out["summary"]
        self.assertEqual(s["cluster_count"], 3)
        self.assertEqual(s["unanimous_count"], 2)
        self.assertEqual(s["conflicted_count"], 1)
        by_center = {tuple(c["center"]): c for c in out["components"]}
        conflict = [c for c in out["components"] if c["status"] == "conflicted"][0]
        self.assertIsNone(conflict["consensus_kind"])
        self.assertTrue(conflict["withheld"])
        self.assertEqual(conflict["kind_counts"], {"body": 1, "support_column": 1})
        bearing = [c for c in out["components"]
                   if c["consensus_kind"] == "bearing_surface"][0]
        self.assertEqual(bearing["coverage"], 1.0)
        # One-scale-only observation must also be withheld, not promoted.
        single = consensus_from_observations(observations[:1])
        self.assertEqual(single["components"][0]["status"], "withheld_single_scale")
        self.assertIsNone(single["components"][0]["consensus_kind"])
        # Comparison treats withheld descriptors as their explicit status.
        again = compare_consensus(out, out)
        self.assertEqual(again["S"], 1.0)

    def test_alternative_frames_are_explicit_for_ambiguous_frames(self):
        frame = {"axes": [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]],
                 "ambiguity": {"in_plane_eigen_tie": True,
                               "orientation_sign_weak": True}}
        alts = alternative_frames(frame)
        self.assertEqual([f["label"] for f in alts],
                         ["base", "rotate_180", "rotate_90", "rotate_minus_90"])
        for alt in alts:
            mat = np.asarray(alt["axes"], float)
            self.assertAlmostEqual(float(np.linalg.det(mat)), 1.0, places=6)
            self.assertTrue(np.allclose(mat @ mat.T, np.eye(3), atol=1e-6))
        unique = {"axes": [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]],
                  "ambiguity": {"in_plane_eigen_tie": False,
                                "orientation_sign_weak": False}}
        self.assertEqual(len(alternative_frames(unique)), 1)

    def test_grid_phase_is_opt_in_and_recorded(self):
        parts = _tilted()
        d0 = analyze_with_canonical_frame(parts, resolution=8)
        d1 = analyze_with_canonical_frame(parts, resolution=8, grid_phase=(0.5, 0.5, 0.5))
        self.assertEqual(d0["grid"]["grid_phase"], [0.0, 0.0, 0.0])
        self.assertEqual(d1["grid"]["grid_phase"], [0.5, 0.5, 0.5])
        self.assertGreater(d1["grid"]["occupied_cells"], 0)
        # Explicit zero phase stays behaviorally identical.
        z = analyze_with_canonical_frame(parts, resolution=8,
                                         grid_phase=(0.0, 0.0, 0.0))
        self.assertEqual(z["grid"]["occupied_cells"], d0["grid"]["occupied_cells"])

    def test_round15_report_contract(self):
        data = json.loads((ROOT / "docs/archive/zero-rule-line/zero-rule-multiscale-invariance-study.json")
                          .read_text(encoding="utf-8"))
        s = data["summary"]
        self.assertEqual(s["expression_models"], 12)
        self.assertEqual(len(data["mesh_expression_invariance"]["summary"]["by_perturbation"]),
                         len(EXPRESSIONS))
        self.assertEqual(s["rigid_rotation_S_mean"], 1.0)
        self.assertEqual(data["multiscale_sampling"]["summary"]["models"], 12)
        self.assertEqual(data["resolution_convergence"]["summary"]["models"], 6)
        self.assertIn("64", data["resolution_convergence"]["summary"][
            "mean_S_vs_res16_by_resolution"])
        self.assertEqual(data["forbidden_token_hits"], [])
        self.assertFalse(data["production_untouched"]["shadow_imports_module"])
        self.assertFalse(data["production_untouched"]["l2_imports_module"])
        self.assertIn("surface_adaptive",
                      data["sampling_modes_and_phase"]["summary"]["modes"])
        self.assertGreater(s["models_requiring_refusal_by_frame_ambiguity"], 0)
        self.assertEqual(data["uncertainty_and_refusal"]["summary"]["models"], 12)
        rows = {r["model"]: r for r in data["multiscale_sampling"]["rows"]}
        self.assertEqual(len(rows), 12)
        self.assertIn("conflicted_count", rows["tilted_support"]["consensus"]["summary"])


if __name__ == "__main__":
    unittest.main()