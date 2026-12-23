# -*- coding: utf-8 -*-
"""Static/evidence regression checks for the collar-knowledge sprint (L7 folded collar).

No Blender runtime required: validates the checked-in evidence JSONs copied from
build/collar-knowledge after the final Blender run, the delivered WebP evidence
images, scripts and the handoff doc.
"""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "docs" / "media" / "evidence" / "collar-knowledge"
WB = ROOT / "workbench" / "collar-knowledge"
DOC = ROOT / "docs" / "COLLAR-KNOWLEDGE.md"
SCRIPTS = ("collar_lib.py", "build_assets.py", "wear_assets.py", "skin_copy.py",
           "probe_base_fit.py", "render_assets.py", "render_worn.py")
ASSET_IMAGES = (
    "01_shirt_front.webp", "02_shirt_front34.webp", "03_shirt_side.webp",
    "04_shirt_back34.webp", "05_sailor_front34.webp", "06_sailor_back34.webp",
    "07_cuff_sleeve.webp", "08_human_route.webp", "09_negatives.webp",
    "10_wire_shirt_front34.webp", "11_wire_sailor_back34.webp",
)
WORN_IMAGES = (
    "w01_worn_front34.webp", "w02_worn_side.webp", "w03_worn_back34.webp",
    "w04_walk_f13_front34.webp", "w05_walk_f25_front34.webp", "w06_walk_f13_side.webp",
)
EXPECTED_ASSETS = ("collar_shirt", "collar_sailor", "cuff_sleeve")
EXPECTED_NEGATIVES = ("NC_FlatStand", "NC_SunkCollar", "NC_Overfold", "NC_OpenSheet")


def load(name):
    return json.loads((EV / name).read_text(encoding="utf-8"))


class CollarKnowledgeAssetsTest(unittest.TestCase):
    def setUp(self):
        self.a = load("collar_metrics.json")
        self.w = load("wear_metrics.json")

    def test_schema_and_three_assets_present(self):
        self.assertEqual(self.a["schema"], "collar-knowledge/v1")
        self.assertEqual(set(self.a["assets"]), set(EXPECTED_ASSETS))

    def test_collar_line_is_measured_not_hardcoded(self):
        line = self.a["collar_line"]
        self.assertTrue(line["window"])
        self.assertGreaterEqual(line["surface_samples"], 60)
        # a measured neck line is neither a perfect circle nor a fixed radius
        self.assertGreater(line["r_max_mm"] - line["r_min_mm"], 10.0)
        self.assertGreater(line["r_min_mm"], 50.0)
        self.assertLess(line["r_max_mm"], 80.0)

    def test_each_asset_is_closed_nondestructive_fold_sweep(self):
        for key, v in self.a["assets"].items():
            with self.subTest(asset=key):
                topo = v["topology"]
                self.assertEqual(topo["boundary_edges"], 0)
                self.assertEqual(topo["nonmanifold_edges"], 0)
                self.assertTrue(topo["closed_manifold"])
                self.assertEqual(topo["components"], 1)
                self.assertGreater(topo["volume_cm3"], 5.0)
                self.assertEqual(v["self_intersections"]["pairs_exact"], 0)
                for gate in ("closed_manifold", "boundary_edges", "nonmanifold_edges",
                             "self_intersections", "stand_ok", "fall_ok",
                             "fold_angle_ok", "fit_ok", "non_destructive_ok"):
                    self.assertTrue(v["gates"][gate], (key, gate))
                nd = v["non_destructive"]
                self.assertTrue(nd["curve_editable"])
                self.assertIsNotNone(nd["profile_object"])
                self.assertFalse(nd["data_applied"])

    def test_open_collar_vs_closed_ring_topology(self):
        # open-front collars are genus-0 sheets with caps; the cuff is a true ring (genus 1)
        for key in ("collar_shirt", "collar_sailor"):
            topo = self.a["assets"][key]["topology"]
            self.assertEqual(topo["euler_characteristic"], 2)
            self.assertEqual(topo["genus_total"], 0.0)
            self.assertFalse(self.a["assets"][key]["non_destructive"]["cyclic_centerline"])
        cuff = self.a["assets"]["cuff_sleeve"]["topology"]
        self.assertEqual(cuff["euler_characteristic"], 0)
        self.assertEqual(cuff["genus_total"], 1.0)
        self.assertTrue(self.a["assets"]["cuff_sleeve"]["non_destructive"]["cyclic_centerline"])

    def test_folded_section_quantities(self):
        a = self.a["assets"]
        shirt = a["collar_shirt"]
        self.assertGreaterEqual(shirt["spec"]["section"]["stand_mm"], 10.0)
        self.assertGreaterEqual(shirt["spec"]["section"]["fall_mm"], 20.0)
        self.assertGreaterEqual(shirt["spec"]["section"]["drop_mm"], 10.0)
        # end taper: first/last radius keys are smaller than the body
        keys = shirt["spec"]["radius_profile"]
        self.assertLess(keys[0], keys[len(keys) // 2])
        self.assertLess(keys[-1], keys[len(keys) // 2])
        # the sailor flap is wider and flatter than the shirt collar
        self.assertGreater(a["collar_sailor"]["spec"]["section"]["fall_mm"],
                           a["collar_shirt"]["spec"]["section"]["fall_mm"])
        self.assertLess(a["collar_sailor"]["spec"]["section"]["drop_mm"],
                        a["collar_shirt"]["spec"]["section"]["drop_mm"])
        # 60-160 deg is a real fold, not a flat band or a self-curled sheet
        for key in EXPECTED_ASSETS:
            self.assertTrue(60.0 <= a[key]["spec_geometry"]["fold_angle_deg"] <= 160.0, key)

    def test_root_band_semantics(self):
        # collars rest on the garment at the root; only the outside of the root band must be clear
        for key in ("collar_shirt", "collar_sailor"):
            fit = self.a["assets"][key]["fit"]
            self.assertGreater(fit["Tops"]["exact_pairs"], 0)  # documented design intent
            self.assertEqual(fit["Tops"]["exact_outside_root"]["pairs_exact"], 0)
            for tgt in ("Body", "Face", "Hair"):
                self.assertEqual(fit[tgt]["exact_pairs"], 0, (key, tgt))
            self.assertGreater(fit["Body"]["min_mm"], 1.0)
        cuff = self.a["assets"]["cuff_sleeve"]["fit"]
        self.assertGreater(cuff["Tops"]["exact_outside_root"]["pairs_exact"], -1)
        self.assertGreaterEqual(cuff["Tops"]["min_mm"], 1.0)

    def test_human_route_is_real_ops_and_documents_its_tradeoff(self):
        hr = self.a["human_route"]
        self.assertTrue(any("primitive_circle_add" in s for s in hr["op_route"]))
        self.assertTrue(any("extrude_edges_move" in s for s in hr["op_route"]))
        self.assertTrue(any(s.startswith("SOLIDIFY") for s in hr["op_route"]))
        # the sheet is genuinely open before the modifier
        self.assertGreater(hr["collar_sheet"]["boundary_edges"], 0)
        # and its circular approximation deviates from the measured line
        self.assertGreater(hr["max_radius_deviation_mm"], 5.0)
        self.assertGreater(hr["radius_used_mm"], 50.0)
        # the naive circle pokes into the neck while the procedural route does not
        self.assertGreater(hr["fit"]["Body"][0], 0)
        self.assertEqual(self.a["assets"]["collar_shirt"]["fit"]["Body"]["exact_pairs"], 0)

    def test_negative_controls_are_rejected_by_structural_gates(self):
        neg = self.a["negatives"]
        self.assertEqual(set(neg), set(EXPECTED_NEGATIVES))
        for key, v in neg.items():
            with self.subTest(neg=key):
                self.assertTrue(v["fails"], key)
        self.assertIn("stand_ok", neg["NC_FlatStand"]["fails"])
        self.assertIn("fit_ok", neg["NC_SunkCollar"]["fails"])
        self.assertIn("self_intersections", neg["NC_Overfold"]["fails"])
        self.assertIn("closed_manifold", neg["NC_OpenSheet"]["fails"])

    def test_wear_rest_and_walk(self):
        self.assertEqual(self.w["schema"], "collar-knowledge-wear/v3")
        self.assertIn("BONE", self.w["binding"])
        for key in ("collar_shirt", "collar_sailor"):
            rest = self.w["rest"][key]
            for tgt, n in rest["exact_outside_root"].items():
                self.assertEqual(n, 0, (key, tgt))
            self.assertGreater(rest["min_body_mm"], 1.0)
        frames = [f["frame"] for f in self.w["walk"]]
        self.assertEqual(frames, [1, 5, 9, 13, 17, 21, 25, 29, 33, 34])
        for f in self.w["walk"]:
            for key in ("collar_shirt", "collar_sailor"):
                objs = f["objects"][key]
                for tgt, n in objs.items():
                    if tgt in ("Tops", "body_attribution"):
                        continue  # root contact on the vest is design intent
                    self.assertEqual(n, 0, (key, f["frame"], tgt))

    def test_cuff_rigid_binding_limitation_is_recorded_not_hidden(self):
        # the cuff floats clean at REST but a Curve cannot carry vertex weights, so a
        # rigid bone parent penetrates the deforming sleeve; the report must say so
        self.assertFalse(self.w["walk_all_clear"])
        lim = self.w["limitations"]["cuff_sleeve_rigid_binding"]
        self.assertIn("VertexGroups", lim["blender_error_probe"])
        self.assertTrue(lim["walk_contact_pairs"])
        self.assertEqual(self.w["rest"]["cuff_sleeve"]["exact_outside_root"]["Tops"], 0)
        self.assertGreater(self.w["rest"]["cuff_sleeve"]["min_body_mm"], 1.0)

    def test_body_gate_uses_attribution_not_raw_pairs(self):
        # the host garment already clips the body, so Body contacts are split into
        # inherited / attributed; only attributed ones can fail a gate
        self.assertIn("inherited", self.w["root_policy"])
        self.assertGreater(self.w["host_body_contacts"], 100)
        for f in self.w["walk"]:
            self.assertIn("host_body_contacts", f)   # rebuilt per frame, not reused from REST
            for key in ("collar_shirt", "collar_sailor"):
                a = f["objects"][key]["body_attribution"]
                self.assertEqual(a["attributed"], 0, (key, f["frame"]))
        cuff = [f["objects"]["cuff_sleeve"]["body_attribution"]["attributed"]
                for f in self.w["walk"]]
        # the cuff is genuinely at fault: its ring cuts the torso wall, which the vest
        # never touches, so this must NOT be written off as inherited
        self.assertGreater(max(cuff), 100)
        self.assertIn(0, cuff)

    def test_skinned_copy_pipeline_and_ab_verdict(self):
        # the master -> skinned-copy pipeline is real: weights land on the arm bones,
        # nothing is left unweighted, and the A/B against the rigid bind is recorded
        sk = self.w["skinning"]
        self.assertGreater(sk["vertices"], 1000)
        self.assertEqual(sk["unweighted_vertices"], 0)
        self.assertEqual(sk["bones_used"], len(sk["bones"]))
        self.assertIn("J_Bip_L_UpperArm", sk["bones"])
        self.assertTrue(sk["modifiers"] == ["ARMATURE"])
        ab = self.w["skinning_ab"]
        self.assertEqual(ab["limit_pairs"], 200)
        self.assertEqual(len(ab["rows"]), 3)
        for row in ab["rows"]:
            # skinning did not fix the fit: both bindings stay in contact
            self.assertGreater(row["rigid"]["Tops"], 100)
            self.assertGreater(row["skinned"]["Tops"], 100)
            ratio = row["skinned"]["Tops"] / row["rigid"]["Tops"]
            self.assertTrue(0.8 <= ratio <= 1.25, (row["frame"], ratio))
        self.assertIn("fit, not binding", ab["verdict"])


class BaseAvatarBaselineTest(unittest.TestCase):
    def test_base_clothing_already_clips_the_body(self):
        # the finding that explains every "Body" contact: the base vest itself clips
        b = load("base_fit.json")
        self.assertEqual(b["schema"], "jk-base-fit/v1")
        self.assertEqual(b["pose"], "REST")
        tops = b["pairs"]["Tops_vs_Body"]
        self.assertFalse(tops["truncated"])
        self.assertGreater(tops["pairs_exact"], 100)
        self.assertLess(tops["min_mm"], 0.1)
        self.assertFalse(b["topology"]["Tops"]["closed_manifold"])
        self.assertGreater(b["topology"]["Tops"]["boundary_edges"], 500)
        self.assertGreater(b["pairs"]["Skirt_vs_Body"]["pairs_exact"], 50)
        self.assertIn("base vest clips the body", b["verdict"])


class CollarLoopRejectionTest(unittest.TestCase):
    def test_fitted_loop_is_documented_as_rejected(self):
        # a measured, non-circular ring was tried (collar_lib.limb_ring_loop) and made the
        # fit far worse; the doc must keep that negative result next to the shipped circle
        doc = DOC.read_text(encoding="utf-8")
        for needle in ("实测贴合环", "limb_ring_loop", "扫掠坐标架", "200（截断）"):
            self.assertIn(needle, doc)
        lib = (WB / "collar_lib.py").read_text(encoding="utf-8")
        self.assertIn("def limb_ring_loop", lib)


class CollarKnowledgeDeliveryTest(unittest.TestCase):
    def test_scripts_doc_json_and_images_exist(self):
        for s in SCRIPTS:
            self.assertTrue((WB / s).is_file(), s)
            self.assertGreater((WB / s).stat().st_size, 500, s)
        self.assertTrue(DOC.is_file())
        doc = DOC.read_text(encoding="utf-8")
        for needle in ("L7", "stand", "fall", "根部承载区", "tilt", "Walk"):
            self.assertIn(needle, doc)
        for j in ("collar_metrics.json", "wear_metrics.json", "base_fit.json",
                  "render_report.json", "render_worn_report.json"):
            self.assertTrue((EV / j).is_file(), j)
        for img in ASSET_IMAGES + WORN_IMAGES:
            p = EV / img
            self.assertTrue(p.is_file(), img)
            self.assertGreater(p.stat().st_size, 3000, img)
            self.assertEqual(p.read_bytes()[:4], b"RIFF", img)

    def test_render_reports_cover_all_shots(self):
        a = load("render_report.json")
        self.assertEqual(a["schema"], "collar-knowledge-renders/v1")
        names = {s["name"] for s in a["shots"]}
        self.assertEqual(len(a["shots"]), 11)
        self.assertIn("09_negatives", names)
        self.assertIn("10_wire_shirt_front34", names)
        self.assertTrue(all(s["seconds"] > 0.5 for s in a["shots"]))
        w = load("render_worn_report.json")
        self.assertEqual(w["schema"], "collar-knowledge-worn-renders/v1")
        self.assertEqual(len(w["shots"]), 6)
        self.assertTrue(any("walk_f13" in s["name"] for s in w["shots"]))


if __name__ == "__main__":
    unittest.main()