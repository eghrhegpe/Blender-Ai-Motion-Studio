# test-suite: unit order=71
"""Viewer preference contract: registry-driven CSS, settings controls, persistence and safe fallbacks."""
from pathlib import Path
import shutil
import subprocess
import sys
import json
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "engine"
sys.path.insert(0, str(ENGINE))
import presentation  # noqa: E402
import theme  # noqa: E402
import viewer_shell  # noqa: E402


class PlayerPreferencesTests(unittest.TestCase):
    def setUp(self):
        self.css = (ENGINE / "viewer.css").read_text(encoding="utf8")
        self.js = (ENGINE / "playback.js").read_text(encoding="utf8")
        self.viewer_js = (ENGINE / "viewer.js").read_text(encoding="utf8")
        self.page = (ENGINE / "page.py").read_text(encoding="utf8")
        self.shell = (ENGINE / "viewer_shell.py").read_text(encoding="utf8")
        self.share = (ENGINE / "share.py").read_text(encoding="utf8")

    def test_page_css_uses_theme_variables_instead_of_duplicate_palette(self):
        for token in ("--bg", "--panel", "--surface", "--primary", "--secondary", "--text",
                      "--accent", "--rule", "--button", "--highlight", "--highlight-text"):
            self.assertIn(f"var({token})", self.css, token)
        self.assertIn("viewer_shell.shell_css_blocks(THEME)", self.page)
        self.assertIn("theme.css_text(theme_doc)", self.shell)
        self.assertIn("presentation.preferences_css()", self.shell)
        # The old hard-coded studio page palette must not linger as literal colors.
        for old in ("#0c1419", "#79e3d1", "#142128", "#1d313a"):
            self.assertNotIn(old, self.css, old)
        # Theme tokens and high-contrast colours are derived from the shared registry.
        for value in presentation.HIGH_CONTRAST_COLORS.values():
            self.assertNotIn(value, self.css, value)
        # The video/share side consumes the same theme object.
        for text in ("import theme", "set_theme(theme.from_meta(meta.get('theme')))", "theme.font(THEME"):
            self.assertIn(text, self.share)
        self.assertIn("import theme", self.page)

    def test_settings_controls_and_size_scale_contract(self):
        # page.py delegates markup to the shared viewer shell, which renders the registry helpers.
        self.assertIn("viewer_shell.viewer_document", self.page)
        for call in ("presentation.size_buttons_html()", "presentation.toggle_inputs_html()",
                     "presentation.rate_options_html()", "presentation.preferences_config()"):
            self.assertIn(call, self.shell, call)
        for ident in ('id="settingsToggle"', 'id="playerSettings"', 'id="settingsClose"'):
            self.assertIn(ident, self.shell, ident)

        controls = (presentation.size_buttons_html() + "\n" + presentation.toggle_inputs_html()
                    + "\n" + presentation.rate_options_html())
        for item in presentation.UI_SIZES:
            self.assertIn(f'data-ui-size="{item["id"]}"', controls)
            self.assertIn(item["label"], controls)
        for toggle in presentation.PREF_TOGGLES:
            self.assertIn(f'id="{toggle["id"]}"', controls)
            self.assertIn(toggle["label"], controls)
        # Normalised decimal strings keep select.value synced for 0.5 as well as 1.25.
        for item in presentation.RATES:
            self.assertIn(f'<option value="{item["value"]:g}"', controls)
            self.assertIn(item["label"], controls)
        self.assertNotIn('<option value=".5"', controls)
        self.assertEqual(controls.count(" selected"), 1)  # one selected default per <select>

        # Generated viewer CSS carries the size scale and high-contrast palette.
        generated = presentation.preferences_css()
        for item in presentation.UI_SIZES:
            rule = f'html[data-ui-size="{item["id"]}"]{{font-size:{item["px"]}}}'
            self.assertIn(rule, generated)
            self.assertNotIn(f'html[data-ui-size="{item["id"]}"]', self.css)
        high = 'html[data-contrast="high"]{'
        self.assertIn(high, generated)
        self.assertNotIn(high, self.css)
        for key in presentation.COLOR_KEYS:
            name = "--" + presentation.COLOR_CSS_SUFFIX[key]
            self.assertIn(f"{name}:{presentation.HIGH_CONTRAST_COLORS[key]}", generated)
        # Sizes are rem-based so headings, buttons, chapter list and status scale together.
        for rule in ("font:1rem var(--font-body)", "font-size:1.47rem", "font-size:.93rem"):
            self.assertIn(rule, self.css)
        self.assertIn("html.pref-no-hints .move-hints", self.css)
        self.assertIn("html.pref-no-key-hud aside small", self.css)

    def test_player_semantics_and_focus_management(self):
        self.assertIn('id="stepStatus" class="sr-only" role="status" aria-live="polite"', self.shell)
        self.assertIn(
            '<canvas id="model" role="application" tabindex="0" aria-label="三维模型视口" '
            'aria-describedby="object help keyboardHelp viewState stepStatus">',
            self.shell,
        )
        self.assertIn('id="keyboardHelp"', self.shell)
        self.assertIn('id="viewState"', self.shell)
        self.assertIn('id="viewStatus" class="sr-only" role="status"', self.shell)
        self.assertIn(".sr-only{", self.css)
        self.assertIn("canvas:focus-visible{", self.css)
        self.assertIn("canvas.onkeydown", self.viewer_js)
        self.assertIn("Shift 加方向键平移", self.shell)
        # Step narration lives in the existing live status region; authored spatial
        # descriptions are also exposed as hover text on their step buttons. No
        # permanent empty explanation panel or duplicate announce button.
        self.assertNotIn('id="narrationTitle"', self.shell)
        self.assertNotIn('id="stepNarration"', self.shell)
        self.assertNotIn('id="currentCue"', self.shell)
        self.assertNotIn('id="announceStep"', self.shell)
        self.assertNotIn('id="narrationStatus"', self.shell)
        self.assertNotIn("NO_NARRATION", self.js)
        self.assertNotIn(".narration{", self.css)
        self.assertNotIn("没有单独撰写", self.js)
        self.assertIn("list[k].title=step.narration", self.js)
        self.assertIn("$('stepStatus').textContent=", self.js)
        self.assertIn("button[data-ui-size]", self.js)
        self.assertNotIn("querySelectorAll('[data-ui-size]')", self.js)
        self.assertIn("settingsClose.focus()", self.js)
        self.assertIn("toggleSettings(false,true)", self.js)
        self.assertNotIn(".blur()", self.js)
        self.assertNotIn(".blur()", self.shell)
        self.assertIn("<h2>0", self.shell)
        self.assertNotIn("<h3>0", self.shell)
        self.assertIn("aside h2{", self.css)

    def test_preferences_are_versioned_persisted_and_storage_safe(self):
        self.assertEqual(presentation.PREF_STORAGE_KEY, "motion-studio:player:v1")
        self.assertIn("const PREFS_KEY=PRESENTATION_SPEC.storageKey", self.js)
        self.assertIn("const UI_SIZES=PRESENTATION_SPEC.uiSizes", self.js)
        self.assertIn("const RATES=PRESENTATION_SPEC.rates", self.js)
        self.assertIn("const DEFAULT_PREFS=PRESENTATION_SPEC.defaults", self.js)
        self.assertIn("try{", self.js)
        self.assertIn("localStorage.getItem(PREFS_KEY)", self.js)
        self.assertIn("localStorage.setItem(PREFS_KEY", self.js)
        self.assertIn("prefs.loop", self.js)
        self.assertIn("prefs.pace", self.js)
        self.assertIn("PACES.includes(Number(raw.pace))", self.js)
        self.assertIn("pace.value=String(prefs.pace)", self.js)
        self.assertIn("applyPrefs()", self.js)
        # Settings never touch course data, and shortcuts remain governed by existing handlers.
        self.assertNotIn("fetch(", self.js)
        self.assertIn("courseShortcut(e)", self.js)
        self.assertIn("toggleSettings", self.js)
        self.assertIn("Escape", self.js)

    def test_shared_registry_matches_theme_and_runtime_config(self):
        self.assertEqual(theme.PRESETS, presentation.THEME_IDS)
        self.assertEqual(theme.COLOR_KEYS, presentation.COLOR_KEYS)
        self.assertEqual(len(presentation.COLOR_CSS_SUFFIX), len(presentation.COLOR_KEYS))
        studio = theme.load("studio")
        vars_ = theme.css_vars(studio)
        for name, value in presentation.color_css_vars(studio["colors"]).items():
            self.assertEqual(vars_[name], value)
        self.assertEqual(set(presentation.HIGH_CONTRAST_COLORS), set(presentation.COLOR_KEYS))
        for value in presentation.HIGH_CONTRAST_COLORS.values():
            self.assertRegex(value, r"^#[0-9a-f]{6}$")

        config = presentation.preferences_config()
        self.assertEqual(config["storageKey"], presentation.PREF_STORAGE_KEY)
        self.assertEqual(config["uiSizes"], [item["id"] for item in presentation.UI_SIZES])
        self.assertEqual(config["rates"], [item["value"] for item in presentation.RATES])
        self.assertEqual(config["defaults"]["uiSize"], presentation.DEFAULT_UI_SIZE)
        self.assertEqual(config["defaults"]["rate"], presentation.DEFAULT_RATE)
        self.assertEqual(config["defaults"]["pace"], presentation.DEFAULT_PACE)
        self.assertEqual(config["paces"], [0, 1, 2])
        for toggle in presentation.PREF_TOGGLES:
            self.assertEqual(config["defaults"][toggle["key"]], toggle["default"])
        # Every persisted key is handled by playback.js.
        for key in config["defaults"]:
            self.assertIn(key, self.js, key)
        runtime = viewer_shell.player_runtime_js(setup_js="", stops_js="[]", total_js="1")
        self.assertIn("const PRESENTATION_SPEC=" + json.dumps(
            presentation.preferences_config(), ensure_ascii=False, separators=(",", ":")), runtime)

    def test_playback_pacing_defaults_to_continuous_and_has_no_edge_drill_controls(self):
        modes = ("连续播放", "每步暂停", "逐键暂停")
        self.assertEqual(presentation.PACE_MODES, modes)
        self.assertEqual(presentation.DEFAULT_PACE, 0)
        options = ("<option value=\"0\" selected>连续播放</option>"
                   "<option value=\"1\">每步暂停</option>"
                   "<option value=\"2\">逐键暂停</option>")
        self.assertEqual(presentation.pace_options_html(), options)
        # The main viewer no longer offers edge-click drills or a per-step fallback.
        self.assertIn("presentation.pace_options_html()", self.shell)
        self.assertIn('aria-label="播放节奏"', self.shell)
        for removed in ("选边练习", "practiceJump", 'id="coach"', "<option selected>选边练习</option>"):
            self.assertNotIn(removed, self.page + self.shell, removed)
        for removed in ("practiceJump", "drills", "cancelPractice", "displayRound", "answerEdge",
                        "pace.selectedIndex=1", "pace.selectedIndex===3"):
            self.assertNotIn(removed, self.js, removed)
        # Default and persisted index always fall back to continuous (index 0).
        self.assertIn("pace:PACES.includes(Number(raw.pace))?Number(raw.pace):DEFAULT_PREFS.pace", self.js)
        self.assertIn("pace.onchange=()=>{prefs.pace=Number(pace.value);resetCue();savePrefs()}", self.js)
        self.assertNotIn("selectedIndex=1", self.js)

    def test_javascript_syntax_checks_cleanly(self):
        if not shutil.which("node"):
            self.skipTest("node is not installed")
        subprocess.run(["node", "--check", str(ENGINE / "playback.js")], check=True)


if __name__ == "__main__":
    unittest.main()
