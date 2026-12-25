# test-suite: unit order=96
"""A procedural page is never a DSL practice page; CI must not expose local media."""
import json
from pathlib import Path
import tempfile
import unittest
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.site_build_support import SiteBuildCase, site_build
from tests.test_procedural_player import fixture


class ProceduralSiteTests(unittest.TestCase):
    def test_explicit_local_course_and_fail_closed_public_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = SiteBuildCase().make_root(tmp)
            SiteBuildCase().write_course(root, "cup", "Cup", 2)
            course, media = fixture(root)
            (root / "courses" / "manifest.json").write_text(json.dumps({"schema": 1, "courses": ["cup"]}))
            prefix = "courses/test-procedural/"
            base = site_build.build(root, use_releases=False)
            self.assertNotIn(prefix + "index.html", base)
            public = site_build.build(root, use_releases=False, extra_courses=["test-procedural"])
            self.assertNotIn(prefix + "lesson.mp4", public)
            self.assertIn("暂不提供播放", public[prefix + "index.html"].decode())
            local = site_build.build(root, use_releases=True, extra_courses=["test-procedural"])
            self.assertEqual(local[prefix + "lesson.mp4"], media.read_bytes())
            self.assertIn('id="player-data"', local[prefix + "index.html"].decode())
            self.assertIn("6 个记录事件", local["courses/index.html"].decode())
            self.assertEqual(local["courses/cup/index.html"], base["courses/cup/index.html"])
            self.assertNotIn("practice/test-procedural/index.html", local)
            manifest = json.loads(local["site-manifest.json"])
            self.assertEqual(manifest["procedural"]["test-procedural"]["state"], "ready")
            media.write_bytes(b"wrong video")
            corrupt = site_build.build(root, use_releases=True, extra_courses=["test-procedural"])
            self.assertNotIn(prefix + "lesson.mp4", corrupt)
            self.assertEqual(json.loads(corrupt["site-manifest.json"])["procedural"]["test-procedural"]["state"],
                             "invalid_evidence")


if __name__ == "__main__":
    unittest.main()
