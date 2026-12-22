# test-suite: unit order=56

import math
import unittest

import numpy as np

from scripts import zero_rule_geometry_identity_stress as r6
from scripts import zero_rule_shadow as zsh
from scripts.zero_rule_stress import rot_matrix, transform_parts
from scripts.zero_rule_topology_stress import structural_fixture


class ZeroRuleRound9Tests(unittest.TestCase):
    def test_without_structure_up_intrinsic_frame_is_not_guessed(self):
        framed = zsh.analyze_frames(structural_fixture(), gravity_up=(0, 0, 1))
        fr = framed["frames"]
        self.assertFalse(fr["structure_frame_supplied"])
        self.assertFalse(fr["frame_split"])
        self.assertIsNone(fr["intrinsic"])
        self.assertIsNone(fr["comparison"]["structural_roles_equal"])
        self.assertFalse(framed["blocking"])
        self.assertEqual(framed["mode"], "shadow")
        default = zsh.analyze_parts(structural_fixture())
        self.assertEqual(fr["gravity"]["suggestions"], default["suggestions"])

    def test_tilted_table_reports_intrinsic_and_gravity_separately(self):
        parts = structural_fixture()
        base = r6.role_signature(zsh.analyze_parts(parts))
        R = rot_matrix(rx=math.radians(45))
        structure_up = tuple(float(x) for x in (R @ np.array([0.0, 0.0, 1.0])))
        framed = zsh.analyze_frames(transform_parts(parts, matrix=R),
                                    gravity_up=(0, 0, 1), structure_up=structure_up)
        fr = framed["frames"]
        self.assertTrue(fr["frame_split"])
        intr, grav = fr["intrinsic"], fr["gravity"]
        self.assertEqual(r6.role_signature(intr), base)
        self.assertNotEqual(r6.role_signature(grav), base)
        cmp = fr["comparison"]
        self.assertFalse(cmp["structural_roles_equal"])
        self.assertEqual(cmp["intrinsic_roles"]["bearing"], "part_1")
        self.assertEqual(cmp["gravity_roles"]["bearing"], "part_4")
        self.assertIn("bearing", cmp["divergent_role_keys"])
        for result in (intr, grav):
            self.assertFalse(result["blocking"])
            for s in result["suggestions"]:
                self.assertIn(s["status"], r6.VALID_STATES)
                self.assertEqual(s["mode"], "shadow")
                self.assertFalse(s["blocking"])

    def test_yaw_has_no_frame_split_and_keeps_roles_equal(self):
        parts = structural_fixture()
        base = r6.role_signature(zsh.analyze_parts(parts))
        R = rot_matrix(rz=math.radians(90))
        structure_up = tuple(float(x) for x in (R @ np.array([0.0, 0.0, 1.0])))
        framed = zsh.analyze_frames(transform_parts(parts, matrix=R),
                                    gravity_up=(0, 0, 1), structure_up=structure_up)
        fr = framed["frames"]
        self.assertFalse(fr["frame_split"])
        self.assertTrue(fr["structure_frame_supplied"])
        self.assertIsNotNone(fr["intrinsic"])
        self.assertEqual(fr["comparison"]["divergent_codes"], [])
        self.assertTrue(fr["comparison"]["structural_roles_equal"])
        self.assertEqual(r6.role_signature(fr["gravity"]), base)
        self.assertEqual(r6.role_signature(fr["intrinsic"]), base)


if __name__ == "__main__":
    unittest.main()
