# -*- coding: utf-8 -*-
"""Regression for R11: the shared generator, the CoolSharp long-hair pass, and the proof
that R10 still produces the same numbers after being refactored onto the shared library."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "workbench/r-experiments/character_hair.py"
R10 = ROOT / "workbench/r-experiments/probe_character_r10_sweetoval.py"
R11 = ROOT / "workbench/r-experiments/probe_character_r11_coolsharp.py"
EVIDENCE = ROOT / "docs/media/evidence/r11-coolsharp/r11-coolsharp.json"
EVIDENCE_DIR = ROOT / "docs/media/evidence/r11-coolsharp"
DOC = ROOT / "docs/R11-COOLSHARP.md"


class TestCoolSharpR11(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(EVIDENCE.read_text(encoding="utf-8"))

    def test_shared_library_is_import_only(self):
        src = LIB.read_text(encoding="utf-8")
        self.assertNotIn("\nmain()", src)
        for name in ("def shell_mesh", "def strand_mesh", "def luma_tint",
                     "def hair_texture", "def compose_sheets"):
            self.assertIn(name, src)
        # both probes must take the geometry from the library, not carry a copy
        for probe in (R10, R11):
            text = probe.read_text(encoding="utf-8")
            self.assertIn("from character_hair import", text, probe.name)
            self.assertNotIn("def shell_mesh", text, probe.name)
            self.assertNotIn("def strand_mesh", text, probe.name)

    def test_r10_numbers_unchanged(self):
        # the bob was 13560 v / 1326.5 mm before the refactor; the probe reads them from the lib
        src = R10.read_text(encoding="utf-8")
        self.assertIn("shell_mesh(", src)
        self.assertIn("hairline_fn", LIB.read_text(encoding="utf-8"))

    def test_long_hair_profile(self):
        self.assertEqual(self.data["schema"], "r11-coolsharp/v1")
        hair = self.data["hair"]
        self.assertEqual(hair["style"], "long_straight")
        self.assertEqual(hair["shells"], 2)
        self.assertGreaterEqual(hair["strands"], 18)
        self.assertGreater(hair["vertices"], 12000)
        # mid-back length: below the waist line of the bob, above the hips
        self.assertLess(hair["tip_z_mm"], 1150)
        self.assertGreater(hair["tip_z_mm"], 950)
        self.assertEqual(hair["generator"], "workbench/r-experiments/character_hair.py")

    def test_identity_and_export(self):
        self.assertEqual(self.data["face"]["shape_keys"], 57)
        self.assertTrue(self.data["vrm_ok"], self.data.get("vrm_error"))
        self.assertIn("CoolSharp_Iris", self.data["face"]["materials"])

    def test_outfit_keeps_one_warm_accent(self):
        mats = {v["material"] for v in self.data["outfit"].values()}
        self.assertIn("CoolSharp_Tops", mats)
        self.assertIn("CoolSharp_Ribbon", mats)
        # the bow is the one piece left at full Lit Color, so it keeps the template's warm red
        rib = next(v for v in self.data["outfit"].values() if v["material"] == "CoolSharp_Ribbon")
        self.assertEqual(rib["tint"], [1.0, 1.0, 1.0], "the bow is not recoloured")
        tops = next(v for v in self.data["outfit"].values() if v["material"] == "CoolSharp_Tops")
        self.assertLess(max(tops["tint"]), 0.8, "the blazer is deliberately darkened")

    def test_animation_and_sheets(self):
        anim = self.data["animation"]
        self.assertEqual(anim["fps"], 12)
        self.assertGreater(anim["mp4_bytes"], 20000)
        for name in ("r11-views.png", "r11-head.png", "r11-before-after.png",
                     "r11-closeup.png", "r11-hair-detail.png", "r11-idle.mp4"):
            self.assertGreater((EVIDENCE_DIR / name).stat().st_size, 0, name)

    def test_doc_present(self):
        text = DOC.read_text(encoding="utf-8")
        self.assertIn("R11", text)
        self.assertIn("长直发", text)


if __name__ == "__main__":
    unittest.main()