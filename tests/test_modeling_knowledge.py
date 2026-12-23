# -*- coding: utf-8 -*-
"""Static/evidence regression checks for the modeling-knowledge sprint.

No Blender runtime required: validates the checked-in evidence JSONs (copied
from build/modeling-knowledge after the final Blender run), the delivered
evidence images, scripts and handoff doc.
"""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "docs" / "media" / "evidence" / "modeling-knowledge"
WB = ROOT / "workbench" / "modeling-knowledge"
DOC = ROOT / "docs" / "MODELING-KNOWLEDGE.md"
SCRIPTS = ("mk_lib.py", "build_assets.py", "transfer_knowledge.py", "wear_assets.py",
           "render_assets.py", "render_worn_transfer.py", "plot_garter_section.py")
IMAGES = (
    "01_star_hairclip_34.webp", "02_hollow_buckle_34.webp", "03_leather_garter_34.webp",
    "04_buckled_garter_buckle.webp", "05_compare_proc_vs_human_front.webp",
    "05b_compare_buckle_proc_vs_human.webp", "05c_compare_star_proc_vs_human.webp",
    "06_negative_controls.webp", "07_wire_buckled_34.webp",
    "08_transfer_bracelet.webp", "08b_transfer_bracelet_close.webp",
    "09_transfer_choker.webp", "10_transfer_belt.webp", "11_transfer_belt_34.webp",
    "12_worn_character_front.webp", "13_worn_thigh_garters_rest.webp",
    "14_worn_hairclip_rest.webp", "15_worn_walk25_front.webp",
    "16_worn_walk25_thigh.webp", "17_garter_section_profile.webp",
)


def load(name):
    return json.loads((EV / name).read_text(encoding="utf-8"))


class ModelingKnowledgeAssetsTest(unittest.TestCase):
    def setUp(self):
        self.a = load("assets_metrics.json")

    def test_schema_and_four_assets_present(self):
        self.assertEqual(self.a["schema"], "modeling-knowledge-assets/v1")
        for k in ("star_hair_clip", "hollow_buckle", "leather_garter", "buckled_garter"):
            self.assertIn(k, self.a)
        self.assertEqual(self.a["section"]["garter_mid_height_m"], 0.66)

    def test_l1_star_clip_parts_closed_and_volume_matches_analytic(self):
        s = self.a["star_hair_clip"]
        self.assertEqual(s["through_holes_expected"], 0)
        for name, part in s["parts"].items():
            self.assertTrue(part["closed_manifold"], name)
            self.assertEqual(part["euler_characteristic"], 2, name)
            self.assertEqual(part["boundary_edges"], 0, name)
        self.assertLess(abs(s["main_star_volume_error_pct"]), 3.0)
        self.assertEqual(len(s["parts"]), 7)
        self.assertTrue(s["human_route"]["ops"])

    def test_l2_hollow_buckle_has_real_through_hole(self):
        b = self.a["hollow_buckle"]
        m = b["metrics"]
        self.assertTrue(m["closed_manifold"])
        self.assertEqual(m["euler_characteristic"], 0)
        self.assertEqual(m["genus_total"], 1.0)
        self.assertEqual(m["self_intersections"]["pairs_exact"], 0)
        for ray in b["hole_rays"]:
            self.assertEqual(ray["hits"], 0)
        for ray in b["bar_rays"]:
            self.assertEqual(ray["hits"], 2)
        hr = b["human_route"]["metrics"]
        self.assertEqual(hr["euler_characteristic"], 0)
        self.assertEqual(hr["genus_total"], 1.0)
        self.assertTrue(all(r["hits"] == 0 for r in b["human_route"]["hole_rays"]))

    def test_l3_garter_real_contour_smooth_and_gap_holds(self):
        g = self.a["leather_garter"]
        m = g["metrics"]
        self.assertTrue(m["closed_manifold"])
        self.assertEqual(m["euler_characteristic"], 0)
        self.assertEqual(m["genus_total"], 1.0)
        self.assertEqual(m["self_intersections"]["pairs_exact"], 0)
        self.assertEqual(g["band_vs_body_exact"]["pairs_exact"], 0)
        self.assertEqual(g["stitch_vs_body_exact"]["pairs_exact"], 0)
        self.assertGreaterEqual(g["inner_gap_samples_mm"]["min"], 2.0)
        self.assertGreaterEqual(g["surface_min_distance_to_body"]["min_mm"], 2.0)
        self.assertLess(abs(g["volume_vs_circle_formula_pct"]), 3.0)
        p = g["parameters"]
        self.assertEqual(p["construction_gap_with_sampling_safety_mm"], 4.2)
        self.assertEqual(p["angular_smooth_sigma_bins"], 20.0)
        self.assertEqual(p["angular_dilation_bins"], 10.0)
        # ellipse human route is a valid closed ring but gap varies much more.
        hm = g["human_route"]["metrics"]
        self.assertEqual(hm["euler_characteristic"], 0)
        self.assertEqual(hm["genus_total"], 1.0)
        self.assertEqual(g["human_route"]["band_vs_body_exact"]["pairs_exact"], 0)
        self.assertGreater(g["human_route"]["gap_variation_ratio"], 2.0)
        self.assertGreater(g["procedural_gap_variation_ratio"], 1.0)

    def test_l4_buckled_garter_holes_parts_and_body_clearance(self):
        b = self.a["buckled_garter"]
        p = b["parameters"]
        self.assertEqual(p["band_construction_gap_mm"], 4.2)
        self.assertEqual(p["frame_back_clearance_mm"], 5.2)
        tail = b["parts"]["tail"]
        self.assertTrue(tail["closed_manifold"])
        self.assertEqual(tail["euler_characteristic"], -4)
        self.assertEqual(tail["genus_total"], 3.0)
        self.assertEqual(tail["boundary_edges"], 0)
        self.assertEqual(len(b["hole_rays"]), 3)
        for ray in b["hole_rays"]:
            self.assertEqual(ray["center_hits"], 0)
            self.assertEqual(ray["solid_control_hits"], 2)
        for name, chk in b["body_checks"].items():
            self.assertEqual(chk["exact"]["pairs_exact"], 0, name)
        self.assertGreaterEqual(b["body_checks"]["band"]["min_distance"]["min_mm"], 2.0)
        self.assertGreaterEqual(b["body_checks"]["tail"]["min_distance"]["min_mm"], 2.0)
        # Only the brass hinge barrel is deliberately half-embedded in the frame bar.
        nonzero = {k: v["pairs_exact"] for k, v in b["cross_part_intersections"].items()
                   if v["pairs_exact"]}
        self.assertEqual(set(nonzero), {"frame__VS__hinge"})
        self.assertTrue(b["cross_part_intersections"]["frame__VS__hinge"]["intentional_joint"])
        self.assertGreater(nonzero["frame__VS__hinge"], 0)
        # L4 composed human route: L3 ellipse + L2 hollow frame + manual wrapped tail.
        h = self.a["buckled_human_route"]
        self.assertEqual(h["tail_metrics"]["euler_characteristic"], -4)
        self.assertEqual(h["tail_vs_ellipse_band_exact"]["pairs_exact"], 0)
        for ray in h["tail_hole_rays"]:
            self.assertEqual(ray["center_hits"], 0)
            self.assertEqual(ray["solid_control_hits"], 2)

    def test_negative_controls_really_distinguish_fakes(self):
        n = self.a["negative_controls"]
        fake = n["fake_buckle_solid"]
        self.assertEqual(fake["metrics"]["euler_characteristic"], 2)
        self.assertEqual(fake["hole_rays_center"][0]["hits"], 2)  # solid: ray blocked twice
        blind = n["blind_pocket"]
        self.assertEqual(blind["metrics"]["euler_characteristic"], 2)
        self.assertEqual(blind["hole_rays_center"][0]["hits"], 3)  # known noisy pocket, documented
        sheet = n["zero_thickness_sheet"]
        self.assertEqual(sheet["metrics"]["boundary_edges"], 128)
        inward = n["inward_offset_garter"]
        self.assertGreaterEqual(inward["band_vs_body_exact"]["pairs_exact"], 1)
        self.assertLess(inward["surface_min_distance_to_body"]["min_mm"], 2.0)


class ModelingKnowledgeTransferTest(unittest.TestCase):
    def setUp(self):
        self.t = load("transfer_metrics.json")

    def test_same_geometry_kernel_produced_three_new_objects(self):
        self.assertEqual(self.t["schema"], "modeling-knowledge-transfer/v1")
        self.assertEqual(set(self.t["results"]), {"bracelet", "choker", "belt"})
        for token in ("bracelet", "choker", "belt"):
            r = self.t["results"][token]
            bm = r["band_metrics"]
            self.assertTrue(bm["closed_manifold"], token)
            self.assertEqual(bm["euler_characteristic"], 0, token)
            self.assertEqual(bm["genus_total"], 1.0, token)
            self.assertEqual(bm["self_intersections"]["pairs_exact"], 0, token)

    def test_all_transfer_exact_intersections_zero(self):
        for token, r in self.t["results"].items():
            for k, v in r.items():
                if k.endswith("_exact"):
                    self.assertEqual(v["pairs_exact"], 0, f"{token}.{k}")
                    self.assertEqual(v["pairs_bvh_overlap"], 0, f"{token}.{k}")

    def test_transfer_parameters_reuse_and_recycled_components(self):
        r = self.t["results"]
        self.assertEqual(r["bracelet"]["source_bone"], "J_Bip_L_LowerArm")
        self.assertEqual(r["bracelet"]["parameters"]["width_mm"], 14.0)
        self.assertEqual(r["bracelet"]["charm_metrics"]["euler_characteristic"], 2)
        self.assertGreaterEqual(r["bracelet"]["band_vs_body_min_distance"]["min_mm"], 1.5)
        self.assertGreaterEqual(r["choker"]["band_vs_body_min_distance"]["min_mm"], 1.5)
        self.assertEqual(r["choker"]["parameters"]["origin_m"], [0.0, 0.0, 1.347])
        self.assertEqual(r["choker"]["parameters"]["targets"], ["Body", "Tops"])
        self.assertGreaterEqual(r["choker"]["band_vs_face_min_distance"]["min_mm"], 10.0)
        self.assertGreaterEqual(r["choker"]["band_vs_tops_min_distance"]["min_mm"], 1.5)
        self.assertEqual(r["choker"]["pendant_metrics"]["euler_characteristic"], 2)
        bl = r["belt"]
        self.assertTrue(bl["parameters"]["closed_loop"])
        self.assertEqual(bl["parameters"]["width_mm"], 28.0)
        self.assertEqual(bl["frame_metrics"]["euler_characteristic"], 0)
        self.assertEqual(bl["frame_metrics"]["genus_total"], 1.0)
        self.assertEqual(bl["prong_metrics"]["euler_characteristic"], 2)
        md = bl["band_vs_min_distances_mm"]
        self.assertGreaterEqual(md["body"], 10.0)
        self.assertGreaterEqual(md["tops"], 2.0)
        self.assertGreaterEqual(md["skirt"], 5.0)


class ModelingKnowledgeWearTest(unittest.TestCase):
    def setUp(self):
        self.w = load("wear_metrics.json")

    def test_binding_and_preservation(self):
        self.assertEqual(self.w["schema"], "modeling-knowledge-wear/v1")
        b = self.w["binding"]
        for name in ("LeatherGarter_Band", "BuckledGarter_Band", "BuckledGarter_Tail"):
            self.assertEqual(b[name], "transfer_body_nearest_triangle")
        self.assertIn("rigid", b["BuckledGarter_Frame"])
        self.assertEqual(b["Star_Body"], {"rigid": {"J_Bip_C_Head": 1.0}})
        p = self.w["preservation"]
        self.assertEqual(p["action_name"], "Walk_M2M_Female_CC0")
        self.assertEqual(p["tested_frames"], [1, 5, 9, 13, 17, 21, 25, 29, 33, 34])
        self.assertEqual(p["rig_bones"], 99)

    def test_rest_clearance_and_hairclip_offset(self):
        self.assertEqual(self.w["star_placement"]["clip_back_clearance_mm"], 3.2)
        parts = self.w["rest_reference"]["parts"]
        self.assertGreaterEqual(parts["LeatherGarter_Band"]["body_min_distance"]["min_mm"], 2.0)
        self.assertGreaterEqual(parts["BuckledGarter_Band"]["body_min_distance"]["min_mm"], 2.0)
        self.assertGreaterEqual(parts["BuckledGarter_Tail"]["body_min_distance"]["min_mm"], 2.0)
        for name, p in parts.items():
            if name.startswith("Star_"):
                self.assertGreaterEqual(p["hair_min_distance"]["min_mm"], 1.0, name)

    def test_all_ten_walk_frames_zero_contacts(self):
        self.assertEqual([r["frame"] for r in self.w["walk"]],
                         [1, 5, 9, 13, 17, 21, 25, 29, 33, 34])
        for row in self.w["walk"]:
            for group in ("garter_vs_body_exact", "star_vs_hair_exact",
                          "star_vs_body_exact", "cross_part_exact"):
                self.assertTrue(all(v == 0 for v in row[group].values()),
                                f"frame {row['frame']} {group}: {row[group]}")


class ModelingKnowledgeEvidenceFilesTest(unittest.TestCase):
    def test_scripts_doc_and_evidence_exist(self):
        for s in SCRIPTS:
            p = WB / s
            self.assertTrue(p.is_file() and p.stat().st_size > 500, str(p))
        self.assertTrue(DOC.is_file() and DOC.stat().st_size > 4000)
        for name in ("assets_metrics.json", "garter_section.json", "garter_section_profile.json",
                     "transfer_metrics.json", "wear_metrics.json", "render_report.json",
                     "render_worn_transfer_report.json"):
            self.assertTrue((EV / name).is_file(), name)
        for name in IMAGES:
            p = EV / name
            self.assertTrue(p.is_file() and p.stat().st_size > 3000, name)

    def test_render_reports_list_all_shots(self):
        ra = load("render_report.json")
        self.assertEqual(ra["schema"], "modeling-knowledge-renders/v1")
        names = {s["name"] for s in ra["shots"]}
        self.assertIn("05_compare_proc_vs_human_front", names)
        self.assertIn("07_wire_buckled_34", names)
        self.assertEqual(len([n for n in names if n.startswith("07_wire_")]), 4)
        self.assertEqual(len(names), 21)
        rw = load("render_worn_transfer_report.json")
        self.assertEqual(rw["schema"], "modeling-knowledge-worn-transfer-renders/v1")
        names2 = {s["name"] for s in rw["shots"]}
        for req in ("12_worn_character_front", "13_worn_thigh_garters_rest",
                    "14_worn_hairclip_rest", "15_worn_walk25_front",
                    "08_transfer_bracelet", "09_transfer_choker", "10_transfer_belt"):
            self.assertIn(req, names2)


if __name__ == "__main__":
    unittest.main()
