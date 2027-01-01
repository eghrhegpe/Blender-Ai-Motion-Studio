# test-suite: unit order=61
import json
import math
import unittest
from pathlib import Path

import numpy as np

from engine.zero_rule_geometry_evidence import analyze_geometry_evidence
from engine.zero_rule_representation_invariance import (
    analyze_with_canonical_frame, canonical_body_frame, structural_signature)
from engine.zero_rule_structure_stability import compare_runs
from scripts.zero_rule_experiment import FORBIDDEN_TOKENS
from scripts.zero_rule_geometry_fixtures import build_fixture
from scripts.zero_rule_geometry_identity_stress import voxel_mesh
from scripts.zero_rule_stress import (
    retriangulate, rot_matrix, subdivide, transform_parts)

ROOT = Path(__file__).resolve().parents[1]


def _tilted():
    return [voxel_mesh("tilted", build_fixture("tilted_support")["cells"])]


class ZeroRuleRound14Tests(unittest.TestCase):
    def test_study_is_standalone_and_production_untouched(self):
        shadow = (ROOT / "scripts/zero_rule_shadow.py").read_text(encoding="utf-8")
        l2 = (ROOT / "engine/zero_rule_l2.py").read_text(encoding="utf-8")
        self.assertNotIn("zero_rule_representation_invariance", shadow)
        self.assertNotIn("zero_rule_representation_invariance", l2)
        source = "\n".join((ROOT / p).read_text(encoding="utf-8") for p in (
            "engine/zero_rule_representation_invariance.py",
            "engine/zero_rule_geometry_evidence.py"))
        self.assertEqual([t for t in FORBIDDEN_TOKENS if t in source], [])
        res = analyze_with_canonical_frame(_tilted(), resolution=10)
        self.assertEqual(res["mode"], "shadow")
        self.assertFalse(res["blocking"])
        self.assertEqual(res["body_frame"]["method"], "canonical_plan_pca")

    def test_canonical_frame_is_rotation_equivariant_on_arbitrary_rotation(self):
        parts = _tilted()
        r = rot_matrix(rx=math.radians(35.0), ry=math.radians(28.0),
                       rz=math.radians(41.0))
        rotated = transform_parts(parts, matrix=r)
        up = tuple(float(v) for v in (r @ np.array([0.0, 0.0, 1.0])))
        f0 = canonical_body_frame(parts)
        f1 = canonical_body_frame(rotated, up_hint=up)
        for k in range(3):
            expected = r @ np.array(f0["axes"][k], float)
            actual = np.array(f1["axes"][k], float)
            self.assertGreater(abs(float(expected @ actual)), 0.999)
        base = analyze_with_canonical_frame(parts, resolution=12)
        rot = analyze_with_canonical_frame(rotated, resolution=12, up_hint=up)
        cmp = compare_runs(base, parts, rot, rotated)
        self.assertEqual(cmp["S"], 1.0)
        self.assertEqual(cmp["role_changes"], 0)
        self.assertEqual(structural_signature(base)["roles"],
                         structural_signature(rot)["roles"])
        # The old default in-plane axis order still drifts on this perturbation.
        old_base = analyze_geometry_evidence(parts, resolution=12)
        old_rot = analyze_geometry_evidence(rotated, resolution=12, up_hint=up)
        old_cmp = compare_runs(old_base, parts, old_rot, rotated)
        self.assertLess(old_cmp["S"], 1.0)
        # Ambiguity flags are explicit data, not hidden assumptions.
        self.assertIn("in_plane_eigen_tie", f0["ambiguity"])
        self.assertIn("orientation_sign_weak", f0["ambiguity"])

    def test_translation_retriangulation_and_subdivision_keep_tilted_identity(self):
        parts = _tilted()
        base = analyze_with_canonical_frame(parts, resolution=12)
        moved = transform_parts(parts, translate=(7.5, -4.25, 3.0))
        moved_res = analyze_with_canonical_frame(moved, resolution=12)
        self.assertEqual(compare_runs(base, parts, moved_res, moved)["S"], 1.0)
        for variant in (retriangulate(parts), subdivide(parts)):
            vres = analyze_with_canonical_frame(variant, resolution=12)
            cmp = compare_runs(base, parts, vres, variant)
            self.assertEqual(cmp["role_changes"], 0)
            self.assertGreaterEqual(cmp["S"], 0.8)
            self.assertEqual(structural_signature(base)["roles"],
                             structural_signature(vres)["roles"])

    def test_round14_report_contract(self):
        data = json.loads((ROOT / "docs/archive/zero-rule-line/zero-rule-representation-invariance-study.json")
                          .read_text(encoding="utf-8"))
        s = data["summary"]
        self.assertEqual(s["models"], 10)
        self.assertEqual(s["comparisons_total"], 60)
        self.assertEqual(s["rotation_canonical_frame_S_mean"], 1.0)
        self.assertEqual(s["rigid_translation_S_mean"] if "rigid_translation_S_mean" in s
                         else s["by_perturbation"]["translation"]["S_mean"], 1.0)
        self.assertLess(s["rotation_old_estimator_S_mean"], 1.0)
        self.assertGreaterEqual(s["rotation_canonical_improved_models"], 1)
        self.assertLess(s["by_perturbation"]["resolution_shift"]["S_mean"],
                        s["by_perturbation"]["rotation"]["S_mean"])
        self.assertEqual(data["forbidden_token_hits"], [])
        self.assertFalse(data["production_untouched"]["shadow_imports_module"])
        self.assertFalse(data["production_untouched"]["l2_imports_module"])
        rows = {r["model"]: r for r in data["representation_invariance"]["rows"]}
        self.assertEqual(len(rows), 10)
        self.assertEqual(rows["tilted_support"]["variants"]["rotation"]["S"], 1.0)
        self.assertLess(rows["tilted_support"]["rotation_old_frame"]["S"], 1.0)
        self.assertEqual(rows["adjacent_decoration"]["variants"]["rotation"]["S"], 1.0)
        self.assertTrue(rows["welded_table"]["baseline"]["ambiguity"]["in_plane_eigen_tie"])
        self.assertIn("known_courses", s["by_group"])
        self.assertIn("unseen_models", s["by_group"])
        self.assertEqual(s["by_group"]["unseen_models"]["models"], 3)


if __name__ == "__main__":
    unittest.main()