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
    def test_each_scene_has_its_own_detail_page_and_the_archive_is_untouched(self):
        files = site_build.build(ROOT, use_releases=False)
        data = json.loads((ROOT / site_arachne.CATALOG).read_text(encoding="utf-8"))
        home = files["index.html"].decode()
        courses = files["courses/index.html"].decode()
        gallery = files["arachne/index.html"].decode()
        receipt = json.loads(files["site-manifest.json"])
        # The course catalog is the only way in: no second entry that bypasses it.
        self.assertNotIn('href="arachne/index.html"', home)
        self.assertIn('href="../courses/index.html"', gallery)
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
            # Course card, detail page and player form one chain: card -> detail -> player.
            detail_out = site_arachne.detail_output(wid)
            self.assertIn(f'href="../{detail_out}"', courses)
            detail = files[detail_out].decode()
            self.assertIn(f'<iframe src="../../{base}embed.html"', detail)
            self.assertIn(f'href="../../{base}view.html"', detail)
            for name in ("landscape.mp4", "portrait.mp4", "scene.arcd", "tutorial.zip", "source.zip", "player.html"):
                self.assertIn(f'href="../../{base}{name}"', detail)
            self.assertIn(item["geometry"], detail)
            # One page per work keeps its own claim; the shared template must not merge them.
            for other in data["works"]:
                if other["id"] != wid:
                    self.assertNotIn(other["geometry"], detail)
            derived = files[base + "view.html"].decode()
            back = f'../../../../arachne/{wid}/index.html'
            self.assertIn(f'<a href="{back}">← 返回作品详情</a>', derived)
            self.assertIn(f'<a href="{back}">返回作品详情 · {item["title"]}</a>', derived)
            self.assertNotIn("返回作品画廊", derived)
            self.assertNotIn("返回作品专区", derived)
            self.assertIn('href="../../../../arachne/scene-theme.css"', derived)
            self.assertIn('id="sceneChapter"', derived)
            self.assertIn('id="detailPanel" open', derived)
            self.assertEqual(re.findall(r'<script src="([^"]+)">', derived),
                             ["lesson-steps.js","player.js","../../../../arachne/scene-player.js"])
            # The iframe variant is the same player without its own page header.
            embed = files[base + "embed.html"].decode()
            self.assertNotIn('class="studio-header"', embed)
            self.assertNotIn("<h1>", embed)
            self.assertEqual(re.findall(r'<script src="([^"]+)">', embed),
                             ["lesson-steps.js","player.js","../../../../arachne/scene-player.js"])
            self.assertIn('src="portrait.mp4"', embed)
            self.assertNotIn(f"practice/{wid}/index.html", files)
        # The old gallery address survives as an index of the same three works.
        self.assertEqual(re.findall(r'<article class="arachne-card" id="(n[0-9]+)"', gallery), ["n19", "n20", "n21"])
        for wid in ("n19", "n20", "n21"):
            self.assertIn(f'href="{wid}/index.html"', gallery)
            self.assertIn(f'id="{wid}"', gallery)
        self.assertIn("不计入 Blender 课程数", gallery)
        self.assertIn("GUI", files["arachne/n19/index.html"].decode())
        self.assertIn("GUI", files["arachne/n20/index.html"].decode())
        # The single GUI lesson belongs to N21 only.
        self.assertIn("gui-practice.zip", files["arachne/n21/index.html"].decode())
        self.assertNotIn("gui-practice.zip", files["arachne/n19/index.html"].decode())

    def test_wide_containers_start_in_landscape_through_the_archive_button(self):
        files = site_build.build(ROOT, use_releases=False)
        js = files["arachne/scene-player.js"].decode()
        # 竖屏是归档播放器的默认值，改它要动 tutorial.zip；宽容器只在加载时点一次归档的「横屏」。
        self.assertIn("matchMedia('(min-width:900px)')", js)
        self.assertIn("landscapeButton.click()", js)
        data = json.loads((ROOT / site_arachne.CATALOG).read_text(encoding="utf-8"))
        for item in data["works"]:
            base = f"{site_arachne.ASSET_ROOT}/{item['id']}/"
            self.assertIn('src="portrait.mp4"', files[base + "player.html"].decode())
            for name in ("view", "embed"):
                html = files[f"{base}{name}.html"].decode()
                self.assertIn('id="l"', html)
                self.assertIn('id="sceneChapter"', html)

    def test_embed_page_refuses_to_guess_the_header(self):
        with self.assertRaisesRegex(ValueError, "missing studio header"):
            arachne_scene_presentation.embed_page("<main>no header</main>", "t")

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
