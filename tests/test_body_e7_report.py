# test-suite: unit geometry order=45
"""E7 knee deformation report: pose direction audit, corrected-flexion baselines,
native DQS/CS/helper/PSD, and sock SurfaceDeform follow."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "docs" / "media" / "evidence" / "body-gt"
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evidence_index import body_gt_path  # noqa: E402



class BodyE7KneeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.aud = json.loads(body_gt_path("" + str("e7_pose_audit_native.json")).read_text(encoding="utf-8"))
        cls.ab = json.loads(body_gt_path("" + str("e7_pose_audit_report.json")).read_text(encoding="utf-8"))
        cls.k = json.loads(body_gt_path("" + str("e7_knee_report.json")).read_text(encoding="utf-8"))
        cls.p = json.loads(body_gt_path("" + str("e7_psd_report.json")).read_text(encoding="utf-8"))
        cls.h = json.loads(body_gt_path("" + str("e7_hero_report.json")).read_text(encoding="utf-8"))
        cls.v = cls.k["variants"]

    def test_pose_direction_audit(self):
        self.assertEqual(self.aud["coordinate_frame"]["anterior_sign"], -1.0)
        self.assertEqual(self.aud["coordinate_frame"]["flex_world_x_deg_sign"], 1.0)
        nat = self.aud["anny_native_local_bone"]
        self.assertTrue(nat["flex90"]["ankle_moves_posterior"])
        self.assertFalse(nat["ext90"]["ankle_moves_posterior"])
        self.assertGreater(nat["flex90"]["ankle_dy_m"], 0.3)
        self.assertLess(nat["ext90"]["ankle_dy_m"], -0.3)
        rows = self.ab["rows"]
        self.assertTrue(rows["native_flex90"]["is_anatomical_flexion"])
        self.assertTrue(rows["blender_flex90"]["is_anatomical_flexion"])
        self.assertFalse(rows["native_ext90"]["is_anatomical_flexion"])
        self.assertFalse(rows["blender_ext90"]["is_anatomical_flexion"])
        self.assertLess(rows["blender_flex90"]["native_same_angle_max_mm"], 80.0)
        self.assertEqual(self.k["flex_world_x_deg_sign"], 1.0)
        self.assertEqual(self.p["flex_world_x_deg_sign"], 1.0)

    def test_original_anny_and_e6_after_flexion_fix(self):
        orig90 = self.v["orig_lbs"]["90"]; e690 = self.v["e6_lbs"]["90"]
        orig120 = self.v["orig_lbs"]["120"]; e6120 = self.v["e6_lbs"]["120"]
        self.assertAlmostEqual(orig90["s2_min"], 0.059, delta=0.005)
        self.assertAlmostEqual(e690["s2_min"], 0.066, delta=0.005)
        self.assertAlmostEqual(orig90["s2_min"], e690["s2_min"], delta=0.03)
        self.assertGreaterEqual(e6120["s2_min"], orig120["s2_min"])

    def test_native_dqs_oracle_still_matches(self):
        self.assertLess(self.k["dqs_native_vs_numpy_knee90"]["max_mm"], 0.002)
        self.assertLess(self.k["lbs_native_vs_numpy_knee90"]["max_mm"], 0.002)
        dqs90 = self.v["e6_dqs"]["90"]; lbs90 = self.v["e6_lbs"]["90"]
        dqs120 = self.v["e6_dqs"]["120"]; lbs120 = self.v["e6_lbs"]["120"]
        self.assertGreater(dqs90["s2_min"], lbs90["s2_min"])
        self.assertGreater(dqs120["s1_max"], lbs120["s1_max"])

    def test_cs_helper_psd_under_corrected_flexion(self):
        cs60 = self.v["e6_cs"]["60"]; cs90 = self.v["e6_cs"]["90"]
        self.assertGreater(cs60["s2_min"], 0.3)
        self.assertEqual(cs60["s2_lt03"], 0.0)
        self.assertGreater(cs90["s2_lt03"], 0.05)
        self.assertLess(cs90["s1_max"], 1.4)
        h90 = self.v["e6_helper"]["90"]; h120 = self.v["e6_helper"]["120"]
        self.assertGreater(h90["s2_min"], 0.25)
        self.assertLess(h90["s2_lt03"], 0.01)
        self.assertGreater(h90["s1_max"], 2.5)
        self.assertLess(h120["s2_min"], 0.1)
        poses = self.p["poses"]
        self.assertGreater(poses["30"]["s2_min"], 0.6)
        self.assertGreater(poses["60"]["s2_min"], 0.3)
        self.assertGreater(poses["90"]["s2_min"], 0.25)
        self.assertLess(poses["90"]["s2_lt03"], 0.01)
        self.assertGreater(poses["120"]["s2_min"], 0.15)
        self.assertLess(poses["120"]["s2_lt03"], 0.05)

    def test_sock_surface_deform_under_corrected_flexion(self):
        poses = self.h["poses"]
        for a in ("0", "30"):
            r = poses[a]
            self.assertEqual(r["triangle_intersections_sock_body"], 0)
            self.assertEqual(r["sock_self_intersections"], 0)
            self.assertGreater(r["min_clearance_mm"], 5.0)
        self.assertGreater(poses["60"]["sock_self_intersections"], 100)
        self.assertLess(poses["60"]["min_edge_stretch"], 0.15)
        self.assertGreater(poses["90"]["sock_self_intersections"], 100)
        self.assertLess(poses["120"]["min_clearance_mm"], 0.0)
        self.assertGreater(poses["120"]["triangle_intersections_sock_body"], 100)

    def test_evidence_files_present(self):
        for fn in ("e7_pose_direction_panel.webp", "e7_pose_audit_native.json",
                   "e7_pose_audit_report.json", "e7_knee_panel.webp", "e7_hero_panel.webp",
                   "e7_flexion.webp", "e7_knee_report.json", "e7_psd_report.json", "e7_hero_report.json"):
            self.assertTrue(body_gt_path("" + str(fn)).is_file(), fn)


if __name__ == "__main__":
    unittest.main()
