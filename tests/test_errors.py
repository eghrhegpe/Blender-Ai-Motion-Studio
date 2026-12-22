"""Structured CLI errors: cause extraction, error codes, hints, and persistent logs."""
import ast
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from errors import classify_failure, extract_cause, extract_warnings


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

    def test_exception_chain_uses_final_direct_cause(self):
        output = (
            "Traceback (most recent call last):\n"
            '  File "engine/export.py", line 5, in <module>\n'
            '    run()\n'
            '  File "engine/inner.py", line 2, in run\n'
            '    raise ValueError("坏数据")\n'
            "ValueError: 坏数据\n"
            "\n"
            "The above exception was the direct cause of the following exception:\n"
            "\n"
            "Traceback (most recent call last):\n"
            '  File "engine/export.py", line 7, in <module>\n'
            '    raise RuntimeError("导出失败") from exc\n'
            "RuntimeError: 导出失败\n"
        )
        self.assertEqual(extract_cause(output), "导出失败")

    def test_exception_chain_during_handling_and_systemexit_wins(self):
        output = (
            "Traceback (most recent call last):\n"
            '  File "engine/outer.py", line 5, in <module>\n'
            "    run()\n"
            "ValueError: 坏数据\n"
            "\n"
            "The above exception was the direct cause of the following exception:\n"
            "\n"
            "Traceback (most recent call last):\n"
            '  File "engine/outer.py", line 7, in <module>\n'
            '    raise RuntimeError("导出失败") from exc\n'
            "RuntimeError: 导出失败\n"
            "\n"
            "During handling of the above exception, another exception occurred:\n"
            "\n"
            "Traceback (most recent call last):\n"
            '  File "engine/outer.py", line 9, in <module>\n'
            '    sys.exit("终止：导出失败")\n'
            "SystemExit: 终止：导出失败\n"
            "\n"
            "Error: script failed, file: 'engine/outer.py', exiting.\n"
            "Blender quit\n"
        )
        self.assertEqual(extract_cause(output), "终止：导出失败")

    def test_translated_traceback_caret_lines_keep_final_message(self):
        output = (
            "Traceback (most recent call last):\n"
            '  File "engine/export.py", line 12, in <module>\n'
            '    raise RuntimeError("\u6a21\u578b\u6821\u9a8c\u5931\u8d25")\n'
            "    ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^\n"
            "RuntimeError: 模型校验失败\n"
        )
        self.assertEqual(extract_cause(output), "模型校验失败")

    def test_systemexit_header_with_reason(self):
        output = (
            "Traceback (most recent call last):\n"
            '  File "engine/cut.py", line 2, in <module>\n'
            '    sys.exit("Movie frame out of range (0-5)")\n'
            "SystemExit: Movie frame out of range (0-5)\n"
            "Blender quit\n"
        )
        self.assertEqual(extract_cause(output), "Movie frame out of range (0-5)")

    def test_trailing_systemexit_after_exception(self):
        output = (
            "Traceback (most recent call last):\n"
            '  File "engine/export.py", line 2, in <module>\n'
            "    raise ValueError('first')\n"
            "ValueError: first\n"
            "SystemExit: cleanup failed\n"
        )
        self.assertEqual(extract_cause(output), "cleanup failed")

    def test_third_party_custom_exception_without_error_suffix(self):
        output = (
            "Traceback (most recent call last):\n"
            '  File "engine/export.py", line 3, in <module>\n'
            '  File "site-packages/vendor/solver.py", line 9, in solve\n'
            "    raise vendor.errors.CustomFailure('mesh 校验失败')\n"
            "vendor.errors.CustomFailure: mesh 校验失败\n"
        )
        self.assertEqual(extract_cause(output), "mesh 校验失败")

    def test_unicode_long_exception_is_truncated_cleanly(self):
        message = "中文路径 / 模型.obj: " + "错误" * 600
        cause = extract_cause("Traceback (most recent call last):\nValueError: " + message + "\n")
        self.assertLessEqual(len(cause), 900)
        self.assertTrue(cause.endswith("…"))
        self.assertTrue(cause.startswith("中文路径 / 模型.obj:"))
        self.assertNotIn("\ufffd", cause)

    def test_warning_excerpt_keeps_warning_and_context_but_not_blender_noise(self):
        output = (
            "Blender 5.2.5 LTS\n"
            "Read prefs: /tmp/blender\n"
            "Info: object created 'Cube'\n"
            "Info: modifier 'Bevel' attached\n"
            "Warning: Modifier 'Bevel' has unapplied scale\n"
            "Info: export completed\n"
            "Blender quit\n"
        )
        lines = extract_warnings(output)
        joined = "\n".join(lines)
        self.assertIn("Warning: Modifier 'Bevel' has unapplied scale", joined)
        self.assertIn("object created 'Cube'", joined)
        self.assertIn("modifier 'Bevel' attached", joined)
        self.assertNotIn("Blender 5.2.5", joined)
        self.assertNotIn("Read prefs", joined)
        self.assertNotIn("Blender quit", joined)

    def test_warning_excerpt_catches_warning_and_deprecation_variants(self):
        output = (
            "Blender 5.2.5 LTS\n"
            "WARNING: material slot missing\n"
            "/tmp/tool.py:3: DeprecationWarning: bpy.ops is deprecated\n"
            "Info: done\n"
        )
        joined = "\n".join(extract_warnings(output))
        self.assertIn("WARNING: material slot missing", joined)
        self.assertIn("DeprecationWarning: bpy.ops is deprecated", joined)
        self.assertNotIn("Blender 5.2.5", joined)
        self.assertEqual(extract_warnings("Blender 5.2.5 LTS\nInfo: clean\nBlender quit\n"), [])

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

    def cli_ok(self, argv, mock):
        with (patch.object(sys, "argv", ["studio.py", *argv]),
              patch("subprocess.run", mock),
              redirect_stderr(self.stderr), redirect_stdout(self.stdout)):
            runpy.run_path(str(self.root / "studio.py"))

    def seed_packable_build(self):
        published = self.root / "build/demo/output/demo"
        published.mkdir(parents=True)
        files = {
            "index.html": b"<html></html>",
            "lesson.mp4": b"valid lesson video placeholder",
            "cover.jpg": b"jpeg cover",
            "model.blend": b"blend model",
            "replay.py": b"# frozen replay\n",
            "replay.json": b"{}",
        }
        for name, data in files.items():
            (published / name).write_bytes(data)
        (self.root / "build/demo/silent.mp4").write_bytes(b"silent video placeholder")
        share = published / "share"
        share.mkdir()
        (share / "step-01.gif").write_bytes(b"gif share")

        def digest_file(path):
            return hashlib.sha256(path.read_bytes()).hexdigest()

        def engine_hashes(folder):
            result = {}
            for path in sorted(folder.rglob("*")):
                name = path.relative_to(folder).as_posix()
                if "__pycache__" not in path.parts and path.suffix != ".pyc" and path.is_file():
                    result[name] = digest_file(path)
            return result

        course_sha = digest_file(self.root / "courses/demo/demo.json")
        names = [*files, "share/step-01.gif"]
        receipt = {
            "schema": 1,
            "course_sha256": course_sha,
            "engine": engine_hashes(self.root / "engine"),
            "pipeline_sha256": digest_file(self.root / "studio.py"),
            "artifacts": {name: digest_file(published / name) for name in names},
            "silent_sha256": digest_file(self.root / "build/demo/silent.mp4"),
        }
        (published / "build-inputs.json").write_text(json.dumps(receipt, indent=2, sort_keys=True), encoding="utf-8")
        (published / "built.sha256").write_text(course_sha, encoding="utf-8")
        return published

    def test_successful_blender_export_shows_warning_context_not_banner(self):
        calls = []

        def mock(command, cwd=None, **kwargs):
            calls.append(next(Path(part).name for part in command if str(part).endswith(".py")))
            if len(calls) == 1:
                output = (
                    "Blender 5.2.5 LTS\n"
                    "Read prefs: /tmp/blender\n"
                    "Info: object created 'Cube'\n"
                    "Warning: Modifier 'Bevel' has unapplied scale\n"
                    "Info: export completed\n"
                    "Blender quit\n"
                )
                return subprocess.CompletedProcess(command, 0, stdout=output)
            return subprocess.CompletedProcess(command, 0, stdout="")

        self.cli_ok(["preview", "demo", "--blender", "fake-blender"], mock)
        out = self.stdout.getvalue()
        self.assertIn("Warning: Modifier 'Bevel' has unapplied scale", out)
        self.assertIn("object created 'Cube'", out)
        self.assertNotIn("Blender 5.2.5", out)
        self.assertNotIn("Read prefs", out)
        self.assertNotIn("Blender quit", out)
        self.assertFalse((self.root / "build/demo/preview/studio-error.log").exists())
        self.assertIn("[studio] blender-export: done", self.stderr.getvalue())

    def test_frames_blender_failure_replaces_stale_log_and_releases_lock(self):
        stale = self.root / "build/demo/studio-error.log"
        stale.parent.mkdir(parents=True)
        stale.write_text("STALE OLD LOG\n", encoding="utf-8")
        before = (self.root / "courses/demo/demo.json").read_bytes()
        calls = []

        def mock(command, cwd=None, **kwargs):
            calls.append(next(Path(part).name for part in command if str(part).endswith(".py")))
            return subprocess.CompletedProcess(command, 1, stdout=BLENDER_TRACE)

        code = self.cli(["frames", "demo", "--frame", "0", "--blender", "fake-blender"], mock)
        err = self.stderr.getvalue()
        self.assertEqual(code, 1)
        self.assertEqual(calls, ["export.py"])
        self.assertIn("[studio] ERROR [E_COURSE] (frames / demo / stage=draft-blender-export)", err)
        self.assertIn("LOG: build/demo/studio-error.log", err)
        self.assertFalse(stale.read_text(encoding="utf-8").startswith("STALE"))
        log = stale.read_text(encoding="utf-8")
        self.assertIn("stage: draft-blender-export\n", log)
        self.assertIn("command: ", log)
        self.assertIn("Traceback (most recent call last)", log)
        self.assertIn("G W 2", log)
        self.assertFalse((self.root / "build/demo/.lock").exists())
        self.assertEqual(before, (self.root / "courses/demo/demo.json").read_bytes())

    def test_pack_decode_failure_keeps_release_untouched_and_writes_full_log(self):
        published = self.seed_packable_build()
        before = {p.relative_to(published).as_posix(): p.read_bytes()
                  for p in sorted(published.rglob("*")) if p.is_file()}
        old_release = self.root / "releases/demo-V1"
        old_release.mkdir(parents=True)
        (old_release / "sentinel.txt").write_text("keep me", encoding="utf-8")
        stale = self.root / "build/demo/studio-error.log"
        stale.write_text("STALE OLD LOG\n", encoding="utf-8")
        calls = []

        def mock(command, cwd=None, **kwargs):
            calls.append(command)
            return subprocess.CompletedProcess(
                command, 7,
                stdout="[mov,mp4 @ 0x1] invalid NAL unit\nfault-injected ffmpeg decode failure\n")

        code = self.cli(["pack", "demo", "--version", "V2"], mock)
        err = self.stderr.getvalue()
        self.assertEqual(code, 1)
        self.assertEqual(len(calls), 1)
        self.assertIn("ffmpeg", calls[0][0])
        self.assertIn("[studio] ERROR [E_ARTIFACT] (pack / demo / stage=decode-lesson.mp4)", err)
        self.assertIn("fault-injected ffmpeg decode failure", err)
        self.assertIn("LOG: build/demo/studio-error.log", err)
        log = stale.read_text(encoding="utf-8")
        self.assertNotIn("STALE", log)
        self.assertIn("stage: decode-lesson.mp4\n", log)
        self.assertIn("command: ffmpeg ", log)
        self.assertIn("invalid NAL unit", log)
        self.assertIn("fault-injected ffmpeg decode failure", log)
        self.assertFalse((self.root / "releases/demo-V2").exists())
        self.assertEqual((old_release / "sentinel.txt").read_text(encoding="utf-8"), "keep me")
        after = {p.relative_to(published).as_posix(): p.read_bytes()
                 for p in sorted(published.rglob("*")) if p.is_file()}
        self.assertEqual(before, after)
        self.assertFalse((self.root / "build/demo/.lock").exists())

    def test_pack_zip_failure_is_artifact_error_with_log(self):
        self.seed_packable_build()
        old_release = self.root / "releases/demo-V1"
        old_release.mkdir(parents=True)
        (old_release / "sentinel.txt").write_text("keep me", encoding="utf-8")

        def mock(command, cwd=None, **kwargs):
            return subprocess.CompletedProcess(command, 0, stdout="")

        with patch("zipfile.ZipFile.testzip", return_value="lesson.mp4"):
            code = self.cli(["pack", "demo", "--version", "V2"], mock)
        err = self.stderr.getvalue()
        self.assertEqual(code, 1)
        self.assertIn("[studio] ERROR [E_ARTIFACT] (pack / demo / stage=zip-verify)", err)
        self.assertIn("Archive verification failed", err)
        self.assertIn("LOG: build/demo/studio-error.log", err)
        log = (self.root / "build/demo/studio-error.log").read_text(encoding="utf-8")
        self.assertIn("stage: zip-verify\n", log)
        self.assertIn("testzip() failed at archive member: lesson.mp4", log)
        self.assertFalse((self.root / "releases/demo-V2").exists())
        self.assertEqual((old_release / "sentinel.txt").read_text(encoding="utf-8"), "keep me")
        self.assertFalse((self.root / "build/demo/.lock").exists())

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

    def test_frames_invalid_frame_is_usage_error_exit_2(self):
        def mock(command, cwd=None, **kwargs):
            self.fail("invalid frame selection must fail before starting Blender")

        code = self.cli(["frames", "demo", "--frame", "-1"], mock)
        err = self.stderr.getvalue()
        self.assertEqual(code, 2)
        self.assertIn("[E_USAGE]", err)
        self.assertIn("unique nonnegative --frame indices", err)
        self.assertIn("HINT:", err)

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


class StageCoverageAuditTest(unittest.TestCase):
    """Keep every real run_stage() name wired to a tested classify_failure() outcome."""

    STAGE_CODES = {
        "blender-export": "E_COURSE",
        "draft-blender-export": "E_COURSE",
        "geometry-check": "E_COURSE",
        "draft-geometry-check": "E_COURSE",
        "freeze-replay": "E_COURSE",
        "preview-frames": "E_STAGE",
        "draft-frames": "E_STAGE",
        "render": "E_STAGE",
        "page": "E_STAGE",
        "share": "E_STAGE",
        "decode-*": "E_ARTIFACT",
    }
    DYNAMIC_SAMPLES = {
        "decode-*": ("decode-lesson.mp4", "decode-silent.mp4"),
    }
    DIRECT_STAGE_CODES = {
        ("draft-blender-export", "E_COURSE"),
        ("draft-blender-export", "E_STATE"),
        ("draft-geometry-check", "E_STATE"),
        ("pack", "E_ARTIFACT"),
        ("pack", "E_STATE"),
        ("zip-verify", "E_ARTIFACT"),
    }

    def studio_ast(self):
        return ast.parse((ROOT / "studio.py").read_text(encoding="utf-8"))

    def extract_run_stage_names(self, tree):
        literal, dynamic, direct = set(), set(), set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if (isinstance(target, ast.Name) and target.id == "stage_name"
                            and isinstance(node.value, ast.JoinedStr)
                            and node.value.values
                            and isinstance(node.value.values[0], ast.Constant)
                            and isinstance(node.value.values[0].value, str)):
                        dynamic.add(node.value.values[0].value + "*")
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)):
                continue
            if node.func.id == "run_stage":
                first = node.args[0]
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    literal.add(first.value)
                elif isinstance(first, ast.BoolOp):
                    # call() forwards its validated stage/script default; call sites are audited below.
                    continue
                elif isinstance(first, ast.Name) and first.id == "stage_name":
                    continue
                else:
                    self.fail(f"unrecognized run_stage stage expression on line {node.lineno}")
            elif node.func.id == "call":
                stages = [kw.value.value for kw in node.keywords
                          if kw.arg == "stage" and isinstance(kw.value, ast.Constant)
                          and isinstance(kw.value.value, str)]
                if len(stages) != 1:
                    self.fail(f"call() on line {node.lineno} must pass a literal stage=")
                literal.add(stages[0])
            elif node.func.id in ("studio_error", "StudioError"):
                code = (node.args[0].value if node.args and isinstance(node.args[0], ast.Constant)
                        and isinstance(node.args[0].value, str) else None)
                stage = next((kw.value.value for kw in node.keywords
                              if kw.arg == "stage" and isinstance(kw.value, ast.Constant)
                              and isinstance(kw.value.value, str)), None)
                if code and stage:
                    direct.add((stage, code))
        return literal, dynamic, direct

    def test_every_real_run_stage_has_classification_contract(self):
        literal, dynamic, _direct = self.extract_run_stage_names(self.studio_ast())
        self.assertEqual(sorted(literal | dynamic), sorted(self.STAGE_CODES),
                         "run_stage stage names drifted from the audited contract; "
                         "add the stage and its classify_failure() assertion in STAGE_CODES")
        for stage, expected in self.STAGE_CODES.items():
            if stage.endswith("*"):
                self.assertIn(stage, self.DYNAMIC_SAMPLES, f"add sample names for dynamic stage {stage}")
                for sample in self.DYNAMIC_SAMPLES[stage]:
                    code, hint = classify_failure(sample, "decode failed", "RuntimeError: decode failed")
                    self.assertEqual(code, expected, sample)
                    self.assertTrue(hint)
            else:
                code, hint = classify_failure(stage, "generic failure", "RuntimeError: generic failure")
                self.assertEqual(code, expected, stage)
                self.assertTrue(hint)

    def test_direct_studio_errors_stage_codes_are_audited(self):
        _literal, _dynamic, direct = self.extract_run_stage_names(self.studio_ast())
        self.assertEqual(direct, self.DIRECT_STAGE_CODES,
                         "direct studio_error()/StudioError stage+code pairs changed; "
                         "update DIRECT_STAGE_CODES and add a failure-path assertion")
        self.assertIn(("zip-verify", "E_ARTIFACT"), direct)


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