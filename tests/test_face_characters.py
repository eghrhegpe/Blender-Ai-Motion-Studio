# -*- coding: utf-8 -*-
"""Static regression for the three character presets built from native face/eye/brow keys."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/media/evidence/face-characters/face-characters.json"
DOC = ROOT / "docs/FACE-CHARACTERS.md"
SCRIPT = ROOT / "workbench/r-experiments/probe_face_characters.py"
IMG_CHARS = ROOT / "docs/media/evidence/face-characters/character-presets.png"
IMG_ANIM = ROOT / "docs/media/evidence/face-characters/character-animation.png"


class TestFaceCharacters(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(EVIDENCE.read_text(encoding="utf-8"))

    def test_keys_and_invariants(self):
        d = self.data
        self.assertEqual(d["schema"], "face-characters/v1")
        added = d["invariants"]["added_keys"]
        self.assertEqual(len(added), 13)
        for k in ("BrowHeight", "BrowSpacing", "EyeTilt", "FaceJawWidth"):
            self.assertIn(k, added)
        self.assertEqual(d["invariants"]["orig_shape_key_count_including_basis"], 57)
        self.assertEqual(d["invariants"]["new_shape_key_count_including_basis"], 70)
        self.assertTrue(d["invariants"]["orig_keys_preserved"])
        self.assertTrue(d["invariants"]["topology_unchanged"])
        self.assertTrue(d["invariants"]["materials_unchanged"])
        self.assertTrue(d["invariants"]["images_unchanged"])
        self.assertTrue(d["invariants"]["all_new_key_values_zero_at_save"])
        self.assertTrue(all(d["invariants"]["new_keys_have_vertex_data"].values()))
        self.assertEqual(d["invariants"]["face_keys_non_skin_max_displacement_mm"], 0.0)
        self.assertEqual(d["invariants"]["eye_keys_mouth_brow_max_displacement_mm"], 0.0)
        self.assertEqual(d["invariants"]["brow_keys_eye_mouth_max_displacement_mm"], 0.0)
        self.assertEqual(d["invariants"]["armature_bones"], 99)
        self.assertEqual(len(d["invariants"]["slider_bounds"]), 13)
        self.assertTrue(d["invariants"]["character_values_within_slider_bounds"])
        self.assertLess(d["invariants"]["native_preset_max_error_mm"], 0.01)
        sb = d["invariants"]["slider_bounds"]
        self.assertLessEqual(sb["FaceJawWidth"][0], -1.6)
        self.assertLessEqual(sb["EyeHeight"][0], -0.8)
        self.assertLessEqual(sb["BrowHeight"][0], -0.2)

    def test_characters_are_distinct(self):
        chars = self.data["characters"]
        self.assertEqual(set(chars), {"SweetOval", "CoolSharp", "GenkiRound"})
        jaw = {k: v["face"]["jaw_width_mm"] for k, v in chars.items()}
        self.assertAlmostEqual(jaw["CoolSharp"], 100.75, places=2)
        self.assertAlmostEqual(jaw["SweetOval"], 111.31, places=2)
        self.assertAlmostEqual(jaw["GenkiRound"], 128.82, places=2)
        self.assertGreater(jaw["GenkiRound"] - jaw["CoolSharp"], 25.0)
        eye_h = {k: v["eye"]["left_eye_bbox_h_mm"] for k, v in chars.items()}
        self.assertAlmostEqual(eye_h["SweetOval"], 56.90, places=2)
        self.assertAlmostEqual(eye_h["CoolSharp"], 44.45, places=2)
        gap = {k: v["eye"]["inner_gap_mm"] for k, v in chars.items()}
        self.assertAlmostEqual(gap["GenkiRound"], 27.69, places=2)
        self.assertGreater(gap["GenkiRound"] - gap["SweetOval"], 10.0)
        brow_z = {k: v["brow"]["brow_center_z_mm"] for k, v in chars.items()}
        self.assertAlmostEqual(brow_z["CoolSharp"], 1482.54, places=2)
        self.assertAlmostEqual(brow_z["GenkiRound"], 1486.14, places=2)
        for k, v in chars.items():
            self.assertGreaterEqual(v["moved_vertices"], 1380)
            self.assertLess(v["moved_vertices"], 1400)
            self.assertLessEqual(v["max_displacement_mm"], 11.0)
            self.assertEqual(v["mouth_max_mm"], 0.0)
            self.assertEqual(len(v["values"]), 13)

    def test_falloff_variants(self):
        geo = self.data["euclidean_vs_geodesic"]
        v = geo["variants"]
        self.assertEqual(set(v), {"euclid_2_18", "euclid_6_20", "geodesic_4_25"})
        self.assertAlmostEqual(v["euclid_2_18"]["weight_corr_vs_2_18"], 1.0, places=4)
        self.assertGreater(v["euclid_6_20"]["weight_corr_vs_2_18"], 0.98)
        self.assertLess(v["euclid_6_20"]["skin_vertices_weight_diff_gt_0_3"], 10)
        self.assertLess(v["euclid_6_20"]["biground_skin_max_disp_diff_vs_2_18_mm"], 2.5)
        self.assertGreater(v["geodesic_4_25"]["skin_vertices_weight_diff_gt_0_3"], 50)
        self.assertLess(v["geodesic_4_25"]["weight_corr_vs_2_18"], 0.9)
        for name, item in v.items():
            self.assertEqual(item["max_weight_on_mouth_skin"], 0.0, name)
            self.assertEqual(item["biground_mouth_brow_max_mm"], 0.0, name)

    def test_exports_and_reimport(self):
        self.assertEqual(set(self.data["outputs"]), {"face-characters.blend", "face-characters.glb", "face-characters.vrm"})
        for name, meta in self.data["outputs"].items():
            self.assertGreater(meta["bytes"], 1_000_000, name)
            self.assertEqual(len(meta["sha256"]), 64, name)
        for kind in ("glb", "vrm"):
            r = self.data["reimport"][kind]
            self.assertTrue(r["ok"], r)
            self.assertEqual(r["shape_key_count_including_basis"], 70)
            self.assertTrue(r["all_wanted_present"])
            self.assertEqual(r["nonzero_values_at_import"], {})
            self.assertTrue(all(r["original_expression_sample"].values()))
        self.assertLess(self.data["timings_s"]["total_s"], 180.0)

    def test_doc_script_images_index(self):
        self.assertTrue(SCRIPT.is_file() and SCRIPT.stat().st_size > 5000)
        for img in (IMG_CHARS, IMG_ANIM):
            self.assertTrue(img.is_file() and img.stat().st_size > 50_000)
        doc = DOC.read_text(encoding="utf-8")
        for needle in ("BrowHeight", "BrowSpacing", "SweetOval", "CoolSharp", "GenkiRound",
                       "111.31", "128.82", "27.69", "0.9898", "6.52 mm", "70（含 Basis）",
                       "63.335 s", "0.000281 mm", "slider_min", "character-presets.png", "character-animation.png"):
            self.assertIn(needle, doc)
        script = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("FACE_CHARACTERS_OK", script)
        self.assertIn("J_Bip_C_Head", script)
        self.assertIn("FACE-CHARACTERS.md", (ROOT / "docs/index.d/evidence.md").read_text(encoding="utf-8"))
        self.assertIn("FACE-CHARACTERS.md", (ROOT / "docs/ROADMAP-R-EXPERIMENTS.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
