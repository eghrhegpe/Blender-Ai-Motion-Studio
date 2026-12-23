# -*- coding: utf-8 -*-
"""Static regression for face sliders + eye shape controls + expression/reimport checks."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/media/evidence/face-sliders/face-sliders.json"
DOC = ROOT / "docs/FACE-SLIDERS.md"
SCRIPT = ROOT / "workbench/r-experiments/probe_face_sliders.py"
IMG_FACE = ROOT / "docs/media/evidence/face-sliders/face-sliders-presets.png"
IMG_EYE = ROOT / "docs/media/evidence/face-sliders/eye-shape-presets.png"
IMG_EXPR = ROOT / "docs/media/evidence/face-sliders/face-expression-combos.png"


class TestFaceSliders(unittest.TestCase):
    def test_face_keys_and_linear_presets(self):
        data = json.loads(EVIDENCE.read_text(encoding="utf-8"))
        self.assertEqual(data["schema"], "face-sliders/v1")
        face_keys = ["FaceJawWidth", "FaceChinWidth", "FaceCheekOut", "FaceCheekForward",
                     "FaceHeight", "FaceTempleWidth", "FaceChinForward"]
        eye_keys = ["EyeWidth", "EyeHeight", "EyeSpacing", "EyeTilt"]
        self.assertEqual(data["invariants"]["added_keys"], face_keys + eye_keys)
        for k in face_keys:
            self.assertIn(k, data["key_checks"])
            self.assertEqual(data["key_checks"][k]["mouth_max_mm"], 0.0)
            self.assertEqual(data["key_checks"][k]["brow_max_mm"], 0.0)
        self.assertEqual(set(data["face_presets"]), {"Oval", "SharpV", "RoundYouth"})
        for p in data["face_presets"].values():
            self.assertLess(p["linear_vs_direct_preset_max_diff_mm"], 0.001)
        self.assertAlmostEqual(data["face_presets"]["Oval"]["metrics"]["jaw_width_mm"], 111.31, places=2)
        self.assertAlmostEqual(data["face_presets"]["SharpV"]["metrics"]["jaw_width_mm"], 100.75, places=2)
        self.assertAlmostEqual(data["face_presets"]["RoundYouth"]["metrics"]["jaw_width_mm"], 128.82, places=2)

    def test_eye_presets_metrics_and_guards(self):
        data = json.loads(EVIDENCE.read_text(encoding="utf-8"))
        base = data["base_metrics"]["eye"]
        self.assertAlmostEqual(base["left_eye_bbox_w_mm"], 83.51, places=2)
        self.assertAlmostEqual(base["left_eye_bbox_h_mm"], 49.48, places=2)
        p = data["eye_presets"]
        self.assertEqual(set(p), {"BigRound", "SharpCat", "WideDroop"})
        self.assertAlmostEqual(p["BigRound"]["metrics"]["left_eye_bbox_w_mm"], 93.54, places=2)
        self.assertAlmostEqual(p["BigRound"]["metrics"]["left_eye_bbox_h_mm"], 56.90, places=2)
        self.assertAlmostEqual(p["SharpCat"]["metrics"]["left_eye_bbox_h_mm"], 44.45, places=2)
        self.assertAlmostEqual(p["WideDroop"]["metrics"]["inner_gap_mm"], 27.69, places=2)
        for v in p.values():
            self.assertEqual(v["moved_vertices"], 1014)
            self.assertLessEqual(v["max_displacement_mm"], 8.0)
            self.assertEqual(v["mouth_brow_max_displacement_mm"], 0.0)
            self.assertEqual(v["far_skin_max_displacement_mm"], 0.0)
        inv = data["invariants"]
        self.assertEqual(inv["orig_shape_key_count_including_basis"], 57)
        self.assertEqual(inv["new_shape_key_count_including_basis"], 68)
        self.assertTrue(inv["orig_keys_preserved"])
        self.assertTrue(inv["topology_unchanged"])
        self.assertTrue(inv["materials_unchanged"])
        self.assertTrue(inv["images_unchanged"])
        self.assertEqual(inv["face_keys_non_skin_max_displacement_mm"], 0.0)
        self.assertEqual(inv["eye_keys_mouth_brow_max_displacement_mm"], 0.0)
        self.assertEqual(inv["eye_component_vertices"], 778)
        self.assertEqual(inv["exclusive_skin_vertices"], 780)
        self.assertEqual(inv["skin_vertices_shared_with_other_materials_excluded"], 0)

    def test_exports_and_reimport(self):
        data = json.loads(EVIDENCE.read_text(encoding="utf-8"))
        self.assertEqual(set(data["outputs"]), {"face-sliders.blend", "face-sliders.glb", "face-sliders.vrm"})
        for v in data["outputs"].values():
            self.assertGreater(v["bytes"], 1_000_000)
            self.assertEqual(len(v["sha256"]), 64)
        for kind in ("glb", "vrm"):
            r = data["reimport"][kind]
            self.assertTrue(r["ok"], r)
            self.assertEqual(r["shape_key_count_including_basis"], 68)
            self.assertTrue(r["all_wanted_present"])
            self.assertTrue(all(r["missing_original_expressions_sample"].values()))
        self.assertLess(data["timings_s"]["total_s"], 180.0)

    def test_independent_native_audit(self):
        report = json.loads((EVIDENCE.parent / "native-audit.json").read_text(encoding="utf-8"))
        self.assertEqual(report["schema"], "native-face-slider-audit/v1")
        self.assertEqual(report["vertices"], 2054)
        self.assertEqual(report["total_keys"], 68)
        self.assertTrue(report["original_key_coordinates_unchanged"])
        self.assertGreater(report["presets"]["SharpV"]["old_vs_intended_max_mm"], 10)
        self.assertAlmostEqual(report["presets"]["SharpV"]["fixed_jaw_mm"], 100.75, places=2)
        for preset in report["presets"].values():
            self.assertLess(preset["fixed_vs_intended_max_mm"], .005)
        self.assertEqual(len(report["combined_face_eye_expression_max_error_mm"]), 27)
        self.assertLess(max(report["combined_face_eye_expression_max_error_mm"].values()), .005)
        self.assertLess(max(report["reopened_max_error_mm"].values()), .005)
        self.assertTrue((EVIDENCE.parent / "native-before-after.webp").is_file())

    def test_doc_script_images_and_index(self):
        self.assertTrue(SCRIPT.is_file() and SCRIPT.stat().st_size > 2000)
        for img in (IMG_FACE, IMG_EYE, IMG_EXPR):
            self.assertTrue(img.is_file() and img.stat().st_size > 10_000)
        doc = DOC.read_text(encoding="utf-8")
        for needle in ("FaceJawWidth", "EyeWidth", "EyeSpacing", "EyeTilt", "BigRound", "SharpCat",
                       "WideDroop", "0.000000 mm", "111.277 s", "eye-shape-presets.png",
                       "face-expression-combos.png", "68 个形态键"):
            self.assertIn(needle, doc)
        script = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("FACE_SLIDERS_OK", script)
        self.assertIn("probe_face_shaping", script)
        index = (ROOT / "docs/index.d/evidence.md").read_text(encoding="utf-8")
        self.assertIn("FACE-SLIDERS.md", index)
        self.assertIn("FACE-SLIDERS.md", (ROOT / "docs/ROADMAP-R-EXPERIMENTS.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
