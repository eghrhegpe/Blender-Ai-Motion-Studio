# test-suite: unit order=50
import unittest

from scripts import zero_rule_shadow as zsh
from scripts import zero_rule_stress as zss
from scripts import zero_rule_topology_stress as ztopo
from scripts import zero_rule_perf as zperf


def _plate_leg():
    plate = zss._box_part("plate", (-1.0, -1.0, 1.0), (1.0, 1.0, 1.2))
    leg = zss._box_part("leg", (-0.9, -0.9, 0.0), (-0.7, -0.7, 1.0))
    return [plate, leg]


def _shift_bearing(dz):
    parts = _plate_leg()
    for v in parts[0]["vertices"]:
        v[2] += dz
    return parts


def _relation(parts):
    res = zsh.analyze_parts(parts)
    conn = next(s for s in res["suggestions"] if s["code"] == "part_connection")
    return conn["ok"], conn["evidence"]["gaps"][0]


class ZeroRuleTopologyTests(unittest.TestCase):
    def test_solid_relation_classes_on_contact_penetration_and_gaps(self):
        tol = _relation(_plate_leg())[1]["relation_detail"]["penetration_tolerance_m"]
        self.assertEqual(_relation(_plate_leg())[1]["relation"], "touching")
        shallow = _relation(_shift_bearing(-0.3 * tol))
        self.assertTrue(shallow[0])
        self.assertEqual(shallow[1]["relation"], "shallow_penetration")
        deep = _relation(_shift_bearing(-3.0 * tol))
        self.assertTrue(deep[0])
        self.assertEqual(deep[1]["relation"], "deep_embedding")
        near = _relation(_shift_bearing(0.03))
        self.assertFalse(near[0])
        self.assertEqual(near[1]["relation"], "near_gap")
        far = _relation(_shift_bearing(0.2))
        self.assertFalse(far[0])
        self.assertEqual(far[1]["relation"], "far_gap")

    def test_through_plate_penetration_is_deep_embedding(self):
        plate = zss._box_part("plate", (-1, -1, 1.0), (1, 1, 1.2))
        leg = zss._box_part("leg", (-0.9, -0.9, 0.0), (-0.7, -0.7, 1.4))
        ok, gap = _relation([plate, leg])
        self.assertTrue(ok)
        self.assertEqual(gap["relation"], "deep_embedding")
        self.assertGreater(gap["relation_detail"]["penetration_depth_m"], 0.01)

    def test_wall_proxy_flags_thin_nonconvex_shell_but_not_thick_shell(self):
        thin = ztopo.hollow_open_box_part("shell", (0.6, 0.5, 0.4), 0.008)
        thick = ztopo.hollow_open_box_part("shell", (0.6, 0.5, 0.4), 0.04)
        r_thin = zsh.analyze_parts([thin])
        r_thick = zsh.analyze_parts([thick])
        w_thin = next(s for s in r_thin["suggestions"] if s["code"] == "local_wall_thickness")
        w_thick = next(s for s in r_thick["suggestions"] if s["code"] == "local_wall_thickness")
        self.assertFalse(w_thin["ok"])
        self.assertTrue(w_thick["ok"])
        self.assertIsNotNone(w_thin["evidence"]["min_ratio"])

    def test_open_sheet_wall_unmeasured_does_not_fail_wall_code(self):
        r = zsh.analyze_parts([ztopo.open_sheet_part()])
        wall = next(s for s in r["suggestions"] if s["code"] == "local_wall_thickness")
        self.assertTrue(wall["ok"])
        self.assertIsNone(wall["evidence"]["min_ratio"])
        self.assertLessEqual(wall["confidence"], 0.3)

    def test_split_leg_split_beam_and_merged_role_keep_verdicts(self):
        out = ztopo.structural_experiments()
        self.assertTrue(all(c["ok"] for c in out["cases"]), out["cases"])
        self.assertTrue(all(out["cases"][0]["signature"].values()))

    def test_percentile_helper(self):
        self.assertEqual(zperf.pct([1.0, 2.0, 3.0, 4.0], 0.5), 2.5)
        self.assertEqual(zperf.pct([5.0], 0.95), 5.0)


if __name__ == "__main__":
    unittest.main()
