# -*- coding: utf-8 -*-
"""Static regression for R9: three independently editable / animatable characters.

R9 turns the earlier "one template + three presets" deliverable into three standalone assets:
identity deformation is baked into each mesh's Basis (and into every other shape key, so the
relative expression deltas are untouched). These checks pin that contract and the evidence
files the report links to; they do not re-run Blender.
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/media/evidence/r9-characters/r9-characters.json"
EVIDENCE_DIR = ROOT / "docs/media/evidence/r9-characters"
DOC = ROOT / "docs/R9-CHARACTERS.md"
SCRIPT = ROOT / "workbench/r-experiments/probe_character_r9.py"

CHARS = ("SweetOval", "CoolSharp", "GenkiRound")
EXPRESSIONS = ("Face.M_F00_000_00_Fcl_ALL_Joy", "Face.M_F00_000_00_Fcl_ALL_Surprised",
               "Face.M_F00_000_00_Fcl_EYE_Close")


class TestCharacterR9(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(EVIDENCE.read_text(encoding="utf-8"))

    def test_schema_and_character_set(self):
        self.assertEqual(self.data["schema"], "r9-characters/v1")
        self.assertEqual(tuple(self.data["characters"]), CHARS)

    def test_identity_baked_into_basis(self):
        """Identity must live in the rest mesh, not in a leftover preset key."""
        for name in CHARS:
            c = self.data["characters"][name]
            # 13 baked preset keys are removed: 70 -> 57 keys (including Basis)
            self.assertEqual(c["shape_key_count_including_basis"], 57, name)
            self.assertLess(c["identity_basis_error_mm"], 0.01, name)
            self.assertGreater(c["identity_basis_error_mm"], 0.0, name)

    def test_expression_deltas_survive_baking(self):
        """Every other key keeps its original delta, so expressions still read correctly."""
        for name in CHARS:
            exprs = self.data["characters"][name]["expression_error_mm"]
            for key in ("Joy", "Surprised", "Blink"):
                self.assertIn(key, exprs, name)
                self.assertLess(exprs[key], 0.01, f"{name}/{key}")

    def test_assets_reimport_with_identity_and_expressions(self):
        for name in CHARS:
            for kind in ("glb", "vrm"):
                r = self.data["reimport"][name][kind]
                self.assertTrue(r["ok"], f"{name}/{kind}")
                self.assertEqual(r["shape_key_count_including_basis"], 57, f"{name}/{kind}")
                self.assertEqual(r["rest_bbox_delta_mm"], 0.0, f"{name}/{kind}")
                for expr in EXPRESSIONS:
                    self.assertTrue(r["expressions_present"][expr], f"{name}/{kind}/{expr}")

    def test_three_distinct_hairstyles(self):
        styles = {self.data["characters"][n]["hair_style"] for n in CHARS}
        self.assertEqual(styles, {"bob", "long", "side"})
        verts = {self.data["characters"][n]["hair_metrics"]["vertices"] for n in CHARS}
        self.assertEqual(len(verts), 3, "each silhouette must come from different hair geometry")

    def test_silhouette_overlap_is_measured_not_assumed(self):
        sil = self.data["silhouette"]
        self.assertEqual(len(sil), 6)  # 3 pairs x front/side
        for key, val in sil.items():
            self.assertGreater(val["iou"], 0.5, key)
            self.assertLess(val["iou"], 1.0, key)
            self.assertGreater(val["diff_px"], 0, key)

    def test_exported_assets_and_evidence_exist(self):
        for name in CHARS:
            self.assertTrue((EVIDENCE_DIR / f"{name}-performance.mp4").stat().st_size > 0, name)
        for sheet in ("r9-lineup.png", "r9-faces.png", "r9-silhouette.png", "r9-performance.png"):
            self.assertTrue((EVIDENCE_DIR / sheet).stat().st_size > 0, sheet)
        self.assertTrue(SCRIPT.exists())

    def test_script_has_no_preset_wipe_before_save(self):
        """R6 wiped every key before saving; R9 must bake instead, so pre-save value reset is gone."""
        src = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("bake_delta_into_basis", src)
        self.assertNotIn("set_key_values(face, {})\n        bpy.context.view_layer.update()\n        bpy.ops.wm.save_as_mainfile", src)

    def test_doc_present(self):
        text = DOC.read_text(encoding="utf-8")
        self.assertIn("R9", text)
        self.assertIn("Basis", text)


if __name__ == "__main__":
    unittest.main()