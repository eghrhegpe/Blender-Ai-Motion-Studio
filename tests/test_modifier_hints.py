# test-suite: unit
"""Modifier hints must spell out every value that differs from Blender's native defaults."""
import json
import runpy
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCENE = ROOT / "engine" / "scene.py"


def compile_steps(steps):
    data = {"title": "probe", "chapters": [{"title": "probe", "steps": steps}]}
    with tempfile.TemporaryDirectory(prefix="modifier-hints-") as tmp:
        path = Path(tmp) / "probe.json"
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        old_argv = sys.argv[:]
        sys.argv = ["scene.py", str(path)]
        try:
            return runpy.run_path(str(SCENE), run_name="__main__")["S"]
        except (ValueError, KeyError, TypeError, SystemExit):
            return None
        finally:
            sys.argv = old_argv


def step(cmd):
    return {"cmd": cmd, "title": cmd}


class ModifierHintsTest(unittest.TestCase):
    def hints(self, *cmds):
        compiled = compile_steps([step("ADD"), *[step(c) for c in cmds]])
        self.assertIsNotNone(compiled, f"probe rejected: {cmds}")
        return "\n".join(" ".join(row["hints"]) for row in compiled[1:])

    def test_solidify_declares_offset_zero_and_rim(self):
        text = self.hints("SOLIDIFY 0.03")
        self.assertIn("0.03", text)
        self.assertIn("偏移 0", text)
        self.assertIn("封边", text)

    def test_solid_declares_thickness_and_offset(self):
        text = self.hints("SOLID 0.02", "SOLID 0.004 0")
        self.assertIn("厚度 0.02 米，偏移 -1", text)
        self.assertIn("厚度 0.004 米，偏移 0", text)

    def test_bevmod_declares_width_segments_angle(self):
        text = self.hints("BEVMOD 0.008 2 30")
        self.assertIn("宽度 0.008 米", text)
        self.assertIn("段数 2", text)
        self.assertIn("角度 30°", text)

    def test_mirror_declares_merge_state(self):
        off = self.hints("MIRROR")
        self.assertIn("只开 X 轴", off)
        self.assertIn("关闭合并", off)
        on = self.hints("MIRROR XY 0.001")
        self.assertIn("勾选 X / Y 轴", on)
        self.assertIn("合并 0.001 米", on)
        xmerge = self.hints("MIRROR 0.001")
        self.assertIn("开启合并 0.001 米", xmerge)


if __name__ == "__main__":
    unittest.main()
