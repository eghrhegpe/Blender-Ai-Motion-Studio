"""Structured CLI errors: cause extraction, error codes, hints, and persistent logs."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from errors import classify_failure, extract_cause


BLENDER_TRACE = """Blender 5.2.5 LTS (hash fake built 2026-01-01)
Traceback (most recent call last):
  File "/tmp/engine/export.py", line 5, in <module>
    from scene import *
  File "/tmp/engine/scene.py", line 326, in <module>
    raise ValueError(f'Invalid step {len(S)+1} (chapter {r+1}): {exc}') from exc
ValueError: Invalid step 2 (chapter 1): invalid command or arguments: G W 2

Error: script failed, file: '/tmp/engine/export.py', exiting.
Blender quit
"""


class CauseExtractionTest(unittest.TestCase):
    def test_prefers_last_exception_over_blender_footer(self):
        self.assertEqual(extract_cause(BLENDER_TRACE),
                         "Invalid step 2 (chapter 1): invalid command or arguments: G W 2")

    def test_keeps_multiline_assertion_details(self):
        output = ("Traceback (most recent call last):\n"
                  "AssertionError:\n"
                  "Not equal to tolerance rtol=1e-05\n"
                  "Mismatched elements: 3 / 4\n")
        cause = extract_cause(output)
        self.assertIn("Not equal to tolerance", cause)
        self.assertIn("Mismatched elements: 3 / 4", cause)

    def test_falls_back_to_systemexit_message(self):
        self.assertEqual(extract_cause("Movie frame out of range (0–5)\nBlender quit\n"),
                         "Movie frame out of range (0–5)")

    def test_classifies_missing_tool_and_dependency(self):
        code, hint = classify_failure(
            "render",
            "[Errno 2] No such file or directory: 'ffmpeg'",
            "FileNotFoundError: [Errno 2] No such file or directory: 'ffmpeg'")
        self.assertEqual(code, "E_TOOL")
        self.assertIn("ffmpeg", hint)
        code, hint = classify_failure("geometry-check", "No module named 'numpy'",
                                      "ModuleNotFoundError: No module named 'numpy'")
        self.assertEqual(code, "E_DEPENDENCY")
        self.assertIn("--group runtime", hint)


class CliErrorContractTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        shutil.copy2(ROOT / "studio.py", self.root / "studio.py")
        (self.root / "engine").mkdir()
        for name in ("toolchain.py", "course_lock.py", "errors.py"):
            shutil.copy2(ROOT / "engine" / name, self.root / "engine" / name)
        course = self.root / "courses/demo/demo.json"
        course.parent.mkdir(parents=True)
        course.write_text(json.dumps({
            "title": "演示",
            "chapters": [{"title": "形状", "steps": [
                {"cmd": "ADD", "title": "添加方块"},
                {"cmd": "S Z 0.3", "title": "压薄方块"},
            ]}],
        }, ensure_ascii=False), encoding="utf-8")
        self.stderr = io.StringIO()
        self.stdout = io.StringIO()

    def cli(self, argv, mock):
        with (patch.object(sys, "argv", ["studio.py", *argv]),
              patch("subprocess.run", mock),
              redirect_stderr(self.stderr), redirect_stdout(self.stdout)):
            with self.assertRaises(SystemExit) as caught:
                runpy.run_path(str(self.root / "studio.py"))
        return caught.exception.code

    def test_blender_trace_is_summarized_and_logged(self):
        calls = []

        def mock(command, cwd=None, **kwargs):
            calls.append((command, cwd))
            return subprocess.CompletedProcess(command, 1, stdout=BLENDER_TRACE)

        code = self.cli(["preview", "demo", "--blender", "fake-blender"], mock)
        err = self.stderr.getvalue()
        self.assertEqual(code, 1)
        self.assertEqual(len(calls), 1)
        self.assertIn("[studio] ERROR [E_COURSE] (preview / demo / stage=blender-export)", err)
        self.assertIn("Invalid step 2 (chapter 1): invalid command or arguments: G W 2", err)
        self.assertIn("HINT:", err)
        self.assertIn("LOG: build/demo/preview/studio-error.log", err)
        self.assertNotIn("Traceback (most recent call last)", err)
        log = self.root / "build/demo/preview/studio-error.log"
        self.assertTrue(log.is_file())
        self.assertIn("Traceback (most recent call last)", log.read_text(encoding="utf-8"))

    def test_geometry_check_failure_reports_course_stage(self):
        calls = []
        check_trace = ("camera_track write: 3 frames\n"
                       "Traceback (most recent call last):\n"
                       "  File \"engine/check.py\", line 1, in <module>\n"
                       "ValueError: Chapter 1 Cube size [2.0, 2.0, 2.0] != expected [4, 2, 2] (tol 0.01)\n")

        def mock(command, cwd=None, **kwargs):
            calls.append(next(Path(part).name for part in command if str(part).endswith(".py")))
            if len(calls) == 1:
                return subprocess.CompletedProcess(command, 0, stdout="")
            raise subprocess.CalledProcessError(1, command, output=check_trace)

        code = self.cli(["preview", "demo", "--blender", "fake-blender"], mock)
        err = self.stderr.getvalue()
        self.assertEqual(code, 1)
        self.assertEqual(calls, ["export.py", "check.py"])
        self.assertIn("[studio] ERROR [E_COURSE] (preview / demo / stage=geometry-check)", err)
        self.assertIn("Chapter 1 Cube size [2.0, 2.0, 2.0] != expected [4, 2, 2] (tol 0.01)", err)
        self.assertIn("LOG: build/demo/preview/studio-error.log", err)
        self.assertNotIn("Traceback (most recent call last)", err)
        self.assertIn("Traceback (most recent call last)",
                      (self.root / "build/demo/preview/studio-error.log").read_text(encoding="utf-8"))

    def test_frames_reports_invalid_course_json_before_staging(self):
        (self.root / "courses/demo/demo.json").write_text('{"title": "坏", "chapters": [}', encoding="utf-8")

        def mock(command, cwd=None, **kwargs):
            self.fail("frames must reject invalid JSON before starting a stage")

        code = self.cli(["frames", "demo", "--frame", "0"], mock)
        err = self.stderr.getvalue()
        self.assertEqual(code, 1)
        self.assertIn("[studio] ERROR [E_COURSE] (frames / demo / stage=draft-blender-export)", err)
        self.assertIn("Invalid JSON in demo.json at line 1, column", err)
        self.assertIn("HINT:", err)
        self.assertNotIn("Traceback (most recent call last)", err)

    def test_missing_blender_is_actionable_tool_error(self):
        def mock(command, cwd=None, **kwargs):
            raise FileNotFoundError(2, "No such file or directory", "fake-blender")

        code = self.cli(["preview", "demo", "--blender", "fake-blender"], mock)
        err = self.stderr.getvalue()
        self.assertEqual(code, 1)
        self.assertIn("[studio] ERROR [E_TOOL] (preview / demo / stage=blender-export)", err)
        self.assertIn("Blender could not be started", err)
        self.assertIn("fake-blender", err)
        self.assertIn("--blender", err)
        self.assertIn("MOTION_STUDIO_BLENDER", err)
        self.assertNotIn("Traceback (most recent call last)", err)


class SceneValidationTest(unittest.TestCase):
    def run_scene(self, lesson_text):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "bad.json"
            source.write_text(lesson_text, encoding="utf-8")
            result = subprocess.run([sys.executable, str(ROOT / "engine/scene.py"), str(source)],
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, timeout=30)
            return result

    def test_invalid_json_reports_line_and_column(self):
        result = self.run_scene('{"title": "坏", "chapters": [}')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Invalid JSON in bad.json at line 1, column", result.stdout)

    def test_missing_step_title_reports_step_and_chapter(self):
        result = self.run_scene(json.dumps({
            "title": "坏",
            "chapters": [{"title": "形状", "steps": [
                {"cmd": "ADD", "title": "添加方块"},
                {"cmd": "S Z 0.3"},
            ]}],
        }, ensure_ascii=False))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Invalid step 2 (chapter 1): each step needs a non-empty string "title"',
                      result.stdout)

    def test_mode_error_includes_step_number_and_title(self):
        result = self.run_scene(json.dumps({
            "title": "坏",
            "chapters": [{"title": "形状", "steps": [
                {"cmd": "ADD", "title": "添加方块"},
                {"cmd": "CUT", "axis": "X", "title": "直接环切"},
            ]}],
        }, ensure_ascii=False))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Check edit mode before CUT (step 2: 直接环切)", result.stdout)


if __name__ == "__main__":
    unittest.main()