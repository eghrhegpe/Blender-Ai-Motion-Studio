# test-suite: unit order=41
"""Behavior tests for scripts/install_env.py (cross-platform one-command environment setup)."""
import importlib.util
import io
import json
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "install_env.py"


def load_module():
    spec = importlib.util.spec_from_file_location("install_env", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def full_probe(module, **overrides):
    base = {
        "python_version": (3, 12, 7),
        "which": lambda name: "/usr/bin/" + name if name in ("ffmpeg", "ffprobe", "node") else None,
        "find_blender": lambda: "/opt/blender/blender",
        "blender_version": lambda path: "Blender 5.2.5",
        "font_path": lambda: "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "missing_deps": lambda dev=False: [],
        "install_deps": lambda dev=False: {"ok": True, "command": "pip", "output": ""},
    }
    base.update(overrides)
    return module.collect_report(**base)


class PythonVersionGuardTest(unittest.TestCase):
    def test_rejects_older_than_312_and_accepts_312(self):
        mod = load_module()
        self.assertFalse(mod.python_supported((3, 11, 9)))
        self.assertTrue(mod.python_supported((3, 12, 0)))
        self.assertTrue(mod.python_supported((3, 13, 1)))


class ReportTest(unittest.TestCase):
    def test_full_probe_is_ok(self):
        mod = load_module()
        report = full_probe(mod)
        self.assertTrue(report["ok"])
        for key in ("python", "dependencies", "blender", "ffmpeg", "fonts", "node"):
            self.assertIn(key, report)

    def test_missing_blender_has_download_url_and_env_hint(self):
        mod = load_module()
        report = full_probe(mod, find_blender=lambda: None, platform="linux")
        self.assertFalse(report["ok"])
        blender = report["blender"]
        self.assertFalse(blender["ok"])
        self.assertIn("blender.org", blender["hint"])
        self.assertIn("MOTION_STUDIO_BLENDER", blender["hint"])

    def test_missing_ffmpeg_hint_is_platform_specific(self):
        mod = load_module()
        which = lambda name: None if name in ("ffmpeg", "ffprobe") else "/usr/bin/node"
        linux = full_probe(mod, which=which, platform="linux")
        windows = full_probe(mod, which=which, platform="windows")
        macos = full_probe(mod, which=which, platform="darwin")
        self.assertIn("apt-get install -y ffmpeg", linux["ffmpeg"]["hint"])
        self.assertIn("winget install", windows["ffmpeg"]["hint"])
        self.assertIn("brew install ffmpeg", macos["ffmpeg"]["hint"])

    def test_missing_font_hint_lists_linux_package(self):
        mod = load_module()
        report = full_probe(mod, font_path=lambda: None, platform="linux")
        self.assertFalse(report["fonts"]["ok"])
        self.assertIn("fonts-noto-cjk", report["fonts"]["hint"])

    def test_node_is_optional(self):
        mod = load_module()
        which = lambda name: "/usr/bin/" + name if name in ("ffmpeg", "ffprobe") else None
        report = full_probe(mod, which=which)
        self.assertFalse(report["node"]["ok"])
        self.assertTrue(report["ok"])

    def test_render_report_contains_status_lines(self):
        mod = load_module()
        text = mod.render_report(full_probe(mod, find_blender=lambda: None))
        self.assertIn("Blender", text)
        self.assertIn("缺失", text)
        self.assertIn("OK", text)


class InstallFlowTest(unittest.TestCase):
    def test_check_only_never_runs_installer(self):
        mod = load_module()
        calls = []

        def installer(dev=False):
            calls.append(dev)
            return {"ok": True, "command": "pip", "output": ""}

        report = full_probe(
            mod,
            missing_deps=lambda dev=False: ["moderngl"],
            install_deps=installer,
            run_install=False,
        )
        self.assertEqual(calls, [])
        self.assertFalse(report["dependencies"]["ok"])
        self.assertEqual(report["dependencies"]["missing"], ["moderngl"])

    def test_missing_deps_trigger_installer_and_recheck(self):
        mod = load_module()
        state = {"installed": False}

        def installer(dev=False):
            state["installed"] = True
            return {"ok": True, "command": "python -m pip install --group runtime", "output": ""}

        report = full_probe(
            mod,
            missing_deps=lambda dev=False: [] if state["installed"] else ["moderngl"],
            install_deps=installer,
            run_install=True,
        )
        self.assertTrue(state["installed"])
        self.assertTrue(report["dependencies"]["ok"])
        self.assertTrue(report["dependencies"]["install"]["ok"])

    def test_install_uses_group_then_falls_back_to_pinned(self):
        mod = load_module()
        commands = []

        def runner(cmd, **kwargs):
            commands.append(cmd)
            if "--group" in cmd:
                return mock.Mock(returncode=2, stdout="", stderr="no such option: --group")
            return mock.Mock(returncode=0, stdout="Successfully installed", stderr="")

        result = mod.install_dependencies(dev=False, python="/usr/bin/python3", runner=runner)
        self.assertTrue(result["ok"])
        self.assertIn("--group", commands[0])
        self.assertIn("runtime", commands[0])
        self.assertTrue(any("Pillow==" in part for part in commands[1]))
        self.assertEqual(result["fallback"], True)


class MainTest(unittest.TestCase):
    def run_main(self, argv, report):
        mod = load_module()
        out, err = io.StringIO(), io.StringIO()
        code = mod.main(argv, probe=lambda **kw: report, stdout=out, stderr=err)
        return code, out.getvalue(), err.getvalue()

    def test_json_output_is_parseable(self):
        mod = load_module()
        code, out, _ = self.run_main(["--json", "--check-only"], full_probe(mod))
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertTrue(data["ok"])
        self.assertIn("python", data)

    def test_nonzero_exit_when_blender_missing(self):
        mod = load_module()
        code, _, err = self.run_main(["--check-only"], full_probe(mod, find_blender=lambda: None))
        self.assertEqual(code, 1)
        self.assertIn("Blender", err)

    def test_old_python_exits_when_fake_probe_runs(self):
        mod = load_module()
        code, _, err = self.run_main(
            ["--check-only"], full_probe(mod, python_version=(3, 10, 0))
        )
        self.assertEqual(code, 1)
        self.assertIn("3.12", err)


if __name__ == "__main__":
    unittest.main()
