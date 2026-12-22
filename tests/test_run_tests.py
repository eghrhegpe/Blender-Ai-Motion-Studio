"""Runner coverage without Blender: inject results at the suite boundary."""
from contextlib import redirect_stderr, redirect_stdout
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

    def test_fast_gate_runs_only_docs_site_and_units_without_probing_blender(self):
        calls = []

        def run(label, command, cwd=run_tests.ROOT, required=True):
            calls.append((label, required))
            return True

        out = StringIO()
        with (patch.object(sys, "argv", ["run_tests.py", "--fast"]),
              patch.object(run_tests, "find_blender", side_effect=AssertionError("fast gate must not probe Blender")),
              patch.object(run_tests, "browser_launch_options", side_effect=AssertionError("fast gate must not probe browsers")),
              patch.object(run_tests, "run", side_effect=run),
              redirect_stdout(out)):
            rc = run_tests.main()
        self.assertEqual(rc, 0)
        self.assertEqual(calls, [("test_docs.py", True), ("test_site_build.py", True), ("unit tests", True)])
        self.assertIn("Fast gate", out.getvalue())
        self.assertNotIn("Blender:", out.getvalue())

    def test_fast_gate_is_blocking_and_keep_going_keeps_failure_visible(self):
        rc, calls, out = self.exercise(("--fast",), {"test_site_build.py"})
        self.assertEqual(rc, 1)
        self.assertEqual(calls, [("test_docs.py", True), ("test_site_build.py", True)])
        self.assertIn("FAIL  test_site_build.py", out)
        rc, calls, out = self.exercise(("--fast", "--keep-going"), {"test_site_build.py"})
        self.assertEqual(rc, 1)
        self.assertEqual(calls, [("test_docs.py", True), ("test_site_build.py", True), ("unit tests", True)])
        self.assertIn("PASS  unit tests", out)

    def test_fast_gate_rejects_opt_in_suites(self):
        for flag in ("--browser", "--full", "--share", "--research", "--all"):
            with self.subTest(flag=flag):
                with self.assertRaises(SystemExit), redirect_stderr(StringIO()):
                    self.exercise(("--fast", flag))

    def test_geometry_gate_is_narrow_and_does_not_probe_blender(self):
        calls = []

        def run(label, command, cwd=run_tests.ROOT, required=True):
            calls.append((label, command, required))
            return True

        out = StringIO()
        with (patch.object(sys, "argv", ["run_tests.py", "--geometry"]),
              patch.object(run_tests, "find_blender", side_effect=AssertionError("geometry gate must not probe Blender")),
              patch.object(run_tests, "browser_launch_options", side_effect=AssertionError("geometry gate must not probe browsers")),
              patch.object(run_tests, "run", side_effect=run),
              redirect_stdout(out)):
            rc = run_tests.main()
        self.assertEqual(rc, 0)
        self.assertEqual([c[0] for c in calls], ["geometry proof tests"])
        command = calls[0][1]
        self.assertIn("tests.test_vessel_stress_generalization", command)
        self.assertIn("tests.test_vessel_geometry", command)
        self.assertNotIn("tests.test_publish", command)
        self.assertIn("Geometry gate", out.getvalue())
        self.assertNotIn("Blender:", out.getvalue())
        for flag in ("--fast", "--browser", "--all"):
            with self.subTest(flag=flag):
                with self.assertRaises(SystemExit), redirect_stderr(StringIO()):
                    self.exercise(("--geometry", flag))
