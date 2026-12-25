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
from tools.build_procedural_player import build_player
import course_artifacts


class ProceduralSiteTests(unittest.TestCase):
    def test_registered_course_uses_verified_staged_artifact_not_local_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = SiteBuildCase().make_root(tmp)
            SiteBuildCase().write_course(root, "cup", "Cup", 2)
            course, media = fixture(root)
            cid = "test-procedural"
            (root / "courses" / "manifest.json").write_text(json.dumps({"schema": 1, "courses": ["cup", cid]}))
            prefix = f"courses/{cid}/"
            staged = root / "release-assets"
            folder = staged / f"course-{cid}-V1"
            build_player(course, folder)
            index = course_artifacts.record(None, cid, "V1", folder, "ci-artifacts")
            course_artifacts.write_manifest(root / "artifacts.index.json", index)
            site_config = root / "site.json"
            config = json.loads(site_config.read_text())
            config["artifacts_index"] = "artifacts.index.json"
            site_config.write_text(json.dumps(config))
            media.unlink()
            no_stage = site_build.build(root, use_releases=False)
            self.assertIn("暂不提供播放", no_stage[prefix + "index.html"].decode())
            self.assertNotIn(prefix + "lesson.mp4", no_stage)
            public = site_build.build(root, use_releases=False, release_assets=staged)
            self.assertIn('id="player-data"', public[prefix + "index.html"].decode())
            self.assertIn("返回全部课程", public[prefix + "index.html"].decode())
            self.assertEqual(public[prefix + "lesson.mp4"], (folder / "lesson.mp4").read_bytes())
            self.assertNotIn(f"practice/{cid}/index.html", public)
            self.assertEqual(json.loads(public["site-manifest.json"])["procedural"][cid]["state"], "ready")
            (folder / "lesson.mp4").write_bytes(b"wrong bytes")
            corrupted = site_build.build(root, use_releases=False, release_assets=staged)
            self.assertNotIn(prefix + "lesson.mp4", corrupted)
            self.assertIn("暂不提供播放", corrupted[prefix + "index.html"].decode())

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
