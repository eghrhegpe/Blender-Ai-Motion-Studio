# test-suite: unit
"""Course document manifest discovery regression tests."""
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from course_docs import discover


class CourseDocsTest(unittest.TestCase):
    def test_directory_named_docs_is_rejected_as_manifest(self):
        with TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "courses" / "example" / "DOCS.md"
            manifest.mkdir(parents=True)
            with self.assertRaisesRegex(ValueError, "expected a regular file"):
                discover(tmp)


if __name__ == "__main__":
    unittest.main()
