# test-suite: unit order=73
"""Viewer move-list contract: derived from the control table, with a real keyboard practice drill."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "engine"
sys.path.insert(0, str(ENGINE))
import presentation  # noqa: E402


class MoveListTests(unittest.TestCase):
    def test_dialog_groups_existing_keys_and_hints_by_chapter(self):
        steps = [
            {"chapter": 0, "title": "添加圆环起底", "keys": "Shift+A → 网格 → 圆环",
             "hints": ["打开添加菜单", "展开网格", "选圆环"]},
            {"chapter": 0, "title": "<b>压扁</b>", "keys": "S → Z → 0.3 → Enter",
             "hints": ["缩放", "选择 Z 轴", "输入 0.3", "确认"]},
            {"chapter": 1, "title": "挤出", "keys": "E → Z → 0.05 → 回车",
             "hints": ["挤出", "沿 Z 轴", "确认"]},
        ]
        html = presentation.moves_dialog_html(steps, [{"title": "起形"}, {"title": "塑形"}])

        self.assertIn('id="movesDialog"', html)
        self.assertEqual(html.count('<details class="moves-chapter"'), 2)
        self.assertIn('<details class="moves-chapter" data-chapter="0" open>', html)
        self.assertIn('<details class="moves-chapter" data-chapter="1">', html)
        self.assertIn("第1章　起形", html)
        self.assertIn("第2章　塑形", html)
        self.assertIn("<small>2 步</small>", html)
        self.assertIn("<small>1 步</small>", html)
        for index in range(3):
            self.assertIn(f'data-step="{index}"', html)
            self.assertIn(f'data-practice="{index}"', html)
        self.assertEqual(html.count('class="move-row"'), 3)
        self.assertEqual(html.count('class="move-practice"'), 3)
        for ident in ("movePractice", "practiceTitle", "practiceRail", "practicePrompt",
                      "practiceFeedback", "practiceHint", "practiceReset", "practiceExit",
                      "practiceManual", "practiceWatch", "practiceNext"):
            self.assertIn(f'id="{ident}"', html, ident)
        # Keys and hints are paired token-by-token so the dialog mirrors the video
        # operation HUD (keycap + action label) instead of a key string and a
        # separate hint line.
        self.assertIn(
            '<span class="move-op"><kbd>Shift+A</kbd><em>打开添加菜单</em></span>'
            '<i>→</i><span class="move-op"><kbd>网格</kbd><em>展开网格</em></span>'
            '<i>→</i><span class="move-op"><kbd>圆环</kbd><em>选圆环</em></span>', html)
        self.assertNotIn('class="move-hints"', html)
        self.assertIn(
            '<span class="move-op"><kbd>0.3</kbd><em>输入 0.3</em></span>'
            '<i>→</i><span class="move-op"><kbd>回车</kbd><em>确认</em></span>', html)
        self.assertNotIn("<kbd>Enter</kbd>", html)
        self.assertIn("&lt;b&gt;压扁&lt;/b&gt;", html)
        self.assertNotIn("<b>压扁</b>", html)

    def test_dynamic_dialog_leaves_step_rows_for_the_data_bundle(self):
        html = presentation.moves_dialog_html([], [], dynamic=True)
        self.assertIn('id="movesDialog"', html)
        self.assertIn('id="movesKicker">按键速查</span>', html)
        self.assertNotIn('class="move-row"', html)
        self.assertNotIn('class="moves-chapter"', html)
        for ident in ("movePractice", "practiceTitle", "practiceRail", "practicePrompt",
                      "practiceFeedback", "practiceHint", "practiceReset", "practiceExit",
                      "practiceManual", "practiceWatch", "practiceNext"):
            self.assertIn(f'id="{ident}"', html, ident)
        for token in ("hydrateLessonUi", "data.steps", "data.chapters", "move-op"):
            self.assertIn(token, (ENGINE / "hydrate.js").read_text(encoding="utf8"), token)

    def test_invalid_step_chapter_fails_loudly(self):
        with self.assertRaises(ValueError):
            presentation.moves_dialog_html(
                [{"chapter": 2, "title": "越界", "keys": "Tab", "hints": []}],
                [{"title": "起形"}],
            )

    def test_viewer_wiring_reuses_control_table_and_preserves_play_state(self):
        page = (ENGINE / "page.py").read_text(encoding="utf8")
        shell = (ENGINE / "viewer_shell.py").read_text(encoding="utf8")
        moves = (ENGINE / "moves.js").read_text(encoding="utf8")
        playback = (ENGINE / "playback.js").read_text(encoding="utf8")
        css = (ENGINE / "viewer.css").read_text(encoding="utf8")

        self.assertIn("viewer_shell.viewer_document", page)
        self.assertIn("presentation.moves_dialog_html(steps, chapters)", shell)
        self.assertIn('id="movesToggle"', shell)
        self.assertIn('_read("moves.js")', shell)
        self.assertIn("typeof syncMoves==='function'", playback)
        self.assertIn("const wasPaused=v.paused", moves)
        self.assertIn("if(!wasPaused)playVideo()", moves)
        self.assertNotIn("v.pause()", moves)
        self.assertIn("movesDialog.close()", moves)
        # Practice listens to real key presses, masks the answer until hint, and keeps
        # mouse/menu-only controls as explicit manual steps instead of faking a key.
        for token in ("function practiceStart", "function drillKey", "document.addEventListener('keydown',drillKey,true)",
                      "mode:'manual'", "mode:'chars'", "function failDrill", "function practiceReset"):
            self.assertIn(token, moves, token)
        for token in (".moves-dialog", ".move-keys kbd", ".move-op", "@media(max-width:600px)",
                      ".move-practice", ".practice-rail", ".moves-dialog.drilling .moves-scroll"):
            self.assertIn(token, css, token)


if __name__ == "__main__":
    unittest.main(verbosity=2)
