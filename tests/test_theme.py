# test-suite: unit order=69
"""Presentation System V1: theme schema, font roles, CSS tokens and studio golden frames."""
from pathlib import Path
from unittest import mock
import hashlib
import json
import os
import sys
import tempfile
import unittest

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
import share
import theme
import typeface


def synthetic_stage():
    stage = Image.new("RGB", (960, 810), "#1b2b33")
    px = stage.load()
    for y in range(810):
        for x in range(960):
            px[x, y] = ((x * 255) // 960, (y * 255) // 810, 80)
    return stage


def sample_meta():
    return dict(title="方块", chapters=["形状", "细节"], fps=30)


def sample_step():
    return dict(index=0, chapter=0, title="添加方块并压薄", op="S", keys="S → Z → 0.3 → Enter",
                hints=["沿 Z 轴缩放", "输入厚度", "确认缩放"], start=0, length=60,
                cues=[[0, 0, "沿 Z 轴缩放"], [10, 1, "输入 0.3"], [20, 2, "确认缩放"]])


def rgb(hex_color):
    return tuple(int(hex_color[i:i + 2], 16) for i in (1, 3, 5))


class PresetTests(unittest.TestCase):
    def test_three_presets_validate_and_have_distinct_teaching_roles(self):
        themes = {name: theme.load(name) for name in theme.PRESETS}
        self.assertEqual(set(themes), {"studio", "classroom", "minimal"})
        studio, classroom, minimal = themes["studio"], themes["classroom"], themes["minimal"]
        self.assertEqual(studio["colors"]["background"], "#0c1419")
        self.assertEqual(studio["colors"]["primary"], "#79e3d1")
        self.assertEqual(studio["shape"]["key_radius"], 12)
        # classroom is a light theme with dark text; minimal lowers panel contrast and key radius
        self.assertGreater(sum(rgb(classroom["colors"]["background"])), 600)
        self.assertLess(sum(rgb(classroom["colors"]["text"])), 250)
        self.assertEqual(minimal["shape"]["key_radius"], 8)
        self.assertNotEqual(studio["colors"], classroom["colors"])
        self.assertNotEqual(studio["colors"], minimal["colors"])
        for doc in themes.values():
            self.assertEqual(theme.validate(doc)["id"], doc["id"])

    def test_fingerprint_is_stable_and_sensitive_to_tokens(self):
        studio = theme.load("studio")
        self.assertEqual(theme.fingerprint(studio), theme.fingerprint(theme.load("studio")))
        changed = json.loads(json.dumps(studio))
        changed["colors"]["primary"] = "#ffffff"
        self.assertNotEqual(theme.fingerprint(studio), theme.fingerprint(changed))

    def test_css_vars_are_derived_from_theme_tokens(self):
        doc = theme.load("classroom")
        css = theme.css_vars(doc)
        self.assertEqual(css["--bg"], doc["colors"]["background"])
        self.assertEqual(css["--primary"], doc["colors"]["primary"])
        self.assertEqual(css["--key-radius"], "12px")
        text = theme.css_text(doc)
        self.assertTrue(text.startswith(":root{") and "--bg:#f6f2e8" in text)
        minimal = theme.css_vars(theme.load("minimal"))
        self.assertEqual(minimal["--key-radius"], "8px")


class SchemaTests(unittest.TestCase):
    def assert_bad(self, doc, fragment):
        with self.assertRaises(theme.ThemeError) as caught:
            theme.validate(doc)
        self.assertIn(fragment, str(caught.exception))

    def test_rejects_unknown_fields_bad_schema_and_bad_values(self):
        base = theme.load("studio")
        self.assert_bad({**base, "scripts": []}, "Unknown theme field")
        bad_schema = dict(base, schema=2)
        self.assert_bad(bad_schema, "schema must be 1")
        bad_color = json.loads(json.dumps(base))
        bad_color["colors"]["primary"] = "teal"
        self.assert_bad(bad_color, "#rrggbb")
        unknown_color = json.loads(json.dumps(base))
        unknown_color["colors"]["glow"] = "#ffffff"
        self.assert_bad(unknown_color, "Unknown theme field(s) in colors")
        missing_color = json.loads(json.dumps(base))
        del missing_color["colors"]["primary"]
        self.assert_bad(missing_color, "colors missing")
        out_of_range = json.loads(json.dumps(base))
        out_of_range["typography"]["scale"] = 3
        self.assert_bad(out_of_range, "typography.scale")
        bad_shape = json.loads(json.dumps(base))
        bad_shape["shape"]["radius"] = 2.5
        self.assert_bad(bad_shape, "shape.radius must be an integer")
        bad_font = json.loads(json.dumps(base))
        bad_font["fonts"]["body"] = "comic-sans"
        self.assert_bad(bad_font, "Unknown font role")

    def test_partial_custom_theme_inherits_base_and_resolves_relative_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            # Use the platform Noto font through a relative symlink when available.
            noto = Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")
            if not noto.is_file():
                self.skipTest("pinned Noto CJK font is not available on this machine")
            (folder / "fonts").mkdir()
            link = folder / "fonts/Noto.ttc"
            link.symlink_to(noto)
            doc = {
                "schema": 1, "id": "teacher-light", "label": "Teacher Light",
                "base": "studio",
                "colors": {"primary": "#005f73", "background": "#faf7ef"},
                "fonts": {"body": {"path": "fonts/Noto.ttc", "index": 0}},
                "typography": {"scale": 1.1},
            }
            path = folder / "teacher.json"
            path.write_text(json.dumps(doc), encoding="utf8")
            loaded = theme.load(str(path))
            self.assertEqual(loaded["id"], "teacher-light")
            self.assertEqual(loaded["colors"]["primary"], "#005f73")
            self.assertEqual(loaded["colors"]["panel"], theme.load("studio")["colors"]["panel"])
            self.assertEqual(loaded["fonts"]["body"]["path"], str(link.resolve()))
            self.assertEqual(loaded["typography"]["scale"], 1.1)
            self.assertEqual(theme.font(loaded, 20, False).size, 22)

    def test_rejects_missing_font_bad_checksum_and_bad_index(self):
        # A missing path fails during theme validation regardless of fallback.
        doc = {"schema": 1, "id": "broken", "fonts": {"body": {"path": "/no/such/font.ttf"}}}
        self.assert_bad(doc, "does not exist")
        noto = Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")
        if not noto.is_file():
            self.skipTest("pinned Noto CJK font is not available on this machine")
        bad_hash = {"schema": 1, "id": "broken", "fonts": {"body": {"path": str(noto), "sha256": "0" * 64}}}
        self.assert_bad(bad_hash, "sha256 mismatch")
        bad_index = {"schema": 1, "id": "broken", "fonts": {"body": {"path": str(noto), "index": 99}}}
        self.assert_bad(bad_index, "Font index")

    def test_non_cjk_font_fails_strictly_or_falls_back_to_platform(self):
        dejavu = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
        if not dejavu.is_file():
            self.skipTest("DejaVu font is not available on this machine")
        strict = theme.validate({
            "schema": 1, "id": "latin-only",
            "fonts": {"body": {"path": str(dejavu), "index": 0}},
        })
        with self.assertRaises(typeface.FontSpecError) as caught:
            theme.font(strict, 20, False)
        self.assertIn("no glyph", str(caught.exception))
        fallback = theme.validate({
            "schema": 1, "id": "latin-fallback",
            "fonts": {"body": {"path": str(dejavu), "index": 0, "fallback": "platform"}},
        })
        self.assertEqual(theme.font(fallback, 20, False).size, 20)

    def test_precedence_and_meta_roundtrip(self):
        studio = theme.load("studio")
        self.assertEqual(theme.active(course="classroom", env={})["id"], "classroom")
        self.assertEqual(theme.active(spec="minimal", course="classroom", env={"MOTION_STUDIO_THEME": "studio"})["id"], "minimal")
        self.assertEqual(theme.active(env={"MOTION_STUDIO_THEME": "minimal"})["id"], "minimal")
        self.assertEqual(theme.from_meta(studio)["id"], "studio")
        self.assertEqual(theme.from_meta(None)["id"], "studio")


NOTO_REGULAR = Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc")
NOTO_BOLD = Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc")


@unittest.skipUnless(NOTO_REGULAR.is_file() and NOTO_BOLD.is_file(), "pinned Noto CJK fonts are not available")
class ShareGoldenTests(unittest.TestCase):
    """Pinned-font pixel hashes captured from the pre-theme implementation."""

    def setUp(self):
        self.env = mock.patch.dict(os.environ, {
            "MOTION_STUDIO_FONT": str(NOTO_REGULAR),
            "MOTION_STUDIO_FONT_BOLD": str(NOTO_BOLD),
            "MOTION_STUDIO_FONT_INDEX": "0",
        })
        self.env.start()
        typeface.font.cache_clear()
        typeface._auto_index.cache_clear()
        share.set_theme(theme.load("studio"))

    def tearDown(self):
        self.env.stop()
        typeface.font.cache_clear()
        typeface._auto_index.cache_clear()
        share.set_theme(theme.load("studio"))

    def test_studio_share_frames_are_pixel_identical_to_baseline(self):
        stage = synthetic_stage()
        meta, step = sample_meta(), sample_step()
        geo = share.compact_geometry(share.GIF_WIDTH)
        compact = share.compact_frame(stage, step, 15, 3, meta, geo)
        vertical = share.vertical_frame(stage, step, 15, 3, meta)
        self.assertEqual(compact.size, (960, 537))
        self.assertEqual(vertical.size, (1080, 1920))
        self.assertEqual(hashlib.sha256(compact.tobytes()).hexdigest(),
                         "62e4c6266b65219bb2f309eedcdf755894d367367d87bf15678ccfe0f551884c")
        self.assertEqual(hashlib.sha256(vertical.tobytes()).hexdigest(),
                         "d64dda5104390d48648f70409cb9394600fb93412af5850785cb111a70251dbc")

    def test_classroom_and_minimal_use_theme_tokens_in_share_frames(self):
        stage = synthetic_stage()
        meta, step = sample_meta(), sample_step()
        geo = share.compact_geometry(share.GIF_WIDTH)
        baseline = hashlib.sha256(share.compact_frame(stage, step, 15, 3, meta, geo).tobytes()).hexdigest()
        compact_stage = stage.resize((share.GIF_WIDTH, geo["stage_h"]))
        vertical_stage = stage.resize((share.VERT_W, round(810 * share.VERT_W / 960)))
        square_stage = stage.resize((share.SQUARE_W, share.SQUARE_STAGE_H))
        square_baseline = hashlib.sha256(share.square_frame(square_stage, step, 15, 3, meta).tobytes()).hexdigest()
        for name in ("classroom", "minimal"):
            doc = theme.load(name)
            share.set_theme(doc)
            compact = share.compact_frame(compact_stage, step, 15, 3, meta, geo)
            vertical = share.vertical_frame(vertical_stage, step, 15, 3, meta)
            square = share.square_frame(square_stage, step, 15, 3, meta)
            self.assertNotEqual(hashlib.sha256(compact.tobytes()).hexdigest(), baseline, name)
            self.assertNotEqual(hashlib.sha256(square.tobytes()).hexdigest(), square_baseline, name)
            self.assertEqual(compact.getpixel((compact.width // 2, compact.height - 2)), rgb(doc["colors"]["panel"]))
            self.assertEqual(vertical.getpixel((2, 2)), rgb(doc["colors"]["background"]))
            self.assertEqual(square.getpixel((2, 900)), rgb(doc["colors"]["background"]))


if __name__ == "__main__":
    unittest.main()
