# -*- coding: utf-8 -*-
"""Static regression for the R3 VRM-template research + personalization probe."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/media/evidence/vrm-template/template-edit.json"
DOC = ROOT / "docs/VRM-TEMPLATE-ECOSYSTEM.md"
SCRIPT = ROOT / "workbench/r-experiments/probe_vrm_template_personalize.py"
IMAGE = ROOT / "docs/media/evidence/vrm-template/template-edit-before-after.png"


class TestVrmTemplateResearch(unittest.TestCase):
    def test_evidence_fields(self):
        data = json.loads(EVIDENCE.read_text(encoding="utf-8"))
        self.assertEqual(data["schema"], "template-personalization/v1")
        expected = {
            "body_skin", "iris", "expression", "hair_0", "hair_1",
            "hair_bangs", "skirt_hem", "necktie",
        }
        self.assertTrue(expected.issubset(data["edits"]))
        self.assertEqual(set(data["outputs"]), {"personalized.blend", "personalized.glb", "personalized.vrm"})
        self.assertTrue(all(v["bytes"] > 0 and len(v["sha256"]) == 64 for v in data["outputs"].values()))
        self.assertTrue(all(data["topology_unchanged"].values()))
        self.assertLess(data["timings_s"]["total_s"], 60.0)
        reimport = data["vrm_reimport"]
        self.assertEqual(reimport["armature_bones"], 99)
        self.assertEqual(reimport["custom_shape_keys_present"], {"BangsShort15": True, "SkirtHem-20mm": True})
        self.assertTrue(all(v["packed"] for v in reimport["tinted_textures"].values()))
        self.assertEqual(reimport["joy_values_after_reimport"]["Face.M_F00_000_00_Fcl_ALL_Joy"], 0.0)

    def test_doc_script_image_and_index(self):
        self.assertTrue(SCRIPT.is_file() and SCRIPT.stat().st_size > 1000)
        self.assertTrue(IMAGE.is_file() and IMAGE.stat().st_size > 10_000)
        text = DOC.read_text(encoding="utf-8")
        for needle in ("VRoid Studio", "VRM 回读", "25.766 s", "刘海", "template-edit-before-after.png"):
            self.assertIn(needle, text)
        index = (ROOT / "docs/index.d/evidence.md").read_text(encoding="utf-8")
        self.assertIn("VRM-TEMPLATE-ECOSYSTEM.md", index)


if __name__ == "__main__":
    unittest.main()