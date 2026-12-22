# test-suite: unit order=75
"""Live operator HUD contract: timeline-driven key animation, typing echo and numbered rail."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "engine"
sys.path.insert(0, str(ENGINE))
import presentation  # noqa: E402
import viewer_shell  # noqa: E402


class KeyHudTests(unittest.TestCase):
    def setUp(self):
        self.css = (ENGINE / "viewer.css").read_text(encoding="utf8")
        self.js = (ENGINE / "keyhud.js").read_text(encoding="utf8")
        self.playback = (ENGINE / "playback.js").read_text(encoding="utf8")
        self.hydrate = (ENGINE / "hydrate.js").read_text(encoding="utf8")
        self.shell = (ENGINE / "viewer_shell.py").read_text(encoding="utf8")
        self.page = (ENGINE / "page.py").read_text(encoding="utf8")

    def _sample_document(self):
        return viewer_shell.viewer_document(
            title="测试",
            chapters=[{"title": "起形"}],
            steps=[{"chapter": 0, "title": "挤出", "keys": "E → Z → 0.1 → 回车", "hints": ["挤出", "沿 Z 轴", "距离", "确认"]}],
            at=[0], lengths=[10], start_hint="从空场景开始", layout_id="test",
            layout_fp="0123456789abcdef")

    def test_live_hud_is_one_panel_inside_synced_3d_pane(self):
        doc = self._sample_document()
        pair = doc.index('<div class="pair">')
        synced = doc.index('<section><div class="bar"><strong id="stateLabel">', pair)
        hud = doc.index('<section id="keyHud"')
        controls = doc.index('<div class="controls">')
        moves = doc.index('<dialog id="movesDialog"')
        aside = doc.index("<aside>")
        self.assertLess(pair, synced)
        self.assertLess(synced, hud)
        self.assertLess(hud, controls)
        self.assertLess(controls, moves)
        self.assertLess(moves, aside)
        self.assertIn('<section id="keyHud"', doc[synced:controls])
        self.assertIn('class="pair">', doc[:hud])
        for ident in ("keyHud", "keyHudMeta", "keyHudChapter", "keyHudTitle", "keyHudRows"):
            self.assertIn(f'id="{ident}"', doc, ident)
        self.assertIn('class="key-hud-top"', doc)
        self.assertIn('id="viewAxes"', doc)
        self.assertNotIn("当前步骤只在底部步骤条", doc)
        rail = doc[aside:doc.index("</aside>")]
        self.assertEqual(rail.count('<span class="sr-only">'), 1)
        self.assertIn('<span class="sr-only">挤出</span>', rail)
        self.assertIn('title="挤出"', rail)
        self.assertIn('data-keys="E → Z → 0.1 → 回车"', rail)
        self.assertNotIn("<span>挤出</span>", rail)
        # Visible step chip is only the CSS-generated two-digit counter.
        self.assertIn("aside button:before{content:counter(step,decimal-leading-zero)", self.css)
        self.assertIn("aside button{display:inline-flex", self.css)

    def test_runtime_receives_step_metadata_for_both_viewer_builds(self):
        self.assertIn("steps_js=json.dumps(step_meta", self.page)
        self.assertIn('steps_js="data.steps"', self.shell)
        self.assertIn('"const STEP_META=" + steps_js', self.shell)
        runtime = viewer_shell.player_runtime_js(
            setup_js="", stops_js="[]", total_js="1",
            steps_js='[{"title":"挤出","keys":"E → Z → 0.1 → 回车","hints":["挤出","沿 Z 轴","距离","确认"]}]')
        self.assertIn('const STEP_META=[{"title":"挤出"', runtime)
        self.assertIn("function updateKeyHud(", runtime)
        self.assertIn("if(typeof updateKeyHud==='function')updateKeyHud(index,step,cue,f,ending)",
                      self.playback)
        # Hydrated split rails keep accessible titles and data-keys without visible duplication.
        self.assertIn('class="sr-only"', self.hydrate)
        self.assertIn("'\" title=\"'+esc(title)+'\">'", self.hydrate)

    def test_hud_drives_animation_from_timeline_cues_without_frame_rebuilds(self):
        for token in (
            "lastAtMost(timelineStep.cues,frame-timelineStep.start,c=>c[0])",
            "function hudCueRow(raw,cueText,cueIndex)",
            "const signature=[index,cueIndex,cueText,ending?'1':'0'",
            "hint='目标 '+token",
            "confirm=isActive&&isEnterStep&&j===tokens.raw.length-1",
            "hud-check",
            "aria-label",
        ):
            self.assertIn(token, self.js, token)
        # animation: active keycap presses and row flashes on every new cue; reduced-motion safe.
        for token in (
            ".key-hud{", ".key-hud-title", ".hud-row.active .hud-cap",
            "animation:hud-press", "@keyframes hud-press", "@keyframes hud-row-flash",
            "@media(prefers-reduced-motion:reduce)", "grid-template-columns:16px minmax(0,auto) minmax(0,1fr)",
            "--hud-progress", "grid-template-columns:minmax(0,2fr) minmax(0,1fr)",
            ".key-hud-top{", ".key-hud-chapter{", ".view-axes{",
        ):
            self.assertIn(token, self.css, token)
        self.assertIn("MOTION_LESSON_DATA?.chapters?.[source.chapter]", self.js)
        self.assertIn("crumb=[lessonTitle,chapter]", self.js)
        self.assertIn('chapters=[r["title"] for r in R]', self.page)
        self.assertIn("html.pref-no-hints #help,html.pref-no-hints .move-op em,html.pref-no-hints .hud-label{display:none}", self.css)
        self.assertIn("html.pref-no-key-hud .key-hud,html.pref-no-key-hud .move-keys{display:none}", self.css)
        self.assertIn("显示按键 HUD", presentation.toggle_inputs_html())


if __name__ == "__main__":
    unittest.main(verbosity=2)
