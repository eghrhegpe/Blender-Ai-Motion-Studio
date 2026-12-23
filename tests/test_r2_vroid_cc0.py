# -*- coding: utf-8 -*-
"""Static regression checks for the R2 downgraded CC0 VRoid + lochara run.

No Blender/network needed: validates the tracked recipe, acceptance JSON,
probe evidence and documentation registration.
"""
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("r_screen", ROOT / "tools" / "r_screen.py")
r_screen = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(r_screen)

EVIDENCE = ROOT / "docs" / "media" / "evidence" / "r2-vroid"
ACCEPTANCE = EVIDENCE / "r2-vroid-cc0.json"
GLB_PROBE = EVIDENCE / "glb-probe.json"
EDIT_PROBE = EVIDENCE / "vrm-edit-probe.json"
CONTACT = EVIDENCE / "contact-sheet.png"
RECIPE = ROOT / "workbench" / "r-experiments" / "vroid-cc0" / "character.json"
DOC = ROOT / "docs" / "R2-VROID-CC0-EDITABILITY.md"


class R2VroidEvidenceTest(unittest.TestCase):
    def test_acceptance_json_is_valid_r_acceptance_v1(self):
        doc = json.loads(ACCEPTANCE.read_text(encoding="utf-8"))
        self.assertEqual(r_screen.validate_acceptance(doc), [])
        self.assertEqual(doc["route"], "R2")
        self.assertTrue(doc["outputs"]["editable_mesh"])
        self.assertEqual(doc["tool"]["man_interventions"], 0)
        self.assertEqual(doc["tool"]["api_cost_usd"], 0.0)

    def test_recipe_targets_cc0_vroid_and_mixamo_contract(self):
        recipe = json.loads(RECIPE.read_text(encoding="utf-8"))
        self.assertEqual(recipe["base"]["licence"], "CC0")
        self.assertIn("vroid-studio-cc0-models", recipe["base"]["source"])
        self.assertEqual(recipe["style"]["bones"], "mixamo")
        self.assertEqual(sorted(recipe["style"]["morphs"]["keep"]), ["blink", "happy"])
        self.assertEqual(sorted(recipe["contract"]["morphs"]), ["blink", "happy"])
        self.assertIn("Head", recipe["contract"]["bones"])

    def test_glb_metrics_exclude_importer_helper_and_are_consistent(self):
        gp = json.loads(GLB_PROBE.read_text(encoding="utf-8"))
        self.assertEqual(gp["import_helpers_excluded"], ["Icosphere"])
        self.assertEqual(gp["topology"]["base"]["verts"], 18271)
        self.assertEqual(gp["topology"]["base"]["tris"], 26007)
        self.assertEqual(gp["topology"]["base"]["quad_ratio"], 0.0)
        self.assertEqual(gp["skin_weights"]["unweighted_vertices"], 0)
        self.assertEqual(gp["skin_weights"]["armature_bones"], 156)
        self.assertTrue(gp["pose_test"]["rest_space_mismatch_in_optimized_glb"])
        self.assertIn("raw", gp["pose_test"]["source_glb"])
        # all required r-acceptance/v1 keys actually came from measured data
        for k in ("verts", "faces", "quads", "ngons", "nonmanifold_edges", "degenerate_faces"):
            self.assertIsInstance(gp["topology"]["base"][k], int)

    def test_vrm_edit_roundtrip_persisted_all_edits(self):
        ep = json.loads(EDIT_PROBE.read_text(encoding="utf-8"))
        v = ep["verification"]
        self.assertEqual(v["brow_faces_remaining"], 0)
        self.assertTrue(v["shape_keys_preserved"])
        self.assertTrue(v["armature_bones_preserved"])
        self.assertTrue(v["spring_counts_preserved"])
        self.assertGreater(v["expression_drive_after_reimport"]["max_vertex_displacement_m"], 0)
        self.assertGreater(v["rig_pose_drive_after_reimport"]["max_vertex_displacement_m"], 0)
        self.assertEqual(ep["baseline"]["armature_bones"], 156)
        self.assertEqual(ep["baseline"]["shape_keys"]["Face"], 42)
        self.assertIn("VRM", ep["roundtrip"]["vrm_header_edited"]["extensions_used"])

    def test_acceptance_matches_probe_outputs(self):
        doc = json.loads(ACCEPTANCE.read_text(encoding="utf-8"))
        gp = json.loads(GLB_PROBE.read_text(encoding="utf-8"))
        ep = json.loads(EDIT_PROBE.read_text(encoding="utf-8"))
        self.assertEqual(doc["topology"]["base"], gp["topology"]["base"])
        self.assertEqual(doc["skin_weights"]["armature_bones"], gp["skin_weights"]["armature_bones"])
        self.assertEqual(doc["post_gen_editability"]["source_vrm_edit_probe"]["verification"], ep["verification"])
        self.assertTrue(all(doc["post_gen_editability"]["source_vrm_edit_probe"]["editability_success"].values()))

    def test_v02_archived_boot_evidence_keeps_skirt_limit(self):
        # Archived evidence consistency, not another Blender runtime test.
        report = json.loads((EVIDENCE / "v02-short-boots.json").read_text(encoding="utf-8"))
        self.assertTrue(report["boot_surface_checks_pass"])
        self.assertTrue(report["skirt_baseline_unchanged"])
        self.assertTrue(report["original_shoes_restored"])
        for name, rows in report["states"].items():
            self.assertEqual([r["frame"] for r in rows], list(range(1, 49)))
            if name != "original":
                self.assertTrue(all(r["shoe_pair"] == 0 for r in rows))
                for side in ("L", "R"):
                    for metric in ("skin", "skirt", "self_nonadjacent"):
                        self.assertTrue(all(r[f"V02.Boot.{side}_{metric}"] == 0 for r in rows))
        self.assertGreater(max(r["skin_skirt"] for r in report["states"]["combined"]),
                           max(r["skin_skirt"] for r in report["states"]["original"]))
        self.assertLess(max(report["reopen_max_mm"].values()), .01)

    def test_v03_archived_art_evidence_keeps_action_and_limits(self):
        # Evidence consistency only; the native experiment is documented separately.
        report = json.loads((EVIDENCE / "v03-character-art.json").read_text(encoding="utf-8"))
        self.assertTrue(report["reopen"])
        self.assertEqual(report["hair"]["added_bones"], 16)
        self.assertEqual(report["face_shape_keys"], 57)
        self.assertEqual(report["skin_shirt_signature"][1], 9798)
        self.assertEqual([r["frame"] for r in report["rows"]], list(range(1, 49)))
        for r in report["rows"]:
            for key in ("belt_skin", "belt_skirt", "buckle_skin", "buckle_skirt"):
                self.assertEqual(r[key], [0, 0])
            self.assertEqual(r["bow_skin"], 0)
            self.assertEqual(r["hair_face"], report["hair"]["donor_face_pairs"])
        self.assertLess(max(report["bow_attachment"]["edge_error_mm"].values()), .001)
        self.assertTrue((EVIDENCE / "v03-character-art.webp").is_file())

    def test_visual_and_docs_registered(self):
        self.assertTrue(CONTACT.is_file())
        self.assertGreater(CONTACT.stat().st_size, 10000)
        self.assertTrue(DOC.is_file())
        text = DOC.read_text(encoding="utf-8")
        for heading in ("结论先行", "环境", "复现命令", "统一验收表", "人工干预", "失败与限制", "下一步"):
            self.assertIn(heading, text)
        index = (ROOT / "docs" / "index.d" / "evidence.md").read_text(encoding="utf-8")
        self.assertIn("R2-VROID-CC0-EDITABILITY.md", index)


if __name__ == "__main__":
    unittest.main()