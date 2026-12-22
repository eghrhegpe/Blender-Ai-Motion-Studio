# test-suite: unit order=1
"""Exercise the real CLI and filesystem without spending time rendering."""
from pathlib import Path
import hashlib, runpy, shutil, sys, tempfile, unittest
from unittest.mock import patch


class PublishTest(unittest.TestCase):
    def test_publish(self):
        for previous in (False, True):
            for fault in ("error", "old", "new", "commit", "success", "locked", "locked2", "locked_error"):
                if fault in ("old", "locked", "locked2", "locked_error") and not previous:
                    continue
                with self.subTest(previous=previous, fault=fault), tempfile.TemporaryDirectory() as tmp:
                    self.exercise(Path(tmp).resolve(), previous, fault)

    def test_pack_uses_frozen_replay_and_rejects_mixed_outputs(self):
        import zipfile

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            script = root / "studio.py"
            src = Path(__file__).resolve().parents[1]
            shutil.copy2(src / "studio.py", script)
            shutil.copytree(src / "engine", root / "engine", ignore=shutil.ignore_patterns("__pycache__"))
            course = root / "courses/demo/demo.json"
            course.parent.mkdir(parents=True)
            course.write_text("{}")
            published = root / "build/demo/output/demo"
            commands = []

            def mock_run(cmd, cwd=None, **kwargs):
                commands.append(cmd)
                if "native_replay.py" in str(cmd[1]):
                    Path(cmd[-1]).write_text("frozen replay")
                if "--output" in cmd:
                    output = Path(cmd[-1])
                    output.mkdir()
                    (output / "model.blend").write_text("built model")
                    (output / "replay.json").write_text("{}")
                if Path(cmd[1]).name == "render.py":
                    output = cwd / "output/demo"
                    output.mkdir(parents=True, exist_ok=True)
                    for name in ("index.html", "lesson.mp4", "cover.jpg", "model.blend"):
                        (output / name).write_text(name)
                    (cwd / "silent.mp4").write_text("silent")
                    (output / "share").mkdir()
                    (output / "share/step-01.gif").write_bytes(b"forum clip")

            def run(*argv):
                with patch.object(sys, "argv", ["studio.py", *argv]), patch("subprocess.run", mock_run):
                    runpy.run_path(str(script))

            run("build", "demo")
            self.assertTrue(any("--output" in cmd and "replay.py" in str(cmd[cmd.index("--python") + 1])
                                for cmd in commands))
            run("pack", "demo", "--version", "V1")
            folder = root / "releases/demo-V1"
            with zipfile.ZipFile(folder / "demo-V1-offline.zip") as z:
                self.assertEqual(z.read("replay.py"), (folder / "replay.py").read_bytes())
                self.assertEqual(z.read("replay.py"), b"frozen replay")
                self.assertEqual(z.read("share/step-01.gif"), b"forum clip")
                self.assertEqual(len(z.namelist()), len(set(z.namelist())))
            for path in (root / "engine/export.py", root / "engine/viewer.css", published / "replay.py",
                         published / "model.blend", published / "share/step-01.gif",
                         root / "build/demo/silent.mp4"):
                before = path.read_bytes()
                path.write_bytes(before + b"!")
                with self.assertRaises(SystemExit):
                    run("pack", "demo", "--version", "V2")
                self.assertFalse((root / "releases/demo-V2").exists(), path)
                path.write_bytes(before)

    def exercise(self, root, previous, fault):
        script = root/"studio.py"
        shutil.copy2(Path(__file__).resolve().parents[1] / "studio.py", script)
        course = root/"courses/demo/demo.json"
        course.parent.mkdir(parents=True)
        course.write_text("{}")
        base = root/"build/demo"

        def populate(folder, label):
            out = folder/"output/demo"
            out.mkdir(parents=True)
            for name in ("lesson.mp4", "index.html", "cover.jpg", "model.blend", "replay.json"):
                (out/name).write_text(label)
            if label=="old":
                (out/"replay.py").write_text(label)
                (out/"build-inputs.json").write_text(label)
                (out/"built.sha256").write_text("old-stamp")
            (out/"share").mkdir()
            (out/"share"/"step-01.gif").write_text(label)
            (folder/"silent.mp4").write_text(label)

        shutil.copytree(Path(__file__).resolve().parents[1] / "engine",root/"engine",
                        ignore=shutil.ignore_patterns("__pycache__"))
        if previous:
            populate(base, "old")

        def mock_run(cmd, cwd, **kwargs):
            if Path(cmd[1]).name == "native_replay.py":
                Path(cmd[-1]).write_text("new")
            if Path(cmd[1]).name == "render.py":
                populate(cwd, "new")
                course.write_text("changed during render")

        blocked = [False]

        def intercept(fn, kind):
            def move(src, dst):
                if dst == base/"silent.mp4" and fault in ("error", "locked_error"):
                    raise PermissionError("video locked")
                if kind == "rename" and src == base/"output" and fault in ("locked", "locked2", "locked_error"):
                    raise PermissionError("folder open in browser")
                if kind == "replace" and fault == "locked2" and dst == base/"output/demo/lesson.mp4" and not blocked[0]:
                    blocked[0] = True
                    raise PermissionError("media in use")
                result = fn(src, dst)
                if ((fault == "old" and src == base/"output") or
                    (fault == "new" and dst == base/"output") or
                    (fault == "commit" and dst == base/"silent.mp4")):
                    raise SystemExit(99)
                return result
            return move

        def run(action):
            with patch.object(sys, "argv", ["studio.py", action, "demo"]), patch("subprocess.run", mock_run):
                runpy.run_path(str(script))

        with patch.object(Path, "rename", intercept(Path.rename, "rename")), patch.object(Path, "replace", intercept(Path.replace, "replace")):
            if fault in ("success", "locked"):
                run("build")
            elif fault in ("error", "locked2", "locked_error"):
                with self.assertRaises(PermissionError):
                    run("build")
            else:
                with self.assertRaises(SystemExit) as caught:
                    run("build")
                self.assertEqual(caught.exception.code, 99)
        if fault in ("old", "new", "commit"):
            run("preview")
        expected = "new" if fault in ("commit", "success", "locked") else "old" if previous else None
        for path in (base/"output/demo/lesson.mp4", base/"silent.mp4", base/"output/demo/share/step-01.gif",
                     base/"output/demo/replay.py"):
            self.assertEqual(path.read_text() if path.exists() else None, expected)
        if expected == "new":
            fingerprint = (base/"output/demo/built.sha256").read_text()
            self.assertEqual(fingerprint, hashlib.sha256(b"{}").hexdigest())
        else:
            stamp = base/"output/demo/built.sha256"
            receipt = base/"output/demo/build-inputs.json"
            self.assertEqual(stamp.read_text() if stamp.exists() else None, "old-stamp" if previous else None)
            self.assertEqual(receipt.read_text() if receipt.exists() else None, "old" if previous else None)
        self.assertFalse(list(base.glob("runs/*/.publishing")))


if __name__ == "__main__":
    unittest.main()
