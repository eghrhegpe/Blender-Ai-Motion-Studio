# test-suite: unit
"""编辑算子提示与 Blender 原生行为对齐：比例编辑半径/方向、倒角段数、LINKMAT 泛化。"""
import copy
import json
import runpy
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCENE = ROOT / "engine" / "scene.py"
BASE = {
    "title": "probe",
    "materials": [
        {"name": "未指定", "color": [0.12, 0.17, 0.28]},
        {"name": "M_Probe", "color": [0.5, 0.6, 0.7]},
    ],
    "chapters": [{"title": "probe", "steps": [{"cmd": "ADD", "title": "a"}]}],
}


def compile_steps(steps):
    data = copy.deepcopy(BASE)
    data["chapters"][0]["steps"] = steps
    with tempfile.TemporaryDirectory(prefix="editor-hints-") as tmp:
        path = Path(tmp) / "probe.json"
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        old_argv = sys.argv[:]
        sys.argv = ["scene.py", str(path)]
        try:
            return runpy.run_path(str(SCENE), run_name="__main__")["S"]
        finally:
            sys.argv = old_argv


def edit_steps(body):
    return [{"cmd": "ADD", "title": "a"}, {"cmd": "TAB", "title": "tab"},
            {"cmd": "ALL", "title": "all"}, *body, {"cmd": "EXIT", "title": "exit"}]


class EditorHintsTest(unittest.TestCase):
    def test_proportional_hints_state_radius_and_match_keys(self):
        S = compile_steps(edit_steps([
            {"cmd": "SOFT S Y 1.6 0.8", "title": "soft"},
            {"cmd": "PS 0.9 0.3", "title": "ps"},
            {"cmd": "PG Z 0.008 0.13", "title": "pg"},
        ]))
        soft, ps, pg = S[3], S[4], S[5]
        for step in (soft, ps, pg):
            self.assertEqual(len(step["keys"].split(" → ")), len(step["hints"]), step["op"])
        self.assertIn("半径 0.8 米", " ".join(soft["hints"]))
        self.assertIn("缩放至 160%", " ".join(soft["hints"]))
        self.assertIn("半径 0.3 米", " ".join(ps["hints"]))
        self.assertIn("缩放至 90%", " ".join(ps["hints"]))
        self.assertIn("半径 0.13 米", " ".join(pg["hints"]))
        self.assertIn("上移 0.008 米", " ".join(pg["hints"]))
        self.assertIn("Smooth", " ".join(pg["hints"]))

    def test_pg_direction_words_follow_axis(self):
        cases = [
            ("PG X 0.02 0.15", "右移 0.02 米"),
            ("PG X -0.02 0.15", "左移 0.02 米"),
            ("PG Y 0.02 0.15", "后移 0.02 米"),
            ("PG Y -0.02 0.15", "前移 0.02 米"),
            ("PG Z 0.02 0.15", "上移 0.02 米"),
            ("PG Z -0.02 0.15", "下移 0.02 米"),
        ]
        S = compile_steps(edit_steps([{"cmd": cmd, "title": "pg"} for cmd, _ in cases]))
        for step, (cmd, expected) in zip(S[3:9], cases):
            with self.subTest(cmd=cmd):
                self.assertIn(expected, " ".join(step["hints"]))

    def test_bevel_hints_include_segment_count(self):
        S = compile_steps(edit_steps([{"cmd": "BEVEL 0.05 3", "title": "bevel"}]))
        bevel = S[3]
        self.assertEqual(len(bevel["keys"].split(" → ")), len(bevel["hints"]))
        self.assertIn("3 段", " ".join(bevel["hints"]))
        self.assertIn("0.05 米", " ".join(bevel["hints"]))

    def test_linkmat_hints_are_generic_and_name_material(self):
        S = compile_steps([
            {"cmd": "ADD", "title": "a"},
            {"cmd": "LINKMAT 1", "title": "link"},
        ])
        link = S[1]
        self.assertEqual(len(link["keys"].split(" → ")), len(link["hints"]))
        self.assertEqual(link["hints"], ["先选目标物体，再 Shift 加选源物体",
                                         "把源物体的「M_Probe」（槽 1）共享给目标物体"])
        self.assertNotIn("裙", " ".join(link["hints"]))


if __name__ == "__main__":
    unittest.main()
