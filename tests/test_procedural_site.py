# test-suite: unit order=96
"""A procedural page is never a DSL practice page; CI must not expose local media."""
import json
import base64
import hashlib
import shutil
import subprocess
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
    def test_public_name_and_subtitle_only_change_presentation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = SiteBuildCase().make_root(tmp)
            course, media = fixture(root)
            cid = "test-procedural"
            folder = course.parent
            (root / "courses/manifest.json").write_text(json.dumps({"schema": 1, "courses": [cid]}))
            (root / "courses/catalog.json").write_text(json.dumps({"schema": 2, "categories": [
                {"id": "apparel", "title": "服饰"}]}))
            title, subtitle = "海风 & <百褶裙>", "从收腰到 <折褶>"
            (folder / "catalog-entry.json").write_text(json.dumps({
                "category": "apparel", "status": "experiment", "hidden": False,
                "display": title, "subtitle": subtitle}))
            original = course.read_bytes()
            no_stage = site_build.build(root, use_releases=False)
            prefix = f"courses/{cid}/"
            self.assertIn("海风 &amp; &lt;百褶裙&gt;", no_stage[prefix+"index.html"].decode())
            self.assertIn("从收腰到 &lt;折褶&gt;", no_stage[prefix+"index.html"].decode())
            staged = root / "release-assets"
            bundle = staged / f"course-{cid}-V1"
            build_player(course, bundle)
            index = course_artifacts.record(None, cid, "V1", bundle, "ci-artifacts")
            course_artifacts.write_manifest(root / "artifacts.index.json", index)
            config = root / "site.json"
            settings = json.loads(config.read_text()); settings["artifacts_index"] = "artifacts.index.json"
            config.write_text(json.dumps(settings))
            public = site_build.build(root, use_releases=False, release_assets=staged)
            card = public["courses/index.html"].decode()
            html = public[prefix+"index.html"].decode()
            import re
            self.assertIn("海风 &amp; &lt;百褶裙&gt;", card)
            self.assertIn("从收腰到 &lt;折褶&gt;", card)
            self.assertIn("<title>海风 &amp; &lt;百褶裙&gt; · 建模回放</title>", html)
            self.assertIn('<h1 id="title">海风 &amp; &lt;百褶裙&gt;</h1>', html)
            self.assertIn('<p class="course-subtitle">从收腰到 &lt;折褶&gt;</p>', html)
            player_data = json.loads(re.search(r'<script type="application/json" id="player-data">(.*?)</script>', html, re.S).group(1))
            self.assertEqual(player_data["title"], title)
            self.assertIn("原始课程：SYNTHETIC PLAYER TEST / 合成测试", html)
            self.assertEqual(public[prefix+"course.json"], (bundle/"course.json").read_bytes())
            self.assertEqual(json.loads(public[prefix+"course.json"]), json.loads(original))
            self.assertEqual(public[prefix+"lesson.mp4"], media.read_bytes())
            self.assertEqual(course.read_bytes(), original)
            standalone = root / "standalone"
            build_player(course, standalone)
            self.assertIn('<h1 id="title">SYNTHETIC PLAYER TEST / 合成测试</h1>', (standalone/"index.html").read_text())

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

    def test_verified_procedural_poster_drives_catalog_and_first_screen(self):
        """A versioned cover is copied only when verified and the bound film is valid."""
        with tempfile.TemporaryDirectory() as tmp:
            root = SiteBuildCase().make_root(tmp)
            course, media = fixture(root)
            cid = "test-procedural"
            (root / "courses" / "manifest.json").write_text(json.dumps({"schema": 1, "courses": [cid]}))
            staged = root / "release-assets"
            folder = staged / f"course-{cid}-V1"
            build_player(course, folder)
            poster = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a4f0AAAAASUVORK5CYII=")
            (folder / "cover.png").write_bytes(poster)
            index = course_artifacts.record(None, cid, "V1", folder, "ci-artifacts")
            row = index["artifacts"][0]
            row["viewer"]["poster"] = "cover.png"
            row["assets"]["cover.png"] = {"size": len(poster), "sha256": hashlib.sha256(poster).hexdigest()}
            course_artifacts.write_manifest(root / "artifacts.index.json", index)
            sc = root / "site.json"
            cfg = json.loads(sc.read_text()); cfg["artifacts_index"] = "artifacts.index.json"
            sc.write_text(json.dumps(cfg))
            prefix = f"courses/{cid}/"
            public = site_build.build(root, use_releases=False, release_assets=staged)
            self.assertEqual(public[prefix + "poster.png"], poster)
            self.assertIn(f'{cid}/poster.png', public["courses/index.html"].decode())
            self.assertIn('poster.png', public[prefix + "index.html"].decode())
            self.assertEqual(public[prefix+"lesson.mp4"], media.read_bytes())
            (folder / "cover.png").write_bytes(b"wrong")
            broken = site_build.build(root, use_releases=False, release_assets=staged)
            self.assertNotIn(prefix+"poster.png", broken)
            self.assertNotIn(f'{cid}/poster.png', broken["courses/index.html"].decode())
            self.assertEqual(broken[prefix+"lesson.mp4"], media.read_bytes())

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "media tools required")
    def test_intro_asset_is_bound_and_published_independently(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = SiteBuildCase().make_root(tmp)
            course, media = fixture(root)
            cid = "test-procedural"
            (root / "courses" / "manifest.json").write_text(json.dumps({"schema": 1, "courses": [cid]}))
            staged = root / "release-assets"; folder = staged / f"course-{cid}-V1"
            build_player(course, folder)
            geometry = folder / "lesson-geometry.mp4"; geometry.write_bytes(media.read_bytes())
            intro = folder / "lesson-intro.mp4"
            concat = folder / "concat.txt"; concat.write_text("file 'lesson-geometry.mp4'\nfile 'lesson-geometry.mp4'\n")
            subprocess.run(["ffmpeg","-nostdin","-v","error","-f","concat","-safe","1","-i",str(concat),
                            "-map","0:v:0","-c","copy",str(intro)],check=True,timeout=20)
            index = course_artifacts.record(None,cid,"V1",folder,"ci-artifacts")
            row = index["artifacts"][0]
            for role, file in (("geometry",geometry),("intro",intro)):
                payload = file.read_bytes(); row["viewer"][role] = file.name
                row["assets"][file.name] = {"sha256":hashlib.sha256(payload).hexdigest(),"size":len(payload)}
            row["intro_frames"] = 40
            row["intro_source_sha256"] = row["assets"][geometry.name]["sha256"]
            bad = json.loads(json.dumps(index)); bad["artifacts"][0]["intro_source_sha256"] = "0"*64
            with self.assertRaises(ValueError): course_artifacts.validate_manifest(bad,"test")
            course_artifacts.write_manifest(root/"artifacts.index.json",index)
            sc = root/"site.json"; cfg = json.loads(sc.read_text()); cfg["artifacts_index"] = "artifacts.index.json"
            sc.write_text(json.dumps(cfg))
            prefix = f"courses/{cid}/"
            public = site_build.build(root,use_releases=False,release_assets=staged,require_declared_assets=True)
            self.assertEqual(public[prefix+"lesson-intro.mp4"],intro.read_bytes())
            self.assertEqual(public[prefix+"lesson.mp4"],media.read_bytes())
            self.assertIn('src="lesson-intro.mp4"',public[prefix+"index.html"].decode())
            bad_bytes=bytearray(intro.read_bytes());bad_bytes[-1]^=1;intro.write_bytes(bad_bytes)
            with self.assertRaisesRegex(ValueError,"片头教学版"):
                site_build.build(root,use_releases=False,release_assets=staged,require_declared_assets=True)
            fallback=site_build.build(root,use_releases=False,release_assets=staged)
            self.assertNotIn(prefix+"lesson-intro.mp4",fallback)
            self.assertEqual(fallback[prefix+"lesson-geometry.mp4"],geometry.read_bytes())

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
            catalog = local["courses/index.html"].decode()
            card = next(part for part in catalog.split("<article") if "test-procedural/index.html" in part)
            card = card.split("</article>", 1)[0]
            self.assertIn('data-level="procedural"', card)
            self.assertIn("6 次构建", card)
            self.assertIn("源码同步", card)
            self.assertIn("视频教程", card)
            self.assertNotIn("拍摄点", card)
            self.assertNotIn("可在线跟练", card)
            self.assertNotIn('data-level="beginner"', card)
            missing = next(part for part in public["courses/index.html"].decode().split("<article")
                           if "test-procedural/index.html" in part).split("</article>", 1)[0]
            self.assertIn("成片未核验", missing)
            self.assertNotIn("视频教程", missing)
            self.assertNotIn("源码同步", missing)
            self.assertIn("个拍摄点", public[prefix+"index.html"].decode())
            self.assertIn('id="level-unrated"', catalog)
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
