# test-suite: unit order=48
"""X2 evidence contract: artist-structure parametric boot probe (docs/media/evidence/body-gt/e6/x2/)."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "docs" / "media" / "evidence" / "body-gt" / "e6" / "x2"
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evidence_index import body_gt_path  # noqa: E402



class TestX2Evidence(unittest.TestCase):
    def setUp(self):
        self.r = json.loads(body_gt_path("e6/x2/" + str("x2_boot_report.json")).read_text(encoding="utf-8"))

    def test_landmarks_come_from_measured_foot(self):
        lm = self.r["landmarks_E6_right_foot"]
        self.assertAlmostEqual(lm["foot_len_mm"], 258.4, places=1)
        self.assertAlmostEqual(lm["ball_w_mm"], 112.3, places=1)
        P = self.r["params"]
        # last is longer than the foot (toe + heel allowances) and has a toe spring
        last_len = (P["heel_y"] - P["toe_y"]) * 1000
        self.assertGreater(last_len, lm["foot_len_mm"] + 10)
        self.assertGreater(P["toe_spring_mm"], 5)

    def test_structural_zones_exist(self):
        z = self.r["zones"]["base"]
        for k in ("upper_v", "upper_f", "shaft_v", "outsole_f", "welt_f", "collar_f"):
            self.assertGreater(z[k], 100)
        self.assertGreater(z["panels"]["toe_cap_faces"], 50)
        self.assertGreater(z["panels"]["heel_counter_faces"], 50)
        self.assertLess(z["panels"]["toe_cap_faces"], z["upper_f"])
        self.assertGreaterEqual(self.r["params"]["subsurf"], 2)

    def test_variant_is_parameter_only(self):
        zv = self.r["zones"]["variant"]
        self.assertNotEqual(zv["shaft_v"], self.r["zones"]["base"]["shaft_v"])  # more shaft rings
        diff = self.r["variant_params_diff"]
        self.assertGreater(diff["p_top"], self.r["params"]["p_top"])
        self.assertGreater(diff["outsole_mm"], self.r["params"]["outsole_mm"])
        self.assertGreater(diff["shaft_top_z"], self.r["params"]["shaft"][-1][0])

    def test_media_and_doc_present(self):
        for fn in ("x2_boot_34.webp", "x2_boot_side.webp", "x2_boot_front_low.webp", "x2_variant_34.webp", "x2_variant_side.webp"):
            self.assertGreater(body_gt_path("e6/x2/" + str(fn)).stat().st_size, 4000)
        _doc = ROOT / "docs" / "BODY-GT-X2-ARTIST-BOOT.md"
        if not _doc.is_file():
            _doc = ROOT / "docs" / "archive" / "body-line" / "BODY-GT-X2-ARTIST-BOOT.md"
        self.assertTrue(_doc.is_file(), "BODY-GT-X2-ARTIST-BOOT.md")


if __name__ == "__main__":
    unittest.main()
