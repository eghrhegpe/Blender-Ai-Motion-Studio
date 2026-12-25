# test-suite: unit order=49
"""X3 evidence contract: three-lane boot modeling competition (docs/media/evidence/body-gt/e6/x3/)."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "docs" / "media" / "evidence" / "body-gt" / "e6" / "x3"
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evidence_index import body_gt_path  # noqa: E402



class TestX3Evidence(unittest.TestCase):
    def setUp(self):
        self.r = json.loads(body_gt_path("e6/x3/" + str("x3_boot_lanes_report.json")).read_text(encoding="utf-8"))
        self.ab = self.r["ab"]
        self.a = self.ab["lanes"]["A"]
        self.b = self.ab["lanes"]["B"]
        self.c = self.r["c"]

    def test_shared_body_and_pose(self):
        m = self.ab["measured_foot"]
        self.assertAlmostEqual(m["foot_len"], 0.2584, places=3)
        # last (A/B shared reference) is longer than the measured foot: toe + heel allowances
        P = self.ab["last_params"]
        self.assertAlmostEqual(P["last_len_mm"], 274.4, places=1)
        self.assertIn("D4", self.ab["common"]["pose"])

    def test_lane_a_is_blender_op_prototype(self):
        self.assertEqual(self.a["base"]["nonmanifold_edges"], 0)
        self.assertEqual(self.a["evaluated"]["nonmanifold_edges"], 0)
        ops = [o["op"] for o in self.a["ops_log"]]
        for k in ("outline(40 rays)", "extrude sidewall", "extrude shaft", "support loop", "sole"):
            self.assertTrue(any(k in o for o in ops), k)
        # A2/A3 polish: densified outline/dome, real ankle opening, closed heel block, parameter material zones
        self.assertGreaterEqual(self.a["base"]["verts"], 500)
        blob = " ".join(o["op"] + " " + o["bmesh"] for o in self.a["ops_log"]).lower()
        for k in ("delete 23 faces", "heel prism", "toe narrowing", "toe cap", "heel counter"):
            self.assertIn(k, blob, k)
        self.assertGreaterEqual(len(ops), 9)
        self.assertEqual(self.a["evaluated_modifier_check"]["nonmanifold_edges"], 0)

    def test_lane_b_fixes_x2_bugs(self):
        fixes = " ".join(self.b["x2_bugs_fixed"]).lower()
        self.assertIn("material", fixes)
        self.assertIn("cavity", fixes)
        self.assertIn("measured", fixes)
        self.assertGreaterEqual(self.b["corrections"]["ankle_hole_faces_deleted"], 50)
        self.assertEqual(self.b["evaluated"]["nonmanifold_edges"], 0)

    def test_gap_probe_usable_on_both_lanes(self):
        for lane in (self.a, self.b):
            g = lane["static_gap_vs_rest_sock"]
            self.assertGreater(g["covered_sock_verts"], 3000)
            self.assertLess(g["outside_count"], g["covered_sock_verts"] * 0.1)   # most sock verts are inside the boot
            self.assertGreater(g["median_clearance_mm"], 0.0)
            p = lane["pose_gap_D4"]
            self.assertLess(p["outside_count"], g["covered_sock_verts"] * 0.1)
        # A2/A3 polish: op-based lane within ~1 mm max penetration in rest AND D4 pose, at a fraction of lane B's evaluated faces
        self.assertLess(self.a["static_gap_vs_rest_sock"]["max_penetration_mm"], 2.0)
        self.assertLess(self.a["pose_gap_D4"]["max_penetration_mm"], 2.0)
        self.assertLess(self.a["evaluated"]["faces"] * 3, self.b["evaluated"]["faces"])

    def test_lane_c_mature_asset(self):
        self.assertEqual(self.c["total_verts"], 476)
        self.assertEqual(self.c["total_faces"], 724)
        self.assertEqual(self.c["quads"], 0)          # all-triangle low-poly VRoid shoe
        self.assertIn("UVMap", self.c["uv_layers"])
        self.assertGreaterEqual(len(self.c["bone_examples"]), 3)
        # scale differs from E6 foot → not worn on E6
        self.assertLess(self.c["side_bbox_mm"]["right"]["size"][1], 180.0)

    def test_media_and_doc_present(self):
        for fn in ("x3_sheet_34_x2_A_B_C.webp", "x3_sheet_34_A_B_Ctex.webp", "x3_sheet_wire_A_B_C.webp", "x3_sheet_section_A_B_C.webp", "x3_sheet_posed_A_B.webp"):
            self.assertGreater(body_gt_path("e6/x3/" + str(fn)).stat().st_size, 4000, fn)
        for fn in ("x3_A_boot_34.webp", "x3_B_boot_34.webp", "x3_c_shoe_34_textured.webp"):
            self.assertGreater(body_gt_path("e6/x3/" + str(fn)).stat().st_size, 1000, fn)
        _doc = ROOT / "docs" / "BODY-GT-X3-BOOT-LANES.md"
        if not _doc.is_file():
            _doc = ROOT / "docs" / "archive" / "body-line" / "BODY-GT-X3-BOOT-LANES.md"
        self.assertTrue(_doc.is_file(), "BODY-GT-X3-BOOT-LANES.md")


if __name__ == "__main__":
    unittest.main()