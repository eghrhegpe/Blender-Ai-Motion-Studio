# -*- coding: utf-8 -*-
"""Static/evidence regression checks for the curve-knowledge sprint (L5 ribbon / L6 hair lock).

No Blender runtime required: validates the checked-in evidence JSONs copied
from build/curve-knowledge after the final Blender run, the delivered WebP
evidence images, scripts and handoff doc.
"""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "docs" / "media" / "evidence" / "curve-knowledge"
WB = ROOT / "workbench" / "curve-knowledge"
DOC = ROOT / "docs" / "CURVE-KNOWLEDGE.md"
SCRIPTS = ("curve_lib.py", "build_assets.py", "wear_assets.py",
           "render_assets.py", "render_worn.py")
ASSET_IMAGES = (
    "01_ribbon_streamer_34.webp", "02_ribbon_bowtail_34.webp",
    "03_ribbon_scarf_34.webp", "04_hairlock_s_34.webp",
    "04b_hairlock_s_front.webp", "05_hairlock_bang_34.webp",
    "06_ornament_horn_34.webp", "07_compare_ribbon_proc_vs_human.webp",
    "08_compare_hairlock_proc_vs_human.webp", "09_gn_vs_bevel_ribbon.webp",
    "10_negative_controls.webp", "11_wire_ribbon_34.webp",
    "12_wire_hairlock_34.webp",
)
WORN_IMAGES = (
    "12_worn_curve_front.webp", "13_worn_head_s_ahoge.webp",
    "14_worn_head_side.webp", "15_worn_ribbon_back34.webp",
    "16_worn_walk25_curve.webp",
)
EXPECTED_ASSETS = (
    "ribbon_streamer", "ribbon_bow_tail", "ribbon_scarf_tail",
    "hairlock_s_strand", "hairlock_bang_left", "ornament_curved_horn",
)


def load(name):
    return json.loads((EV / name).read_text(encoding="utf-8"))


class CurveKnowledgeAssetsTest(unittest.TestCase):
    def setUp(self):
        self.a = load("assets_metrics.json")
        self.w = load("wear_metrics.json")

    def test_schema_and_six_assets_present(self):
        self.assertEqual(self.a["schema"], "curve-knowledge-assets/v1")
        self.assertEqual(set(self.a["assets"]), set(EXPECTED_ASSETS))
        roles = {v["role"] for v in self.a["assets"].values()}
        self.assertEqual(roles, {"core", "transfer", "novel_transfer"})
        levels = {v["level"] for v in self.a["assets"].values()}
        self.assertEqual(levels, {"L5", "L6"})

    def test_each_asset_is_closed_nondestructive_curve_sweep(self):
        for key, v in self.a["assets"].items():
            with self.subTest(asset=key):
                m = v["metrics"]
                mesh = m["mesh"]
                self.assertEqual(mesh["boundary_edges"], 0)
                self.assertTrue(mesh["closed_manifold"])
                self.assertEqual(mesh["euler_characteristic"], 2)
                self.assertEqual(m["mesh_self_intersections"]["pairs_exact"], 0)
                g = v["gates"]
                self.assertTrue(g["closed_manifold"] and g["taper_ok"] and
                                g["twist_step_ok"] and g["non_destructive_ok"])
                cs = m["curve_structure"]
                self.assertEqual(cs["object_type"], "CURVE")
                self.assertEqual(cs["twist_mode"], "MINIMUM")
                self.assertTrue(cs["editable_curve"])
                self.assertGreaterEqual(cs["control_points"], 5)
                nd = m["non_destructive"]
                self.assertTrue(nd["curve_editable"])
                self.assertFalse(nd["data_applied"])
                if nd["sweep_route"] == "gn":
                    self.assertEqual(cs["bevel_mode"], "ROUND")
                    self.assertIsNone(cs["bevel_object"])
                    self.assertTrue(any(x["type"] == "NODES" for x in cs["modifiers"]))
                else:
                    self.assertEqual(cs["bevel_mode"], "OBJECT")
                    self.assertIsNotNone(cs["bevel_object"])
                    self.assertEqual(cs["modifiers"], [])

    def test_transfer_geometry_quantities(self):
        a = self.a["assets"]
        # Thin ribbon / flat hair lock / tapered horn have distinct aspect + curvature regimes
        self.assertLess(a["ribbon_streamer"]["spec"]["thickness_mm"], 2.5)
        self.assertEqual(a["ribbon_bow_tail"]["metrics"]["non_destructive"]["sweep_route"], "gn")
        self.assertGreater(a["ribbon_scarf_tail"]["spec"]["width_mm"], 70.0)
        self.assertLessEqual(a["ribbon_scarf_tail"]["metrics"]["radial_taper"]["tip_over_mid"], 0.35)
        self.assertLess(a["hairlock_s_strand"]["metrics"]["radial_taper"]["tip_over_mid"], 0.15)
        self.assertLessEqual(a["hairlock_s_strand"]["spec"]["thickness_mm"], 9.0)
        self.assertEqual(a["hairlock_s_strand"]["metrics"]["spatial"]["inflection_count_xy"], 2)
        self.assertGreater(a["ornament_curved_horn"]["metrics"]["spatial"]["max_curvature_1_per_m"], 70.0)
        self.assertLess(a["ornament_curved_horn"]["metrics"]["radial_taper"]["tip_over_mid"], 0.08)

    def test_minimum_rotation_frame_vs_frenet_instability_evidence(self):
        # Every spatial curve documents both frames; PT stays smooth while Frenet flips near inflections.
        for key, v in self.a["assets"].items():
            with self.subTest(asset=key):
                sp = v["metrics"]["spatial"]
                self.assertLess(sp["pt_frame_max_step_deg"], 3.0)
                self.assertGreater(sp["frenet_frame_max_step_deg"], 150.0)
                self.assertGreaterEqual(sp["frenet_normal_flips"], 2)

    def test_gn_vs_native_parity(self):
        g = self.a["gn_parity"]
        self.assertEqual(g["vertex_delta"], 0)
        self.assertLess(abs(g["volume_delta_pct"]), 1e-3)
        self.assertGreater(g["native_mesh"]["volume_cm3"], 17.0)
        self.assertTrue(g["gn_closed_manifold"])
        self.assertEqual(g["gn_self_intersections"], 0)
        self.assertTrue(any(x["type"] == "NODES" for x in g["gn_structure"]["modifiers"]))
        self.assertEqual(g["gn_structure"]["bevel_mode"], "ROUND")

    def test_human_route_ops_executed_and_geometrically_close(self):
        hr = self.a["human_route"]
        self.assertEqual(set(hr), {"ribbon", "hairlock"})
        for key, v in hr.items():
            with self.subTest(route=key):
                self.assertGreaterEqual(v["ops_ok"], 10)
                self.assertEqual(v["ops_ok"], v["ops_total"])
                self.assertEqual(len(v["ops_log"]), v["ops_total"])
                self.assertTrue(all(o["ok"] for o in v["ops_log"]))
                m = v["metrics"]
                self.assertTrue(m["mesh"]["closed_manifold"])
                self.assertEqual(m["mesh_self_intersections"]["pairs_exact"], 0)
                self.assertTrue(m["curve_structure"]["editable_curve"])
        proc_r = self.a["assets"]["ribbon_streamer"]["metrics"]["spatial"]["arc_length_mm"]
        proc_h = self.a["assets"]["hairlock_s_strand"]["metrics"]["spatial"]["arc_length_mm"]
        self.assertAlmostEqual(hr["ribbon"]["metrics"]["spatial"]["arc_length_mm"] / proc_r, 1.0, delta=0.02)
        self.assertAlmostEqual(hr["hairlock"]["metrics"]["spatial"]["arc_length_mm"] / proc_h, 1.0, delta=0.02)

    def test_negative_controls_are_rejected_by_structural_gates(self):
        neg = self.a["negative_controls"]
        self.assertEqual(set(neg), {"open_profile_ribbon", "twist_jump_ribbon",
                                    "no_taper_lock", "self_crossing_ribbon"})
        open_c = neg["open_profile_ribbon"]["metrics"]
        self.assertFalse(open_c["mesh"]["closed_manifold"])
        self.assertGreater(open_c["mesh"]["boundary_edges"], 0)
        twist_c = neg["twist_jump_ribbon"]["metrics"]
        self.assertGreater(twist_c["twist"]["max_key_step_deg"], 45.0)
        no_tap = neg["no_taper_lock"]["metrics"]
        self.assertGreater(no_tap["radial_taper"]["tip_over_mid"], 0.35)
        cross = neg["self_crossing_ribbon"]["metrics"]
        self.assertGreater(cross["mesh_self_intersections"]["pairs_exact"], 0)
        for key, v in neg.items():
            with self.subTest(neg=key):
                self.assertTrue(v["detected_by"])

    def test_wear_rest_and_walk_outside_root_zero(self):
        self.assertEqual(self.w["schema"], "curve-knowledge-wear/v1")
        self.assertEqual(set(self.w["anchors"]), {"hairlock_s_strand", "ribbon_streamer"})
        self.assertIn("BONE", self.w["binding"])
        # ahoge root tangent points up; ribbon root tangent flows back/up; guards the anchor-frame metrics bug
        self.assertGreater(self.w["anchors"]["hairlock_s_strand"]["root_tangent_world"][2], 0.8)
        self.assertLess(self.w["anchors"]["ribbon_streamer"]["root_tangent_world"][2], -0.3)
        for key in ("hairlock_s_strand", "ribbon_streamer"):
            with self.subTest(worn=key):
                a = self.w["anchors"][key]
                self.assertEqual(a["curve_structure"]["object_type"], "CURVE")
                self.assertTrue(a["curve_structure"]["editable_curve"])
                r = self.w["rest"][key]
                for tgt, hit in r["outside_root_exact"].items():
                    self.assertEqual(hit["pairs_exact"], 0, (key, tgt))
                self.assertEqual(r["self_intersections"]["pairs_exact"], 0)
                # Root cap is intentionally embedded into Hair only (documented design intent).
                self.assertEqual(r["full_exact"]["Hair"]["pairs_exact"], 20)
                for tgt, hit in r["full_exact"].items():
                    if tgt != "Hair":
                        self.assertEqual(hit["pairs_exact"], 0, (key, tgt))
                self.assertGreater(r["outside_root_min_dist"]["Body"]["min_mm"], 1.0)
        frames = [f["frame"] for f in self.w["walk"]]
        self.assertEqual(frames, [1, 5, 9, 13, 17, 21, 25, 29, 33, 34])
        nonzero = [(f["frame"], k, tgt, n) for f in self.w["walk"]
                   for k, objs in f["objects"].items() for tgt, n in objs.items() if n]
        self.assertEqual(nonzero, [])


class CurveKnowledgeDeliveryTest(unittest.TestCase):
    def test_scripts_doc_json_and_images_exist(self):
        for s in SCRIPTS:
            self.assertTrue((WB / s).is_file(), s)
            self.assertGreater((WB / s).stat().st_size, 500, s)
        self.assertTrue(DOC.is_file())
        doc = DOC.read_text(encoding="utf-8")
        for needle in ("L5", "L6", "Curve to Mesh", "Parallel Transport", "Walk"):
            self.assertIn(needle, doc)
        for j in ("assets_metrics.json", "wear_metrics.json",
                  "render_report.json", "render_worn_report.json"):
            self.assertTrue((EV / j).is_file(), j)
        for img in ASSET_IMAGES + WORN_IMAGES:
            p = EV / img
            self.assertTrue(p.is_file(), img)
            self.assertGreater(p.stat().st_size, 3000, img)
            self.assertEqual(p.read_bytes()[:4], b"RIFF", img)

    def test_render_reports_cover_all_shots(self):
        a = load("render_report.json")
        self.assertEqual(a["schema"], "curve-knowledge-renders/v1")
        names = {s["name"] for s in a["shots"]}
        self.assertEqual(len(a["shots"]), 13)
        self.assertIn("11_wire_ribbon_34", names)
        self.assertIn("12_wire_hairlock_34", names)
        self.assertTrue(all(s["seconds"] > 0.5 for s in a["shots"]))
        w = load("render_worn_report.json")
        self.assertEqual(w["schema"], "curve-knowledge-worn-renders/v1")
        self.assertEqual(len(w["shots"]), 5)
        self.assertTrue(any("walk25" in s["name"] for s in w["shots"]))


if __name__ == "__main__":
    unittest.main()
