# test-suite: unit order=52
"""Draft-course generator: one C.box must become the same box through the DSL.

The Blender half (recording + engine export) lives in
``tools/scene_blocking_probe.py`` / ``tools/script_to_course_draft.py`` and is exercised
by hand; these tests lock the mapping rules that must not drift:

* ADD is a 2 m cube, so every axis factor is ``extent / 2`` -- read from the command
  catalog instead of hard-coding the number twice;
* the draft's ``expect`` promise equals the script's own numbers;
* a part needs no ``APPLY`` when it is already the unit cube.
"""
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import script_to_course_draft as draft  # noqa: E402


def catalog_cube_edge():
    text = (ROOT / "engine" / "command_catalog.py").read_text(encoding="utf-8")
    start = next(i for i, l in enumerate(text.splitlines()) if '"ADD"' in l and "_cmd(" in l)
    line = " ".join(text.splitlines()[start:start + 2])
    match = re.search(r"立方体边长 ([0-9.]+) m", line)
    return float(match.group(1))


class CubeAssumptionTest(unittest.TestCase):
    def test_generator_matches_the_catalog(self):
        self.assertAlmostEqual(draft.CUBE, catalog_cube_edge(), places=6)


class DraftShapeTest(unittest.TestCase):
    def setUp(self):
        self.blocking = {"script": "workbench/demo/demo.py", "parts": [
            {"kind": "box", "name": "leg_-1", "size": [0.06, 0.06, 0.30], "loc": [-0.73, 0.0, 0.15]},
            {"kind": "box", "name": "leg_1", "size": [0.06, 0.06, 0.30], "loc": [0.73, 0.0, 0.15]},
            {"kind": "box", "name": "unit", "size": [2.0, 2.0, 2.0], "loc": [0.0, 0.0, 0.0]},
            {"kind": "plane", "name": "Floor", "size": [6.0, 6.0], "loc": [0.0, 0.0, 0.0]},
        ]}
        self.course, self.skipped = draft.draft(self.blocking)

    def test_one_chapter_per_part_family(self):
        titles = [c["title"] for c in self.course["chapters"]]
        self.assertEqual(len(titles), 2)                       # leg x2, unit x1
        self.assertIn("leg（2 件块面）", titles)
        self.assertIn("unit（1 件块面）", titles)

    def test_floor_plane_is_skipped_not_taught(self):
        self.assertEqual(self.skipped, ["Floor"])
        names = [n for c in self.course["chapters"] for n in c["expect"]]
        self.assertNotIn("Floor", names)

    def test_expect_promises_the_script_numbers(self):
        expect = {n: v for c in self.course["chapters"] for n, v in c["expect"].items()}
        self.assertEqual(expect["leg_-1"]["size"], [0.06, 0.06, 0.30])
        self.assertEqual(expect["leg_-1"]["center"], [-0.73, 0.0, 0.15])
        self.assertEqual(expect["leg_-1"]["topology"]["nonmanifold_edges"], 0)

    def test_steps_are_add_scale_apply_move(self):
        legs = self.course["chapters"][0]
        cmds = [s["cmd"] for s in legs["steps"]]
        self.assertEqual(cmds[:6], ["ADD", "S X 0.03", "S Y 0.03", "S Z 0.15", "APPLY", "G X -0.73"])
        self.assertIn("G Z 0.15", cmds)

    def test_unit_cube_needs_no_scale_or_apply(self):
        unit = next(c for c in self.course["chapters"] if c["title"].startswith("unit"))
        self.assertEqual([s["cmd"] for s in unit["steps"]], ["ADD"])

    def test_round_trip_is_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "c.json"
            path.write_text(json.dumps(self.course, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["chapters"][0]["title"],
                             "leg（2 件块面）")


if __name__ == "__main__":
    unittest.main()