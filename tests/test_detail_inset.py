"""Unit checks for the opt-in add_inset validation/drawing kernel and preview plan admission."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "engine"))
import detail_inset  # noqa: E402
import inset_production_preview as ipp  # noqa: E402
import share  # noqa: E402
import theme  # noqa: E402


def _synthetic_meta(length=4, cues=None):
    return {
        "title": "演示课程",
        "chapters": ["第一章"],
        "fps": 30,
        "steps": [{
            "index": 0, "chapter": 0, "length": length, "title": "挤出梗身",
            "op": "EXTRUDE",
            "keys": "E → Z → 0.1 → Enter", "hints": ["挤出", "移动", "确认"],
            "cues": cues or [[0, 0, "E"], [1, 1, "Z"], [2, 2, "确认"]],
        }],
    }


def _valid_plan():
    return {
        "action": "add_inset", "surface": "square", "step": 1, "title": "挤出梗身",
        "placement": {"x": 700.0, "y": 40.0, "size": 264},
        "crop_master": [300.0, 300.0, 55.7],
        "display_magnification": 4.21,
        "hard_collision": False, "out_of_stage": False, "roi_collision": False,
        "hud_collisions": [],
    }


class DetailInsetTests(unittest.TestCase):
    def setUp(self):
        share.set_theme(theme.load("studio"))

    def test_apply_inset_pastes_crop_and_preserves_original(self):
        canvas = Image.new("RGB", (1080, 1080), (10, 20, 30))
        source = Image.new("RGB", (960, 810), (5, 6, 7))
        for x in range(300, 356):
            for y in range(300, 356):
                source.putpixel((x, y), (180, 90, 40))
        style = {"font": share.font, "ink": share.INK, "paper": share.PAPER, "aqua": share.AQUA}
        out = detail_inset.apply_inset(
            canvas, source, [300.0, 300.0, 55.7],
            {"x": 40.0, "y": 40.0, "size": 264}, 4.21, style)
        self.assertEqual(canvas.getpixel((50, 50)), (10, 20, 30))
        self.assertEqual(out.getpixel((40 + 132, 40 + 132)), (180, 90, 40))
        self.assertNotEqual(out.getpixel((40, 40 + 132)), (10, 20, 30))

    def test_stage_from_master_is_square_1080x880(self):
        master = Image.new("RGB", (960, 810), (30, 40, 50))
        stage = detail_inset.stage_from_master(master)
        self.assertEqual(stage.size, (1080, 880))
        with self.assertRaises(detail_inset.DetailInsetError):
            detail_inset.stage_from_master(master, "vertical")

    def test_validate_accepts_valid_add_plan_and_normalizes(self):
        meta = _synthetic_meta()
        out = detail_inset.validate_add_inset_plan(meta, _valid_plan(), 1,
                                                   share._measure, share._pixel_size)
        self.assertEqual(out["action"], "add_inset")
        self.assertEqual(out["placement"], {"x": 700.0, "y": 40.0, "size": 264})
        self.assertEqual(out["crop_master"], [300.0, 300.0, 55.7])

    def test_validate_rejects_replacement_and_collision_flags(self):
        meta = _synthetic_meta()
        for action in ("replace_builtin_detail", "replacement_1ring", "ring_context"):
            bad = dict(_valid_plan(), action=action)
            with self.assertRaisesRegex(detail_inset.DetailInsetError, "not promoted"):
                detail_inset.validate_add_inset_plan(meta, bad, 1, share._measure, share._pixel_size)
        for flag in ("hard_collision", "out_of_stage", "roi_collision"):
            bad = dict(_valid_plan(), **{flag: True})
            with self.assertRaisesRegex(detail_inset.DetailInsetError, "already reports"):
                detail_inset.validate_add_inset_plan(meta, bad, 1, share._measure, share._pixel_size)
        bad = dict(_valid_plan(), hud_collisions=["title_row"])
        with self.assertRaisesRegex(detail_inset.DetailInsetError, "already reports"):
            detail_inset.validate_add_inset_plan(meta, bad, 1, share._measure, share._pixel_size)


    def test_validate_rejects_baked_op_hud_overlap(self):
        meta = _synthetic_meta()
        bad = dict(_valid_plan(), placement={"x": 40.0, "y": 40.0, "size": 264})
        with self.assertRaisesRegex(detail_inset.DetailInsetError, "baked op_hud"):
            detail_inset.validate_add_inset_plan(meta, bad, 1, share._measure, share._pixel_size)
        # Without the terminal Enter, op_hud_layout hides the card and the same rect is allowed.
        quiet = _synthetic_meta()
        quiet["steps"][0]["keys"] = "E → Z → 0.1"
        out = detail_inset.validate_add_inset_plan(
            quiet, bad, 1, share._measure, share._pixel_size)
        self.assertEqual(out["placement"], {"x": 40.0, "y": 40.0, "size": 264})

    def test_validate_rejects_bounds_crop_ratio_and_surface(self):
        meta = _synthetic_meta()
        for placement in ({"x": -1, "y": 40, "size": 264},
                          {"x": 40, "y": 700, "size": 264},
                          {"x": 40, "y": 40, "size": 20}):
            bad = dict(_valid_plan(), placement=placement)
            with self.assertRaises(detail_inset.DetailInsetError):
                detail_inset.validate_add_inset_plan(meta, bad, 1, share._measure, share._pixel_size)
        bad = dict(_valid_plan(), crop_master=[930.0, 300.0, 55.7])
        with self.assertRaisesRegex(detail_inset.DetailInsetError, "master frame"):
            detail_inset.validate_add_inset_plan(meta, bad, 1, share._measure, share._pixel_size)
        bad = dict(_valid_plan(), display_magnification=2.0)
        with self.assertRaisesRegex(detail_inset.DetailInsetError, "disagrees"):
            detail_inset.validate_add_inset_plan(meta, bad, 1, share._measure, share._pixel_size)
        bad = dict(_valid_plan(), surface="vertical")
        with self.assertRaisesRegex(detail_inset.DetailInsetError, "square surface"):
            detail_inset.validate_add_inset_plan(meta, bad, 1, share._measure, share._pixel_size)
        bad = dict(_valid_plan(), step=9)
        with self.assertRaises(detail_inset.DetailInsetError):
            detail_inset.validate_add_inset_plan(meta, bad, 1, share._measure, share._pixel_size)

    def test_share_preview_rejects_replacement_before_ffmpeg(self):
        meta = _synthetic_meta()
        step = meta["steps"][0]
        bad = dict(_valid_plan(), action="replacement_1ring")
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(detail_inset.DetailInsetError):
                share.encode_square_inset_preview(
                    Path(tmp) / "missing-video.mp4", (step, 0.0, 4 / 30), Path(tmp) / "out.mp4",
                    1, meta, bad)

    def test_plan_from_shadow_report_admits_goblet_add_and_rejects_tshirt_replace(self):
        goblet = json.loads((ROOT / "docs" / "media" / "evidence" / "semantic-inset-goblet.json").read_text())
        plan = ipp.plan_from_shadow_report(goblet, 12, "goblet")
        self.assertEqual(plan["action"], "add_inset")
        self.assertEqual(plan["step"], 12)
        self.assertEqual(plan["surface"], "square")
        self.assertFalse(plan["hard_collision"])
        self.assertIn("placement", plan)
        for step in (14, 16, 18):
            self.assertEqual(ipp.plan_from_shadow_report(goblet, step, "goblet")["action"], "add_inset")
        tshirt = json.loads((ROOT / "docs" / "media" / "evidence" / "semantic-inset-tshirt-d.json").read_text())
        with self.assertRaisesRegex(detail_inset.DetailInsetError, "only add_inset"):
            ipp.plan_from_shadow_report(tshirt, 29, "tshirt-d")


if __name__ == "__main__":
    unittest.main()