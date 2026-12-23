# -*- coding: utf-8 -*-
"""Static regression for the base-garment fit classification.

No Blender needed: the test reads the evidence JSON produced by
`workbench/garment-fit/classify_base_fit.py` and pins the three-way split.

The point of these assertions is to keep the *interpretation* honest: the base JK's
garment contacts the body in 407 pairs, but only 20 of them are the visible outer
surface actually cutting the body.  Any future change that silently turns an opening
crossing into an outer-surface penetration (or the reverse) has to update this file.
"""
from __future__ import annotations
import json
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
EV = REPO / "docs" / "media" / "evidence" / "garment-fit"
DOC = REPO / "docs" / "GARMENT-FIT.md"
SCRIPT = REPO / "workbench" / "garment-fit" / "classify_base_fit.py"


def load(name):
    return json.loads((EV / name).read_text(encoding="utf-8"))


class BaseFitClassificationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = load("base_fit_classified.json")

    def test_schema_and_scope(self):
        self.assertEqual(self.d["schema"], "jk-base-fit-classified/v1")
        self.assertEqual(self.d["pose"], "REST")
        self.assertEqual(sorted(self.d["garments"]), ["Skirt", "Tops"])
        self.assertIn("nearest garment boundary edge", self.d["method"])

    def test_three_way_split_is_pinned(self):
        tops = self.d["garments"]["Tops"]
        self.assertEqual(tops["pairs_total"], 335)
        self.assertEqual(tops["opening_crossing"], 233)
        self.assertEqual(tops["interior_inner_layer"], 96)
        self.assertEqual(tops["interior_outer_surface"], 6)
        skirt = self.d["garments"]["Skirt"]
        self.assertEqual(skirt["pairs_total"], 72)
        self.assertEqual(skirt["interior_outer_surface"], 14)

    def test_split_is_additive(self):
        for name, g in self.d["garments"].items():
            self.assertEqual(
                g["pairs_total"],
                g["opening_crossing"] + g["interior_inner_layer"] + g["interior_outer_surface"],
                name)
            self.assertFalse(g["truncated"], name)

    def test_most_contacts_are_not_defects(self):
        # the correction this whole document exists for
        total = sum(g["pairs_total"] for g in self.d["garments"].values())
        outer = sum(g["interior_outer_surface"] for g in self.d["garments"].values())
        self.assertEqual(total, 407)
        self.assertEqual(outer, 20)
        self.assertLess(outer / total, 0.06)
        self.assertIn("interior intersections", self.d["verdict"])

    def test_outer_defects_sit_where_the_cuff_lives(self):
        # Tops' outer-surface penetrations must be at the sleeves (|x| ~ 0.21), which is
        # exactly the cuff position described in docs/COLLAR-KNOWLEDGE.md 8.2
        clusters = self.d["garments"]["Tops"]["interior_clusters"]
        self.assertTrue(clusters)
        reach = max(abs(c["at"][0]) for c in clusters)
        self.assertGreater(reach, 0.15)

    def test_opening_threshold_and_boundaries_are_reported(self):
        for name, g in self.d["garments"].items():
            self.assertEqual(g["opening_threshold_mm"], 12.0)
            self.assertGreater(g["boundary_segments"], 500, name)
            self.assertIsNotNone(g["dist_p05_mm"])


class GarmentFitDeliveryTest(unittest.TestCase):
    def test_script_and_doc_exist(self):
        self.assertTrue(SCRIPT.is_file())
        self.assertGreater(SCRIPT.stat().st_size, 2000)
        self.assertTrue(DOC.is_file())
        text = DOC.read_text(encoding="utf-8")
        for needle in ("opening_crossing", "interior_inner_layer", "interior_outer_surface",
                       "335", "20", "blender -b -P"):
            self.assertIn(needle, text)

    def test_collar_doc_points_at_this_finding(self):
        collar = (REPO / "docs" / "COLLAR-KNOWLEDGE.md").read_text(encoding="utf-8")
        self.assertIn("GARMENT-FIT.md", collar)
        self.assertIn("只有 6 对", collar)


if __name__ == "__main__":
    unittest.main()