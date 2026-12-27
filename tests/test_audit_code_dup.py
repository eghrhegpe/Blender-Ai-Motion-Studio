"""Unit tests for tools/audit_code_dup.py on a synthetic built site."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import audit_code_dup  # noqa: E402

CSS = (
    "body{margin:0;background:#111;color:#eee}\n"
    ".card{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:12px}\n"
    ".card{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:12px}\n"
    + "\n".join(f".rule{i:02d}{{padding:{i}px;margin:{i}px}}" for i in range(12))
    + "\n.x{display:flex;flex-wrap:nowrap;overflow-x:auto}\n"
)
VIEWER_CSS = ".viewer{display:grid;color:#fff}\n" * 10
PLAYER_JS = "window.__player=function(){};\n" * 8


def shell(course_id, course_name, steps=2, chapters=1):
    return (
        "<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
        f"<title>{course_name} 跟练页：当前版本 V1，{steps} 步 {chapters} 章 · Demo</title>"
        f"<style>{CSS}</style></head><body>"
        "<header class=\"site-header\"><nav><a href=\"/\">首页</a><a href=\"/courses/\">课程库</a></nav></header>"
        f"<main><h1>跟练页：{course_name}</h1><p>当前学习 {course_name} V1 · {steps} 步 · {chapters} 章</p>"
        f"<iframe src=\"../../practice/{course_id}/index.html\" title=\"播放器\"></iframe></main>"
        "<footer>空格播放或暂停　·　共享页脚说明文字</footer></body></html>"
    )


PRACTICE_A = (
    "<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
    "<link rel=\"stylesheet\" href=\"../../_viewer/abc/viewer.css\"></head><body><main>"
    "<dialog id=\"movesDialog\"><ol class=\"moves-list\">"
    "<li><button type=\"button\" class=\"move-row\" data-step=\"0\"><span class=\"move-no\">01</span>"
    "<span class=\"move-copy\"><strong>添加立方体</strong>"
    "<span class=\"move-keys\"><span class=\"move-op\"><kbd>Shift+A</kbd><em>打开添加菜单</em></span>"
    "<i>→</i><span class=\"move-op\"><kbd>网格</kbd><em>展开网格</em></span></span>"
    "</span></button></li>"
    "<li><button type=\"button\" class=\"move-row\" data-step=\"1\"><span class=\"move-no\">02</span>"
    "<span class=\"move-copy\"><strong>压薄坐面</strong>"
    "<span class=\"move-keys\"><span class=\"move-op\"><kbd>S</kbd><em>缩放</em></span>"
    "<i>→</i><span class=\"move-op\"><kbd>Z</kbd><em>沿 Z 轴</em></span>"
    "<i>→</i><span class=\"move-op\"><kbd>0.1</kbd></span></span>"
    "</span></button></li>"
    "</ol></dialog>"
    "<aside><h2>01　制作坐面</h2>"
    "<button data-at=\"2.0\" data-d=\"4.5\" data-keys=\"Shift+A → 网格\"><span>添加立方体</span></button>"
    "<button data-at=\"6.5\" data-d=\"2.0\" data-keys=\"S → Z → 0.1\"><span>压薄坐面</span></button>"
    "</aside>"
    "<video id=\"v\" poster=\"cover.jpg\" src=\"lesson.mp4\"></video>"
    "</main><script src=\"lesson.data.js\"></script>"
    "<script src=\"../../_viewer/abc/player.js\"></script></body></html>"
)

LESSON_DATA = (
    'window.MOTION_LESSON_DATA={"schema":1,"title":"甲","chapters":["制作坐面"],"steps":['
    '{"index":0,"chapter":0,"title":"添加立方体","keys":"Shift+A → 网格",'
    '"hints":["打开添加菜单","展开网格"],"at":2.0,"d":4.5},'
    '{"index":1,"chapter":0,"title":"压薄坐面","keys":"S → Z → 0.1",'
    '"hints":["缩放","沿 Z 轴"],"at":6.5,"d":2.0}]};\n'
)

PRACTICE_B = (
    "<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
    "<link rel=\"stylesheet\" href=\"../../_viewer/abc/viewer.css\"></head><body><main>"
    "<p>课程乙的跟练占位内容，播放器脚本共享。</p></main>"
    "<script src=\"../../_viewer/abc/player.js\"></script></body></html>"
)


class AuditCodeDupTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.site = Path(self._tmp.name)
        files = {
            "learn/a/index.html": shell("a", "课程甲"),
            "learn/b/index.html": shell("b", "课程乙"),
            "practice/a/index.html": PRACTICE_A,
            "practice/a/lesson.data.js": LESSON_DATA,
            "practice/a/lesson.mp4": "\x00\x01\x02" * 100,
            "practice/a/cover.jpg": "J" * 50,
            "practice/b/index.html": PRACTICE_B,
            "_viewer/abc/viewer.css": VIEWER_CSS,
            "_viewer/abc/player.js": PLAYER_JS,
        }
        for rel, content in files.items():
            path = self.site / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            if rel.endswith(".mp4") or rel.endswith(".jpg"):
                path.write_bytes(content.encode("latin-1"))
            else:
                path.write_text(content, encoding="utf-8", newline="\n")
        self.files = files

    def tearDown(self):
        self._tmp.cleanup()

    def test_self_cross_page_and_inline_style_layers(self):
        report = audit_code_dup.analyze(self.site, "learn/a/index.html")
        target = report["target"]
        self.assertEqual(target["path"], "learn/a/index.html")
        self.assertEqual(target["bytes"], len(self.files["learn/a/index.html"].encode("utf-8")))
        self.assertGreater(target["sections"]["style"]["share"], 0.5)
        self.assertGreaterEqual(report["self"]["line_duplication"]["extra_line_copies"], 1)
        self.assertGreaterEqual(report["self"]["longest_repeated_substring"]["chars"], 40)
        self.assertGreater(report["self"]["ngram_self_coverage"]["24"], 0.1)

        cross = report["cross_page"]
        self.assertGreater(cross["coverage"]["24"], 0.8)
        self.assertLess(cross["coverage"]["48"], cross["coverage"]["24"] + 0.05)
        joined = "".join(run["text"] for run in cross["unique_runs"])
        self.assertIn("课程甲", joined)
        self.assertNotIn("课程乙", joined)
        self.assertEqual(cross["top_matches"][0]["page"], "learn/b/index.html")
        self.assertEqual(cross["section_coverage"]["style"], 1.0)
        self.assertEqual(cross["section_coverage"]["header"], 1.0)

        inline = report["inline_style"]
        self.assertEqual(inline["pages"], 4)
        self.assertEqual(inline["pages_with_inline_style"], 2)
        self.assertEqual(inline["distinct_inline_styles"], 1)
        self.assertGreater(inline["externalized_gzip_saving_bytes"], 0)
        self.assertAlmostEqual(inline["inline_style_share"],
                               inline["inline_style_bytes"] / inline["html_bytes"])

        site_wide = report["site_wide"]
        self.assertEqual(site_wide["pages"], 4)
        self.assertGreater(site_wide["cross_page_duplicated_share"], 0.5)

    def test_closure_reference_share_and_shared_assets(self):
        report = audit_code_dup.analyze(self.site, "learn/a/index.html", site_wide=False)
        closure = report["closure"]
        self.assertEqual(closure["missing"], [])
        paths = {row["path"] for row in closure["files"]}
        self.assertEqual(paths, {
            "learn/a/index.html", "practice/a/index.html", "practice/a/lesson.data.js",
            "_viewer/abc/viewer.css", "_viewer/abc/player.js",
            "practice/a/lesson.mp4", "practice/a/cover.jpg",
        })
        target_bytes = len(self.files["learn/a/index.html"].encode("utf-8"))
        expected_code = target_bytes + sum(
            len(self.files[rel].encode("utf-8"))
            for rel in ("practice/a/index.html", "practice/a/lesson.data.js",
                        "_viewer/abc/viewer.css", "_viewer/abc/player.js"))
        self.assertEqual(closure["target_bytes"], target_bytes)
        self.assertEqual(closure["code_bytes"], expected_code)
        self.assertEqual(closure["referenced_code_bytes"], expected_code - target_bytes)
        self.assertAlmostEqual(closure["referenced_code_share"],
                               (expected_code - target_bytes) / expected_code)
        self.assertAlmostEqual(closure["closure_to_target_ratio"], expected_code / target_bytes)
        self.assertEqual(closure["media_bytes"], 300 + 50)

        shared = {row["path"]: row for row in closure["shared_assets"]}
        self.assertEqual(set(shared), {"_viewer/abc/viewer.css", "_viewer/abc/player.js"})
        viewer = shared["_viewer/abc/viewer.css"]
        self.assertEqual(viewer["direct_ref_pages"], 2)
        self.assertEqual(viewer["logical_bytes"], len(VIEWER_CSS) * 2)
        self.assertEqual(viewer["saved_bytes"], len(VIEWER_CSS))
        self.assertAlmostEqual(viewer["saved_share"], 0.5)

    def test_semantic_duplication_between_static_markup_and_lesson_data(self):
        report = audit_code_dup.analyze(self.site, "learn/a/index.html", site_wide=False)
        sem = report["semantic"]
        self.assertIsNotNone(sem)
        self.assertEqual(sem["source"], "practice/a/lesson.data.js")
        self.assertEqual(sem["html"], "practice/a/index.html")
        self.assertEqual(sem["steps"], 2)
        self.assertEqual(sem["data_chapters"], 1)
        self.assertEqual(sem["dialog"], {"rows": 2, "title": 2, "hints": 2, "keys": 2})
        self.assertEqual(sem["aside"], {"buttons": 2, "title": 2, "keys": 2, "at": 2, "d": 2})
        titles = len("添加立方体") + len("压薄坐面")
        hints = len("打开添加菜单 → 展开网格") + len("缩放 → 沿 Z 轴")
        keys = len("Shift+A → 网格") + len("S → Z → 0.1")
        self.assertEqual(sem["payload_chars"], titles + hints + keys)
        self.assertEqual(sem["fields"]["title"]["literal_in_html"], 2)
        self.assertEqual(sem["fields"]["keys"]["literal_in_html"], 2)
        self.assertEqual(sem["total_chars_across_stores"], titles * 3 + hints * 2 + keys * 3)
        self.assertEqual(sem["redundant_chars"], titles * 2 + hints + keys * 2)
        self.assertGreater(sem["redundancy_ratio"], 0.5)

    def test_semantic_is_none_without_data_file_and_missing_page_raises(self):
        report = audit_code_dup.analyze(self.site, "learn/b/index.html", site_wide=False)
        self.assertIsNone(report["semantic"])
        with self.assertRaises(FileNotFoundError):
            audit_code_dup.analyze(self.site, "learn/missing/index.html", site_wide=False)

    def test_cli_writes_json_report(self):
        out = self.site / "artifacts" / "report.json"
        with contextlib.redirect_stdout(io.StringIO()):
            code = audit_code_dup.main(
                ["--site", str(self.site), "--page", "learn/a/index.html", "--json-out", str(out)])
        self.assertEqual(code, 0)
        data = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(data["page"], "learn/a/index.html")
        self.assertEqual(data["semantic"]["steps"], 2)
        self.assertIn("site_wide", data)


if __name__ == "__main__":
    unittest.main()
