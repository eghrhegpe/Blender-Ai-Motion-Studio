# test-suite: unit order=57

import math
import unittest

import numpy as np

from engine import zero_rule_l1 as zl1
from engine import zero_rule_l2 as zl2
from scripts import zero_rule_geometry_identity_stress as r6
from scripts import zero_rule_overhead_attachment_stress as r10
from scripts import zero_rule_shadow as zsh
from scripts.zero_rule_stress import _box_part, rot_matrix, transform_parts


class ZeroRuleRound10Tests(unittest.TestCase):
    def test_overhead_attachment_four_states_and_existing_verdicts_intact(self):
        hang = r10.suspended_board_parts()
        base = zsh.analyze_parts(hang)
        by = r6._by_code(base)
        self.assertEqual(by["overhead_attachment"]["status"], "pass")
        self.assertEqual(by["support_structure"]["status"], "not_applicable")
        self.assertEqual(by["overhead_attachment"]["evidence"]["applicability"],
                         "contact_chain_above_bearing")
        near = r10._by_code(zsh.analyze_parts(r10._shift_overhead(hang, 0.05)))
        self.assertEqual(near["overhead_attachment"]["status"], "uncertain")
        far = r10._by_code(zsh.analyze_parts(r10._shift_overhead(hang, 0.30)))
        self.assertEqual(far["overhead_attachment"]["status"], "fail")
        table = r10._by_code(zsh.analyze_parts(r10.structural_fixture()))
        self.assertNotIn("overhead_attachment", table)
        self.assertEqual(table["support_structure"]["evidence"]["overhead_attachment"]["status"],
                         "not_applicable")

    def test_grounded_base_with_mounted_parts_keeps_round8_contract(self):
        by = r10._by_code(zsh.analyze_parts(r10._grounded_base_mounted()))
        for code in ("support_structure", "grounding", "part_connection"):
            self.assertEqual(by[code]["status"], "not_applicable", code)
        self.assertEqual(by["overhead_attachment"]["status"], "pass")

    def test_overhead_attachment_is_rigid_and_scale_invariant(self):
        hang = r10.suspended_board_parts()
        R = rot_matrix(rx=math.radians(35), ry=math.radians(20), rz=math.radians(70))
        up = tuple(float(x) for x in (R @ np.array([0.0, 0.0, 1.0])))
        rot = zsh.analyze_parts(transform_parts(hang, matrix=R, translate=(2, -1, 0.5)), up=up)
        self.assertEqual(r10._by_code(rot)["overhead_attachment"]["status"], "pass")
        scaled = zsh.analyze_parts(transform_parts(hang, scale=2.5))
        self.assertEqual(r10._by_code(scaled)["overhead_attachment"]["status"], "pass")

    def test_thresholds_shadow_and_no_new_always_on_code(self):
        self.assertEqual(zl1.PLATE_ASPECT_MAX, 0.15)
        self.assertEqual(zl2.CONTACT_FRAC, 0.01)
        self.assertEqual(zl2.NEAR_GAP_FACTOR, 5.0)
        res = zsh.analyze_parts([_box_part("shell", (-1, -1, 0), (1, 1, 0.2))])
        self.assertFalse(res["blocking"])
        self.assertEqual({s["code"] for s in res["suggestions"]},
                         {"base_geometry_health", "local_thickness", "local_wall_thickness",
                          "bearing_surface", "support_structure", "grounding", "part_connection"})


if __name__ == "__main__":
    unittest.main()
