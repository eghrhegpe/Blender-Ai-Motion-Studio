# test-suite: unit order=74
"""Viewer chrome budget: keep primary rows scannable by tucking secondary controls into popovers."""
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "engine"
sys.path.insert(0, str(ENGINE))
import viewer_shell  # noqa: E402


def _sample_document():
    return viewer_shell.viewer_document(
        title="测试",
        chapters=[{"title": "起形"}],
        steps=[{"chapter": 0, "title": "挤出", "keys": "E → Z → 0.1 → 回车", "hints": ["挤出", "确认"]}],
        at=[0], lengths=[10], start_hint="从空场景开始", layout_id="test",
        layout_fp="0123456789abcdef")


class ViewerToolbarTests(unittest.TestCase):
    def test_secondary_3d_actions_live_in_one_view_popover(self):
        doc = _sample_document()
        match = re.search(r'<details[^>]*id="viewMenu"[^>]*>(.*?)</details>', doc, re.S)
        self.assertIsNotNone(match, "secondary 3D controls should sit behind a single view menu")
        panel = match.group(1)
        self.assertIn("<summary>视图</summary>", panel)
        for ident in ("focusMode", "before", "after", "isolate", "wire", "home"):
            self.assertIn(f'id="{ident}"', panel, ident)
        # The always-visible 3D bar only keeps its state label and the single 视图 trigger.
        marker = doc.index('<details id="viewMenu"')
        bar_start = doc.rindex('<div class="bar">', 0, marker)
        outside = doc[bar_start:marker]
        self.assertNotIn("<button", outside)
        self.assertIn('id="stateLabel"', outside)

    def test_pace_and_rate_live_in_settings_not_transport_row(self):
        doc = _sample_document()
        controls = doc[doc.index('<div class="controls">'):doc.index('<aside>')]
        self.assertNotIn('id="pace"', controls)
        self.assertNotIn('id="rate"', controls)
        self.assertNotIn('aria-label="播放节奏"', controls)
        settings = doc[doc.index('<div id="playerSettings"'):doc.index('<dialog id="movesDialog"')]
        self.assertIn('id="pace"', settings)
        self.assertIn('id="rate"', settings)
        self.assertIn('aria-label="播放节奏"', settings)
        self.assertIn('class="settings-grid"', settings)
        self.assertIn('class="settings-checks"', settings)
        # Settings are a header-anchored popover rather than an inline block that shifts the page.
        self.assertLess(doc.index('id="playerSettings"'), doc.index('</header>'))
        self.assertIn('position:absolute', (ENGINE / "viewer.css").read_text(encoding="utf8"))

    def test_frame_step_buttons_are_removed_while_keyboard_stepping_stays(self):
        doc = _sample_document()
        self.assertNotIn('id="backFrame"', doc)
        self.assertNotIn('id="forwardFrame"', doc)
        self.assertNotIn("−1 帧", doc)
        self.assertNotIn("+1 帧", doc)
        playback = (ENGINE / "playback.js").read_text(encoding="utf8")
        self.assertIn("ArrowLeft", playback)
        self.assertIn("stepFrame(e.key==='ArrowRight'?1:-1)", playback)

    def test_active_step_is_shown_once_not_triplicated(self):
        doc = _sample_document()
        # The aside step strip is pure navigation (number + title). Keys live in the
        # baked video HUD for the live step and in the 出招表 keycap reference; keeping
        # them in data-keys preserves the split-viewer parser without rendering a
        # second visible key string under every step title.
        self.assertNotIn('class="step-readout"', doc)
        self.assertNotIn('id="current"', doc)
        self.assertNotIn('id="keys"', doc)
        aside = doc[doc.index("<aside>"):doc.index("</aside>")]
        self.assertIn('data-keys="E → Z → 0.1 → 回车"', aside)
        self.assertNotIn("<small", aside)
        self.assertNotIn("→ 0.1", aside.replace('data-keys="E → Z → 0.1 → 回车"', ""))
        playback = (ENGINE / "playback.js").read_text(encoding="utf8")
        self.assertNotIn("$('keys')", playback)
        self.assertNotIn("$('current')", playback)

    def test_secondary_controls_are_still_keyboard_and_mouse_reachable(self):
        css = (ENGINE / "viewer.css").read_text(encoding="utf8")
        for token in (".view-menu", ".view-menu-panel", ".move-practice"):
            self.assertIn(token, css, token)
        shelf = (ENGINE / "playback.js").read_text(encoding="utf8")
        for ident in ("focusMode", "before", "after", "isolate", "wire", "home", "stepFrame"):
            self.assertIn(ident, (ENGINE / "viewer.js").read_text(encoding="utf8") + shelf, ident)


if __name__ == "__main__":
    unittest.main(verbosity=2)
