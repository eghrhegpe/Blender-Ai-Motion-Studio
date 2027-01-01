# test-suite: unit order=59
import json
import math
import unittest
from collections import Counter
from pathlib import Path

import numpy as np

from engine.zero_rule_geometry_evidence import (
    analyze_geometry_evidence, estimate_body_axes)
from scripts.zero_rule_experiment import FORBIDDEN_TOKENS
from scripts.zero_rule_geometry_fixtures import (
    curved_arc_cells, table_cells, tilted_support_cells)
from scripts.zero_rule_geometry_identity_stress import voxel_mesh
from scripts.zero_rule_stress import _box_part, rot_matrix, transform_parts

ROOT = Path(__file__).resolve().parents[1]


def _sig(res):
    roles = Counter(r["role"] for r in res["regions"])
    return dict(sorted(roles.items()))


class ZeroRuleRound12Tests(unittest.TestCase):
    def test_study_is_standalone_and_production_untouched(self):
        shadow = (ROOT / "scripts/zero_rule_shadow.py").read_text(encoding="utf-8")
        l2 = (ROOT / "engine/zero_rule_l2.py").read_text(encoding="utf-8")
        self.assertNotIn("zero_rule_geometry_evidence", shadow)
        self.assertNotIn("zero_rule_geometry_evidence", l2)
        source = (ROOT / "engine/zero_rule_geometry_evidence.py").read_text(encoding="utf-8")
        self.assertEqual([t for t in FORBIDDEN_TOKENS if t in source], [])
        res = analyze_geometry_evidence([_box_part("box", (0, 0, 0), (1, 1, 1))], resolution=8)
        self.assertEqual(res["mode"], "shadow")
        self.assertFalse(res["blocking"])
        self.assertFalse(res["integrated_into_zero_rule_l2"])

    def test_body_frame_recovers_rotated_axis_and_probe_preserves_signature(self):
        base_parts = [voxel_mesh("welded", table_cells())]
        for ang in (17.0, 47.0):
            R = rot_matrix(rz=math.radians(ang))
            rotated = transform_parts(base_parts, matrix=R)
            frame = estimate_body_axes(rotated)
            self.assertEqual(frame["method"], "face_normal_clusters")
            up = np.array(frame["up_axis"], float)
            target = R @ np.array([0.0, 0.0, 1.0])
            self.assertGreater(abs(float(up @ target)), 0.995)
        base = analyze_geometry_evidence(base_parts, resolution=20, sampling="interior",
                                         connectivity=4)
        rot30 = transform_parts(base_parts, matrix=rot_matrix(rz=math.radians(30)))
        r30 = analyze_geometry_evidence(rot30, resolution=20, sampling="interior",
                                        connectivity=4)
        self.assertEqual(_sig(base), {"bearing_surface": 1, "support_column": 2,
                                      "connector_brace": 1})
        self.assertEqual(_sig(r30), _sig(base))
        self.assertEqual(
            Counter(q["relation"] for q in r30["relations"]),
            Counter(q["relation"] for q in base["relations"]))

    def test_thin_plate_interior_miss_is_recovered_by_surface_sampling(self):
        plate = _box_part("thin", (-1, -1, 0), (1, 1, 0.03))
        interior = analyze_geometry_evidence([plate], resolution=20, sampling="interior")
        surface = analyze_geometry_evidence([plate], resolution=20, sampling="hybrid",
                                            connectivity=4)
        self.assertIsNone(interior["grid"])
        self.assertEqual(interior["applicability"], "no_interior_or_surface_cells_sampled")
        self.assertEqual(interior["regions"], [])
        self.assertGreater(surface["grid"]["occupied_cells"], 0)
        self.assertEqual(_sig(surface), {"bearing_surface": 1})

    def test_negative_controls_and_evidence_ledger(self):
        arc = analyze_geometry_evidence(
            [voxel_mesh("arc", curved_arc_cells())], resolution=20,
            sampling="interior", connectivity=8)
        self.assertIsNone(arc["primary_bearing_region"])
        self.assertNotIn("bearing_surface", _sig(arc))
        self.assertIn("unresolved", _sig(arc))
        for reg in arc["regions"]:
            self.assertIn("supports", reg["evidence"])
            self.assertIn("opposes", reg["evidence"])
            self.assertIn("coverage", reg["evidence"])
        self.assertIn("low_fill_region_without_structural_contact_evidence",
                      json.dumps(arc["regions"], ensure_ascii=False))

    def test_round12_report_contract(self):
        data = json.loads((ROOT / "docs/archive/zero-rule-line/zero-rule-geometry-representation-study.json").read_text(
            encoding="utf-8"))
        s = data["summary"]
        self.assertEqual(s["experiment_a_rotation"], {"passed": 6, "total": 6})
        self.assertEqual(s["experiment_b_thin"], {"passed": 2, "total": 2})
        self.assertEqual(s["experiment_c_curved"], {"improved": 2, "total": 2})
        self.assertEqual(s["negative_controls"], {"passed": 3, "total": 3})
        self.assertTrue(s["evidence_ledger_complete_all"])
        self.assertTrue(s["all_new_pipeline_regions_witnessed"])
        self.assertFalse(data["production_untouched"]["shadow_imports_module"])
        self.assertFalse(data["production_untouched"]["l2_imports_module"])
        self.assertEqual(data["forbidden_token_hits"], [])
        # Honest boundaries must remain recorded, not smoothed away.
        curved = {r["course"]: r for r in data["experiment_c_curved"]}
        self.assertEqual(curved["cup"]["round11_regions"], 13)
        self.assertEqual(curved["cup"]["round12_regions"], 5)
        self.assertEqual(curved["goblet"]["round12_regions"], 14)
        self.assertEqual(curved["goblet"]["unresolved_count"], 6)
        self.assertIsNone(curved["goblet"]["primary_bearing"])
        neg = {r["case"]: r for r in data["negative_controls"]}
        self.assertEqual(neg["negative_tilted_support_columns"]["support_column_count"], 6)
        self.assertEqual(neg["negative_gusset_like_decoration"]["signature"]["roles"].get(
            "reinforcement", 0), 0)


if __name__ == "__main__":
    unittest.main()
