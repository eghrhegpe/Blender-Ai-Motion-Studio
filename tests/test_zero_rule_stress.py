# test-suite: unit order=49
import math
import unittest

import numpy as np

from engine.zero_rule_l1 import analyze_l1
from engine.zero_rule_l2 import analyze_l2
from scripts import zero_rule_shadow as zsh
from scripts import zero_rule_stress as zss


def plate_and_leg():
    plate = zss._box_part("plate", (-1.0, -1.0, 1.0), (1.0, 1.0, 1.2))
    leg = zss._box_part("leg", (-0.9, -0.9, 0.0), (-0.7, -0.7, 1.0))
    return [plate, leg]


def signature(result):
    return {s["code"]: s["ok"] for s in result["suggestions"]}


class ZeroRuleStressTests(unittest.TestCase):
    def test_geometry_invariance_yaw_translate_scale_rename(self):
        parts = plate_and_leg()
        base = zsh.analyze_parts(parts)
        self.assertTrue(all(signature(base).values()), signature(base))
        cases = [
            zss.transform_parts(parts, matrix=zss.rot_matrix(rz=math.radians(37))),
            zss.transform_parts(parts, translate=(3.2, -1.7, 4.5)),
            zss.transform_parts(parts, scale=1.7),
            zss.transform_parts(parts, scale=0.37),
            zss.transform_parts(parts, rename=True),
        ]
        for transformed in cases:
            res = zsh.analyze_parts(transformed)
            self.assertEqual(signature(res), signature(base))
            self.assertEqual(zss.risk_vector(res), zss.risk_vector(base))

    def test_arbitrary_3d_rotation_with_transformed_up_is_invariant(self):
        parts = plate_and_leg()
        base = zsh.analyze_parts(parts)
        m = zss.rot_matrix(math.radians(24), math.radians(-17), math.radians(38))
        up = tuple((m @ np.array([0.0, 0.0, 1.0])).tolist())
        res = zsh.analyze_parts(zss.transform_parts(parts, matrix=m, translate=(1, -2, 0.5)), up=up)
        self.assertEqual(signature(res), signature(base))

    def test_retriangulate_and_subdivide_keep_verdicts(self):
        parts = plate_and_leg()
        base = signature(zsh.analyze_parts(parts))
        self.assertEqual(signature(zsh.analyze_parts(zss.retriangulate(parts))), base)
        self.assertEqual(signature(zsh.analyze_parts(zss.subdivide(parts))), base)

    def test_split_bearing_fragments_form_one_composite_bearing(self):
        left = zss._box_part("left", (-1.0, -1.0, 1.0), (0.0, 1.0, 1.2))
        right = zss._box_part("right", (0.0, -1.0, 1.0), (1.0, 1.0, 1.2))
        leg_l = zss._box_part("leg_l", (-0.9, -0.9, 0.0), (-0.7, -0.7, 1.0))
        leg_r = zss._box_part("leg_r", (0.7, 0.7, 0.0), (0.9, 0.9, 1.0))
        res = zsh.analyze_parts([left, right, leg_l, leg_r])
        by_code = {s["code"]: s for s in res["suggestions"]}
        self.assertTrue(by_code["part_connection"]["ok"], by_code["part_connection"])
        self.assertEqual(by_code["support_structure"]["evidence"]["bearing_group"],
                         ["part_1", "part_2"])

    def test_exact_surface_contact_used_when_parts_supplied(self):
        parts = plate_and_leg()
        l1 = analyze_l1(parts)
        l2 = analyze_l2(l1["metrics"], parts=parts)
        conn = next(s for s in l2["suggestions"] if s["code"] == "part_connection")
        self.assertEqual(conn["evidence"]["gaps"][0]["method"], "triangle_bvh")

    def test_counterfactual_thickness_and_gap_scores_are_monotonic(self):
        parts = plate_and_leg()
        base = zsh.analyze_parts(parts)
        risks, oks = [], []
        for f in (1.0, 0.5, 0.25, 0.15, 0.05):
            res = zsh.analyze_parts(zss.compress_bearing(parts, base, f))
            s = {x["code"]: x for x in res["suggestions"]}
            oks.append(s["local_thickness"]["ok"])
            risks.append(s["local_thickness"]["evidence"]["risk_score"])
        self.assertTrue(oks[0])
        self.assertFalse(oks[-1])
        self.assertEqual(sum(1 for a, b in zip(oks, oks[1:]) if a != b), 1)
        self.assertEqual(risks, sorted(risks))

        gaps, gok = [], []
        for d in (0.0, 0.02, 0.05, 0.1):
            res = zsh.analyze_parts(zss.translate_bearing(parts, base, d))
            s = {x["code"]: x for x in res["suggestions"]}
            gok.append(s["part_connection"]["ok"])
            gaps.append(max(g["risk_score"] for g in s["part_connection"]["evidence"]["gaps"]))
        self.assertTrue(gok[0])
        self.assertFalse(gok[-1])
        self.assertEqual(gaps, sorted(gaps))


if __name__ == "__main__":
    unittest.main()
