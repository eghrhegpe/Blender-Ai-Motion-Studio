"""Checks for the publish() markdown summary in tools/verify.py."""
import importlib.util
from pathlib import Path
import tempfile
import types
import unittest


def load_verify():
    path = Path(__file__).resolve().parents[1] / "tools/verify.py"
    spec = importlib.util.spec_from_file_location("verify_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PublishSummary(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / "build/verification"
        self.run = self.out / "runs/20260101T000000Z-fixture"
        (self.run / "logs").mkdir(parents=True)
        self.verify = load_verify()
        self.verify.ROOT = self.root
        self.verify.OUT = self.out

    def publish(self, rows):
        tasks = [types.SimpleNamespace(name=r["name"], categories=("test",), receipt="")
                 for r in rows]
        status = self.verify.publish(self.run, rows, tasks, {})
        return status, (self.run / "summary.md").read_text(encoding="utf-8")

    def test_slowest_task_is_compact_and_listed_once(self):
        rows = [
            dict(name="L0-syntax", status="pass", seconds=1.25, log="build/verification/runs/r/logs/L0-syntax.log"),
            dict(name="L1-fast", status="pass", seconds=12.5, log="build/verification/runs/r/logs/L1-fast.log"),
            dict(name="L2-replay", status="pass", seconds=3.0, log="build/verification/runs/r/logs/L2-replay.log"),
        ]
        status, md = self.publish(rows)
        self.assertEqual(status, "pass")
        self.assertEqual(md.count("Slowest task:"), 1)
        self.assertIn("Slowest task: L1-fast (12.5s)", md)
        self.assertNotIn("Slowest task: L2-replay", md)

    def test_failure_log_path_added_only_when_missing(self):
        rows = [
            dict(name="L1-fast", status="fail", seconds=2.0),
            dict(name="L2-replay", status="fail", seconds=1.0,
                 log="build/verification/runs/r/logs/L2-replay.log"),
        ]
        status, md = self.publish(rows)
        self.assertEqual(status, "fail")
        expected = "Failure log: " + str((self.run / "logs/L1-fast.log").relative_to(self.root))
        self.assertEqual(md.count(expected), 1)
        self.assertIn("- L1-fast **fail** 2.0s", md)
        self.assertNotIn("L1-fast **fail** 2.0s — None", md)
        self.assertEqual(md.count("Failure log:"), 1)
        self.assertIn("- L2-replay **fail** 1.0s — build/verification/runs/r/logs/L2-replay.log", md)

    def test_errors_already_in_tail_are_not_repeated(self):
        rows = [dict(name="L1-fast", status="fail", seconds=4.0,
                     log="build/verification/runs/r/logs/L1-fast.log",
                     errors=["FAIL: test_a", "AssertionError: late"],
                     tail="FAIL: test_a\nAssertionError: late")]
        _, md = self.publish(rows)
        self.assertEqual(md.count("FAIL: test_a"), 1)
        self.assertNotIn("  - FAIL: test_a", md)

        rows[0]["errors"] = ["ERROR: earlier", "FAIL: test_a"]
        _, md = self.publish(rows)
        self.assertEqual(md.count("ERROR: earlier"), 1)
        self.assertIn("  - ERROR: earlier", md)
        self.assertEqual(md.count("FAIL: test_a"), 1)


if __name__ == "__main__":
    unittest.main()