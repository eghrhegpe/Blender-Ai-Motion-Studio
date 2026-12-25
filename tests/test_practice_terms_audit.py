"""Contract tests for scripts/practice_terms_audit.py (the ambiguity report)."""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import practice_terms_audit as audit


def write(site: Path, rel: str, body: str) -> None:
    path = site / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"<!doctype html><html><body>{body}</body></html>", encoding="utf-8")


class PageKindTest(unittest.TestCase):
    def test_each_learner_surface_has_its_own_kind(self):
        cases = {
            "index.html": "home",
            "courses/index.html": "course-index",
            "courses/cup/index.html": "course-detail",
            "practice/index.html": "practice-center",
            "learn/cup/index.html": "learn-shell",
            "docs/LEARN/index.html": "docs",
            "404.html": "other",
        }
        for rel, kind in cases.items():
            with self.subTest(rel=rel):
                self.assertEqual(audit.page_kind(rel), kind)


class AuditTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.site = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_counts_visible_text_only(self):
        write(self.site, "index.html",
              "<script>const a='离线包';</script><style>.x{content:'离线包'}</style>"
              "<p>可在线跟练</p>")
        report = audit.audit(self.site)
        self.assertEqual(report["capabilities"]["learn"]["terms"], {"可在线跟练": 1})
        self.assertEqual(report["capabilities"]["offline"]["terms"], {})

    def test_retired_wording_on_a_learner_surface_fails_the_gate(self):
        write(self.site, "courses/cup/index.html", "<p>打开在线跟练</p>")
        write(self.site, "docs/NOTES/index.html", "<p>打开在线跟练</p>")
        report = audit.audit(self.site)
        # Only the learner path is gated; the design record may quote the old word.
        self.assertEqual(report["retired"], {"打开在线跟练": ["courses/cup/index.html"]})
        self.assertEqual(report["status"], "ambiguous")

    def test_retired_wording_inside_the_design_record_is_ignored(self):
        write(self.site, "docs/PRACTICE-TERMS.html", "<p>可在线跟练</p>")
        write(self.site, "index.html", "<p>有跟练页</p>")
        self.assertEqual(audit.audit(self.site)["status"], "clear")

    def test_separate_capabilities_are_clear(self):
        write(self.site, "index.html", "<p>在线按键模拟</p>")
        write(self.site, "practice/index.html", "<p>离线 ZIP</p>")
        report = audit.audit(self.site)
        self.assertEqual(report["status"], "clear")

    def test_pages_are_attributed_to_the_surface_that_uses_them(self):
        write(self.site, "courses/cup/index.html", "<p>打开在线跟练</p>")
        write(self.site, "learn/cup/index.html", "<p>打开在线跟练</p>")
        report = audit.audit(self.site)
        self.assertEqual(report["capabilities"]["learn"]["pages"],
                         {"course-detail": 1, "learn-shell": 1})

    def test_strict_exit_code_follows_the_report(self):
        write(self.site, "index.html", "<p>可在线跟练</p>")
        write(self.site, "practice/index.html", "<p>跟练中心</p>")
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            self.assertEqual(audit.main([str(self.site)]), 0)
            self.assertEqual(audit.main([str(self.site), "--strict"]), 1)
        write(self.site, "index.html", "<p>在线按键模拟</p>")
        write(self.site, "practice/index.html", "<p>离线 ZIP</p>")
        with redirect_stdout(io.StringIO()):
            self.assertEqual(audit.main([str(self.site), "--strict"]), 0)

    def test_json_report_is_machine_readable(self):
        write(self.site, "index.html", "<p>可在线跟练</p>")
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            audit.main([str(self.site), "--json"])
        report = json.loads(buffer.getvalue())
        self.assertEqual(report["capabilities"]["learn"]["about"],
                         "浏览器内按招式还原 + 步骤回放，不评分、不读本机 Blender")

    def test_missing_site_is_an_argument_error(self):
        with redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as raised:
            audit.main([str(self.site / "not-built")])
        self.assertEqual(raised.exception.code, 2)


if __name__ == "__main__":
    unittest.main()