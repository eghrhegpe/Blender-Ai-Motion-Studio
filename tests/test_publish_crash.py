# test-suite: unit order=2
"""Abrupt death tests for the file-level publish fallback (no rendering)."""
from pathlib import Path
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import unittest


CHILD = r"""
from pathlib import Path
import os, runpy, subprocess, sys
from unittest.mock import patch

script, scenario, action = sys.argv[1:]
root = Path(script).parent
base = root / "build/demo"
live = base / "output/demo"
sys.argv = [script, action, "demo"]
rename, replace, write = Path.rename, Path.replace, Path.write_text

def render(cmd, cwd, **kwargs):
    if Path(cmd[1]).name == "native_replay.py":
        Path(cmd[-1]).write_text("new replay")
    elif Path(cmd[1]).name == "render.py":
        out = cwd / "output/demo"
        out.mkdir(parents=True)
        for name in ("index.html", "lesson.mp4", "cover.jpg", "model.blend", "replay.json"):
            (out / name).write_text("new " + name)
        (out / "share").mkdir()
        (out / "share/full.webp").write_text("new share")
        (out / "new.txt").write_text("new only")
        (cwd / "silent.mp4").write_text("new silent")

def locked(src, dst):
    if action == "build" and src == base / "output":
        raise PermissionError("simulate Windows holding the output directory")
    return rename(src, dst)

def crash_write(path, value, *args, **kwargs):
    result = write(path, value, *args, **kwargs)
    if scenario == "prepare" and (value == "files" or path.name == ".files-journal.tmp"):
        os._exit(91)
    return result

def crash_replace(src, dst):
    result = replace(src, dst)
    from_backup = src.parent.name in ("previous", "file-backup")
    to_backup = dst.parent.name in ("previous", "file-backup")
    if ((scenario == "old-saved" and src == live / "lesson.mp4" and to_backup)
        or (scenario == "journal-ready" and dst.name == ".files-journal.json")
        or (scenario == "old-extra-saved" and src == live / "obsolete.bin"
            and dst.parent.name in ("previous", "file-backup"))
        or (scenario == "restore-new" and src == live / "lesson.mp4"
            and dst.parent.parent.name == "output")
        or (scenario == "new-live" and dst == live / "new.txt")
        or (scenario == "all-live" and dst == live / "built.sha256")
        or (scenario == "restore-old" and from_backup and dst == live / "lesson.mp4")
        or (scenario == "commit" and dst == base / "silent.mp4")):
        os._exit(91)
    return result

with patch.object(Path, "rename", locked), patch.object(Path, "replace", crash_replace), \
     patch.object(Path, "write_text", crash_write), patch.object(subprocess, "run", render):
    runpy.run_path(script)
"""


class CrashTest(unittest.TestCase):
    def test_process_death_and_restart(self):
        script = Path(__file__).resolve().parents[1] / "studio.py"
        scenarios = ("prepare", "journal-ready", "old-saved", "new-live", "all-live",
                     "old-extra-saved", "restore-new", "restore-old", "commit")
        for scenario in scenarios:
            with self.subTest(scenario=scenario), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp).resolve()
                shutil.copy2(script, root / "studio.py")
                (root / "engine").mkdir()
                shutil.copy2(script.with_name("engine") / "toolchain.py", root / "engine" / "toolchain.py")
                shutil.copy2(script.with_name("engine") / "course_lock.py", root / "engine" / "course_lock.py")
                shutil.copy2(script.with_name("engine") / "errors.py", root / "engine" / "errors.py")
                (root / "courses/demo").mkdir(parents=True)
                (root / "courses/demo/demo.json").write_text("{}")
                base = root / "build/demo"
                live = base / "output/demo"
                (live / "share").mkdir(parents=True)
                for file in ("index.html", "lesson.mp4", "cover.jpg", "model.blend", "replay.py",
                             "replay.json", "build-inputs.json", "built.sha256",
                             "share/old.gif", "obsolete.bin", "extra-obsolete.bin", "placed.json"):
                    (live / file).write_text("old " + file)
                (base / "silent.mp4").write_text("old silent")

                def snapshot():
                    return {p.relative_to(base).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                            for p in [base / "silent.mp4", *live.rglob("*")] if p.is_file()}

                def run(fault, action, rc):
                    result = subprocess.run(
                        [sys.executable, "-c", CHILD, str(root / "studio.py"), fault, action],
                        capture_output=True, timeout=20,
                    )
                    self.assertEqual(result.returncode, rc, result.stderr.decode(errors="replace"))
                    if rc == 91 and not Path("/proc/self/ns/pid").exists():
                        # Without PID namespaces the crash leaves a live-looking
                        # heartbeat. Simulate expiry, keeping the real lock in place.
                        os.utime(base / ".lock", (1, 1))

                before = snapshot()
                twice = scenario.startswith("restore-")
                run("all-live" if twice else scenario, "build", 91)
                if twice:
                    run(scenario, "preview", 91)
                expected = snapshot() if scenario == "commit" else before
                run("none", "preview", 0)
                self.assertEqual(snapshot(), expected)
                run("none", "preview", 0)
                self.assertEqual(snapshot(), expected)
                self.assertFalse(list(base.glob("runs/*/.publishing")))
                if scenario == "commit":
                    self.assertEqual((live / "lesson.mp4").read_text(), "new lesson.mp4")
                    self.assertTrue((live / "share/full.webp").is_file())
                    self.assertFalse((live / "obsolete.bin").exists())


if __name__ == "__main__":
    unittest.main()
