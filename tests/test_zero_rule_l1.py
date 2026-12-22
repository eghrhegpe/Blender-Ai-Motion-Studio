# test-suite: unit order=46
"""Pure-Python tests for shadow-mode L1 geometry health / thickness / bearing proposals."""
import unittest
from engine import zero_rule_l1 as l1


def box(lo, hi):
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    verts = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
             (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    tris = [(0, 1, 2), (0, 2, 3), (4, 6, 5), (4, 7, 6),
            (0, 4, 5), (0, 5, 1), (1, 5, 6), (1, 6, 2),
            (2, 6, 7), (2, 7, 3), (3, 7, 4), (3, 4, 0)]
    return {"vertices": verts, "triangles": tris}


class ZeroRuleL1Tests(unittest.TestCase):
    def codes(self, parts):
        return {s["code"]: s for s in l1.analyze_l1(parts)["suggestions"]}

    def test_healthy_chair_like_parts(self):
        parts = [box((-1, -1, 1), (1, 1, 1.2)), box((.7, .7, 0), (.9, .9, 1))]
        s = self.codes(parts)
        self.assertTrue(s["base_geometry_health"]["ok"])
        self.assertTrue(s["local_thickness"]["ok"])
        self.assertTrue(s["bearing_surface"]["ok"])
        self.assertEqual(s["bearing_surface"]["evidence"]["selected"], "part_1")
        self.assertFalse(s["base_geometry_health"]["blocking"])

    def test_thin_plate_is_flagged_with_evidence(self):
        parts = [box((-1, -1, 1), (1, 1, 1.015))]
        s = self.codes(parts)["local_thickness"]
        self.assertFalse(s["ok"])
        self.assertEqual(s["evidence"]["thin_parts"], ["part_1"])
        self.assertLess(s["evidence"]["min_aspect"], 0.02)

    def test_non_finite_and_degenerate_parts_fail_health(self):
        p = box((0, 0, 0), (1, 1, 1))
        p["vertices"][0] = (float("nan"), 0, 0)
        s = self.codes([p, box((0, 0, 0), (0, 0, 0))])
        self.assertFalse(s["base_geometry_health"]["ok"])
        self.assertEqual(len(s["base_geometry_health"]["evidence"]["bad_parts"]), 2)

    def test_part_order_does_not_change_geometry_verdicts(self):
        parts = [box((-1, -1, 1), (1, 1, 1.2)), box((.7, .7, 0), (.9, .9, 1))]
        a = self.codes(parts)
        b = self.codes(list(reversed(parts)))
        self.assertEqual(a["local_thickness"]["ok"], b["local_thickness"]["ok"])
        self.assertEqual(a["bearing_surface"]["evidence"]["selected_thickness"],
                         b["bearing_surface"]["evidence"]["selected_thickness"])


if __name__ == "__main__":
    unittest.main()
