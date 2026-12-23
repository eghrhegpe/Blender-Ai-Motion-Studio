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
import subprocess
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

    def test_repeated_parts_become_shift_d_copies(self):
        legs = self.course["chapters"][0]
        dups = [st for st in legs["steps"] if st["cmd"].startswith("D ")]
        self.assertEqual(len(dups), 1)                       # 2 legs = 1 taught + 1 copy
        self.assertEqual(dups[0]["cmd"], "D X 1.46")         # single axis, signed delta
        self.assertEqual(dups[0]["object"], "leg_1")         # the copy carries its own name
        self.assertEqual(dups[0].get("name"), None)          # 'name' is not the DSL key
        self.assertEqual(self.course["source"]["taught_parts"], 2)

    def test_no_dedupe_gives_every_part_its_own_add(self):
        course, _ = draft.draft(self.blocking, dedupe=False)
        self.assertEqual(course["source"]["duplicated_parts"], 0)
        self.assertEqual(course["source"]["taught_parts"], 3)
        self.assertEqual(sum(1 for c in course["chapters"] for st in c["steps"]
                             if st["cmd"] == "ADD"), 3)

    def test_dedupe_cuts_steps(self):
        full = sum(len(c["steps"]) for c in draft.draft(self.blocking, dedupe=False)[0]["chapters"])
        cut = sum(len(c["steps"]) for c in self.course["chapters"])
        self.assertLess(cut, full)

    def test_axis_path_snakes_a_rectangle(self):
        # 4 corners: the greedy path must never need a diagonal move
        locs = [(-1.0, -1.0, 0.0), (-1.0, 1.0, 0.0), (1.0, 1.0, 0.0), (1.0, -1.0, 0.0)]
        path = draft.axis_path(locs)
        self.assertEqual(len(path), 4)
        for a, b in zip(path, path[1:]):
            moved = [k for k in range(3) if abs(locs[a][k] - locs[b][k]) > 1e-9]
            self.assertEqual(len(moved), 1)
        self.assertEqual(draft.axis_path([(0, 0, 0), (1, 1, 0)]), [])   # diagonal only -> []

    def test_one_command_runner_builds_the_probe_call(self):
        seen = {}

        class Done:
            returncode = 0
            stdout = stderr = ""

        def fake_run(cmd, cwd=None, capture_output=None, text=None):
            seen["cmd"] = cmd
            dest = Path(cmd[cmd.index("--") + 2])
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(json.dumps({"script": "x.py", "parts": []}), encoding="utf-8")
            return Done()

        real = subprocess.run
        subprocess.run = fake_run
        try:
            out = draft.record("workbench/bedroom/bed_build.py", "workbench/bedroom/bed_common.py")
        finally:
            subprocess.run = real
        cmd = seen["cmd"]
        self.assertIn("scene_blocking_probe.py", " ".join(cmd))
        self.assertIn("--module", cmd)
        self.assertTrue(str(out).endswith("bed_build.json"))

    def test_finish_steps_come_from_the_recording(self):
        blocking = {"script": "x.py", "parts": [
            {"kind": "box", "name": "a_-1", "size": [0.05, 1.9, 0.17], "loc": [0.0, 0.0, 0.085],
             "finish": {"bevel": 0.003, "segments": 2, "subsurf": 0}},
            {"kind": "box", "name": "a_1", "size": [0.05, 1.9, 0.17], "loc": [0.7, 0.0, 0.085],
             "finish": {"bevel": 0.006, "segments": 3, "subsurf": 1}},
        ]}
        course, _ = draft.draft(blocking)
        cmds = [st["cmd"] for c in course["chapters"] for st in c["steps"]]
        self.assertIn("BEVMOD 0.003 2 40", cmds)          # taught part keeps its own bevel
        self.assertNotIn("SUB", cmds)                      # its subsurf level is 0 -> no step
        self.assertEqual(sum(1 for c in cmds if c.startswith("BEVMOD")), 1)   # copy inherits

    def test_global_art_override_still_works(self):
        course, _ = draft.draft(self.blocking, bevel=(0.004, 3, 40), sub=1)
        cmds = [st["cmd"] for c in course["chapters"] for st in c["steps"]]
        self.assertIn("BEVMOD 0.004 3 40", cmds)
        self.assertIn("SUB 1", cmds)

    def test_coverage_is_reported_not_implied(self):
        blocking = {"script": "x.py", "coverage": {
            "objects": 4, "captured_objects": 2, "scene_verts": 1000, "captured_verts": 100,
            "uncovered": [{"name": "duvet", "type": "MESH", "verts": 400, "kind": "procedural"},
                          {"name": "rail_sec", "type": "MESH", "verts": 500, "kind": "helper"}]},
            "parts": [{"kind": "box", "name": "a", "size": [1, 1, 1], "loc": [0, 0, 0],
                       "finish": {"bevel": 0.0, "segments": 2, "subsurf": 0}}]}
        course, _ = draft.draft(blocking)
        cov = course["coverage"]
        self.assertEqual(cov["objects"], 4)
        self.assertEqual(cov["captured_objects"], 2)
        self.assertAlmostEqual(cov["fraction"], 0.1)
        self.assertAlmostEqual(cov["deliverable_fraction"], 0.2)   # 500 v are diagnostic sections
        self.assertEqual(cov["gap"]["procedural"], ["duvet (400 v)"])
        self.assertEqual(cov["gap"]["helper"], ["rail_sec (500 v)"])

    def test_a_blocking_without_coverage_says_so(self):
        course, _ = draft.draft({"script": "x.py", "parts": []})
        self.assertIn("no coverage", course["coverage"]["note"])

    def test_derived_boxes_are_rebuilt_from_geometry_and_verified(self):
        """Kitchen: the script uses its own cube(), so the probe records nothing. The
        geometry still carries size, bevel width and segment count, and every rebuilt part
        must land on the same bbox and the same vertex count."""
        ev = Path("docs/media/evidence/course-draft/kitchen-verify.json")
        verify = json.loads(ev.read_text(encoding="utf-8"))
        self.assertEqual(verify["parts"], 60)
        self.assertEqual(verify["worst_error_m"], 0.0)
        self.assertEqual(verify["worst_verts_gap"], 0)
        for row in verify["rows"]:
            self.assertEqual(row["verts_got"], row["verts_want"], row["name"])
            self.assertIn(row["verts_want"], (8, 24, 56, 96, 152), row["name"])

    def test_derived_parts_group_by_size_not_by_name(self):
        blocking = {"script": "x.py", "coverage": {
            "objects": 3, "captured_objects": 0, "scene_verts": 300, "captured_verts": 0,
            "uncovered": [], "derivable": [
                {"name": "chair1 leg", "size": [0.04, 0.04, 0.45], "loc": [0.0, 0.0, 0.225],
                 "finish": {"bevel": 0.002, "segments": 3, "subsurf": 0}, "verts": 96},
                {"name": "chair2 leg", "size": [0.04, 0.04, 0.45], "loc": [0.5, 0.0, 0.225],
                 "finish": {"bevel": 0.002, "segments": 3, "subsurf": 0}, "verts": 96},
                {"name": "shelf", "size": [1.0, 0.3, 0.02], "loc": [0.0, 0.0, 1.0],
                 "finish": {"bevel": 0.0, "segments": 2, "subsurf": 0}, "verts": 8}]},
            "parts": []}
        course, _ = draft.draft(blocking, derive=True)
        self.assertEqual(len(course["chapters"]), 2)               # one size group + the shelf
        group = next(c for c in course["chapters"] if "同尺寸" in c["title"])
        self.assertEqual(len(group["expect"]), 2)                  # both legs land here
        cmds = [st["cmd"] for st in group["steps"]]
        self.assertEqual(sum(1 for c in cmds if c.startswith("D ")), 1)   # one becomes a copy
        self.assertEqual(course["source"]["derived_verts"],
                         {"chair1 leg": 96, "chair2 leg": 96, "shelf": 8})

    def test_round_trip_is_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "c.json"
            path.write_text(json.dumps(self.course, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["chapters"][0]["title"],
                             "leg（2 件块面）")


if __name__ == "__main__":
    unittest.main()