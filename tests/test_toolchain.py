# test-suite: unit order=18
"""Cross-platform discovery tests: Blender, browser launch options, CJK fonts and GL context."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))

import toolchain
import typeface


class BlenderLookupTest(unittest.TestCase):
    def test_env_override_wins(self):
        with mock.patch.dict(os.environ, {toolchain.BLENDER_ENV: "/custom/blender"}), \
                mock.patch.object(toolchain.shutil, "which", return_value="/usr/bin/blender"):
            self.assertEqual(toolchain.find_blender(), "/custom/blender")

    def test_path_lookup_before_install_locations(self):
        with mock.patch.dict(os.environ, {toolchain.BLENDER_ENV: ""}), \
                mock.patch.object(toolchain.shutil, "which", return_value="/usr/bin/blender"):
            self.assertEqual(toolchain.find_blender(), "/usr/bin/blender")

    def test_standard_install_location_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            program = Path(tmp) / "bin" / "blender"
            program.parent.mkdir()
            program.write_text("#!/bin/sh\n")
            program.chmod(0o755)
            with mock.patch.dict(os.environ, {toolchain.BLENDER_ENV: ""}), \
                    mock.patch.object(toolchain.shutil, "which", return_value=None), \
                    mock.patch.object(toolchain, "_blender_candidates", return_value=[program]):
                self.assertEqual(toolchain.find_blender(), str(program))

    def test_fixed_install_short_circuits_home_globs(self):
        if os.name == "nt" or sys.platform == "darwin":
            self.skipTest("POSIX fixed install path check")
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            program = home / "bin" / "blender"
            program.parent.mkdir()
            program.write_text("#!/bin/sh\n")
            program.chmod(0o755)
            with mock.patch.object(toolchain.Path, "home", return_value=home), \
                    mock.patch.object(toolchain.shutil, "which", return_value=None), \
                    mock.patch.object(toolchain.Path, "glob", side_effect=AssertionError("scanned HOME")), \
                    mock.patch.dict(os.environ, {toolchain.BLENDER_ENV: ""}):
                self.assertEqual(toolchain.find_blender(), str(program))

    def test_missing_blender_is_reported_without_crashing_argparse(self):
        with mock.patch.dict(os.environ, {toolchain.BLENDER_ENV: ""}), \
                mock.patch.object(toolchain.shutil, "which", return_value=None), \
                mock.patch.object(toolchain, "_blender_candidates", return_value=[]):
            self.assertIsNone(toolchain.find_blender())
            command = toolchain.blender_command()
            if os.name == "nt":
                self.assertTrue(command.endswith("blender.exe"))
            else:
                self.assertEqual(command, "blender")


class BrowserLookupTest(unittest.TestCase):
    def test_env_channel(self):
        with mock.patch.dict(os.environ, {toolchain.BROWSER_ENV: "msedge"}):
            self.assertEqual(toolchain.browser_launch_options(), {"channel": "msedge"})

    def test_env_executable_path_and_command(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "chromium"
            exe.write_text("#!/bin/sh\n")
            exe.chmod(0o755)
            with mock.patch.dict(os.environ, {toolchain.BROWSER_ENV: str(exe)}):
                self.assertEqual(toolchain.browser_launch_options(), {"executable_path": str(exe)})
        with mock.patch.dict(os.environ, {toolchain.BROWSER_ENV: "my-chrome"}), \
                mock.patch.object(toolchain.shutil, "which", return_value="/opt/my-chrome"):
            self.assertEqual(toolchain.browser_launch_options(), {"executable_path": "/opt/my-chrome"})

    def test_unknown_env_browser_raises_clear_error(self):
        with mock.patch.dict(os.environ, {toolchain.BROWSER_ENV: "/no/such/browser"}), \
                mock.patch.object(toolchain.shutil, "which", return_value=None):
            with self.assertRaises(FileNotFoundError) as caught:
                toolchain.browser_launch_options()
            self.assertIn(toolchain.BROWSER_ENV, str(caught.exception))

    def test_explicit_argument_overrides_env(self):
        with mock.patch.dict(os.environ, {toolchain.BROWSER_ENV: "msedge"}):
            self.assertEqual(toolchain.browser_launch_options("chrome"), {"channel": "chrome"})

    def test_linux_uses_system_chromium(self):
        if os.name == "nt" or sys.platform == "darwin":
            self.skipTest("Linux fallback check")
        with mock.patch.dict(os.environ, {toolchain.BROWSER_ENV: ""}), \
                mock.patch.object(toolchain.shutil, "which", side_effect=lambda n: "/usr/local/bin/chromium" if n == "chromium" else None):
            self.assertEqual(toolchain.browser_launch_options(), {"executable_path": "/usr/local/bin/chromium"})


class TypefaceTest(unittest.TestCase):
    def setUp(self):
        typeface.font.cache_clear()
        typeface._auto_index.cache_clear()

    def tearDown(self):
        typeface.font.cache_clear()
        typeface._auto_index.cache_clear()

    def test_environment_font_and_index_are_honoured(self):
        faces = [path for path in typeface.candidates(True) if Path(path).is_file()]
        if not faces:
            self.skipTest("no platform font available")
        with mock.patch.dict(os.environ, {"MOTION_STUDIO_FONT_BOLD": faces[0], "MOTION_STUDIO_FONT_INDEX": "0"}):
            f = typeface.font(24, True)
            self.assertEqual(f.size, 24)
            self.assertGreater(f.getlength("蝴蝶结"), 0)

    def test_auto_detected_font_renders_chinese(self):
        with mock.patch.dict(os.environ, {"MOTION_STUDIO_FONT": "", "MOTION_STUDIO_FONT_BOLD": "", "MOTION_STUDIO_FONT_INDEX": ""}):
            for bold in (False, True):
                if not any(Path(path).is_file() for path in typeface.candidates(bold)):
                    self.skipTest("no platform font available")
                with self.subTest(bold=bold):
                    f = typeface.font(30, bold)
                    self.assertGreater(f.getlength("从空场景开始"), 0)

    def test_auto_index_picks_simplified_chinese_face(self):
        # Installed collections vary. Only some families use a regional suffix.
        with mock.patch.object(typeface.ImageFont, "truetype") as load:
            load.return_value.getname.side_effect = [
                ("Noto Sans CJK JP", "Bold"), ("Noto Sans Mono CJK SC", "Bold"),
                ("Noto Sans CJK SC", "Bold"),
            ]
            self.assertEqual(typeface._auto_index("example.ttc"), 2)
            self.assertEqual(load.call_args_list, [
                mock.call("example.ttc", 12, index=i) for i in range(3)
            ])

    def test_auto_index_defaults_to_first_face_without_region_suffix(self):
        with mock.patch.object(typeface.ImageFont, "truetype") as load:
            load.return_value.getname.side_effect = [
                ("Microsoft YaHei", "Regular"), ("Microsoft YaHei UI", "Regular"), OSError(),
            ]
            self.assertEqual(typeface._auto_index("msyh.ttc"), 0)

    def test_missing_font_explains_environment_variables(self):
        with mock.patch.dict(os.environ, {"MOTION_STUDIO_FONT": "", "MOTION_STUDIO_FONT_BOLD": ""}), \
                mock.patch.object(typeface, "candidates", return_value=["/no/such/font.ttf"]):
            with self.assertRaises(FileNotFoundError) as caught:
                typeface.font(18, True)
            self.assertIn("MOTION_STUDIO_FONT", str(caught.exception))


class GlContextTest(unittest.TestCase):
    @staticmethod
    def engine_gpu():
        try:
            import gpu
        except Exception as exc:  # pragma: no cover - depends on the host GL stack
            raise unittest.SkipTest(f"no usable OpenGL context on this machine: {exc}")
        return gpu

    def test_requested_backend_name_is_forwarded(self):
        gpu = self.engine_gpu()
        with mock.patch.dict(os.environ, {"MOTION_STUDIO_GL_BACKEND": "egl"}), \
                mock.patch.object(gpu.gl, "create_standalone_context", return_value="ctx") as create:
            self.assertEqual(gpu._context(), "ctx")
            create.assert_called_once_with(backend="egl")

    def test_posix_falls_back_to_egl_when_default_fails(self):
        gpu = self.engine_gpu()
        if os.name == "nt" or sys.platform == "darwin":
            self.skipTest("EGL fallback is POSIX/Linux only")
        calls = []

        def fake(**kw):
            calls.append(kw)
            if not kw:
                raise RuntimeError("glx unavailable")
            return "ctx-egl"

        with mock.patch.dict(os.environ, {"MOTION_STUDIO_GL_BACKEND": ""}), \
                mock.patch.object(gpu.gl, "create_standalone_context", side_effect=fake):
            self.assertEqual(gpu._context(), "ctx-egl")
        self.assertEqual(calls, [{}, {"backend": "egl"}])

    def test_double_failure_has_actionable_message(self):
        gpu = self.engine_gpu()
        if os.name == "nt" or sys.platform == "darwin":
            self.skipTest("EGL fallback is POSIX/Linux only")
        with mock.patch.dict(os.environ, {"MOTION_STUDIO_GL_BACKEND": ""}), \
                mock.patch.object(gpu.gl, "create_standalone_context", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError) as caught:
                gpu._context()
            self.assertIn("MOTION_STUDIO_GL_BACKEND", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
