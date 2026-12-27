# test-suite: unit order=86
"""Test stage diagnostics against the CLI without running Blender or FFmpeg."""
from contextlib import redirect_stderr, redirect_stdout
import io
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


class StudioTimingTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.script = self.root / "studio.py"
        shutil.copy2(Path(__file__).resolve().parents[1] / "studio.py", self.script)
        (self.root / "engine").mkdir()
        shutil.copy2(Path(__file__).resolve().parents[1] / "engine" / "toolchain.py",
                     self.root / "engine" / "toolchain.py")
        shutil.copy2(Path(__file__).resolve().parents[1] / "engine" / "course_lock.py",
                     self.root / "engine" / "course_lock.py")
        shutil.copy2(Path(__file__).resolve().parents[1] / "engine" / "errors.py",
                     self.root / "engine" / "errors.py")
        course = self.root / "courses/demo/demo.json"
        course.parent.mkdir(parents=True)
        course.write_text("{}", encoding="utf-8")
        self.stderr = io.StringIO()
        self.stdout = io.StringIO()
        self.fault = None
        self.camera_modes = {}

    def mock_run(self, command, cwd=None, **kwargs):
        script = Path(command[1]).name
        self.camera_modes[script] = kwargs.get("env", {}).get("MOTION_STUDIO_RUN_TRACK")
        if script == self.fault:
            raise subprocess.CalledProcessError(7, command)
        if script == "native_replay.py":
            Path(command[-1]).write_text("replay", encoding="utf-8")
        if "--output" in command:
            Path(command[-1]).mkdir()
        if script == "render.py":
            (cwd / "silent.mp4").write_bytes(b"silent")
        if script == "page.py":
            for name in ("lesson.mp4", "index.html", "cover.jpg", "model.blend", "replay.json"):
                (cwd / "output/demo" / name).write_bytes(b"demo")

    def run_cli(self, *args):
        with (patch.object(sys, "argv", ["studio.py", *args]),
              patch.object(sys, "path", sys.path.copy()),
              patch("subprocess.run", self.mock_run),
              redirect_stderr(self.stderr), redirect_stdout(self.stdout)):
            runpy.run_path(str(self.script))

    def assert_stages(self, stages, failed=None):
        expected = []
        for name in stages:
            stage = re.escape(f"[studio] {name}:")
            expected.extend((rf"{stage} start", rf"{stage} {'failed' if name == failed else 'done'} in \d+\.\d{{2}}s"))
        lines = [line for line in self.stderr.getvalue().splitlines()
                 if re.match(r"^\[studio\] [a-z0-9.-]+: (?:start|(?:done|failed) in \d+\.\d{2}s)$", line)]
        self.assertEqual(len(lines), len(expected))
        for line, pattern in zip(lines, expected):
            self.assertRegex(line, rf"^{pattern}$")

    def test_build_and_pack_log_order_on_stderr(self):
        self.run_cli("build", "demo")
        self.run_cli("pack", "demo", "--version", "V1")
        self.assert_stages(("freeze-replay", "blender-export", "geometry-check", "render", "page",
                            "decode-lesson.mp4", "decode-silent.mp4", "zip-compress", "zip-verify"))
        release = self.root / "releases/demo-V1"
        self.assertEqual(self.stdout.getvalue().strip(), str(release))
        self.assertTrue((release / "demo-V1-offline.zip").is_file())
        self.assertEqual({key: self.camera_modes[key] for key in ("check.py", "render.py", "page.py")},
                         {"check.py": "write", "render.py": "read", "page.py": "read"})

    def test_invalid_course_is_rejected_before_lookup_or_build(self):
        with self.assertRaises(SystemExit) as caught:
            self.run_cli("preview", "missing")
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("invalid choice: 'missing'", self.stderr.getvalue())
        self.assertIn("'demo'", self.stderr.getvalue())
        self.assertEqual(self.camera_modes, {})

    def test_failed_geometry_never_starts_render_or_page(self):
        self.fault = "check.py"
        with self.assertRaises(SystemExit) as caught:
            self.run_cli("build", "demo")
        self.assertEqual(caught.exception.code, 1)
        self.assert_stages(("freeze-replay", "blender-export", "geometry-check"), failed="geometry-check")
        err = self.stderr.getvalue()
        self.assertIn("[studio] ERROR [E_COURSE] (build / demo / stage=geometry-check)", err)
        self.assertIn("HINT:", err)
        self.assertIn("LOG:", err)
        self.assertNotIn("render.py", self.camera_modes)
        self.assertNotIn("page.py", self.camera_modes)

    def test_failed_render_keeps_error_and_never_starts_page(self):
        self.fault = "render.py"
        with self.assertRaises(SystemExit) as caught:
            self.run_cli("build", "demo")
        self.assertEqual(caught.exception.code, 1)
        self.assert_stages(("freeze-replay", "blender-export", "geometry-check", "render"), failed="render")
        err = self.stderr.getvalue()
        self.assertIn("[studio] ERROR [E_STAGE] (build / demo / stage=render)", err)
        self.assertIn("HINT:", err)
        self.assertIn("LOG:", err)
        self.assertNotIn("page.py", self.camera_modes)
        self.assertFalse((self.root / "build/demo/output").exists())


if __name__ == "__main__":
    unittest.main()
