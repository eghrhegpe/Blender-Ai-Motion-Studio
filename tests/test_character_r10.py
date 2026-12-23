# -*- coding: utf-8 -*-
"""Static regression for R10: SweetOval's art pass (bob hair, shading, outfit, stance) and
the hair tutorial course that documents the same technique with native commands."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/media/evidence/r10-sweetoval/r10-sweetoval.json"
EVIDENCE_DIR = ROOT / "docs/media/evidence/r10-sweetoval"
DOC = ROOT / "docs/R10-SWEETOVAL.md"
SCRIPT = ROOT / "workbench/r-experiments/probe_character_r10_sweetoval.py"
COURSE = ROOT / "courses/hair-bob/hair-bob.json"


class TestSweetOvalR10(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(EVIDENCE.read_text(encoding="utf-8"))
        cls.course = json.loads(COURSE.read_text(encoding="utf-8"))

    def test_schema(self):
        self.assertEqual(self.data["schema"], "r10-sweetoval/v1")
        self.assertTrue(self.data["vrm_ok"], self.data.get("vrm_error"))

    def test_hair_is_generated_not_shortened_twintails(self):
        hair = self.data["hair"]
        self.assertEqual(hair["style"], "bob")
        self.assertEqual(hair["shell_rings"], [144, 30])
        self.assertEqual(hair["shells"], 2, "inner shell gives the bob depth")
        self.assertGreaterEqual(hair["strands"], 27)
        self.assertEqual(hair["clip"], "HairClip")
        # R9's bob was 6762 verts of shortened template cards; the generated bob is a new mesh
        self.assertGreater(hair["vertices"], 12000)
        self.assertIn("SOLIDIFY", hair["modifier"])
        # a jaw-length bob: tips below the chin line (1.354 m) but above the shoulder
        self.assertGreater(hair["tip_z_mm"], 1300)
        self.assertLess(hair["tip_z_mm"], 1400)

    def test_identity_keys_survive(self):
        self.assertEqual(self.data["face"]["shape_keys"], 57)
        self.assertIn("SweetOval_Iris", self.data["face"]["materials"])

    def test_outfit_is_restyled_not_raw(self):
        mats = {v["material"] for v in self.data["outfit"].values()}
        self.assertTrue({"SweetOval_Tops", "SweetOval_Skirt", "SweetOval_Ribbon"} <= mats)
        # the floor must stay low so cloth keeps its own shading
        for name, entry in self.data["outfit"].items():
            self.assertLessEqual(entry["floor_gamma"][0], 0.30, name)

    def test_stance_is_not_tpose(self):
        stance = self.data["stance"]
        self.assertGreaterEqual(stance["arms_down_deg"], 50.0)
        self.assertNotEqual(stance["head_yaw_deg"], 0.0)

    def test_idle_animation(self):
        anim = self.data["animation"]
        self.assertEqual(anim["fps"], 12)
        self.assertEqual(anim["keys"], [1, 7, 13, 19, 25])
        self.assertGreaterEqual(anim["yaw_peak_deg"], 5.0)
        # 13 frames at 420x660 do not fit in 9 KB; a one-frame mp4 means the sequence broke
        self.assertGreater(anim["mp4_bytes"], 20000)

    def test_renders_and_sheets_exist(self):
        for name in ("r10-views.png", "r10-head.png", "r10-before-after.png",
                     "r10-closeup.png", "r10-course.png", "r10-hair-detail.png"):
            self.assertGreater((EVIDENCE_DIR / name).stat().st_size, 0, name)

    def test_script_has_no_shade_texture_on_hair_but_keeps_it_on_cloth(self):
        src = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("unlink_shade_tex=True", src)   # hair
        # geometry helpers live in the shared library now; the probe only holds the look
        lib = (ROOT / "workbench/r-experiments/character_hair.py").read_text(encoding="utf-8")
        self.assertIn("def hair_clip", lib)
        self.assertIn("def idle_animation", lib)
        self.assertIn("from character_hair import", src)
        self.assertIn("HairUnder", src)
        self.assertIn("unlink_shade_tex=False", src)  # cloth

    def test_course_uses_only_native_commands(self):
        cmds = {s["cmd"].split()[0] for ch in self.course["chapters"] for s in ch["steps"]}
        allowed = {"ADD", "TAB", "ALL", "S", "G", "FACE", "EXIT", "BEND", "SUB",
                   "SMOOTH", "ARRAY", "DUPE", "R", "PIVOT", "MIRROR", "CUT"}
        self.assertTrue(cmds <= allowed, cmds - allowed)
        self.assertIn("ARRAY", cmds)
        self.assertEqual(len(self.course["chapters"]), 4)

    def test_doc_present(self):
        text = DOC.read_text(encoding="utf-8")
        self.assertIn("R10", text)
        self.assertIn("波波头", text)


if __name__ == "__main__":
    unittest.main()