# test-suite: unit order=82
"""Unit checks for the opt-in add_inset validation/drawing kernel and preview plan admission."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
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



def _stream_md5(path, stream):
    return subprocess.check_output(
        ["ffmpeg", "-v", "error", "-i", str(path), "-map", stream, "-f", "md5", "-"],
        text=True).strip()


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

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is required for square batch encoding")
    def test_square_batch_inset_only_touches_target_step_and_rejects_bad_plans(self):
        meta = _synthetic_meta(length=4)
        step2 = dict(meta["steps"][0])
        step2.update(index=1, title="挤出上段")
        meta["steps"].append(step2)
        args = ["ffmpeg", "-v", "error", "-y",
                "-f", "lavfi", "-i", "testsrc2=size=1440x810:rate=30:duration=0.3",
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=0.3",
                "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-shortest"]
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            video = tmp / "lesson.mp4"
            subprocess.run(args + [str(video)], check=True)
            total = len(meta["steps"])
            steps = meta["steps"]
            fps = meta["fps"]
            plans = [(st, st["index"] * st["length"] / fps, st["length"] / fps) for st in steps]
            plain_paths = [tmp / f"plain-{i + 1}.mp4" for i in range(2)]
            plain_counts, plain_merged = share.encode_square_with_merged(
                video, plans, total, meta, plain_paths, tmp / "plain-full.mp4")
            self.assertEqual(plain_counts, [4, 4])
            self.assertEqual(plain_merged, 8)

            plan = dict(_valid_plan(), step=2, title="挤出上段")
            px, py, size = 700, 40, 264
            outside = np.ones((1080, 1080), dtype=bool)
            outside[py:py + size, px:px + size] = False
            seen = {"frames": 0, "outside": 0, "changed": 0}

            def on_frame(step_no, local, master_crop, stage, plain_frame, frame):
                self.assertEqual(step_no, 2)
                self.assertEqual(master_crop.size, (56, 56))
                pa = np.asarray(plain_frame)
                fa = np.asarray(frame)
                seen["frames"] += 1
                if np.array_equal(pa[outside], fa[outside]):
                    seen["outside"] += 1
                if not np.array_equal(pa[py:py + size, px:px + size], fa[py:py + size, px:px + size]):
                    seen["changed"] += 1

            inset_paths = [tmp / f"inset-{i + 1}.mp4" for i in range(2)]
            counts, merged, stats = share.encode_square_with_merged_inset(
                video, plans, total, meta, inset_paths, tmp / "inset-full.mp4", [plan],
                on_frame=on_frame)
            self.assertEqual(counts, [4, 4])
            self.assertEqual(merged, 8)
            self.assertEqual(stats["triggered_steps"], [2])
            self.assertEqual(stats["target_frames"], 4)
            self.assertEqual(len(stats["overlay_ms"]), 4)
            self.assertEqual(len(stats["master_read_ms"]), 4)
            self.assertEqual(seen, {"frames": 4, "outside": 4, "changed": 4})
            # Non-target step is untouched: identical decoded video and audio streams.
            for stream in ("0:v:0", "0:a:0?"):
                self.assertEqual(_stream_md5(plain_paths[0], stream),
                                 _stream_md5(inset_paths[0], stream), stream)
            # Target step changes video, keeps the same audio slice.
            self.assertNotEqual(_stream_md5(plain_paths[1], "0:v:0"),
                                _stream_md5(inset_paths[1], "0:v:0"))
            self.assertEqual(_stream_md5(plain_paths[1], "0:a:0?"),
                             _stream_md5(inset_paths[1], "0:a:0?"))

            bad = dict(plan, action="replacement_1ring")
            with self.assertRaisesRegex(detail_inset.DetailInsetError, "not promoted"):
                share.encode_square_with_merged_inset(
                    tmp / "missing-video.mp4", plans, total, meta,
                    inset_paths, tmp / "bad.mp4", [bad])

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