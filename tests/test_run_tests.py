"""Runner coverage without Blender: inject results at the suite boundary."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import run_tests


class RunnerTests(unittest.TestCase):
    def exercise(self, args=(), failures=()):
        calls = []

        def run(label, command, cwd=run_tests.ROOT, required=True):
            calls.append((label, required))
            return (False if required else None) if label in failures else True

        out = StringIO()
        with (patch.object(sys, "argv", ["run_tests.py", *args]),
              patch.object(run_tests, "find_blender", return_value="fixture-blender"),
              patch.object(run_tests, "browser_launch_options", return_value={}),
              patch.object(run_tests, "run", side_effect=run),
              patch.object(run_tests, "browser_smoke", side_effect=lambda: run("browser smoke", [])),
              redirect_stdout(out)):
            code = run_tests.main()
        return code, calls, out.getvalue()

    def test_native_failure_keeps_other_suites_visible_and_fails(self):
        rc, calls, out = self.exercise(("--keep-going", "--browser", "--full", "--share", "--research"),
                                        {"test_native_replay.py"})
        self.assertEqual(rc, 1)
        self.assertIn(("test_bow_transfer.py", True), calls)
        self.assertIn(("test_share.py", True), calls)
        self.assertIn(("browser smoke", True), calls)
        self.assertIn(("full lessons", True), calls)
        self.assertIn("FAIL  test_native_replay.py", out)
        self.assertIn("PASS  browser smoke", out)

    def test_advisory_and_strict_docs_preserve_their_exit_statuses(self):
        for opts, rc, state in [((), 0, "WARN"), (("--keep-going", "--strict-docs"), 1, "FAIL")]:
            with self.subTest(opts=opts):
                result, calls, out = self.exercise(opts, {"test_docs.py"})
                self.assertEqual(result, rc)
                self.assertIn(("test_course.py", True), calls)
                self.assertNotIn(("test_share.py", True), calls)
                self.assertIn(f"{state}  test_docs.py", out)

    def test_strict_perf_stays_blocking_with_keep_going(self):
        codes = []
        for flags in [("--keep-going",), ("--keep-going", "--strict-perf")]:
            rc, calls, out = self.exercise(flags, {"test_perf_contract.py"})
            codes.append(rc)
            self.assertIn(("test_course.py", True), calls)
            self.assertNotIn(("browser smoke", True), calls)
            self.assertNotIn(("test_share.py", True), calls)
        self.assertEqual(codes, [0, 1])

    def test_default_fail_fast_leaves_later_suites_unrun(self):
        rc, calls, out = self.exercise(("--browser",), {"test_native_replay.py"})
        self.assertEqual(rc, 1)
        self.assertEqual(calls[-1], ("test_native_replay.py", True))
        self.assertIn("SKIP  browser smoke", out)
        self.assertIn("Stopped at the first failure", out)
