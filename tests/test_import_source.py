# test-suite: unit
"""Pinned inputs must survive cache reuse without trusting filenames."""
import io
import tempfile
import sys
import unittest
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import import_source


class SourceCacheTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cache = Path(tmp.name)
        self.spec = {"sha256": sha256(b"original").hexdigest(), "blob": "b"*40}
        self.source = dict(repository="owner/repo", revision="a"*40, path="测试",
                           files={"src/demo/file.js": self.spec})

    @patch.object(import_source, "urlopen")
    def test_cache_rechecked_offline(self, request):
        request.return_value = io.BytesIO(b"original")
        import_source.fetch(self.source, self.cache, False)
        import_source.fetch(self.source, self.cache, True)
        (self.cache/"src/demo/file.js").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "offline"):
            import_source.fetch(self.source, self.cache, True)
        request.assert_called_once()

    @patch.object(import_source, "urlopen")
    def test_wrong_bytes_never_installed(self, request):
        request.return_value = io.BytesIO(b"wrong")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            import_source.fetch(self.source, self.cache, False)
        self.assertFalse((self.cache/"src/demo/file.js").exists())

    def test_no_branch_or_path_escape(self):
        for changes in ({"revision": "main"}, {"files": {"../file.js": self.spec}}):
            with self.assertRaises(ValueError):
                import_source.fetch(self.source | changes, self.cache, True)

    def test_practice_binds_source_lines_and_escapes_code(self):
        from scripts.course_sources import practice

        name = "src/demo/file.js"
        path = self.cache / name
        path.parent.mkdir(parents=True)
        path.write_text("first\n</pre><script>\n", encoding="utf8")
        source = self.source | dict(adapter="opus-park")
        page = dict(file="park.html", title="乐园", steps=[dict(title="水轮")])
        course = dict(pages=[page])
        study = dict(file=name, title="水轮", lines=[2], parameter="8", reason="等分",
                     exercise="12", answer="4", measurements={})
        with patch.object(practice.park_study, "build", return_value=study):
            practice.attach(course, source, self.cache)
            self.assertEqual(page["practice"]["step"], 1)
            html = practice.card(page, source)
            self.assertIn("#L2", html)
            self.assertIn("&lt;script&gt;", html)
            self.assertNotIn("<script>", html)
            study["lines"] = [0]
            with self.assertRaises(ValueError):
                practice.attach(course, source, self.cache)
            study["file"] = "../file.js"
            with self.assertRaises(ValueError):
                practice.attach(course, source, self.cache)
