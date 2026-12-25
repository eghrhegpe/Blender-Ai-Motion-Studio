# test-suite: unit geometry order=47
"""E9: skeleton-derived knee hinge axis and popliteal-ease study on the sock."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "docs" / "media" / "evidence" / "body-gt"
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evidence_index import body_gt_path  # noqa: E402



class BodyE9Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ax = json.loads(body_gt_path("" + str("e9_flex_axis.json")).read_text(encoding="utf-8"))
        cls.sl = json.loads(body_gt_path("" + str("e9_slack_sweep.json")).read_text(encoding="utf-8"))["amps"]
        cls.h = json.loads(body_gt_path("" + str("e9_hero_report.json")).read_text(encoding="utf-8"))["poses"]

    def test_hinge_axis_derived_from_skeleton(self):
        self.assertEqual(self.ax["axes"]["lateral_hinge"], [1.0, 0.0, 0.0])
        self.assertEqual(self.ax["flex_sign_about_hinge"], 1.0)
        self.assertAlmostEqual(self.ax["world_alignment"]["hinge_dot_worldX"], 1.0, places=6)
        for deg in ("60", "90", "120"):
            row = self.ax[f"ankle_at_{deg}"]
            self.assertLess(row["diff_mm"], 0.01)          # equals the E7 world-X solution here
            self.assertGreater(row["posterior_m"], 0.1)     # still anatomical flexion
            self.assertGreater(row["dz_m"], 0.1)

    def test_ease_sweep_low_angle_gain(self):
        self.assertEqual(sorted(self.sl, key=float), ["0", "1", "2", "3", "4"])
        base, e2 = self.sl["0"], self.sl["2"]
        self.assertLess(base["60"]["min_clearance_mm"], 0.0)
        self.assertGreater(base["60"]["triangle_intersections_sock_body"], 0)
        self.assertGreater(e2["60"]["min_clearance_mm"], 0.0)
        self.assertEqual(e2["60"]["triangle_intersections_sock_body"], 0)
        self.assertGreater(e2["30"]["min_clearance_mm"], base["30"]["min_clearance_mm"])
        self.assertAlmostEqual(e2["0"]["min_clearance_mm"], base["0"]["min_clearance_mm"], delta=0.01)
        # monotone low-angle improvement
        lows = [self.sl[a]["30"]["min_clearance_mm"] for a in ("0", "1", "2", "3", "4")]
        self.assertEqual(lows, sorted(lows))

    def test_ease_worsens_deep_flexion(self):
        base, e2, e4 = self.sl["0"], self.sl["2"], self.sl["4"]
        self.assertLess(e2["90"]["min_clearance_mm"], base["90"]["min_clearance_mm"])
        self.assertLess(e4["120"]["min_clearance_mm"], base["120"]["min_clearance_mm"])
        self.assertEqual(base["60"]["sock_self_intersections"], 0)
        # fold count at 90 deg stays in the same band regardless of ease
        for a in ("0", "1", "2", "3", "4"):
            self.assertGreater(self.sl[a]["90"]["sock_self_intersections"], 200)
            self.assertLess(self.sl[a]["90"]["sock_self_intersections"], 700)
            self.assertGreater(self.sl[a]["120"]["sock_self_intersections"], 700)
            self.assertLess(self.sl[a]["120"]["sock_self_intersections"], 950)

    def test_hero_scene_numbers(self):
        self.assertEqual(self.h["0"]["sock_self_intersections"], 0)
        self.assertEqual(self.h["30"]["triangle_intersections_sock_body"], 0)
        self.assertGreater(self.h["30"]["min_clearance_mm"], 1.9)
        self.assertEqual(self.h["60"]["triangle_intersections_sock_body"], 0)
        self.assertGreater(self.h["60"]["min_clearance_mm"], 0.5)
        self.assertGreater(self.h["60"]["sock_self_intersections"], 100)
        self.assertLess(self.h["90"]["min_clearance_mm"], -5.0)
        self.assertGreater(self.h["120"]["triangle_intersections_sock_body"], 500)

    def test_evidence_files(self):
        for name in ("e9_remedy_matrix.png", "e9_hero_panel.jpg", "e9_flexion.webp"):
            p = body_gt_path(name)
            self.assertTrue(p.exists(), name)
            self.assertGreater(p.stat().st_size, 50000, name)
        for name in ("e9_flex_axis.json", "e9_slack_sweep.json"):
            p = body_gt_path(name)
            self.assertTrue(p.exists(), name)
            self.assertGreater(p.stat().st_size, 1000, name)


if __name__ == "__main__":
    unittest.main()
