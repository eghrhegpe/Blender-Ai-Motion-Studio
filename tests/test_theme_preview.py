# test-suite: unit order=70
"""Offline custom-theme preview tool: real share frames, tokens and determinism."""
import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "tools"))
import theme  # noqa: E402
import theme_preview  # noqa: E402

NOTO_REGULAR = Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")
NOTO_BOLD = Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc")


@unittest.skipUnless(NOTO_REGULAR.is_file() and NOTO_BOLD.is_file(), "pinned Noto CJK fonts are not available")
class ThemePreviewTests(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {
            "MOTION_STUDIO_FONT": str(NOTO_REGULAR),
            "MOTION_STUDIO_FONT_BOLD": str(NOTO_BOLD),
            "MOTION_STUDIO_FONT_INDEX": "0",
        })
        self.env.start()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.env.stop)
        self.addCleanup(lambda: theme.load.cache_clear() if hasattr(theme.load, "cache_clear") else None)

    def test_preset_preview_writes_all_three_real_share_frames_and_html(self):
        out = Path(self.tmp.name) / "studio"
        result = theme_preview.build_preview("studio", out)
        self.assertEqual((result["theme"], result["label"]), ("studio", "Studio"))
        for name in result["files"]:
            self.assertTrue((out / name).is_file(), name)
        with Image.open(out / "compact.png") as im:
            self.assertEqual((im.format, im.size), ("PNG", (480, 537)))
        with Image.open(out / "square.png") as im:
            self.assertEqual((im.format, im.size), ("PNG", (1080, 1080)))
        with Image.open(out / "vertical.png") as im:
            self.assertEqual((im.format, im.size), ("PNG", (1080, 1920)))
        with Image.open(out / "contact-sheet.png") as im:
            self.assertEqual(im.size, (1640, 760))
        html = (out / "preview.html").read_text(encoding="utf8")
        for fragment in (
            "Studio", 'id <code>studio</code>', "布局由 RenderPlan 固定",
            "紧凑分享", "480×537", "方形分享", "1080×1080", "竖屏分享", "1080×1920",
            "compact.png", "square.png", "vertical.png",
            "#79e3d1", "#ffb460", "typography", "theme.json",
        ):
            self.assertIn(fragment, html)
        self.assertNotIn("<script", html.lower())
        doc = json.loads((out / "theme.json").read_text(encoding="utf8"))
        self.assertEqual(doc["schema"], 1)
        self.assertEqual(doc["colors"]["primary"], "#79e3d1")

    def test_custom_partial_theme_inherits_base_and_changes_frames_without_layout(self):
        custom = {
            "schema": 1, "id": "warm-class", "label": "暖色课堂", "base": "classroom",
            "description": "自定义主题测试：覆盖背景与主色，其余继承 classroom。",
            "colors": {"background": "#fff8e1", "primary": "#aa3311"},
        }
        path = Path(self.tmp.name) / "warm-class.json"
        path.write_text(json.dumps(custom, ensure_ascii=False), encoding="utf8")
        out_a = Path(self.tmp.name) / "out-a"
        out_b = Path(self.tmp.name) / "out-b"
        first = theme_preview.build_preview(str(path), out_a)
        second = theme_preview.build_preview(str(path), out_b)
        self.assertEqual((first["theme"], first["label"]), ("warm-class", "暖色课堂"))
        doc = json.loads((out_a / "theme.json").read_text(encoding="utf8"))
        self.assertEqual(doc["base"], "classroom")
        self.assertEqual(doc["colors"]["background"], "#fff8e1")
        self.assertEqual(doc["colors"]["primary"], "#aa3311")
        # Inherited fields come from the base preset.
        base = theme.load("classroom")
        self.assertEqual(doc["colors"]["accent"], base["colors"]["accent"])
        self.assertEqual(doc["shape"], base["shape"])
        self.assertEqual(doc["typography"], base["typography"])
        # Layout dimensions stay fixed while pixels reflect the custom token override.
        with Image.open(out_a / "square.png") as sq:
            self.assertEqual(sq.size, (1080, 1080))
            self.assertEqual(sq.convert("RGB").getpixel((2, 900)), (255, 248, 225))
        for name in ("preview.html", "contact-sheet.png", "theme.json"):
            a = hashlib.sha256((out_a / name).read_bytes()).hexdigest()
            b = hashlib.sha256((out_b / name).read_bytes()).hexdigest()
            self.assertEqual(a, b, f"{name} should be deterministic")
        html = (out_a / "preview.html").read_text(encoding="utf8")
        self.assertIn("暖色课堂", html)
        self.assertIn("#aa3311", html)
        self.assertIn("base <code>classroom</code>", html)
        classroom_out = Path(self.tmp.name) / "classroom"
        theme_preview.build_preview("classroom", classroom_out)
        custom_hash = hashlib.sha256((out_a / "contact-sheet.png").read_bytes()).hexdigest()
        classroom_hash = hashlib.sha256((classroom_out / "contact-sheet.png").read_bytes()).hexdigest()
        self.assertNotEqual(custom_hash, classroom_hash)

    def test_invalid_custom_theme_is_rejected_and_cli_returns_zero(self):
        bad = Path(self.tmp.name) / "bad.json"
        bad.write_text(json.dumps({"schema": 1, "id": "bad", "colors": {"primary": "red"}}), encoding="utf8")
        with self.assertRaises(theme.ThemeError):
            theme_preview.build_preview(str(bad), Path(self.tmp.name) / "bad-out")
        out = Path(self.tmp.name) / "cli"
        with mock.patch("builtins.print") as printed:
            self.assertEqual(theme_preview.main(["minimal", "--out", str(out)]), 0)
        self.assertIn("theme preview OK: minimal", printed.call_args_list[0].args[0])


if __name__ == "__main__":
    unittest.main()
