"""Test the boundary for running course checks in Blender."""

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.course_sources.verify import run_blender_checks


class RunBlenderChecksTest(unittest.TestCase):
    def test_runs_checks_in_an_isolated_background_process(self):
        executable = "C:/custom/blender.exe"
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / "source-comparison.html"
            page.write_text("<html></html>", encoding="utf-8")
            script = Path(__file__).resolve().with_name("blender_checks.py")
            command = [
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

            with patch("subprocess.run") as run:
                run_blender_checks(page, executable)

            run.assert_called_once_with(command, check=True)
            self.assertTrue(Path(run.call_args.args[0][-1]).is_absolute())

    def test_propagates_blender_failure(self):
        failure = subprocess.CalledProcessError(7, "blender")
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / "source-comparison.html"
            with patch("subprocess.run", side_effect=failure) as run:
                with self.assertRaises(subprocess.CalledProcessError) as raised:
                    run_blender_checks(page, "blender")

            self.assertIs(raised.exception, failure)
            run.assert_called_once()


if __name__ == "__main__":
    unittest.main()
