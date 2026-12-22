# test-suite: unit order=55

import unittest

from engine import zero_rule_l1 as zl1
from engine import zero_rule_l2 as zl2
from scripts import zero_rule_geometry_identity_stress as r6
from scripts import zero_rule_shadow as zsh
from scripts.zero_rule_stress import _box_part


class ZeroRuleRound8Tests(unittest.TestCase):
    def test_single_grounded_plate_is_not_a_structural_failure(self):
        res = zsh.analyze_parts([_box_part("shell", (-1, -1, 0), (1, 1, 0.2))])
        by = r6._by_code(res)
        self.assertEqual(by["bearing_surface"]["status"], "pass")
        for code in ("support_structure", "grounding", "part_connection"):
            self.assertEqual(by[code]["status"], "not_applicable", code)
        ss = by["support_structure"]["evidence"]
        self.assertEqual(ss["applicability"],
                         "bearing_is_ground_contact_without_separate_supports")
        self.assertEqual(ss["supports"], [])
        self.assertTrue(any("below-bearing support check is not applicable" in u
                            for u in by["support_structure"]["uncertainty"]))

    def test_grounded_base_with_mounted_parts_above_is_not_applicable(self):
        base = _box_part("base", (-1, -1, 0), (1, 1, 0.1))
        stem = _box_part("stem", (-0.1, -0.1, 0.1), (0.1, 0.1, 1.0))
        head = _box_part("head", (-0.3, -0.2, 0.8), (0.3, 0.2, 1.0))
        by = r6._by_code(zsh.analyze_parts([base, stem, head]))
        self.assertEqual(by["bearing_surface"]["status"], "pass")
        for code in ("support_structure", "grounding", "part_connection"):
            self.assertEqual(by[code]["status"], "not_applicable", code)
        self.assertEqual(by["support_structure"]["evidence"]["applicability"],
                         "bearing_is_ground_contact_without_separate_supports")

    def test_detached_grounded_supports_still_fail(self):
        plate = _box_part("plate", (-1, -1, 1.0), (1, 1, 1.2))
        leg_l = _box_part("leg_l", (-0.9, -0.9, 0.0), (-0.7, -0.7, 0.8))
        leg_r = _box_part("leg_r", (0.7, -0.9, 0.0), (0.9, -0.7, 0.8))
        res = zsh.analyze_parts([plate, leg_l, leg_r])
        by = r6._by_code(res)
        self.assertEqual(by["support_structure"]["status"], "pass")
        self.assertEqual(by["part_connection"]["status"], "fail")
        self.assertEqual(len(by["support_structure"]["evidence"]["supports"]), 2)
        self.assertTrue(all(g["relation"] != "touching"
                            for g in by["part_connection"]["evidence"]["gaps"]))

    def test_thresholds_shadow_contract_and_no_course_specific_names(self):
        self.assertEqual(zl1.PLATE_ASPECT_MAX, 0.15)
        self.assertEqual(zl1.THIN_ASPECT_MIN, 0.02)
        self.assertEqual(zl1.HORIZONTAL_PLATE_MAX, 0.15)
        self.assertEqual(zl1.THIN_WALL_RATIO_MIN, 0.015)
        self.assertEqual(zl2.GROUND_FRAC, 0.02)
        self.assertEqual(zl2.CONTACT_FRAC, 0.01)
        self.assertEqual(zl2.NEAR_GAP_FACTOR, 5.0)
        res = zsh.analyze_parts([_box_part("shell", (-1, -1, 0), (1, 1, 0.2))])
        self.assertFalse(res["blocking"])
        self.assertEqual(res["mode"], "shadow")
        for s in res["suggestions"]:
            self.assertIn(s["status"], r6.VALID_STATES)
            self.assertFalse(s["blocking"])
            self.assertEqual(s["mode"], "shadow")


if __name__ == "__main__":
    unittest.main()
