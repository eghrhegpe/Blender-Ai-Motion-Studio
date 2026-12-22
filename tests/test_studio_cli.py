# test-suite: unit order=85
"""CLI option validation and friendly runtime-dependency diagnostics."""
from pathlib import Path
import json, shutil, subprocess, sys, tempfile, unittest

ROOT = Path(__file__).resolve().parents[1]


class StudioCliTest(unittest.TestCase):
    def test_option_and_dependency_errors_happen_before_blender(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "engine").mkdir()
            shutil.copy2(ROOT / "studio.py", root)
            for name in ("toolchain.py", "course_lock.py", "errors.py", "check.py"):
                shutil.copy2(ROOT / "engine" / name, root / "engine" / name)
            source = root / "courses" / "cube" / "cube.json"
            source.parent.mkdir(parents=True)
            source.write_text(json.dumps({
                "title": "方块",
                "chapters": [{"title": "形状", "steps": [{"cmd": "ADD", "title": "添加方块"}]}],
            }, ensure_ascii=False), encoding="utf-8")

            def run(args, *, isolated=False):
                command = [sys.executable, *(["-S"] if isolated else []), *args]
                return subprocess.run(command, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                      encoding="utf-8", errors="replace", timeout=30)

            for args in (
                ["studio.py", "preview", "cube", "--dest", "elsewhere"],
                ["studio.py", "frames", "cube", "--frame", "0", "--dest", "elsewhere"],
                ["studio.py", "build", "cube", "--dest", "elsewhere"],
            ):
                result = run(args)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("[E_USAGE]", result.stdout)
                self.assertIn("--dest only applies to pack", result.stdout)

            result = run(["studio.py", "preview", "cube", "--version", "V1"])
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("--version only applies to pack", result.stdout)

            result = run(["studio.py", "pack", "cube", "--version", "V1", "--blender", "missing"])
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("--blender only applies to preview, frames or build", result.stdout)

            # -S hides site-packages, so the preflight must fail before Blender starts
            # and without touching build/.
            for args in (["studio.py", "preview", "cube"], ["studio.py", "build", "cube"]):
                result = run(args, isolated=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("[E_DEPENDENCY]", result.stdout)
                self.assertIn("missing Python runtime dependency", result.stdout)
                self.assertIn("numpy", result.stdout)
                self.assertIn("python -m pip install --group runtime", result.stdout)

            result = run(["engine/check.py", "unused.json"], isolated=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Missing Python runtime dependency: numpy", result.stdout)
            self.assertIn("python -m pip install --group runtime", result.stdout)
            self.assertFalse((root / "build").exists())


if __name__ == "__main__":
    unittest.main()