# test-suite: unit order=81
"""Unit checks for the read-only round-6 continuous clip A/B tool."""
import sys
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "engine"))
import render_plan  # noqa: E402
import semantic_inset_clip_ab as clip  # noqa: E402
import semantic_inset_counterfactual as cf  # noqa: E402
import semantic_inset_shadow as si  # noqa: E402
import share  # noqa: E402
import theme  # noqa: E402


class SemanticInsetClipABTests(unittest.TestCase):
    def test_timeline_spec_is_contiguous_pre_full_active_post(self):
        meta = {"steps": [
            {"start": 0, "length": 10, "title": "before"},
            {"start": 10, "length": 20, "title": "target"},
            {"start": 30, "length": 15, "title": "after"},
        ]}
        spec = clip.timeline_spec(meta, 2, pad_frames=3)
        self.assertEqual([r["global"] for r in spec], list(range(7, 33)))
        self.assertEqual(clip._phase_counts(spec), {"pre": 3, "active": 20, "post": 3})
        self.assertEqual(spec[0]["phase"], "pre")
        self.assertEqual((spec[0]["step_index"], spec[0]["local"]), (0, 7))
        self.assertEqual((spec[3]["phase"], spec[3]["step_index"], spec[3]["local"]), ("active", 1, 0))
        self.assertEqual((spec[22]["phase"], spec[22]["local"]), ("active", 19))
        self.assertEqual((spec[23]["phase"], spec[23]["step_index"], spec[23]["local"]), ("post", 2, 0))
        self.assertEqual(spec[-1]["local"], 2)

    def test_timeline_spec_rejects_missing_neighbour(self):
        meta = {"steps": [{"start": 0, "length": 10, "title": "only"}]}
        with self.assertRaises(ValueError):
            clip.timeline_spec(meta, 1, pad_frames=2)

    def test_step_snapshot_indices_detects_dynamic_step_and_static_selection(self):
        ir = {"track": [[100, 0, 5, None, []], [110, 0, 5, None, []], [120, 0, 6, None, []]]}
        self.assertEqual(clip.step_snapshot_indices(ir, 100, 20), [5])
        self.assertEqual(clip.step_snapshot_indices(ir, 100, 21), [5, 6])

    def test_combined_frame_size_and_left_right_layout(self):
        share.set_theme(theme.load("studio"))
        a = Image.new("RGB", (clip.CLIP_W, clip.CLIP_H), (180, 20, 30))
        b = Image.new("RGB", (clip.CLIP_W, clip.CLIP_H), (20, 160, 40))
        out = clip.combined_frame(a, b, "A label", "B label", "active")
        self.assertEqual(out.size, (clip.CLIP_W * 2 + clip.COMBINED_GAP,
                                    clip.CLIP_H + clip.COMBINED_HEADER_H))
        self.assertEqual(out.getpixel((10, clip.COMBINED_HEADER_H + 10)), (180, 20, 30))
        self.assertEqual(out.getpixel((clip.CLIP_W + clip.COMBINED_GAP + 10,
                                       clip.COMBINED_HEADER_H + 10)), (20, 160, 40))

    def test_orange_bbox_ignores_excluded_chrome_and_checks_crop(self):
        img = Image.new("RGB", (960, 810), (20, 20, 20))
        for x in range(100, 121):
            for y in range(120, 131):
                img.putpixel((x, y), (255, 164, 68))
        bbox = clip.orange_highlight_bbox(img)
        self.assertEqual(bbox, [100, 120, 121, 131])
        self.assertTrue(clip._bbox_inside(bbox, (90.0, 110.0, 50.0)))
        self.assertFalse(clip._bbox_inside(bbox, (100.0, 120.0, 10.0)))
        self.assertIsNone(clip.orange_highlight_bbox(img, [(100, 120, 25, 15)]))

    def test_detail_resolution_distinguishes_display_mag_and_upscale(self):
        out = clip.detail_resolution_metrics({
            "window_kind": "square", "panel_px_square": 264,
            "crop_side_master": 48.0, "display_magnification_square": 4.889,
        })
        self.assertEqual(out["panel_to_master_crop_upscale"], 5.5)
        self.assertTrue(out["native_detail_limited_to_master_pixels"])
        whole = clip.detail_resolution_metrics({
            "window_kind": "whole", "panel_px_square": None,
            "crop_side_master": None, "display_magnification_square": 1.0,
        })
        self.assertIsNone(whole["panel_to_master_crop_upscale"])
        self.assertFalse(whole["native_detail_limited_to_master_pixels"])

    def test_cases_stay_within_round5_representatives_and_actions(self):
        by_course = {c["course"]: c for c in cf.CASES}
        self.assertEqual(len(clip.CASES), 3)
        for row in clip.CASES:
            self.assertIn(row["course"], by_course)
            self.assertEqual(row["step"], by_course[row["course"]]["step"])
            self.assertEqual(row["expected_action"], by_course[row["course"]]["expected_action"])
            self.assertNotEqual(row["a"], row["b"])

    def test_operator_card_zone_matches_render_plan_contract(self):
        expected = tuple(float(v) for v in render_plan.master_shell_plan().region("op_hud").rect)
        self.assertEqual(si.OP_HUD_ZONE_MASTER, expected)
        self.assertEqual(si._op_hud_zones({"keys": "E → Z → 0.1 → Enter", "hints": ["挤出"]}),
                         (expected,))
        self.assertEqual(si._op_hud_zones({"keys": "1 → 单击顶点", "hints": ["顶点选择"]}), ())


if __name__ == "__main__":
    unittest.main()