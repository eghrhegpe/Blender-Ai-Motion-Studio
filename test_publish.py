"""Exercise the real CLI and filesystem without spending time rendering."""
from pathlib import Path
import hashlib, runpy, shutil, sys, tempfile, unittest
from unittest.mock import patch


class PublishTest(unittest.TestCase):
    def test_publish(self):
        for previous in (False, True):
            for fault in ("error", "old", "new", "commit", "success"):
                if fault == "old" and not previous:
                    continue
                with self.subTest(previous=previous, fault=fault), tempfile.TemporaryDirectory() as tmp:
                    self.exercise(Path(tmp).resolve(), previous, fault)

    def exercise(self, root, previous, fault):
        script = root/"studio.py"
        shutil.copy2(Path(__file__).with_name("studio.py"), script)
        course = root/"courses/demo/demo.json"
        course.parent.mkdir(parents=True)
        course.write_text("{}")
        base = root/"build/demo"

        def populate(folder, label):
            out = folder/"output/demo"
            out.mkdir(parents=True)
            (out/"lesson.mp4").write_text(label)
            (folder/"silent.mp4").write_text(label)

        if previous:
            populate(base, "old")

        def mock_run(cmd, cwd, **kwargs):
            if Path(cmd[1]).name == "render.py":
                populate(cwd, "new")
                course.write_text("changed during render")

        def intercept(fn):
            def move(src, dst):
                if dst == base/"silent.mp4" and fault == "error":
                    raise PermissionError("video locked")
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

        with patch.object(Path, "rename", intercept(Path.rename)), patch.object(Path, "replace", intercept(Path.replace)):
            if fault == "success":
                run("build")
            elif fault == "error":
                with self.assertRaises(PermissionError):
                    run("build")
            else:
                with self.assertRaises(SystemExit) as caught:
                    run("build")
                self.assertEqual(caught.exception.code, 99)
        if fault in ("old", "new", "commit"):
            run("preview")
        expected = "new" if fault in ("commit", "success") else "old" if previous else None
        for path in (base/"output/demo/lesson.mp4", base/"silent.mp4"):
            self.assertEqual(path.read_text() if path.exists() else None, expected)
        if expected == "new":
            fingerprint = (base/"output/demo/built.sha256").read_text()
            self.assertEqual(fingerprint, hashlib.sha256(b"{}").hexdigest())
        self.assertFalse(list(base.glob("runs/*/.publishing")))


if __name__ == "__main__":
    unittest.main()
