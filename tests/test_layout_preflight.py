# test-suite: unit order=76
"""Pre-render layout preflight: every step is validated before Blender or ffmpeg starts."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
import errors  # noqa: E402
import layout_preflight  # noqa: E402
import render_plan  # noqa: E402
import share  # noqa: E402


def _measure(text, size, bold=True):
    return len(str(text)) * size * 0.6


def _step(index=0, **kwargs):
    base = dict(index=index, chapter=0, title="拉长方块", op="S",
                keys="S → X → 1.4 → Enter", hints=["缩放", "沿 X 轴", "目标比例", "确认"],
                start=100, length=60,
                cues=[[6, 0, "缩放"], [20, 1, "沿 X 轴"], [40, 2, "目标比例"], [55, 3, "确认"]])
    base.update(kwargs)
    return base


def _meta(*steps):
    return {"title": "方块", "chapters": ["形状"], "fps": 30, "steps": list(steps)}


def _course(tmp, title="方块", steps=None):
    root = Path(tmp)
    src = root / "courses" / "cube" / "cube.json"
    src.parent.mkdir(parents=True, exist_ok=True)
    doc = {"title": title, "chapters": [{"title": "形状", "steps": steps or [
        {"cmd": "ADD", "title": "添加方块"},
        {"cmd": "S Z 0.3", "title": "压薄方块"},
    ]}]}
    src.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return src


class PreflightUnitTests(unittest.TestCase):
    def test_preflight_accepts_fitting_steps_and_reports_summary(self):
        meta = _meta(_step(0), _step(1, title="压薄方块", keys="S → Z → 0.3 → Enter",
                                hints=["缩放", "沿 Z 轴", "厚度", "确认"]))
        summary = layout_preflight.preflight(meta, "all", measure=_measure, pixel_size=lambda s, bold=True: s)
        self.assertEqual(summary["steps"], 2)
        self.assertEqual(summary["surfaces"], ["compact", "vertical", "square"])
        self.assertGreaterEqual(summary["state_samples"], 10)

    def test_preflight_reports_step_and_surface_for_shape_overflow(self):
        # 10 caps fit vertical (wrap) and square (one 984px row) but overflow the 480px compact strip.
        keys = ["A"] * 10 + ["Enter"]
        bad = _step(1, title="按键太多", keys=" → ".join(keys), hints=["提示"] * len(keys),
                    cues=[[6, 0, "提示"]])
        meta = _meta(_step(0), bad)
        with self.assertRaises(render_plan.LayoutError) as caught:
            layout_preflight.preflight(meta, "gif", measure=_measure, pixel_size=lambda s, bold=True: s)
        msg = str(caught.exception)
        self.assertIn("step 02", msg)
        self.assertIn("local=0", msg)
        self.assertIn("key_row", msg)
        # The same course still passes vertical-only and square-only preflight.
        summary = layout_preflight.preflight(meta, "vertical", measure=_measure,
                                             pixel_size=lambda s, bold=True: s)
        self.assertEqual(summary["surfaces"], ["vertical"])
        summary = layout_preflight.preflight(meta, "square", measure=_measure,
                                             pixel_size=lambda s, bold=True: s)
        self.assertEqual(summary["surfaces"], ["square"])

    def test_preflight_catches_square_title_and_hint_overflow(self):
        meta = _meta(_step(0, title="超长标题" * 40))
        with self.assertRaises(render_plan.LayoutError) as caught:
            layout_preflight.preflight(meta, "square", measure=_measure, pixel_size=lambda s, bold=True: s)
        self.assertIn("title_row", str(caught.exception))
        meta = _meta(_step(0, hints=["超长提示" * 80, "b", "c", "d"], cues=[[6, 0, "x"]]))
        with self.assertRaises(render_plan.LayoutError) as caught:
            layout_preflight.preflight(meta, "square", measure=_measure, pixel_size=lambda s, bold=True: s)
        self.assertIn("hint_row", str(caught.exception))

    def test_preflight_catches_vertical_footer_collision(self):
        keys = ["A"] * 36 + ["Enter"]
        meta = _meta(_step(0, keys=" → ".join(keys), hints=["提示"] * len(keys), cues=[[6, 0, "提示"]]))
        with self.assertRaises(render_plan.LayoutError) as caught:
            layout_preflight.preflight(meta, "vertical", measure=_measure, pixel_size=lambda s, bold=True: s)
        self.assertIn("collides with footer", str(caught.exception))


class PreflightCliTests(unittest.TestCase):
    def test_compile_meta_matches_course_and_cli_reports_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = _course(tmp)
            meta = layout_preflight.compile_meta(src)
            self.assertEqual([s["title"] for s in meta["steps"]], ["添加方块", "压薄方块"])
            self.assertEqual(meta["title"], "方块")
            self.assertTrue(all(s["length"] > 0 and s["keys"] and s["cues"] for s in meta["steps"]))
            proc = subprocess.run([sys.executable, str(ROOT / "engine/layout_preflight.py"), str(src),
                                   "--only", "all"], capture_output=True, text=True, timeout=60)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("layout preflight OK: 方块", proc.stdout)
            self.assertIn("surfaces: compact, vertical, square", proc.stdout)

    def test_cli_fails_fast_with_first_failing_step(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = _course(tmp, title="方块", steps=[
                {"cmd": "ADD", "title": "添加方块"},
                {"cmd": "S Z 0.3", "title": "超长标题" * 40},
            ])
            proc = subprocess.run([sys.executable, str(ROOT / "engine/layout_preflight.py"), str(src),
                                   "--only", "square"], capture_output=True, text=True, timeout=60)
            self.assertEqual(proc.returncode, 1)
            self.assertIn("LayoutError:", proc.stderr)
            self.assertIn("step 02", proc.stderr)

    def test_errors_classify_preflight_failure_as_layout_error(self):
        code, hint = errors.classify_failure("layout-preflight", "LayoutError: step 02 ...")
        self.assertEqual(code, "E_LAYOUT")
        self.assertIn("layout_preflight.py", hint)


class PreflightRuntimeOrderTests(unittest.TestCase):
    def test_share_rejects_bad_layout_before_creating_share_or_starting_ffmpeg(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "cube.json"
            source.write_text("{}", encoding="utf-8")
            out = root / "output" / "cube"
            out.mkdir(parents=True)
            (out / "lesson.mp4").write_bytes(b"not-a-real-video")
            meta = _meta(_step(0, keys=" → ".join(["A"] * 40 + ["Enter"]),
                               hints=["提示"] * 41, cues=[[6, 0, "提示"]]))
            (out / "lesson.meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
            with mock.patch.object(share.subprocess, "Popen", side_effect=AssertionError("ffmpeg started")):
                with self.assertRaises(render_plan.LayoutError) as caught:
                    share.build_share(source, only="square")
            self.assertIn("step 01", str(caught.exception))
            self.assertFalse((out / "share").exists())

    def test_studio_runs_layout_preflight_before_blender_export(self):
        source = (ROOT / "studio.py").read_text(encoding="utf-8")
        self.assertLess(source.index('timed("layout-preflight")'), source.index('timed("freeze-replay")'))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copy2(ROOT / "studio.py", root / "studio.py")
            shutil.copytree(ROOT / "engine", root / "engine",
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            src = _course(root, title="方块", steps=[
                {"cmd": "ADD", "title": "添加方块"},
                {"cmd": "S Z 0.3", "title": "超长标题" * 40},
            ])
            proc = subprocess.run(
                [sys.executable, str(root / "studio.py"), "build", "cube", "--share", "square",
                 "--blender", str(root / "missing-blender")],
                cwd=root, capture_output=True, text=True, timeout=60)
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            output = proc.stdout + proc.stderr
            self.assertIn("[E_LAYOUT]", output)
            self.assertIn("stage=layout-preflight", output)
            self.assertIn("step 02", output)
            self.assertIn("[studio] layout-preflight: start", output)
            self.assertNotIn("[studio] blender-export: start", output)
            self.assertFalse((root / "build" / "cube" / "output").exists())


if __name__ == "__main__":
    unittest.main()
