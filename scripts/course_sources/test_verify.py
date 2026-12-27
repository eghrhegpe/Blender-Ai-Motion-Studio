"""Test the boundary for running course checks in Blender."""

import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.course_sources.verify import run_blender_checks


class RunBlenderChecksTest(unittest.TestCase):
    receipt_variable = "MOTION_STUDIO_CHECK_RECEIPT"

    @staticmethod
    def expected_command(page, executable):
        script = Path(__file__).resolve().with_name("blender_checks.py")
        return [
            executable,
            "--background",
            "--factory-startup",
            "--python-exit-code",
            "1",
            "--python",
            str(script),
            "--",
            str(page.resolve()),
        ]

    def write_receipt(self, text):
        def side_effect(*args, **kwargs):
            receipt = Path(kwargs["env"][self.receipt_variable])
            if text is None:
                receipt.unlink(missing_ok=True)
            else:
                receipt.write_text(text, encoding="utf-8")
            return subprocess.CompletedProcess(args[0], 0)

        return side_effect

    def assert_run_arguments(self, run, command):
        run.assert_called_once()
        self.assertEqual(run.call_args.args, (command,))
        kwargs = run.call_args.kwargs
        self.assertEqual(set(kwargs), {"check", "timeout", "env"})
        self.assertTrue(kwargs["check"])
        self.assertEqual(kwargs["timeout"], 120)
        return kwargs["env"]

    def test_runs_checks_in_an_isolated_background_process(self):
        executable = "C:/custom/blender.exe"
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / "source-comparison.html"
            page.write_text("<html></html>", encoding="utf-8")
            command = self.expected_command(page, executable)

            with patch.dict(os.environ, {"MOTION_STUDIO_TEST_SENTINEL": "inherited"}):
                with patch("subprocess.run", side_effect=self.write_receipt("ok")) as run:
                    run_blender_checks(page, executable)

                env = self.assert_run_arguments(run, command)
                receipt = Path(env[self.receipt_variable])
                self.assertEqual(env["MOTION_STUDIO_TEST_SENTINEL"], "inherited")
                self.assertTrue(receipt.is_absolute())
                self.assertNotIn(self.receipt_variable, os.environ)
                self.assertFalse(receipt.exists())
                self.assertTrue(Path(run.call_args.args[0][-1]).is_absolute())

    def test_rejects_a_missing_receipt(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / "source-comparison.html"
            command = self.expected_command(page, "blender")
            with patch("subprocess.run", side_effect=self.write_receipt(None)) as run:
                with self.assertRaises(ValueError):
                    run_blender_checks(page, "blender")

            env = self.assert_run_arguments(run, command)
            self.assertFalse(Path(env[self.receipt_variable]).exists())

    def test_rejects_an_incorrect_receipt(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / "source-comparison.html"
            command = self.expected_command(page, "blender")
            with patch("subprocess.run", side_effect=self.write_receipt("not-ok")) as run:
                with self.assertRaises(ValueError):
                    run_blender_checks(page, "blender")

            env = self.assert_run_arguments(run, command)
            self.assertFalse(Path(env[self.receipt_variable]).exists())

    def test_timeout_cleans_up_even_after_receipt(self):
        def hang(*args, **kwargs):
            self.write_receipt("ok")(*args, **kwargs)
            raise subprocess.TimeoutExpired(args[0], kwargs["timeout"])

        with patch("subprocess.run", side_effect=hang) as run:
            with self.assertRaises(subprocess.TimeoutExpired):
                run_blender_checks(Path("page.html"), "blender")
        receipt = Path(run.call_args.kwargs["env"][self.receipt_variable])
        self.assertFalse(receipt.exists())

    def test_propagates_blender_failure(self):
        failure = subprocess.CalledProcessError(7, "blender")
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / "source-comparison.html"
            command = self.expected_command(page, "blender")

            def fail(*args, **kwargs):
                Path(kwargs["env"][self.receipt_variable]).unlink(missing_ok=True)
                raise failure

            with patch("subprocess.run", side_effect=fail) as run:
                with self.assertRaises(subprocess.CalledProcessError) as raised:
                    run_blender_checks(page, "blender")

            self.assertIs(raised.exception, failure)
            env = self.assert_run_arguments(run, command)
            self.assertFalse(Path(env[self.receipt_variable]).exists())


if __name__ == "__main__":
    unittest.main()
