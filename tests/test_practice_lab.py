# test-suite: unit order=76
"""Static contract tests for the R7-C practice lab (diff / target / trial / nav).

Pure-Python: no browser, no Blender. Guards the wiring shared by the split
player and the offline monolithic runtime, the viewer trial hook, the
data-driven (no per-course special casing) rule set, and responsive CSS.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "engine"
if str(ENGINE) not in sys.path:
    sys.path.insert(0, str(ENGINE))

import viewer_shell  # noqa: E402


class PracticeLabContractTests(unittest.TestCase):
    def setUp(self):
        self.lab = (ENGINE / "lab.js").read_text(encoding="utf-8")
        self.viewer = (ENGINE / "viewer.js").read_text(encoding="utf-8")
        self.playback = (ENGINE / "playback.js").read_text(encoding="utf-8")
        self.css = (ENGINE / "viewer.css").read_text(encoding="utf-8")

    def test_lab_is_bundled_in_shared_runtime_and_split_player(self):
        runtime = viewer_shell.player_runtime_js(
            setup_js="const geometry=[]", stops_js="[]", total_js="1", steps_js="[]")
        self.assertIn("practiceLab", runtime)
        self.assertIn("labSync", runtime)
        split = viewer_shell.split_player_js()
        self.assertIn("practiceLab", split)
        self.assertIn("labSync", split)

    def test_lab_uses_asi_guard_semicolon(self):
        # playback.js ends without a semicolon; the lab IIFE must lead with `;`
        # so it cannot be parsed as a call on the previous expression.
        self.assertIn(";(function(){", self.lab)

    def test_viewer_exposes_trial_override_hook(self):
        self.assertIn("trialVerts", self.viewer)
        self.assertIn("setTrial", self.viewer)

    def test_playback_hooks_lab_sync(self):
        self.assertIn("labSync", self.playback)

    def test_no_per_course_special_casing(self):
        lowered = self.lab.lower()
        for course_id in ("goblet", "chair", "lamp", "bowl", "vase", "tshirt"):
            self.assertNotIn(course_id, lowered)

    def test_param_ops_and_unsafe_ops_are_classified(self):
        for op in ("G", "S", "R"):
            self.assertIn(f"op==='{op}'", self.lab)
        for op in ("BEVEL", "FILL", "APPLY", "MIRROR", "BRIDGE"):
            self.assertIn(op, self.lab)

    def test_trial_reset_drops_override(self):
        self.assertIn("setTrial(null)", self.lab)

    def test_lab_css_is_responsive(self):
        for selector in (".lab-grid", ".lab-chapters", ".lab-trial-row", ".lab-progress"):
            self.assertIn(selector, self.css)
        self.assertIn("@media(max-width:950px)", self.css)
        self.assertIn("@media(max-width:550px)", self.css)

    def test_navigation_is_keyboard_accessible(self):
        self.assertIn('type="button"', self.lab)
        self.assertIn('aria-current', self.lab)
        self.assertIn('role="progressbar"', self.lab)


if __name__ == "__main__":
    unittest.main()
