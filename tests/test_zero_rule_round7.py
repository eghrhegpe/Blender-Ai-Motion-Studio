# test-suite: unit order=54

import copy
import math
import unittest

from scripts import zero_rule_geometry_identity_stress as r6
from scripts import zero_rule_shadow as zsh
from scripts import zero_rule_structure_fix_stress as r7
from scripts.zero_rule_stress import rot_matrix, transform_parts
from scripts.zero_rule_topology_stress import structural_fixture
from engine import zero_rule_l1 as zl1
from engine import zero_rule_l2 as zl2
import numpy as np


class ZeroRuleRound7Tests(unittest.TestCase):
    def test_co_rotated_rotation_sweep_keeps_roles_on_fixture(self):
        base = structural_fixture()
        base_role = r6.role_signature(zsh.analyze_parts(base))
        for kw in ({"rx": 30}, {"rx": 45}, {"ry": 45}, {"ry": 60},
                   {"rz": 45}, {"rz": 90}, {"rz": 135}):
            R = rot_matrix(**{k: math.radians(v) for k, v in kw.items()})
            up = tuple(float(x) for x in (R @ np.array([0.0, 0.0, 1.0])))
            res = zsh.analyze_parts(transform_parts(base, matrix=R), up=up)
            self.assertEqual(r6.role_signature(res), base_role, kw)

    def test_composite_tiles_beat_larger_single_beam(self):
        base = structural_fixture()
        tiles = r6._split_bearing_tiles(base[0], 2, 2)
        parts = tiles + copy.deepcopy(base[1:])
        res = zsh.analyze_parts(parts)
        by = r6._by_code(res)
        bs = by["bearing_surface"]["evidence"]
        ss = by["support_structure"]["evidence"]
        self.assertEqual(bs["selected"], "part_1")
        self.assertEqual(ss["bearing_group"], ["part_1", "part_2", "part_3", "part_4"])
        self.assertEqual(len(ss["supports"]), 1)
        self.assertEqual(len(ss["supports"][0]["members"]), 3)
        self.assertEqual(bs["clusters"][0]["total_horizontal_area"], 8.0)
        self.assertTrue(all(by[c]["status"] == "pass"
                            for c in ("bearing_surface", "support_structure",
                                      "part_connection", "grounding")))
        # each tile is smaller than the beam; only the cluster total wins
        self.assertTrue(all(a < 3.25 for a in [
            c["area"] for c in bs["candidates"] if c["part"] in {"part_1", "part_2", "part_3", "part_4"}]))

    def test_aabb_overlap_is_not_exact_contact(self):
        ablation = r7.exact_contact_ablation()
        self.assertTrue(ablation["passed"])
        self.assertEqual(ablation["aabb_gap_m"], 0.0)
        self.assertGreater(ablation["exact_surface_gap_m"], ablation["contact_tolerance_m"])
        self.assertEqual(ablation["support_members"], ["part_2"])
        self.assertFalse(ablation["floating_diamond_joined_support"])

    def test_detector_thresholds_and_shadow_contract_unchanged(self):
        self.assertEqual(zl1.PLATE_ASPECT_MAX, 0.15)
        self.assertEqual(zl1.THIN_ASPECT_MIN, 0.02)
        self.assertEqual(zl1.HORIZONTAL_PLATE_MAX, 0.15)
        self.assertEqual(zl1.THIN_WALL_RATIO_MIN, 0.015)
        self.assertEqual(zl2.GROUND_FRAC, 0.02)
        self.assertEqual(zl2.CONTACT_FRAC, 0.01)
        self.assertEqual(zl2.NEAR_GAP_FACTOR, 5.0)
        res = zsh.analyze_parts(structural_fixture())
        self.assertFalse(res["blocking"])
        self.assertEqual(res["mode"], "shadow")
        for s in res["suggestions"]:
            self.assertIn(s["status"], r6.VALID_STATES)
            self.assertFalse(s["blocking"])
            self.assertEqual(s["mode"], "shadow")


if __name__ == "__main__":
    unittest.main()
