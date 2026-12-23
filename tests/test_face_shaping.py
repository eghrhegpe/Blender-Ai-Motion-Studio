# -*- coding: utf-8 -*-
"""Static regression for the face-shaping experiment (MPFB targets + VRM face presets)."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/media/evidence/face-shaping/face-shaping.json"
DOC = ROOT / "docs/FACE-SHAPING.md"
SCRIPT = ROOT / "workbench/r-experiments/probe_face_shaping.py"
VRM_IMG = ROOT / "docs/media/evidence/face-shaping/face-shaping-before-presets.png"
MPFB_IMG = ROOT / "docs/media/evidence/face-shaping/mpfb-face-targets-presets.png"


class TestFaceShaping(unittest.TestCase):
    def test_mpfb_f1_targets_and_presets(self):
        data = json.loads(EVIDENCE.read_text(encoding="utf-8"))
        self.assertEqual(data["schema"], "face-shaping/v1")
        mpfb = data["mpfb_f1"]
        self.assertEqual(mpfb["human_vertices"], 19158)
        self.assertEqual(mpfb["human_faces"], 18486)
        prim = mpfb["primitive_targets"]
        self.assertEqual(len(prim), 15)
        self.assertEqual(prim["cheek/l-cheek-volume-incr"]["moved_vertices"], 210)
        self.assertAlmostEqual(prim["cheek/l-cheek-volume-incr"]["max_displacement_mm"], 9.46, places=2)
        self.assertEqual(prim["chin/chin-width-decr"]["moved_vertices"], 142)
        self.assertEqual(prim["head/head-diamond"]["moved_vertices"], 645)
        presets = mpfb["presets"]
        self.assertEqual(set(presets), {"Oval", "SharpV", "RoundYouth"})
        self.assertGreater(presets["Oval"]["moved_vertices"], 2000)
        self.assertGreater(presets["SharpV"]["max_displacement_mm"], 20.0)
        self.assertGreater(presets["RoundYouth"]["moved_vertices"], 2000)
        self.assertEqual(set(mpfb["outputs"]), {"mpfb-face-presets.blend", "mpfb-face-presets.glb"})

    def test_vrm_f2_presets_metrics_and_invariants(self):
        data = json.loads(EVIDENCE.read_text(encoding="utf-8"))
        vrm = data["vrm_f2"]
        base = vrm["base_metrics"]
        self.assertAlmostEqual(base["jaw_width_mm"], 119.95, places=2)
        self.assertAlmostEqual(base["face_height_eye_to_chin_mm"], 92.09, places=2)
        p = vrm["presets"]
        self.assertEqual(set(p), {"Oval", "SharpV", "RoundYouth"})
        self.assertAlmostEqual(p["Oval"]["metrics"]["jaw_width_mm"], 111.31, places=2)
        self.assertAlmostEqual(p["SharpV"]["metrics"]["jaw_width_mm"], 100.75, places=2)
        self.assertAlmostEqual(p["RoundYouth"]["metrics"]["jaw_width_mm"], 128.82, places=2)
        self.assertLess(p["SharpV"]["metrics"]["face_height_eye_to_chin_mm"], 96.0)
        self.assertLess(p["RoundYouth"]["metrics"]["face_height_eye_to_chin_mm"], base["face_height_eye_to_chin_mm"])
        for name, preset in p.items():
            self.assertEqual(preset["shape_key"], f"FacePreset_{name}")
            self.assertGreater(preset["moved_vertices"], 300)
            self.assertGreater(preset["max_displacement_mm"], 4.0)
            self.assertLessEqual(preset["max_displacement_non_skin_mm"], 1e-6)
            self.assertLess(preset["max_displacement_near_features_mm"], 0.05)
        inv = vrm["invariants"]
        self.assertEqual(inv["orig_shape_key_count_including_basis"], 57)
        self.assertEqual(inv["new_shape_key_count_including_basis"], 60)
        self.assertTrue(inv["orig_keys_preserved"])
        self.assertTrue(all(inv["existing_expression_keys_intact"].values()))
        self.assertTrue(inv["materials_unchanged"])
        self.assertTrue(inv["images_unchanged"])
        self.assertTrue(inv["topology_unchanged"])
        self.assertEqual(inv["non_skin_max_displacement_mm"], 0.0)
        self.assertTrue(inv["edge_topology_hash_unchanged"])
        self.assertEqual(inv["exclusive_skin_vertices"], 780)
        self.assertEqual(inv["shared_material_boundary_vertices_excluded"], 0)
        self.assertEqual(len(data["mpfb_f1"]["saved_shape_key_names"]), 24)
        self.assertEqual(set(vrm["outputs"]), {"face-presets.blend", "face-presets.glb"})
        self.assertLess(data["timings_s"]["total_s"], 90.0)

    def test_doc_script_images_and_index(self):
        self.assertTrue(SCRIPT.is_file() and SCRIPT.stat().st_size > 1000)
        for img in (VRM_IMG, MPFB_IMG):
            self.assertTrue(img.is_file() and img.stat().st_size > 10_000)
        doc = DOC.read_text(encoding="utf-8")
        for needle in ("head/head-oval", "l-cheek-volume-incr", "FacePreset_Oval", "FacePreset_SharpV",
                       "FacePreset_RoundYouth", "42.032 s", "face-shaping-before-presets.png",
                       "mpfb-face-targets-presets.png"):
            self.assertIn(needle, doc)
        script = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("FACE_SHAPING_OK", script)
        self.assertIn("TargetService.load_target", script)
        index = (ROOT / "docs/index.d/evidence.md").read_text(encoding="utf-8")
        self.assertIn("FACE-SHAPING.md", index)
        self.assertIn("FACE-SHAPING.md", (ROOT / "docs/ROADMAP-R-EXPERIMENTS.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
