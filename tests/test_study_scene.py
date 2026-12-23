# test-suite: unit order=91
"""Scene course pilot: one lesson that builds a whole corner instead of one object.

Locks the merged structure (22 chapters / 183 steps / 21 objects), the relative placement
steps that make "place it against the previous thing" readable, and the fact that the two
world-space contracts (rays / symmetric) are gone instead of silently wrong.
"""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COURSE = ROOT / "courses" / "study-scene" / "study-scene.json"


class StudySceneCourseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.course = json.loads(COURSE.read_text(encoding="utf-8"))
        cls.chapters = cls.course["chapters"]
        cls.steps = [s for ch in cls.chapters for s in ch["steps"]]

    def test_scale(self):
        self.assertEqual(len(self.chapters), 22)
        self.assertEqual(len(self.steps), 183)
        objects = {s["object"] for s in self.steps if s.get("object")}
        self.assertEqual(len(objects), 21)
        self.assertIn("地板", objects)
        self.assertIn("墙", objects)

    def test_placement_steps_are_relative_and_counted(self):
        drops = [s for s in self.steps if "落位" in s.get("title", "")]
        self.assertGreaterEqual(len(drops), 20)                 # 每个原始体至少一条落位
        for step in drops:
            self.assertRegex(step["cmd"], r"^G [XYZ] -?\d")

    def test_every_object_gets_a_placement_step(self):
        prim = {"ADD", "CYL", "TOR", "CIRC", "PLANE"}
        blocks, current = [], None
        for step in self.steps:
            if step["cmd"].split()[0] in prim:
                current = {"object": step.get("object"), "placed": False}
                blocks.append(current)
            elif current is not None and "落位" in step.get("title", ""):
                current["placed"] = True
        self.assertGreaterEqual(len(blocks), 16)   # 21 个物体里其余来自关联复制与镜像
        missing = [b["object"] for b in blocks if not b["placed"]]
        self.assertEqual(missing, [])

    def test_assets_land_where_the_scene_says(self):
        expect = {name: spec for ch in self.chapters for name, spec in (ch.get("expect") or {}).items()}
        self.assertAlmostEqual(expect["桌面"]["center"][0], -0.30, places=3)
        self.assertAlmostEqual(expect["桌面"]["center"][1], 0.47, places=3)
        self.assertAlmostEqual(expect["座垫"]["center"][0], -0.62, places=3)
        self.assertAlmostEqual(expect["座垫"]["center"][1], -0.16, places=3)  # 座垫自身居中，镜像只改 y 符号
        self.assertAlmostEqual(expect["地板"]["center"][2], -0.01, places=3)

    def test_world_space_contracts_are_dropped_not_wrong(self):
        for ch in self.chapters:
            for spec in (ch.get("expect") or {}).values():
                self.assertNotIn("rays", spec)
                self.assertNotIn("symmetric", spec)

    def test_registered(self):
        manifest = json.loads((ROOT / "courses" / "manifest.json").read_text(encoding="utf-8"))
        self.assertIn("study-scene", manifest["courses"])
        entry = json.loads((ROOT / "courses" / "study-scene" / "catalog-entry.json").read_text(encoding="utf-8"))
        self.assertEqual(entry["category"], "furniture")
        self.assertEqual(entry["status"], "experiment")


if __name__ == "__main__":
    unittest.main()
