# test-suite: unit
"""The native redo panel is explicit, without changing the legacy course."""
import unittest
from tests.test_material_color_ops import compile_steps


class CheckerStrideTest(unittest.TestCase):
    def steps(self, cmd):
        return compile_steps([
            {"cmd": "CIRC", "title": "circle"},
            {"cmd": "TAB", "title": "edit"},
            {"cmd": "ALL", "title": "select"},
            {"cmd": cmd, "title": "checker"},
            {"cmd": "EXIT", "title": "exit"},
        ])

    def test_explicit_spacing_shows_real_redo_parameters(self):
        step = self.steps("CHECKER 4")[3]
        self.assertEqual(step["args"], ["4"])
        self.assertIn("F9 → 选1 弃3 偏3", step["keys"])
        self.assertEqual(len(step["keys"].split(" → ")), len(step["hints"]))

    def test_default_keeps_existing_three_cues(self):
        step = self.steps("CHECKER")[3]
        self.assertEqual(step["args"], [])
        self.assertEqual(step["keys"], "F3 → 间隔式弃选 → Enter")

    def test_invalid_spacing_rejected(self):
        for cmd in ("CHECKER 0", "CHECKER 1", "CHECKER 33", "CHECKER 2 3", "CHECKER 2.5"):
            with self.subTest(cmd=cmd):
                self.assertIn("invalid command", self.steps(cmd))
