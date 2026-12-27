# test-suite: helper
"""Portfolio media contract: exact roles, no invisible broken movie source."""
from pathlib import Path
from tempfile import TemporaryDirectory
from hashlib import sha256
import json
import re
try:
    from .site_build_support import SiteBuildCase, ROOT, site_build
except ImportError:
    from site_build_support import SiteBuildCase, ROOT, site_build
import arachne_scene_presentation
import site_arachne


class ArachneGalleryTests(SiteBuildCase):
    def test_published_player_dependencies_and_course_separation(self):
        files = site_build.build(ROOT, use_releases=False)
        data = json.loads((ROOT / site_arachne.CATALOG).read_text(encoding="utf-8"))
        gallery = files["arachne/index.html"].decode()
        home = files["index.html"].decode()
        receipt = json.loads(files["site-manifest.json"])
        self.assertIn('href="arachne/index.html"', home)
        self.assertEqual(gallery.count('class="arachne-card"'), len(data["works"]))
        self.assertNotIn("<script", gallery)
        self.assertIn(site_arachne.CATALOG, receipt["inputs"])
        plan = site_build.Plan(ROOT, site_build.load_manifest(ROOT), None)
        for item in data["works"]:
            wid = item["id"]
            self.assertNotIn(wid, plan.course_ids)
            base = f"{site_arachne.ASSET_ROOT}/{wid}/"
            for role in item["files"]:
                name = base + role
                self.assertIn(name, files)
                self.assertEqual(receipt["inputs"][name], item["files"][role]["sha256"])
                self.assertEqual(sha256(files[name]).hexdigest(), item["files"][role]["sha256"])
            html = files[base + "player.html"].decode()
            for path in ("portrait.mp4", "landscape.mp4", "tutorial.zip", "player.css", "player.js", "lesson-steps.js"):
                self.assertIn(base + path, files)
                if path == "landscape.mp4":
                    self.assertIn("switchFormat('landscape')", files[base + "player.js"].decode())
                else:
                    self.assertIn(path, html + files[base + "player.js"].decode())
            self.assertIn(f"../{base}player.html", gallery)
            self.assertIn(f"../{base}view.html", gallery)
            derived = files[base+"view.html"].decode()
            gallery_link = f'../../../../arachne/index.html#{wid}'
            self.assertIn(f'<a href="{gallery_link}">← 返回作品画廊</a>', derived)
            self.assertIn(f'<a href="{gallery_link}">返回作品画廊 · {item["title"]}</a>', derived)
            self.assertNotIn('>← 课程</a>', derived)
            self.assertNotIn('>返回作品专区</a>', derived)
            self.assertIn('href="../../../../arachne/scene-theme.css"', derived)
            self.assertIn('id="sceneChapter"', derived)
            self.assertIn('id="detailPanel" open', derived)
            self.assertEqual(re.findall(r'<script src="([^"]+)">', derived),
                             ["lesson-steps.js","player.js","../../../../arachne/scene-player.js"])
            self.assertIn("var(--primary)", files["arachne/scene-player.css"].decode())
            theme = json.loads((ROOT/"engine/themes/studio.json").read_text(encoding="utf-8"))
            self.assertIn("--primary:"+theme["colors"]["primary"], files["arachne/scene-theme.css"].decode())
            self.assertNotIn(f"practice/{wid}/index.html", files)
        self.assertIn("GUI", gallery)
        self.assertIn("不计入 Blender 课程数", gallery)

    def test_gallery_return_anchor_is_escaped(self):
        self.assertEqual(arachne_scene_presentation.gallery_anchor({"id": "a#b?c"}), "a%23b%3Fc")

    def test_missing_tampered_or_unknown_gallery_asset_blocks_build(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / site_arachne.ASSET_ROOT / "n99"
            folder.mkdir(parents=True)
            names = {}
            for name in site_arachne.REQUIRED:
                raw = (b'<script src="lesson-steps.js"></script><script src="player.js"></script>'
                       b'<video src="portrait.mp4"></video><a href="tutorial.zip">zip</a>'
                       b'<a href="../../../../arachne/index.html">back</a>'
                       if name == "player.html" else b"fixture")
                (folder / name).write_bytes(raw)
                names[name] = {"size": len(raw), "sha256": sha256(raw).hexdigest()}
            doc = {"schema": 1, "works": [{"id": "n99", "title": "fixture", "subtitle": "fixture",
                    "description": "fixture", "geometry": "fixture", "parts": 1,
                    "chapters": 1, "duration": 1, "files": names}]}
            manifest = root / site_arachne.CATALOG
            manifest.write_text(json.dumps(doc))
            conf = {"source": site_arachne.CATALOG}
            self.assertEqual(len(site_arachne.read_gallery(root, conf)), 1)
            (folder / "landscape.mp4").write_bytes(b"mutated")
            with self.assertRaisesRegex(ValueError, "asset mismatch"):
                site_arachne.read_gallery(root, conf)
            (folder / "landscape.mp4").unlink()
            with self.assertRaisesRegex(ValueError, "missing/escaping"):
                site_arachne.read_gallery(root, conf)
            (folder / "landscape.mp4").write_bytes(b"fixture")
            doc["works"][0]["files"]["../escape.mp4"] = names["landscape.mp4"]
            manifest.write_text(json.dumps(doc))
            with self.assertRaisesRegex(ValueError, "missing/unknown"):
                site_arachne.read_gallery(root, conf)
