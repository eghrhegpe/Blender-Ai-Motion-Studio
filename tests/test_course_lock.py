# test-suite: unit order=24
"""Cross-process course lock: exclusive create, heartbeat ownership, stale takeover."""
from pathlib import Path
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'engine'))
from course_lock import LockHeld, STALE_SECONDS, course_lock


class CourseLockTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name)/".lock"

    def tearDown(self):
        self.temp.cleanup()

    def test_second_run_is_rejected_and_release_removes_only_own_lock(self):
        with course_lock(self.path, "block", "build"):
            self.assertTrue(self.path.exists())
            with self.assertRaises(LockHeld) as caught:
                with course_lock(self.path, "block", "preview"):
                    self.fail("second run entered while lock was held")
            self.assertIn("Another studio run is using block", str(caught.exception))
        self.assertFalse(self.path.exists())

        with course_lock(self.path, "block", "build"):
            self.path.write_text('{"token":"other"}', encoding="utf8")
        self.assertTrue(self.path.exists(), "a lock taken over by another owner must survive")

    def test_abandoned_lock_is_taken_over_after_stale_window(self):
        self.path.write_text("pid 1 preview started 00:00:00", encoding="utf8")
        old = time.time() - STALE_SECONDS - 5
        os.utime(self.path, (old, old))
        with course_lock(self.path, "block", "build"):
            self.assertIn('"action": "build"', self.path.read_text(encoding="utf8"))
        self.assertFalse(self.path.exists())

    def test_fresh_foreign_lock_still_blocks(self):
        # A holder in another container cannot share flock; only the file itself is visible.
        self.path.write_text("pid 99 build started 01:02:03", encoding="utf8")
        with self.assertRaises(LockHeld):
            with course_lock(self.path, "block", "build"):
                self.fail("fresh foreign lock was ignored")

    def test_dead_owner_in_same_namespace_is_taken_over_immediately(self):
        if not Path("/proc/self/ns/pid").exists():
            self.skipTest("PID namespaces are Linux-only")
        import subprocess
        child = subprocess.Popen([sys.executable, "-c", "pass"])
        child.wait()
        owner = '{"pid": %d, "action": "build", "clock": "01:02:03", "host": "x", "pidns": "%s", "token": "old"}' % (
            child.pid, os.readlink("/proc/self/ns/pid"))
        self.path.write_text(owner, encoding="utf8")
        with course_lock(self.path, "block", "preview"):
            pass
        self.assertFalse(self.path.exists())


if __name__ == "__main__":
    unittest.main()