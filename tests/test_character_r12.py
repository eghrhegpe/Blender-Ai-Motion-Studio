# -*- coding: utf-8 -*-
"""Regression for R12: the tube sweeper, GenkiRound's side ponytail, and the three-character
lineup that the whole R10-R12 line exists to produce."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "workbench/r-experiments/character_hair.py"
PROBE = ROOT / "workbench/r-experiments/probe_character_r12_genkiround.py"
EVIDENCE = ROOT / "docs/media/evidence/r12-genkiround/r12-genkiround.json"
EVIDENCE_DIR = ROOT / "docs/media/evidence/r12-genkiround"
DOC = ROOT / "docs/R12-GENKIROUND.md"


class TestGenkiRoundR12(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(EVIDENCE.read_text(encoding="utf-8"))
        cls.lib = LIB.read_text(encoding="utf-8")

    def test_library_can_leave_the_scalp(self):
        # the extension this round was for: sweep along arbitrary points
        self.assertIn("def catmull(", self.lib)
        self.assertIn("def tube_mesh(", self.lib)
        self.assertIn("tube_mesh(", PROBE.read_text(encoding="utf-8"))

    def test_ponytail_geometry(self):
        hair = self.data["hair"]
        self.assertEqual(hair["style"], "side_ponytail")
        self.assertEqual(hair["tails"], 5)
        self.assertEqual(hair["tie"], "HairTie")
        self.assertEqual(hair["ahoge"], "Ahoge")
        self.assertGreater(hair["vertices"], 12000)
        # chest length: below the bob (1.32 m), above the waist
        self.assertGreater(hair["tip_z_mm"], 1100)
        self.assertLess(hair["tip_z_mm"], 1250)

    def test_tail_leaves_the_head_bbox(self):
        xmax = self.data["hair"]["bbox_m"][1][0]
        self.assertGreater(xmax, 0.18, "the tail should stick out past the scalp radius")

    def test_identity_and_export(self):
        self.assertEqual(self.data["face"]["shape_keys"], 57)
        self.assertTrue(self.data["vrm_ok"], self.data.get("vrm_error"))
        self.assertIn("GenkiRound_Iris", self.data["face"]["materials"])

    def test_outfit_records_both_controls(self):
        for name, entry in self.data["outfit"].items():
            self.assertIn("lit", entry, name)
            self.assertIn("texture_tint", entry, name)
            self.assertEqual(len(entry["lit"]), 3)

    def test_animation_sheets_and_lineup(self):
        anim = self.data["animation"]
        self.assertEqual(anim["fps"], 12)
        self.assertGreater(anim["mp4_bytes"], 20000)
        for name in ("r12-views.png", "r12-head.png", "r12-before-after.png",
                     "r12-closeup.png", "r12-lineup.png", "r12-idle.mp4"):
            self.assertGreater((EVIDENCE_DIR / name).stat().st_size, 0, name)

    def test_doc_present(self):
        text = DOC.read_text(encoding="utf-8")
        self.assertIn("R12", text)
        self.assertIn("侧马尾", text)


if __name__ == "__main__":
    unittest.main()