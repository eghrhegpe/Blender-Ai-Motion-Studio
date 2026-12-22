# test-suite: unit order=17
"""Regression: the Pages build import chain must not require Pillow (not installed on Pages runner)."""
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


class PagesImportChainTest(unittest.TestCase):
    def test_site_build_imports_with_pillow_blocked(self):
        code = (
            "import sys; sys.modules['PIL'] = None; "
            "sys.path.insert(0, 'scripts'); sys.path.insert(0, 'engine'); "
            "import site_build; print('site-build-import-ok')"
        )
        proc = subprocess.run([sys.executable, "-c", code], cwd=ROOT,
                              capture_output=True, text=True, timeout=30)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("site-build-import-ok", proc.stdout)


if __name__ == "__main__":
    unittest.main()
