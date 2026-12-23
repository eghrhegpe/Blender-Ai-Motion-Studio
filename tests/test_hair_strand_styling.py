# -*- coding: utf-8 -*-
"""Static regression for the hair-strand styling experiment (length/width/curl + luminance recolor)."""
from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "docs/media/evidence/hair-styling/hair-styling.json"
DOC = ROOT / "docs/HAIR-STRAND-STYLING.md"
SCRIPT = ROOT / "workbench/r-experiments/probe_hair_strand_styling.py"
IMAGE = ROOT / "docs/media/evidence/hair-styling/hair-styling-before-old-new.png"


class TestHairStrandStyling(unittest.TestCase):
    def test_evidence_fields_and_independent_controls(self):
        data = json.loads(EVIDENCE.read_text(encoding="utf-8"))
        self.assertEqual(data["schema"], "hair-strand-styling/v1")
        topo = data["hair_topology"]
        self.assertEqual(topo["mesh_components"], 264)
        self.assertEqual(topo["cards"], 160)
        self.assertEqual(topo["single_ring_or_degenerate_components"], 104)
        c = {k: v["summary"] for k, v in data["controls"].items()}
        self.assertEqual(set(c), {"BangsLength-15pct", "BangsWidth+20pct", "BangsCurl-10deg"})
        length = c["BangsLength-15pct"]
        self.assertAlmostEqual(length["mean_length_ratio"], 0.8496, places=3)
        self.assertAlmostEqual(length["mean_width_ratio"], 1.0, places=3)
        self.assertGreater(length["mean_thickness_ratio"], 0.98)
        self.assertEqual(length["max_displacement_on_unselected_vertices"], 0.0)
        width = c["BangsWidth+20pct"]
        self.assertAlmostEqual(width["mean_width_ratio"], 1.2, places=3)
        self.assertAlmostEqual(width["mean_length_ratio"], 1.0, places=3)
        self.assertAlmostEqual(width["mean_thickness_ratio"], 1.0, places=3)
        curl = c["BangsCurl-10deg"]
        self.assertAlmostEqual(curl["mean_width_ratio"], 1.0, places=3)
        self.assertLess(curl["mean_length_ratio"], 1.02)
        self.assertGreater(curl["max_vertex_displacement_m"], 0.02)
        for v in c.values():
            self.assertEqual(v["max_displacement_on_unselected_vertices"], 0.0)
        self.assertEqual(data["combined"]["shape_values"], {"BangsLength-15pct": 1.0, "BangsWidth+20pct": 1.0, "BangsCurl-10deg": 1.0})
        self.assertAlmostEqual(data["combined"]["selected_mean_length_ratio"], 0.8589, places=3)
        self.assertAlmostEqual(data["combined"]["selected_mean_width_ratio"], 1.1999, places=3)

    def test_luminance_recolor_beats_naive_mean_tint(self):
        data = json.loads(EVIDENCE.read_text(encoding="utf-8"))
        old = data["old_baseline"]["tints"]
        new = data["recolor"]["new_luminance_aware"]
        self.assertGreater(old["hair_slot_0"]["clipped_pixels_pct"], 1.0)
        self.assertGreater(old["hair_slot_1"]["clipped_pixels_pct"], 10.0)
        for slot in ("hair_slot_0", "hair_slot_1"):
            r = new[slot]
            self.assertEqual(r["clipped_pixels_pct"], 0.0)
            self.assertTrue(r["alpha_preserved"])
            self.assertGreater(r["mean_luminance_after"], r["mean_luminance_before"])
            self.assertLess(r["mean_luminance_after"], 1.0)
        self.assertGreater(new["hair_slot_1"]["luminance_correlation"], 0.99)
        self.assertGreater(new["hair_slot_0"]["luminance_correlation"], 0.90)
        self.assertEqual(set(data["outputs"]), {"hair-styled.blend", "hair-styled.glb"})
        self.assertTrue(all(v["bytes"] > 1_000_000 and len(v["sha256"]) == 64 for v in data["outputs"].values()))
        self.assertLess(data["timings_s"]["total_s"], 60.0)

    def test_doc_script_image_and_index(self):
        self.assertTrue(SCRIPT.is_file() and SCRIPT.stat().st_size > 1000)
        self.assertTrue(IMAGE.is_file() and IMAGE.stat().st_size > 10_000)
        text = DOC.read_text(encoding="utf-8")
        for needle in ("BangsLength-15pct", "BangsWidth+20pct", "BangsCurl-10deg", "0%", "23.254 s", "hair-styling-before-old-new.png"):
            self.assertIn(needle, text)
        script = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("HAIR_STRAND_OK", script)
        self.assertIn("bpy.ops.wm.open_mainfile", script)
        index = (ROOT / "docs/index.d/evidence.md").read_text(encoding="utf-8")
        self.assertIn("HAIR-STRAND-STYLING.md", index)
        self.assertIn("HAIR-STRAND-STYLING.md", (ROOT / "docs/ROADMAP-R-EXPERIMENTS.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
