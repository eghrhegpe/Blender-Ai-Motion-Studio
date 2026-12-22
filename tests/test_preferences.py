"""Viewer preference contract: CSS tokens, settings controls, persistence and safe fallbacks."""
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "engine"


class PlayerPreferencesTests(unittest.TestCase):
    def setUp(self):
        self.css = (ENGINE / "viewer.css").read_text(encoding="utf8")
        self.js = (ENGINE / "playback.js").read_text(encoding="utf8")
        self.page = (ENGINE / "page.py").read_text(encoding="utf8")
        self.share = (ENGINE / "share.py").read_text(encoding="utf8")

    def test_page_css_uses_theme_variables_instead_of_duplicate_palette(self):
        for token in ("--bg", "--panel", "--surface", "--primary", "--secondary", "--text",
                      "--accent", "--rule", "--button", "--highlight", "--highlight-text"):
            self.assertIn(f"var({token})", self.css, token)
        self.assertIn("theme.css_text(THEME)", self.page)
        # The old hard-coded studio page palette must not linger as literal colors.
        for old in ("#0c1419", "#79e3d1", "#142128", "#1d313a"):
            self.assertNotIn(old, self.css, old)
        # The video/share side consumes the same theme object.
        for text in ("import theme", "set_theme(theme.from_meta(meta.get('theme')))", "theme.font(THEME"):
            self.assertIn(text, self.share)
        self.assertIn("import theme", self.page)

    def test_settings_controls_and_size_scale_contract(self):
        for ident in ('id="settingsToggle"', 'id="playerSettings"', 'id="optHints"', 'id="optKeyHud"',
                      'id="optContrast"', 'id="optLoop"', 'id="settingsRate"', 'data-ui-size="small"',
                      'data-ui-size="standard"', 'data-ui-size="large"'):
            self.assertIn(ident, self.page, ident)
        self.assertIn('<option value="1.25">1.25 ×</option>', self.page)
        for size in ("small", "standard", "large"):
            self.assertIn(f'html[data-ui-size="{size}"]', self.css)
        # Sizes are rem-based so headings, buttons, chapter list and status scale together.
        for rule in ("font:1rem var(--font-body)", "font-size:1.47rem", "font-size:.93rem"):
            self.assertIn(rule, self.css)
        self.assertIn('html[data-contrast="high"]', self.css)
        self.assertIn("html.pref-no-hints #keys", self.css)
        self.assertIn("html.pref-no-key-hud aside small", self.css)

    def test_preferences_are_versioned_persisted_and_storage_safe(self):
        self.assertIn("PREFS_KEY='motion-studio:player:v1'", self.js)
        self.assertIn("try{", self.js)
        self.assertIn("localStorage.getItem(PREFS_KEY)", self.js)
        self.assertIn("localStorage.setItem(PREFS_KEY", self.js)
        self.assertIn("DEFAULT_PREFS", self.js)
        self.assertIn("RATES=[.5,.75,1,1.25]", self.js)
        self.assertIn("prefs.loop", self.js)
        self.assertIn("applyPrefs()", self.js)
        # Settings never touch course data, and shortcuts remain governed by existing handlers.
        self.assertNotIn("fetch(", self.js)
        self.assertIn("courseShortcut(e)", self.js)
        self.assertIn("toggleSettings", self.js)
        self.assertIn("Escape", self.js)

    def test_javascript_syntax_checks_cleanly(self):
        if not shutil.which("node"):
            self.skipTest("node is not installed")
        subprocess.run(["node", "--check", str(ENGINE / "playback.js")], check=True)


if __name__ == "__main__":
    unittest.main()
