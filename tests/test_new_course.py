# test-suite: unit
"""studio.py new: scaffold courses/<id>/<id>.json + catalog-entry.json only.

Runs in the Blender-free fast gate (python -S hides site-packages, proving the
scaffold needs no runtime dependencies and never starts Blender).
"""
from pathlib import Path
import json
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import course_catalog  # noqa: E402


def make_root(tmp):
    root = Path(tmp)
    (root / "engine").mkdir()
    shutil.copy2(ROOT / "studio.py", root)
    for name in ("toolchain.py", "course_lock.py", "errors.py", "scene.py", "assembly_contract.py"):
        shutil.copy2(ROOT / "engine" / name, root / "engine" / name)
    (root / "courses").mkdir()
    (root / "courses" / "catalog.json").write_text(json.dumps({
        "schema": 2,
        "categories": [{"id": "furniture", "title": "家具", "description": "测试用分类"}],
    }, ensure_ascii=False), encoding="utf-8")
    return root


def run(root, *args):
    return subprocess.run([sys.executable, "-S", "studio.py", *args], cwd=root,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          encoding="utf-8", errors="replace", timeout=30)


class NewCourseTest(unittest.TestCase):
    def test_new_scaffolds_two_files_that_compile_and_validate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp)
            result = run(root, "new", "demo-shelf")
            self.assertEqual(result.returncode, 0, result.stdout)
            folder = root / "courses" / "demo-shelf"
            self.assertEqual(sorted(p.name for p in folder.iterdir()),
                             ["catalog-entry.json", "demo-shelf.json"])
            self.assertIn("created courses/demo-shelf/demo-shelf.json", result.stdout)
            self.assertIn("python studio.py preview demo-shelf", result.stdout)
            self.assertFalse((root / "build").exists())

            entry = json.loads((folder / "catalog-entry.json").read_text(encoding="utf-8"))
            self.assertEqual(entry, {"category": "furniture", "status": "experiment", "hidden": True})

            # The skeleton must compile through the real course compiler (no Blender needed).
            compiled = subprocess.run([sys.executable, str(root / "engine" / "scene.py"),
                                       str(folder / "demo-shelf.json")], cwd=root,
                                      stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                      encoding="utf-8", errors="replace", timeout=30)
            self.assertEqual(compiled.returncode, 0, compiled.stdout)

            skeleton = json.loads((folder / "demo-shelf.json").read_text(encoding="utf-8"))
            self.assertEqual(skeleton["materials"][1]["name"], "M_Body")
            self.assertEqual(skeleton["materials"][1]["roughness"], 0.7)
            commands = [step["cmd"] for step in skeleton["chapters"][0]["steps"]]
            for expected in ("MATNEW M_Body", "MATCOLOR M_Body", "MATPROP M_Body", "MAT M_Body"):
                self.assertIn(expected, commands)

            # And satisfy the schema-2 sidecar inventory (every source needs one catalog-entry).
            catalog = course_catalog.read(root / "courses")
            self.assertEqual(set(catalog["courses"]), {"demo-shelf"})

    def test_new_refuses_to_overwrite_and_rejects_bad_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp)
            self.assertEqual(run(root, "new", "demo").returncode, 0)
            source = root / "courses" / "demo" / "demo.json"
            before = source.read_text(encoding="utf-8")
            again = run(root, "new", "demo")
            self.assertNotEqual(again.returncode, 0)
            self.assertIn("[E_USAGE]", again.stdout)
            self.assertIn("already exists", again.stdout)
            self.assertEqual(source.read_text(encoding="utf-8"), before)

            for bad in ("Demo", "bad/name", "../escape", "_leading"):
                with self.subTest(bad=bad):
                    result = run(root, "new", bad)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("[E_USAGE]", result.stdout)

            for extra in (("--version", "V1"), ("--dest", "elsewhere"), ("--blender", "missing"),
                          ("--share",), ("--frame", "0")):
                with self.subTest(extra=extra):
                    result = run(root, "new", "demo-two", *extra)
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("does not apply to new", result.stdout)
                    self.assertFalse((root / "courses" / "demo-two").exists())

    def test_existing_course_runs_still_reject_missing_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = make_root(tmp)
            result = run(root, "preview", "missing-course")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("invalid choice", result.stdout)
            self.assertIn("Create courses/<id>/<id>.json first", result.stdout)


if __name__ == "__main__":
    unittest.main()