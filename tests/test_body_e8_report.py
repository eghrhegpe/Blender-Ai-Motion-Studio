# test-suite: unit geometry order=46
"""E8 knee target shape + MPFB mature-ecosystem probe + sock variable isolation."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "docs" / "media" / "evidence" / "body-gt"
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evidence_index import body_gt_path  # noqa: E402



class BodyE8Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = json.loads(body_gt_path("" + str("e8_mpfb_report.json")).read_text(encoding="utf-8"))
        cls.t = json.loads(body_gt_path("" + str("e8_target_eval_report.json")).read_text(encoding="utf-8"))
        cls.ts = json.loads(body_gt_path("" + str("e8_target_sculpt_report.json")).read_text(encoding="utf-8"))
        cls.sw = json.loads(body_gt_path("" + str("e8_sock_sweep_report.json")).read_text(encoding="utf-8"))["configs"]
        cls.sd = json.loads(body_gt_path("" + str("e8_sock_sd_report.json")).read_text(encoding="utf-8"))["configs"]
        cls.h = json.loads(body_gt_path("" + str("e8_hero_report.json")).read_text(encoding="utf-8"))["poses"]

    def test_mpfb_probe_corrected_flexion_direction(self):
        self.assertEqual(self.m["mpfb"]["flex_world_x_sign"], 1.0)
        self.assertEqual(self.m["mpfb"]["anterior_sign"], -1.0)
        self.assertEqual(self.m["mpfb"]["bones"], 137)
        self.assertEqual(self.m["mpfb"]["verts"], 19158)
        rows = self.m["rows"]
        self.assertTrue(rows["mpfb_flex_+90"]["ankle_moves_posterior"])
        self.assertTrue(rows["mpfb_flex_+120"]["ankle_moves_posterior"])
        self.assertFalse(rows["mpfb_old_-90"]["ankle_moves_posterior"])
        self.assertGreater(rows["mpfb_flex_+90"]["ankle_y_m"], 0.3)
        self.assertLess(rows["mpfb_old_-90"]["ankle_y_m"], -0.3)

    def test_native_masked_cs_target_metrics(self):
        v = self.t["variants"]
        pairs = self.ts["weights_nonzero"]
        self.assertEqual(pairs, [99, 141])
        self.assertAlmostEqual(self.ts["variants"]["T2"]["posed_move_max_mm"], 30.17, delta=0.2)
        self.assertAlmostEqual(v["base"]["90"]["s2_min"], 0.066, delta=0.005)
        self.assertAlmostEqual(v["base"]["90"]["s1_max"], 2.352, delta=0.01)
        self.assertGreater(v["T2"]["90"]["s2_min"], 2.0 * v["base"]["90"]["s2_min"])
        self.assertLess(v["T2"]["90"]["s1_max"], v["base"]["90"]["s1_max"])
        self.assertLess(v["T2"]["60"]["s1_max"], v["base"]["60"]["s1_max"])
        self.assertLess(v["T2"]["120"]["s1_max"], v["base"]["120"]["s1_max"])
        # 120 popliteal is allowed to compress; T2 trades s2_min for less outer stretch
        self.assertLess(v["T2"]["120"]["s2_min"], v["base"]["120"]["s2_min"])

    def test_lbs_sock_gap_and_thickness_sweep(self):
        self.assertEqual(len(self.sw), 8)
        for tag in ("gap0.5_wall2", "gap1_wall2", "gap2_wall2", "gap4_wall2", "gap6_wall2",
                    "gap2_wall0.5", "gap2_wall1", "gap2_wall4"):
            self.assertIn(tag, self.sw)
        p = self.sw["gap0.5_wall2"]["poses"]
        self.assertLess(p["30"]["min_clearance_mm"], 0.0)
        self.assertGreater(p["30"]["triangle_intersections_sock_body"], 0)
        # gap controls clearance at 60 deg; thickness does not change inner clearance at 60
        self.assertLess(self.sw["gap2_wall2"]["poses"]["60"]["min_clearance_mm"], 0.0)
        self.assertGreater(self.sw["gap6_wall2"]["poses"]["60"]["min_clearance_mm"], 1.5)
        self.assertEqual(self.sw["gap6_wall2"]["poses"]["60"]["triangle_intersections_sock_body"], 0)
        c60 = {w: self.sw[f"gap2_wall{w}"]["poses"]["60"]["min_clearance_mm"] for w in ("0.5", "1", "2", "4")}
        for w in c60:
            self.assertAlmostEqual(c60[w], -0.395, delta=0.01)
        # every gap fails by 90 deg with self-intersections
        for tag in ("gap0.5_wall2", "gap1_wall2", "gap2_wall2", "gap4_wall2", "gap6_wall2"):
            r = self.sw[tag]["poses"]["90"]
            self.assertGreater(r["sock_self_intersections"], 100)
            self.assertLess(r["min_clearance_mm"], 0.0)
        # thicker wall worsens penetration at 90 (same gap)
        self.assertLess(self.sw["gap2_wall4"]["poses"]["90"]["min_clearance_mm"],
                        self.sw["gap2_wall2"]["poses"]["90"]["min_clearance_mm"])

    def test_surface_deform_changes_failure_mode(self):
        self.assertEqual(set(self.sd), {"gap0.5_wall2", "gap2_wall1", "gap2_wall2", "gap2_wall4"})
        sd = self.sd["gap2_wall1"]["poses"]; lb = self.sw["gap2_wall1"]["poses"]
        # at 60 SD removes body penetration but introduces sock self-intersections
        self.assertGreater(sd["60"]["min_clearance_mm"], 0.5)
        self.assertEqual(sd["60"]["triangle_intersections_sock_body"], 0)
        self.assertGreater(sd["60"]["sock_self_intersections"], 50)
        self.assertEqual(lb["60"]["sock_self_intersections"], 0)
        self.assertGreater(lb["60"]["triangle_intersections_sock_body"], 0)
        # at 90 SD is worse than LBS
        self.assertLess(sd["90"]["min_clearance_mm"], lb["90"]["min_clearance_mm"])
        self.assertGreater(sd["90"]["sock_self_intersections"], lb["90"]["sock_self_intersections"])
        # thickness becomes strain-sensitive under SD at 60: wall4 crushed near zero
        self.assertLess(self.sd["gap2_wall4"]["poses"]["60"]["min_edge_stretch"], 0.1)
        self.assertGreater(self.sd["gap2_wall2"]["poses"]["60"]["min_edge_stretch"], 0.15)

    def test_e8_hero_t2_body_with_thin_sock(self):
        self.assertEqual(self.h["0"]["sock_self_intersections"], 0)
        self.assertEqual(self.h["30"]["sock_self_intersections"], 0)
        self.assertEqual(self.h["30"]["triangle_intersections_sock_body"], 0)
        self.assertGreater(self.h["30"]["min_clearance_mm"], 1.0)
        # 60 body still clear but sock already self-folds; 90/120 fail
        self.assertGreater(self.h["60"]["min_clearance_mm"], 0.0)
        self.assertEqual(self.h["60"]["triangle_intersections_sock_body"], 0)
        self.assertGreater(self.h["60"]["sock_self_intersections"], 50)
        self.assertLess(self.h["90"]["min_clearance_mm"], -4.0)
        self.assertGreater(self.h["90"]["sock_self_intersections"], 500)
        self.assertLess(self.h["120"]["min_clearance_mm"], -4.0)
        self.assertGreater(self.h["120"]["triangle_intersections_sock_body"], 500)

    def test_e8_evidence_files_exist(self):
        for name in ("e8_mpfb_panel.jpg", "e8_target_panel.jpg", "e8_hero_panel.jpg",
                     "e8_sock_variables.png", "e8_flexion.webp"):
            p = body_gt_path(name)
            self.assertTrue(p.exists(), name)
            self.assertGreater(p.stat().st_size, 10000, name)


if __name__ == "__main__":
    unittest.main()
