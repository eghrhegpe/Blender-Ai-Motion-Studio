# test-suite: unit geometry order=45
"""E7 knee deformation report: original vs E6 baselines, native DQS/CS/helper/PSD, sock follow."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "docs" / "media" / "evidence" / "body-gt"


class BodyE7KneeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.k = json.loads((EV / "e7_knee_report.json").read_text(encoding="utf-8"))
        cls.p = json.loads((EV / "e7_psd_report.json").read_text(encoding="utf-8"))
        cls.h = json.loads((EV / "e7_hero_report.json").read_text(encoding="utf-8"))
        cls.v = cls.k["variants"]

    def test_original_anny_is_not_better_than_e6(self):
        orig90 = self.v["orig_lbs"]["90"]; e690 = self.v["e6_lbs"]["90"]
        orig120 = self.v["orig_lbs"]["120"]; e6120 = self.v["e6_lbs"]["120"]
        self.assertLess(orig90["s2_min"], 0.15)
        self.assertLess(e690["s2_min"], 0.15)
        self.assertAlmostEqual(orig90["s2_min"], e690["s2_min"], delta=0.03)
        self.assertLess(orig120["s2_min"], 0.1)
        self.assertGreaterEqual(e6120["s2_min"], orig120["s2_min"])

    def test_native_dqs_oracle_matches_numpy(self):
        self.assertLess(self.k["dqs_native_vs_numpy_knee90"]["max_mm"], 0.002)
        self.assertLess(self.k["lbs_native_vs_numpy_knee90"]["max_mm"], 0.002)
        dqs90 = self.v["e6_dqs"]["90"]; lbs90 = self.v["e6_lbs"]["90"]
        self.assertGreater(dqs90["s2_p05"], lbs90["s2_p05"])
        self.assertGreater(dqs90["s1_max"], lbs90["s1_max"])

    def test_corrective_smooth_and_helper_and_psd(self):
        cs90 = self.v["e6_cs"]["90"]; cs120 = self.v["e6_cs"]["120"]
        self.assertGreater(cs90["s2_min"], 0.25)
        self.assertEqual(cs90["s2_lt03"], 0.0)
        self.assertLess(cs120["s2_min"], 0.15)
        h90 = self.v["e6_helper"]["90"]; h120 = self.v["e6_helper"]["120"]
        self.assertGreater(h90["s2_min"], 0.3)
        self.assertGreater(h120["s2_min"], 0.2)
        self.assertEqual(h90["s2_lt03"], 0.0)
        poses = self.p["poses"]
        for a in ("30", "60", "90"):
            self.assertGreater(poses[a]["s2_min"], 0.3)
            self.assertEqual(poses[a]["s2_lt03"], 0.0)
        self.assertGreater(poses["120"]["s2_min"], 0.2)
        self.assertLess(poses["120"]["s2_lt03"], 0.02)

    def test_sock_surface_deform_follows_only_to_60(self):
        poses = self.h["poses"]
        for a in ("0", "30", "60"):
            r = poses[a]
            self.assertEqual(r["triangle_intersections_sock_body"], 0)
            self.assertEqual(r["sock_self_intersections"], 0)
            self.assertGreater(r["min_clearance_mm"], 5.0)
        self.assertGreater(poses["90"]["sock_self_intersections"], 0)
        self.assertGreater(poses["120"]["triangle_intersections_sock_body"], 0)
        self.assertLess(poses["120"]["min_clearance_mm"], 0.0)

    def test_evidence_files_present(self):
        for fn in ("e7_knee_panel.webp", "e7_hero_panel.webp", "e7_flexion.webp",
                   "e7_knee_report.json", "e7_psd_report.json", "e7_hero_report.json"):
            self.assertTrue((EV / fn).is_file(), fn)


if __name__ == "__main__":
    unittest.main()
