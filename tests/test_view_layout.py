# test-suite: unit order=88
"""Wide-screen focus layout: one pane at a time, persisted without breaking narrow stacking."""
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "engine"
sys.path.insert(0, str(ENGINE))
import presentation  # noqa: E402
import viewer_shell  # noqa: E402


class ViewLayoutTests(unittest.TestCase):
    def setUp(self):
        self.css = (ENGINE / "viewer.css").read_text(encoding="utf8")
        self.js = (ENGINE / "playback.js").read_text(encoding="utf8")
        self.viewer_js = (ENGINE / "viewer.js").read_text(encoding="utf8")
        self.shell = (ENGINE / "viewer_shell.py").read_text(encoding="utf8")

    def test_registry_buttons_and_config_share_one_contract(self):
        self.assertEqual([item["id"] for item in presentation.VIEW_LAYOUTS], ["both", "demo", "model"])
        self.assertEqual(presentation.DEFAULT_VIEW_LAYOUT, "both")
        buttons = presentation.view_layout_buttons_html()
        for item in presentation.VIEW_LAYOUTS:
            self.assertIn(f'data-view-layout="{item["id"]}"', buttons)
            self.assertIn(item["label"], buttons)
        self.assertEqual(buttons.count('aria-pressed="true"'), 1)
        config = presentation.preferences_config()
        self.assertEqual(config["viewLayouts"], ["both", "demo", "model"])
        self.assertEqual(config["defaults"]["viewLayout"], "both")
        self.assertIn("presentation.view_layout_buttons_html()", self.shell)
        self.assertIn('class="settings-layout"', self.shell)
        self.assertIn("宽屏布局", self.shell)

    def test_wide_screen_focus_modes_hide_one_pane_and_cap_width(self):
        css = self.css.replace(" ", "")
        self.assertIn('@media(min-width:951px){', css)
        self.assertIn('html[data-view-layout="demo"].pair>section:nth-child(2)', css.replace(" .pair", ".pair"))
        self.assertIn('html[data-view-layout="model"].pair>section:nth-child(1)', css.replace(" .pair", ".pair"))
        self.assertIn("display:none", css)
        self.assertIn("calc((100vh-390px)*1.7778)", css)
        self.assertIn("margin-inline:auto", css)
        # Narrow screens keep the stacked pair and hide the irrelevant control.
        self.assertIn("@media(max-width:950px){.pair{grid-template-columns:1fr}", css)
        self.assertIn("@media(max-width:950px){.settingsfieldset.settings-layout{display:none}}", css)

    def test_preference_persists_and_canvas_recovers_after_show_hide(self):
        self.assertIn("const VIEW_LAYOUTS=PRESENTATION_SPEC.viewLayouts", self.js)
        self.assertIn("viewLayout:VIEW_LAYOUTS.includes(raw.viewLayout)?raw.viewLayout:DEFAULT_PREFS.viewLayout", self.js)
        self.assertIn("root.dataset.viewLayout=prefs.viewLayout", self.js)
        self.assertIn("button[data-view-layout]", self.js)
        self.assertIn("prefs.viewLayout=b.dataset.viewLayout;applyPrefs();savePrefs()", self.js)
        self.assertIn("if(!canDraw()||!center||!canvas.clientWidth||!canvas.clientHeight)return", self.viewer_js)
        self.assertIn("const cw=canvas.clientWidth,ch=canvas.clientHeight\n  if(!cw||!ch)return", self.viewer_js)

    def test_runtime_exposes_layout_controls_and_javascript_parses(self):
        runtime = viewer_shell.player_runtime_js(setup_js="", stops_js="[]", total_js="1")
        self.assertIn('"viewLayouts":["both","demo","model"]', runtime)
        self.assertIn('"viewLayout":"both"', runtime)
        if shutil.which("node"):
            for name in ("playback.js", "viewer.js"):
                subprocess.run(["node", "--check", str(ENGINE / name)], check=True)


if __name__ == "__main__":
    unittest.main()
