# test-suite: unit
"""Blind-test feedback fixes: RAD optional minor radius + TOP/FRONT default view."""
import copy
import json
import runpy
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCENE = ROOT / "engine" / "scene.py"


def compile_steps(steps, extra=None):
    data = {"title": "probe", "chapters": [{"title": "probe", "steps": steps}]}
    if extra:
        data.update(extra)
    with tempfile.TemporaryDirectory(prefix="rad-view-probe-") as tmp:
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


def step(cmd, **extra):
    row = {"cmd": cmd, "title": cmd}
    row.update(extra)
    return row


class RadViewFeedbackTest(unittest.TestCase):
    def test_rad_defaults_to_0_2_and_accepts_radius(self):
        default = compile_steps([step("TOR"), step("RAD")])
        self.assertIsNotNone(default)
        self.assertEqual(default[-1]["args"], ["0.2"])
        self.assertEqual(default[-1]["keys"], "F9 → 次半径 → 0.2 → Enter")

        thin = compile_steps([step("TOR"), step("RAD 0.015")])
        self.assertIsNotNone(thin)
        self.assertEqual(thin[-1]["args"], ["0.015"])
        self.assertEqual(thin[-1]["keys"], "F9 → 次半径 → 0.015 → Enter")

    def test_rad_rejects_bad_arguments(self):
        for cmd in ("RAD 0", "RAD -0.1", "RAD abc", "RAD 0.1 0.2", "RAD 1e-3"):
            with self.subTest(cmd=cmd):
                self.assertIsNone(compile_steps([step("TOR"), step(cmd)]))

    def test_rad_still_requires_tor_immediately_before(self):
        self.assertIsNone(compile_steps([step("TOR"), step("G X 1"), step("RAD 0.02")]))
        self.assertIsNone(compile_steps([step("ADD"), step("RAD 0.02")]))

    def test_top_front_get_default_view_and_keep_explicit_view(self):
        compiled = compile_steps([step("ADD"), step("TOP"), step("FRONT"),
                                  step("TOP", view=[10, 80])])
        self.assertIsNotNone(compiled)
        self.assertEqual(compiled[1]["view"], [0, 90])
        self.assertEqual(compiled[2]["view"], [0, 0])
        self.assertEqual(compiled[3]["view"], [10, 80])


if __name__ == "__main__":
    unittest.main()
