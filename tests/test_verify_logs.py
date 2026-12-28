"""Failure-log excerpt checks for tools.verify.execute."""
import sys
import tempfile
import unittest
from pathlib import Path

from tools import verify


class FailureLogExcerpt(unittest.TestCase):
    def run_failed(self, script):
        tmp = tempfile.TemporaryDirectory(dir=verify.ROOT)
        self.addCleanup(tmp.cleanup)
        run = Path(tmp.name)
        (run / "logs").mkdir()
        task = verify.Task("sample", ["-c", script])
        row = verify.execute(task, run, [sys.executable, "-c", script])
        self.assertEqual(row["status"], "fail")
        return row

    def test_tail_lines_surface_when_no_marker(self):
        row = self.run_failed(
            "import sys\nprint('starting checks')\nprint('detail: widget count 3 != 4')\nsys.exit(2)")
        self.assertEqual(len(row["errors"]), 2)
        self.assertEqual(row["errors"][-1], "detail: widget count 3 != 4")
        self.assertIn("detail: widget count 3 != 4", row["tail"])

    def test_huge_line_is_bounded_and_later_errors_are_found(self):
        row = self.run_failed(
            "import sys\nsys.stdout.buffer.write(b'ERROR:' + b'x' * 5000000 + b'\\nFAIL: next\\n'); "
            "sys.exit(1)")
        self.assertEqual(len(row["errors"]), 2)
        self.assertTrue(row["errors"][0].startswith("ERROR:"))
        self.assertLessEqual(len(row["errors"][0]), 160)
        self.assertEqual(row["errors"][1], "FAIL: next")
        self.assertLessEqual(len(row["tail"]), 700)
        self.assertTrue(all(len(line) <= 180 for line in row["tail"].splitlines()))

    def test_error_list_is_capped(self):
        row = self.run_failed(
            "import sys\n[print('ERROR: failure %d' % i) for i in range(10)]\nsys.exit(1)")
        self.assertEqual(row["errors"], ["ERROR: failure %d" % i for i in range(4)])


if __name__ == "__main__":
    unittest.main()