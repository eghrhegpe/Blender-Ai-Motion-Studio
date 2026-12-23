# test-suite: unit order=90
"""Real-scale study chair: an *indoor* chair, derived without touching the teaching asset.

Locks the numbers that make it usable at the 1.60x0.76 desk, the structure that makes it
an indoor chair rather than a slat stool (leg stretchers, open slat back, cushion), and
the fact that courses/chair still holds the original teaching geometry.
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
        cls.chapters = cls.course["chapters"]
        cls.steps = [s for ch in cls.chapters for s in ch["steps"]]
        cls.cmds = [s["cmd"] for s in cls.steps]

    def test_structure_and_language(self):
        self.assertEqual(len(self.chapters), 14)
        self.assertEqual(len(self.steps), 82)
        for cmd in ("ADD", "MIRROR X", "D Y -0.42", "D Z 0.36", "BEVEL 0.008 3", "ROUND 0.012 3"):
            self.assertIn(cmd, self.cmds)
        self.assertTrue(any(s.get("linked") for s in self.steps))

    def test_seat_and_cushion_are_a_real_pair(self):
        seat = self.chapters[0]["expect"]["坐面"]
        self.assertAlmostEqual(seat["size"][0], 0.46, places=3)
        self.assertAlmostEqual(seat["size"][1], 0.44, places=3)
        self.assertAlmostEqual(seat["center"][2], 0.42, places=3)
        cushion = self.chapters[13]["expect"]["座垫"]
        self.assertAlmostEqual(cushion["size"][0], 0.42, places=3)
        self.assertAlmostEqual(cushion["center"][2], 0.46, places=3)   # 坐在 0.44 的座面上
        self.assertEqual(cushion["modifiers"], ["BEVEL"])

    def test_legs_and_stretchers_form_a_frame(self):
        legs = self.chapters[2]["expect"]["椅腿后排"]
        self.assertAlmostEqual(legs["size"][2], 0.40, places=3)
        self.assertAlmostEqual(legs["center"][2] - legs["size"][2] / 2, 0.0, places=6)
        side = self.chapters[11]["expect"]["侧横撑"]
        self.assertAlmostEqual(side["size"][1], 0.38, places=3)        # 连前后腿
        self.assertAlmostEqual(side["center"][2], 0.14, places=3)
        self.assertEqual(side["modifiers"], ["MIRROR"])
        rear = self.chapters[12]["expect"]["后横撑"]
        self.assertAlmostEqual(rear["size"][0], 0.38, places=3)
        self.assertAlmostEqual(rear["center"][2], 0.14, places=3)

    def test_open_slat_backrestand(self):
        lower = self.chapters[6]["expect"]["靠背下横档"]
        upper = self.chapters[7]["expect"]["靠背上横档"]
        self.assertAlmostEqual(lower["center"][2], 0.47, places=3)     # 0.44–0.50，压在坐面上
        self.assertAlmostEqual(upper["center"][2], 0.83, places=3)     # 0.80–0.86
        pair = self.chapters[8]["expect"]["靠背竖档"]
        self.assertAlmostEqual(pair["size"][0], 0.30, places=3)        # ±0.13 + 0.04
        self.assertEqual(pair["modifiers"], ["MIRROR"])
        self.assertEqual(pair["topology"]["components"], 2)
        lumbar = self.chapters[10]["expect"]["靠背腰椎横档"]
        self.assertAlmostEqual(lumbar["size"][0], 0.29, places=3)      # 两端埋进外侧竖档 5 mm
        self.assertAlmostEqual(lumbar["center"][2], 0.69, places=3)    # 座面上 0.15–0.25 的腰椎区
        middle = self.chapters[9]["expect"]["中央竖档"]
        self.assertAlmostEqual(middle["size"][0], 0.04, places=3)
        self.assertAlmostEqual(middle["center"][2], 0.65, places=3)    # 0.50–0.80 卡在两档之间

    def test_assembly_relations_are_declared(self):
        self.assertEqual(len(self.chapters[5].get("relations", [])), 2)    # 坐面 ↔ 前后腿
        final = self.chapters[13].get("relations", [])
        self.assertEqual(len(final), 9)                                   # 座垫/三档横档/竖档/腿撑
        for rel in self.chapters[5].get("relations", []) + final:
            self.assertEqual(rel["type"], "contact")
            self.assertLessEqual(rel["tol"], 0.002)

    def test_registered_and_original_untouched(self):
        manifest = json.loads((ROOT / "courses" / "manifest.json").read_text(encoding="utf-8"))
        self.assertIn("study-chair", manifest["courses"])
        entry = json.loads((ROOT / "courses" / "study-chair" / "catalog-entry.json").read_text(encoding="utf-8"))
        self.assertEqual(entry["category"], "furniture")
        self.assertEqual(entry["status"], "formal")
        original = json.loads(ORIGINAL.read_text(encoding="utf-8"))
        self.assertEqual(original["title"], "斜背椅")
        self.assertEqual(original["number"], "02")
        self.assertEqual(sum(len(c["steps"]) for c in original["chapters"]), 38)


if __name__ == "__main__":
    unittest.main()
