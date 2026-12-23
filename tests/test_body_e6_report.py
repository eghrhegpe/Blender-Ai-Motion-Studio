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


class BodyE6SockE5DTests(unittest.TestCase):
    """E6-D: E5-D derived sock on the stylized full body (DQS/C0 fail, LBS+k4 6.0mm pass)."""

    @classmethod
    def setUpClass(cls):
        ev = ROOT / "docs" / "media" / "evidence" / "body-gt"
        cls.c0d4 = json.loads((ev / "sock_e5d_report.json").read_text(encoding="utf-8"))
        cls.lbs60 = json.loads((ev / "sock_e5d_lbs_target6.0_report.json").read_text(encoding="utf-8"))
        cls.lbs55 = json.loads((ev / "sock_e5d_lbs_target5.5_report.json").read_text(encoding="utf-8"))
        cls.lbs40 = json.loads((ev / "sock_e5d_lbs_k4.json").read_text(encoding="utf-8"))

    def test_dqs_negative_result_at_knee90(self):
        poses = self.c0d4["poses"]
        st = poses["static"]
        self.assertEqual(st["sock_self_intersections"], 0)
        self.assertEqual(st["triangle_intersections_sock_body"], 0)
        self.assertGreater(st["min_clearance_mm"], 3.5)
        k90 = poses["knee_90"]["D4_DQS_k4"]
        self.assertLess(k90["min_clearance_mm"], -5.0)
        self.assertGreater(k90["triangle_intersections_sock_body"], 200)
        self.assertEqual(k90["sock_self_intersections"], 0)
        self.assertGreater(poses["knee_90"]["C0_LBS_k0"]["sock_self_intersections"], 0)

    def test_lbs_smooth_k4_6mm_passes_all_poses(self):
        r = self.lbs60
        self.assertEqual((r["skin"], r["smooth_k"]), ("LBS", 4))
        self.assertEqual(r["target_mm"], 6.0)
        self.assertEqual(r["static"]["triangle_intersections_sock_body"], 0)
        self.assertEqual(r["static"]["sock_self_intersections"], 0)
        self.assertGreater(r["static"]["min_clearance_mm"], 5.95)
        for p in ("knee_60", "knee_90", "combo_hip30_knee60_ankle20"):
            pose = r["poses"][p]
            self.assertGreater(pose["min_clearance_mm"], 0.0, p)
            self.assertEqual(pose["triangle_intersections_sock_body"], 0, p)
            self.assertEqual(pose["sock_self_intersections"], 0, p)
            self.assertLess(pose["max_edge_stretch"], 1.75, p)

    def test_clearance_target_monotonic_knee90(self):
        vals = [self.lbs40["knee_90"]["min_clearance_mm"],
                self.lbs55["poses"]["knee_90"]["min_clearance_mm"],
                self.lbs60["poses"]["knee_90"]["min_clearance_mm"]]
        self.assertLess(vals[0], vals[1])
        self.assertLess(vals[1], vals[2])
        self.assertLess(vals[1], 0.0)
        self.assertGreater(vals[2], 0.0)
        self.assertEqual(self.lbs40["knee_90"]["sock_self_intersections"], 0)
        for r in (self.lbs55, self.lbs60):
            self.assertEqual(r["poses"]["knee_90"]["sock_self_intersections"], 0)


if __name__ == "__main__":
    unittest.main()