# test-suite: unit geometry order=45
"""E6 full-body stylization: archived evidence report structural and acceptance invariants."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "docs" / "media" / "evidence" / "body-gt" / "e6_report.json"


class BodyE6ReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = json.loads(REPORT.read_text(encoding="utf-8"))
        cls.a = cls.r["variants"]["A_arap11"]
        cls.b = cls.r["variants"]["B_foot02"]
        cls.c = cls.r["variants"]["C_predeform"]

    def test_fullbody_topology_and_fixed_regions(self):
        a = self.a
        self.assertEqual(self.r["best"], "A_arap11")
        topo = a["fullbody"]["topology_full"]
        self.assertEqual((topo["vertices_used"], topo["quads"]), (13718, 13710))
        self.assertEqual(topo["boundary_edges"], 0)
        self.assertEqual(topo["nonmanifold_edges"], 0)
        self.assertEqual(a["fullbody"]["boundary_edges_after"], 0)
        self.assertEqual(a["fullbody"]["outside_leg_max_disp_mm"], 0.0)
        self.assertEqual(a["fullbody"]["thigh_above_0_max_disp_mm"], 0.0)
        self.assertEqual(a["fullbody"]["transition_band"]["top_face_flips"], 0)
        self.assertEqual(a["fullbody"]["self_intersection_full"]["self_intersections"], 0)

    def test_variant_comparison(self):
        self.assertEqual(self.a["geometry"]["flip_regions"]["flipped_tris"], 0)
        self.assertGreater(self.b["geometry"]["flip_regions"]["flipped_tris"], 0)
        self.assertLess(self.a["geometry"]["sdf_surface_residual"]["mean_mm"],
                        self.b["geometry"]["sdf_surface_residual"]["mean_mm"])
        for v in (self.a, self.b, self.c):
            self.assertEqual(v["fullbody"]["outside_leg_max_disp_mm"], 0.0)
            self.assertEqual(v["fullbody"]["thigh_above_0_max_disp_mm"], 0.0)
        self.assertEqual(self.c["fullbody"]["outside_leg_max_disp_mm"], 0.0)

    def test_extreme_quads_blind_spot(self):
        for v in (self.a, self.b, self.c):
            e = v["extreme_quads_full"]
            self.assertIn("leg_extreme_quads", e)
            self.assertIn("neutral_leg_extreme_quads", e)
            self.assertGreaterEqual(e["leg_extreme_quads"], e["neutral_leg_extreme_quads"])
        self.assertGreaterEqual(self.a["extreme_quads_full"]["leg_extreme_quads"],
                                self.a["extreme_quads_full"]["neutral_leg_extreme_quads"])
        self.assertGreater(self.a["extreme_quads_full"]["max_warp_deg"], 90.0)
        self.assertLess(self.a["extreme_quads_full"]["leg_extreme_quads"],
                        self.b["extreme_quads_full"]["leg_extreme_quads"])
        self.assertGreater(self.a["extreme_quads_full"]["leg_extreme_quads"],
                           self.a["extreme_quads_full"]["neutral_leg_extreme_quads"])

    def test_blender_native(self):
        bn = self.r["blender_native"]
        self.assertEqual(bn["exit_code"], 0)
        self.assertLess(bn["py_vs_blender_knee_max_mm"], 0.05)
        self.assertLess(bn["py_vs_blender_combo_max_mm"], 0.05)
        self.assertEqual(bn["subdivision_level"], 1)

    def test_sock_static_pass_dynamic_fail(self):
        sock = self.r["sock"]
        self.assertTrue(sock["sock_watertight"])
        poses = sock["poses"]
        st = poses["static"]
        self.assertEqual(st["triangle_intersections_sock_body"], 0)
        self.assertEqual(st["sock_self_intersections"], 0)
        self.assertLess(st["worst_signed_clearance_mm"], 0.0)
        self.assertEqual(st["samples_inside"], 0)
        self.assertGreater(poses["knee_60"]["triangle_intersections_sock_body"], 0)
        self.assertGreater(poses["knee_90"]["triangle_intersections_sock_body"], 0)
        self.assertGreater(poses["combo_hip30_knee60_ankle20"]["triangle_intersections_sock_body"], 0)


if __name__ == "__main__":
    unittest.main()