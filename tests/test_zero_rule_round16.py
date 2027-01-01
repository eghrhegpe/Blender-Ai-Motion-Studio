# test-suite: unit order=63
import json
import unittest
from pathlib import Path

import numpy as np

from engine.zero_rule_mesh_expressions import (
    apply_expression, local_refine, mesh_quality_diagnostics,
    nonconforming_reference, nonuniform_subdivide, surface_hausdorff)
from engine.zero_rule_multiscale_consensus import consensus_from_observations
from engine.zero_rule_representation_invariance import alternative_frames
from scripts.zero_rule_experiment import FORBIDDEN_TOKENS
from scripts.zero_rule_geometry_fixtures import build_fixture
from scripts.zero_rule_geometry_identity_stress import voxel_mesh

ROOT = Path(__file__).resolve().parents[1]


def _tilted():
    return [voxel_mesh("tilted", build_fixture("tilted_support")["cells"])]


def _comp(cid, kind, center, size=(0.2, 0.2, 0.2), points=None):
    if points is None:
        points = [center, (center[0] + 0.005, center[1], center[2])]
    return {"component_id": cid, "component_kind": kind, "role_status": "uniform",
            "region_ids": [cid], "region_count": 1, "triangle_witness_count": 1,
            "witnesses_preserved": True, "center": np.array(center, float),
            "size": np.array(size, float), "points": np.asarray(points, float)}


def _obs(res, comps):
    return {"resolution": res, "elapsed_ms": 1.0, "components": comps}


class ZeroRuleRound16Tests(unittest.TestCase):
    def test_round16_is_standalone_and_production_untouched(self):
        shadow = (ROOT / "scripts/zero_rule_shadow.py").read_text(encoding="utf-8")
        l2 = (ROOT / "engine/zero_rule_l2.py").read_text(encoding="utf-8")
        for name in ("zero_rule_multiscale_consensus", "zero_rule_mesh_expressions",
                     "zero_rule_representation_invariance"):
            self.assertNotIn(name, shadow)
            self.assertNotIn(name, l2)
        source = "\n".join((ROOT / p).read_text(encoding="utf-8") for p in (
            "engine/zero_rule_multiscale_consensus.py",
            "engine/zero_rule_mesh_expressions.py",
            "engine/zero_rule_representation_invariance.py"))
        self.assertEqual([t for t in FORBIDDEN_TOKENS if t in source], [])

    def test_consensus_missing_scale_refusal_and_duplicate_rejection(self):
        A, B = "bearing_surface", "support_column"
        # A|A|A|A -> unanimous
        out = consensus_from_observations([_obs(r, [_comp(0, A, (0.5, 0.5, 0.5))])
                                           for r in (16, 18, 24, 32)])
        c = out["components"][0]
        self.assertEqual((c["status"], c["consensus_kind"], c["withheld"]),
                         ("unanimous", A, False))
        self.assertEqual(out["summary"]["full_support_clusters"], 1)

        # A|A|missing|missing -> unanimous_partial but withheld, candidates kept
        out = consensus_from_observations([
            _obs(16, [_comp(0, A, (0.5, 0.5, 0.5))]),
            _obs(18, [_comp(0, A, (0.5, 0.5, 0.5))]),
            _obs(24, []), _obs(32, [])])
        c = out["components"][0]
        self.assertEqual((c["status"], c["consensus_kind"], c["withheld"]),
                         ("unanimous_partial", None, True))
        self.assertEqual(c["kind_candidates"], [A])
        self.assertEqual(c["kind_counts"], {A: 2})
        self.assertEqual(c["missing_resolutions"], [24, 32])
        self.assertEqual(out["summary"]["unanimous_count"], 0)

        # A|B|A|A -> conflicted, no majority vote
        out = consensus_from_observations([
            _obs(16, [_comp(0, A, (0.5, 0.5, 0.5))]),
            _obs(18, [_comp(0, B, (0.5, 0.5, 0.5))]),
            _obs(24, [_comp(0, A, (0.5, 0.5, 0.5))]),
            _obs(32, [_comp(0, A, (0.5, 0.5, 0.5))])])
        c = out["components"][0]
        self.assertEqual((c["status"], c["consensus_kind"], c["withheld"]),
                         ("conflicted", None, True))
        self.assertEqual(c["kind_counts"], {A: 3, B: 1})

        # A|missing|missing|missing -> single-scale withheld
        out = consensus_from_observations([
            _obs(16, [_comp(0, A, (0.5, 0.5, 0.5))]),
            _obs(18, []), _obs(24, []), _obs(32, [])])
        c = out["components"][0]
        self.assertEqual((c["status"], c["consensus_kind"], c["withheld"]),
                         ("withheld_single_scale", None, True))

        # Duplicate resolution is rejected rather than counted as two pieces of evidence.
        with self.assertRaises(ValueError):
            consensus_from_observations([
                _obs(16, [_comp(0, A, (0.5, 0.5, 0.5))]),
                _obs(16, [_comp(1, A, (0.5, 0.5, 0.5))])])

    def test_alternative_frames_are_right_handed_rotations_only(self):
        frame = {"axes": [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]],
                 "ambiguity": {"in_plane_eigen_tie": True,
                               "orientation_sign_weak": True}}
        alts = alternative_frames(frame)
        self.assertEqual([a["label"] for a in alts],
                         ["base", "rotate_180", "rotate_90", "rotate_minus_90"])
        for alt in alts:
            mat = np.asarray(alt["axes"], float)
            self.assertAlmostEqual(float(np.linalg.det(mat)), 1.0, places=6)
            self.assertTrue(np.allclose(mat @ mat.T, np.eye(3), atol=1e-6))
            self.assertTrue(np.allclose(np.linalg.norm(mat, axis=1), 1.0, atol=1e-6))
            self.assertAlmostEqual(alt["determinant"], 1.0, places=6)
        unique = {"axes": [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]],
                  "ambiguity": {"in_plane_eigen_tie": False,
                                "orientation_sign_weak": False}}
        self.assertEqual([a["label"] for a in alternative_frames(unique)], ["base"])

    def test_conforming_refinement_has_no_tjunction_and_preserves_surface(self):
        parts = _tilted()
        base_q = mesh_quality_diagnostics(parts)
        self.assertTrue(base_q["conforming"])
        for name, fn in (("nonuniform", nonuniform_subdivide),
                         ("local", local_refine),
                         ("retri", lambda p: apply_expression(p, "random_retriangulation"))):
            variant = fn(parts)
            q = mesh_quality_diagnostics(variant)
            self.assertTrue(q["conforming"], name)
            self.assertEqual(q["tjunction_count"], 0, name)
            self.assertEqual(q["nonmanifold_edge_count"], 0, name)
            haus = surface_hausdorff(parts, variant)
            self.assertIsNotNone(haus)
            self.assertLess(haus, 1e-7, name)
        # Old non-conforming reference intentionally exposes T-junctions (detector sanity).
        bad = nonconforming_reference(parts)
        bad_q = mesh_quality_diagnostics(bad)
        self.assertFalse(bad_q["conforming"])
        self.assertGreater(bad_q["tjunction_count"], 0)

    def test_matching_is_order_independent_and_refuses_split_merge(self):
        # Two adjacent same-kind clusters stay separate but are withheld by proximity.
        obs = [_obs(r, [_comp(0, "support_column", (0.42, 0.5, 0.5), (0.15, 0.15, 0.4)),
                         _comp(1, "support_column", (0.58, 0.5, 0.5), (0.15, 0.15, 0.4))])
               for r in (16, 24)]
        out = consensus_from_observations(obs)
        self.assertEqual(out["summary"]["cluster_count"], 2)
        self.assertTrue(all(c["status"] == "withheld_split_merge" for c in out["components"]))
        self.assertTrue(all(c["withheld"] for c in out["components"]))

        # High-res split / low-res merge must be withheld, not promoted to a confident kind.
        split = consensus_from_observations([
            _obs(16, [_comp(0, "mounted_mass", (0.50, 0.5, 0.5), (0.3, 0.3, 0.3))]),
            _obs(24, [_comp(0, "mounted_mass", (0.42, 0.5, 0.5), (0.12, 0.12, 0.12)),
                      _comp(1, "mounted_mass", (0.58, 0.5, 0.5), (0.12, 0.12, 0.12))])])
        self.assertTrue(all(c["withheld"] for c in split["components"]))
        merge = consensus_from_observations([
            _obs(16, [_comp(0, "mounted_mass", (0.42, 0.5, 0.5), (0.12, 0.12, 0.12)),
                      _comp(1, "mounted_mass", (0.58, 0.5, 0.5), (0.12, 0.12, 0.12))]),
            _obs(24, [_comp(0, "mounted_mass", (0.50, 0.5, 0.5), (0.3, 0.3, 0.3))])])
        self.assertTrue(all(c["withheld"] for c in merge["components"]))

        # Size + witness disambiguation is invariant under input list order.
        c16 = [_comp(0, "support_column", (0.45, 0.5, 0.5), (0.35, 0.1, 0.1),
                     [(0.45, 0.5, 0.5), (0.42, 0.5, 0.5)]),
               _comp(1, "support_column", (0.55, 0.5, 0.5), (0.08, 0.08, 0.08),
                     [(0.55, 0.5, 0.5), (0.56, 0.5, 0.5)])]
        c24 = list(reversed(c16))
        a = consensus_from_observations([_obs(16, c16), _obs(24, c24)])
        b = consensus_from_observations([_obs(24, list(reversed(c24))),
                                         _obs(16, list(reversed(c16)))])
        key = lambda o: sorted((c["status"], c["consensus_kind"],
                                tuple(c["support_resolutions"]), tuple(c["center"]))
                               for c in o["components"])
        self.assertEqual(key(a), key(b))
        self.assertEqual(a["summary"]["cluster_count"], 2)

        # Same-kind components that swap positions follow spatial location, not IDs.
        swap = consensus_from_observations([
            _obs(16, [_comp(0, "auxiliary_attachment", (0.2, 0.5, 0.5), (0.1, 0.1, 0.1)),
                      _comp(1, "auxiliary_attachment", (0.8, 0.5, 0.5), (0.1, 0.1, 0.1))]),
            _obs(24, [_comp(1, "auxiliary_attachment", (0.2, 0.5, 0.5), (0.1, 0.1, 0.1)),
                      _comp(0, "auxiliary_attachment", (0.8, 0.5, 0.5), (0.1, 0.1, 0.1))])])
        self.assertEqual(swap["summary"]["cluster_count"], 2)
        self.assertEqual(swap["summary"]["unanimous_count"], 2)
        self.assertEqual(sorted(round(c["center"][0], 2) for c in swap["components"]),
                         [0.2, 0.8])

    def test_round16_report_contract(self):
        data = json.loads((ROOT / "docs/archive/zero-rule-line/zero-rule-trustworthiness-study.json")
                          .read_text(encoding="utf-8"))
        s = data["summary"]
        self.assertEqual(s["consensus_contract_passed"], s["consensus_contract_total"])
        self.assertEqual(s["invalid_determinant_candidates"], 0)
        self.assertEqual(s["conforming_nonuniform_tjunctions"], 0)
        self.assertEqual(s["conforming_local_tjunctions"], 0)
        self.assertGreater(s["nonconforming_reference_tjunctions"], 0)
        self.assertLess(s["max_hausdorff_conforming"], 1e-6)
        self.assertEqual(s["matching_counterfactuals_passed"],
                         s["matching_counterfactuals_total"])
        self.assertEqual(data["forbidden_token_hits"], [])
        self.assertFalse(data["training"])
        self.assertFalse(data["blocking"])
        self.assertFalse(data["production_integration"])
        self.assertIn("goblet", data["right_handed_frames"]["summary"]["refusal_models"])
        self.assertEqual(len(data["high_resolution_phase_check"]["models"]), 6)
        for row in data["right_handed_frames"]["rows"]:
            self.assertTrue(row["all_right_handed"], row["model"])
            self.assertTrue(row["all_orthonormal"], row["model"])
        self.assertFalse(data["production_untouched"]["shadow_imports_module"])
        self.assertFalse(data["production_untouched"]["l2_imports_module"])


if __name__ == "__main__":
    unittest.main()