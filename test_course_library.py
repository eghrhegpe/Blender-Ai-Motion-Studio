import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("course_library.py")


class CourseLibraryTest(unittest.TestCase):
    def test_clean_checkout_shows_sources_without_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            html = self.generate(base)
            self.assertIn("杯子 &amp; 茶", html)
            self.assertIn("尚无本地发布包", html)
            self.assertNotIn("href=", html)
            self.assertNotIn(str(base), html)

    def test_release_versions_sort_numerically_and_only_existing_files_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for name in ("cup-V9", "cup-V10", "cup-V10.1", "cup-V99-draft", "old-prop-V2"):
                release = base / "成品 space" / name
                release.mkdir(parents=True)
                (release / "index.html").write_text("viewer", encoding="utf-8")
                (release / "lesson.mp4").touch()
                (release / (name + "-offline.zip")).touch()
            latest = base / "成品 space/cup-V10.1"
            (latest / "build-inputs.json").write_text("{invalid", encoding="utf-8")
            (latest / "model.blend").touch()
            (latest / "lesson.mp4").unlink()
            (latest / "share/vertical").mkdir(parents=True)
            (latest / "share/vertical/full.mp4").touch()
            html = self.generate(base)
            self.assertLess(html.index("cup-V10/"), html.index("cup-V9/"))
            self.assertIn("旧版或未附构建回执", html)
            self.assertIn("文件不齐", html)
            self.assertIn("cup-V10.1/model.blend", html)
            self.assertIn("cup-V10.1/share/vertical/full.mp4", html)
            self.assertNotIn("cup-V10.1/lesson.mp4", html)
            self.assertNotIn("cup-V99-draft", html)
            self.assertIn("old-prop-V2/index.html", html)
            self.assertNotIn(str(base), html)

    def test_refuses_to_overwrite_other_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            target = base / "成品 space"
            target.mkdir()
            index = target / "index.html"
            index.write_bytes(b"my original index")
            with self.assertRaises(subprocess.CalledProcessError):
                self.generate(base)
            self.assertEqual(index.read_bytes(), b"my original index")

    def generate(self, base):
        courses = base / "courses/cup"
        courses.mkdir(parents=True)
        (courses / "cup.json").write_text('{"title":"杯子 & 茶"}', encoding="utf-8")
        target = base / "成品 space"
        subprocess.run([sys.executable, str(SCRIPT), "--courses", str(courses.parent),
                        "--dest", str(target)], check=True, cwd=base, capture_output=True)
        return (target / "index.html").read_text(encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
