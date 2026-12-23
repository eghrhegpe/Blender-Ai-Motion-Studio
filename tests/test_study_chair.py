# test-suite: unit order=90
"""Real-scale study chair: the derived course must stay a *real* chair.

Locks the numbers that make it usable next to the 1.60x0.76 desk, and the fact that it
was derived from the teaching-scale chair rather than replacing it.
"""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COURSE = ROOT / "courses" / "study-chair" / "study-chair.json"
ORIGINAL = ROOT / "courses" / "chair" / "chair.json"


class StudyChairCourseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.course = json.loads(COURSE.read_text(encoding="utf-8"))
        cls.steps = [s for ch in cls.course["chapters"] for s in ch["steps"]]
        cls.cmds = [s["cmd"] for s in cls.steps]

    def test_structure_matches_the_teaching_course(self):
        self.assertEqual(len(self.course["chapters"]), 10)
        self.assertEqual(len(self.steps), 40)
        # same modelling language: cube, scale, place, mirror, linked duplicate, bevel, tilt
        for cmd in ("ADD", "MIRROR X", "D Y -0.42", "BEVEL 0.008 3", "BEVEL 0.006 4", "R X -8"):
            self.assertIn(cmd, self.cmds)
        self.assertTrue(any(s.get("linked") for s in self.steps))
        self.assertIn("EXIT", self.cmds)

    def test_seat_is_a_real_seat(self):
        seat = self.course["chapters"][0]["expect"]["坐面"]
        self.assertAlmostEqual(seat["size"][0], 0.46, places=3)   # 座宽 460
        self.assertAlmostEqual(seat["size"][1], 0.44, places=3)   # 座深 440
        self.assertAlmostEqual(seat["size"][2], 0.04, places=3)   # 板厚 40
        self.assertAlmostEqual(seat["center"][2], 0.42, places=3)  # 0.40–0.44
        self.assertAlmostEqual(seat["center"][2] - seat["size"][2] / 2, 0.40, places=6)  # 座面底
        self.assertAlmostEqual(seat["center"][2] + seat["size"][2] / 2, 0.44, places=6)  # 座面顶

    def test_legs_land_on_the_floor_and_reach_the_seat(self):
        legs = self.course["chapters"][2]["expect"]["椅腿后排"]
        self.assertAlmostEqual(legs["size"][2], 0.40, places=3)
        self.assertAlmostEqual(legs["center"][2] - legs["size"][2] / 2, 0.0, places=3)
        mirrored = self.course["chapters"][3]["expect"]["椅腿后排"]
        self.assertAlmostEqual(mirrored["size"][0], 0.46, places=3)  # 与座面同宽
        self.assertEqual(mirrored["modifiers"], ["MIRROR"])

    def test_backrest_sits_on_the_seat_and_stops_under_a_metre(self):
        back = self.course["chapters"][9]["expect"]["靠背"]
        self.assertAlmostEqual(back["size"][0], 0.46, places=3)
        self.assertLess(back["center"][2] + back["size"][2] / 2, 0.90)
        self.assertGreater(back["center"][2] + back["size"][2] / 2, 0.80)
        self.assertAlmostEqual(back["center"][1], 0.205, places=3)

    def test_assembly_relations_are_declared(self):
        chapter_relations = {i: ch.get("relations", []) for i, ch in enumerate(self.course["chapters"])}
        self.assertEqual(len(chapter_relations[5]), 2)   # 坐面 ↔ 前后腿
        self.assertEqual(len(chapter_relations[9]), 1)   # 坐面 ↔ 靠背
        for rel in chapter_relations[5] + chapter_relations[9]:
            self.assertEqual(rel["type"], "contact")
            self.assertLessEqual(rel["tol"], 0.004)

    def test_registered_and_derived_without_touching_the_original(self):
        manifest = json.loads((ROOT / "courses" / "manifest.json").read_text(encoding="utf-8"))
        self.assertIn("study-chair", manifest["courses"])
        entry = json.loads((ROOT / "courses" / "study-chair" / "catalog-entry.json").read_text(encoding="utf-8"))
        self.assertEqual(entry["category"], "furniture")
        self.assertEqual(entry["status"], "formal")
        original = json.loads(ORIGINAL.read_text(encoding="utf-8"))
        self.assertEqual(original["title"], "斜背椅")
        self.assertEqual(original["number"], "02")


if __name__ == "__main__":
    unittest.main()
