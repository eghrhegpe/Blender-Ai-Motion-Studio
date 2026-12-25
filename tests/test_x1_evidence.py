# test-suite: unit order=47
"""X1 (30-min exploration) evidence contract: native Blender workflow vs E6 baseline (docs/media/evidence/body-gt/e6/x1/)."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "docs" / "media" / "evidence" / "body-gt" / "e6" / "x1"
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evidence_index import body_gt_path  # noqa: E402



class TestX1Evidence(unittest.TestCase):
    def setUp(self):
        self.r = json.loads(body_gt_path("e6/x1/" + str("x1_native_report.json")).read_text(encoding="utf-8"))

    def test_single_wall_solidify_matches_e6_double_wall(self):
        b = self.r["route_B_sock"]
        for k in ("sockR", "sockL"):
            s = b[k]
            self.assertEqual((s["E6_verts"], s["E6_faces"]), (8290, 8344))
            self.assertEqual((s["single_verts"], s["single_faces"]), (4145, 4144))
            self.assertEqual((s["modifier_eval_verts"], s["modifier_eval_faces"]), (8290, 8344))
            self.assertLess(s["outer_wall_err_vs_E6_mm"], 0.01)
            self.assertEqual(s["solidify_mm"], 2.0)

    def test_skirt_weights_and_pokes(self):
        c = self.r["route_C_skirt"]
        self.assertEqual(c["leg_share_at_t"]["0.00"], 0.0)
        self.assertGreater(c["leg_share_at_t"]["1.00"], 0.4)
        self.assertLessEqual(c["leg_share_at_t"]["0.40"], 0.1)
        self.assertEqual(c["rest_fit"]["margin_mm"], 4.0)
        self.assertGreater(c["rest_fit"]["verts_pushed"], 0)
        p = self.r["skirt_pokes"]
        self.assertEqual(p["body_verts_in_band"], 534)
        self.assertGreater(p["E6_baseline_poke"], p["native_C_poke"])
        self.assertLess(p["native_C_poke"], p["E6_baseline_poke"] * 0.5)

    def test_boot_derived_from_sock_shell(self):
        b = self.r["route_C2_boot"]
        for k in ("bootR", "bootL"):
            s = b[k]
            self.assertGreater(s["shoe_verts"], 2000)
            self.assertEqual(s["shoe_verts"], s["shoe_faces"] + 1)
            self.assertLess(s["shoe_cut_z"], s["shaft_z"][1])
            self.assertGreater(s["sole_faces"], 500)
            self.assertEqual(s["shrinkwrap_margin_mm"], 4.0)

    def test_media_and_doc_present(self):
        for fn in ("x1_back_e6_vs_native.webp", "x1_front_e6_vs_native.webp", "x1_boots_e6_vs_native.webp", "x1_hem_e6_vs_native.webp"):
            self.assertGreater(body_gt_path("e6/x1/" + str(fn)).stat().st_size, 5000)
        _doc = ROOT / "docs" / "BODY-GT-X1-NATIVE-WORKFLOW.md"
        if not _doc.is_file():
            _doc = ROOT / "docs" / "archive" / "body-line" / "BODY-GT-X1-NATIVE-WORKFLOW.md"
        self.assertTrue(_doc.is_file(), "BODY-GT-X1-NATIVE-WORKFLOW.md")


if __name__ == "__main__":
    unittest.main()
