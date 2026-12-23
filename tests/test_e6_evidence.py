# test-suite: unit evidence order=46
"""E6 evidence contract: full sock, density ablation, Blender native check (archived JSONs in docs/media/evidence/body-gt/e6/)."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "docs" / "media" / "evidence" / "body-gt" / "e6"


def load(name):
    return json.loads((EV / name).read_text(encoding="utf-8"))


class TestE6Evidence(unittest.TestCase):
    def test_full_sock_geometry_and_static(self):
        r = load("e6_fullsock_report.json")
        g = r["geometry"]
        self.assertTrue(g["watertight"])
        self.assertEqual(g["stations"], 74)
        self.assertEqual(g["triangles"], 16576)
        self.assertEqual(g["quads"], 8232)
        self.assertEqual(g["toe_cap_triangles"], 112)
        self.assertGreaterEqual(r["static"]["min_clearance_mm"], 4.0)
        self.assertEqual(r["static"]["penetrating_samples"], 0)
        self.assertEqual(r["static"]["tris_clearance_lt_3mm"], 0)
        self.assertEqual(r["static"]["sock_self_intersections"], 0)
        self.assertEqual(r["static"]["triangle_intersections_sock_body"], 0)
        # toe closure: sock cap covers all foot vertices (no toe pokes through the cap plane)
        tc = g["toe_cover"]
        self.assertGreater(tc["beyond_tip_mm"], 0.0)
        self.assertEqual(tc["foot_verts_beyond_sock_cap"], 0)
        self.assertGreater(tc["n_foot_verts"], 100)

    def test_full_sock_dynamic_tradeoff_and_corrective(self):
        r = load("e6_fullsock_report.json")
        d0 = r["dynamic_D4"]["D0_DQS_k0"]
        d2 = r["dynamic_D4"]["D2_DQS_k2"]
        dc = r["dynamic_D4"]["D2C_DQS_k2_corrective"]
        # smoothing reduces longitudinal stretch but costs dynamic clearance
        self.assertLess(d2["aniso"]["longitudinal_stretch_all"][1], d0["aniso"]["longitudinal_stretch_all"][1])
        self.assertLess(d2["min_clearance_mm"], d0["min_clearance_mm"])
        # corrective restores the 4 mm dense target with zero tri / self intersections
        self.assertGreaterEqual(dc["min_clearance_mm"], 4.0)
        self.assertEqual(dc["triangle_intersections_sock_body"], 0)
        self.assertEqual(dc["sock_self_intersections"], 0)
        self.assertEqual(dc["penetrating_samples"], 0)
        self.assertLess(dc["max_vertex_displacement_vs_D2_mm"], 5.0)

    def test_density_ablation(self):
        r = load("e6_density_report.json")["variants"]
        self.assertGreaterEqual(len(r), 7)
        ref = r["ref_26_12_36_56"]
        self.assertEqual(ref["dynamic_D4_DQS_k4"]["sock_self_intersections"], 0)
        low = r["adaptive_low_16_5_18_32"]
        self.assertLess(low["geometry"]["triangles"], 5000)
        # corrective reaches the 4 mm target on the 4.8k variant ...
        self.assertGreaterEqual(low["dynamic_D4_DQS_k4"]["min_clearance_mm"], 4.0)
        self.assertEqual(low["dynamic_D4_DQS_k4"]["triangle_intersections_sock_body"], 0)
        # ... but folds appear (documented negative result, not hidden)
        self.assertGreater(low["dynamic_D4_DQS_k4"]["sock_self_intersections"], 0)
        uni_min = r["uniform_min_13_4_15_26"]["dynamic_D4_DQS_k4"]
        self.assertGreater(uni_min["sock_self_intersections"], 0)  # 3.2k tris without adaptive: corrective fails

    def test_blender_native_equivalence(self):
        r = load("e6_blender_metrics.json")
        self.assertLess(r["sock_preserve_volume_OFF_vs_numpy_LBS"]["max_mm"], 0.05)
        self.assertLess(r["sock_preserve_volume_ON_vs_numpy_DQS"]["max_mm"], 0.05)
        self.assertGreater(r["negative_control_DQS_vs_LBS_mm"]["max_mm"], 0.5)
        self.assertLess(r["body_eval_vs_numpy_body_dyn_mm"]["max_mm"], 0.05)
        self.assertEqual(r["uv"]["uv_degenerate_quads"], 0)
        self.assertEqual(r["uv"]["cap_tris"], 112)
        self.assertEqual(r["uv"]["uv_degenerate_cap_tris"], 0)
        self.assertTrue(r["uv"]["uv_finite"])

    def test_character_demo_blender_consistency(self):
        r = load("e6_character_blender.json")
        for k in ("sockR", "sockL", "bootR", "bootL", "skirt"):
            self.assertLess(r["eval_vs_stored_mm"][k], 1.0)
        c = load("e6_character_report.json")["objects"]
        # both socks include the 112 toe-cap triangles; native left sock built on the left leg
        self.assertEqual(c["sockR"]["quads"], 8232 + 112)
        self.assertEqual(c["sockL"]["quads"], 8232 + 112)
        self.assertEqual(c["sockL"]["verts"], c["sockR"]["verts"])

    def test_sweep_evidence(self):
        r = load("e6_sweep_report.json")
        self.assertEqual(len(r["bodies"]), 3)
        for k in r["bodies"]:
            self.assertEqual(len(r["coarse"][k]), 75)
        c = load("e6_sweep_corrective_report.json")
        self.assertGreater(c["summary"]["n"], 0)


if __name__ == "__main__":
    unittest.main()