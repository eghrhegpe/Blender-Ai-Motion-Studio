# test-suite: helper
"""Deterministic build, manifest receipt, metadata and CLI contracts.

Runnable directly or imported by tests/test_site_build.py; shared fixtures live in
site_build_support.py. Not auto-added to fast gate (compatibility aggregator stays audited).
"""
try:
    from .site_build_support import *
except ImportError:  # direct execution: python tests/test_site_*.py
    from site_build_support import *



class SiteManifestContractTest(SiteBuildCase):

    def test_repo_site_is_deterministic_and_every_internal_link_resolves(self):
        first = site_build.build(ROOT, use_releases=False)
        second = site_build.build(ROOT, use_releases=False)
        self.assertEqual(first, second)
        self.assertIn("index.html", first)
        self.assertIn("courses/index.html", first)
        self.assertIn("docs/SITE.html", first)
        self.assertIn("404.html", first)
        self.assertIn("sitemap.xml", first)
        self.assertIn("robots.txt", first)
        self.assertIn("docs/media/bow-preview.gif", first)
        catalog = course_catalog.read(ROOT / "courses")
        for cid, entry in catalog["courses"].items():
            if entry.get("hidden"):
                self.assertNotIn(f"courses/{cid}/index.html", first, f"hidden course page emitted: {cid}")
            else:
                self.assertIn(f"courses/{cid}/index.html", first, f"missing page for {cid}")

        pages = {rel: parse(data.decode("utf-8")) for rel, data in first.items() if rel.endswith(".html")}
        checked = 0
        for rel, (ids, links) in pages.items():
            for href in links:
                parts = urlsplit(href)
                if parts.scheme or href.startswith("//"):
                    continue
                target = (posixpath.normpath(posixpath.join(posixpath.dirname(rel), unquote(parts.path)))
                          if parts.path else rel)
                checked += 1
                self.assertTrue(target in first, f"{rel} -> {href}: target missing ({target})")
                if parts.fragment and target.endswith(".html"):
                    self.assertIn(unquote(parts.fragment), pages[target][0], f"{rel} -> {href}: anchor missing")
        self.assertGreater(checked, 200)
        for rel, data in first.items():
            if rel.endswith(".html"):
                html = data.decode("utf-8")
                if rel == "docs/media/basic-ops/lab.html":
                    # The interactive basic-key lab is the one intentionally scripted page;
                    # it must only load local assets (offline-safe).
                    self.assertIn('<script src="lab-data.js"></script>', html)
                    self.assertIn('<script src="lab.js"></script>', html)
                    self.assertNotIn('src="http', html)
                    continue
                if rel in {f"docs/media/arachne/n{n}/{name}.html" for n in (19, 20, 21)
                           for name in ("view", "embed")}:
                    self.assertEqual(re.findall(r'<script src="([^"]+)">', html),
                                     ["lesson-steps.js", "player.js", "../../../../arachne/scene-player.js"])
                    self.assertEqual(html.count("<script"), 3)
                    self.assertNotIn('src="http', html)
                    continue
                if rel in {f"docs/media/arachne/n{n}/player.html" for n in (19, 20, 21)}:
                    # Only these already-delivered portable players are scripted; the gallery shell is not.
                    self.assertEqual(re.findall(r'<script src="([^"]+)">', html),
                                     ["lesson-steps.js", "player.js"])
                    self.assertEqual(html.count("<script"), 2)
                    self.assertNotIn('src="http', html)
                    self.assertIn('href="tutorial.zip"', html)
                    continue
                self.assertNotIn("<script", html, f"{rel} should stay script-free")
                self.assertNotIn('src="http', html, f"{rel} should not load remote assets")


    def test_repo_portal_contracts_converged_entries_and_new_pages(self):
        files = site_build.build(ROOT, use_releases=False)
        index = files["index.html"].decode("utf-8")
        for marker in ('<section class="hero">', 'class="why"', 'class="course-grid"',
                       'class="practice-shot"', 'class="home-teasers"'):
            self.assertIn(marker, index)
        nav = index[index.index("<nav"):index.index("</nav>")]
        for target in ("index.html", "courses/index.html", "learn/index.html", "projects/index.html"):
            self.assertIn(f'href="{target}"', nav)
        self.assertIn('href="learn/index.html">知识中心</a>', nav)
        for retired in ("paths/index.html", "practice/index.html", "presentation/index.html"):
            self.assertNotIn(f'href="{retired}"', nav)
        self.assertIn('href="dev/index.html"', nav)
        footer = index[index.index("<footer"):]
        self.assertIn('href="presentation/index.html"', footer)
        self.assertIn("界面预览", footer)
        for rel in ("paths/index.html", "projects/index.html", "practice/index.html",
                    "presentation/index.html", "learn/index.html", "dev/index.html", "dev/README.html",
                    "docs/media/covers/goblet.webp", "docs/media/practice-view.webp",
                    "docs/media/presentation-settings.webp"):
            self.assertIn(rel, files, rel)
        redirect = files["paths/index.html"].decode("utf-8")
        self.assertIn("已合并：全部课程", redirect)
        self.assertIn('content="0; url=../courses/index.html"', redirect)
        manifest = json.loads(files["site-manifest.json"])
        for key in ("courses/paths.json", "courses/projects.json", "docs/LEARN.md", "site.json",
                    "engine/themes/studio.json", "engine/themes/classroom.json", "engine/themes/minimal.json",
                    "docs/media/presentation-settings.webp"):
            self.assertIn(key, manifest["inputs"])
        self.assertEqual({key for key in manifest["inputs"] if key.endswith("/projects.json") and key != "courses/projects.json"},
                         {p.relative_to(ROOT).as_posix() for p in (ROOT/"courses").glob("*/projects.json")})
        practice = files["practice/index.html"].decode("utf-8")
        self.assertNotIn('class="unpublished-courses"', practice)
        self.assertNotIn('id="unpublished-courses"', practice)
        self.assertNotIn('src="../docs/media/practice-view.webp"', practice)
        self.assertNotIn("尚未发布线上跟练", practice)
        self.assertNotIn("预览外观主题与播放设置", practice)
        self.assertIn("这里不重复维护未发布课程目录", practice)
        practice_footer = practice[practice.index("<footer"):]
        self.assertIn('href="../presentation/index.html"', practice_footer)
        self.assertIn("界面预览", practice_footer)

        preview = files["presentation/index.html"].decode("utf-8")
        studio = json.loads((ROOT / "engine/themes/studio.json").read_text(encoding="utf-8"))
        classroom = json.loads((ROOT / "engine/themes/classroom.json").read_text(encoding="utf-8"))
        minimal = json.loads((ROOT / "engine/themes/minimal.json").read_text(encoding="utf-8"))
        markers = ["pres-theme-" + theme_id for theme_id in presentation.THEME_IDS]
        markers += ["pres-size-" + item["id"] for item in presentation.UI_SIZES]
        markers += [site_build._pres_toggle_id(toggle) for toggle in presentation.PREF_TOGGLES]
        markers += [site_build._pres_rate_id(item["value"]) for item in presentation.RATES]
        for marker in markers:
            self.assertIn(f'id="{marker}"', preview, marker)
        for item in presentation.UI_SIZES:
            self.assertIn(item["label"], preview)
        for toggle in presentation.PREF_TOGGLES:
            self.assertIn(toggle["label"], preview)
        for item in presentation.RATES:
            self.assertIn(item["label"], preview)
        for marker in (presentation.PREF_STORAGE_KEY, "界面预览",
                       'src="../docs/media/presentation-settings.webp"',
                       "跟练页（Release 校验镜像）", "releases.index.json",
                       "GitHub Release（唯一发布源）", "releases.index.json",
                       "本地构建（开发者预览）", "独立的开发者预览流程"):
            self.assertIn(marker, preview)
        self.assertNotIn("课程成片发布到 GitHub Release 并登记", preview)
        self.assertNotIn("当前清单为空", preview)
        preview_css = files["presentation/presentation.css"].decode("utf-8")
        self.assertIn('<link rel="stylesheet" href="presentation.css">', preview)
        self.assertNotIn("<style", preview)
        self.assertIn("--p-bg:" + studio["colors"]["background"], preview_css)
        self.assertIn("--p-bg:" + classroom["colors"]["background"], preview_css)
        self.assertIn("--p-bg:" + minimal["colors"]["background"], preview_css)
        self.assertIn("--p-radius:" + str(classroom["shape"]["radius"]) + "px", preview_css)
        for name, value in presentation.high_contrast_css_vars("--p-").items():
            self.assertIn(f"{name}:{value}", preview_css)
        self.assertNotIn("<script", preview)
        self.assertIn('<details class="pres-shot-fold"><summary>真实跟练页实拍（Classroom 主题）</summary>', preview)
        self.assertIn('<details class="pres-where"><summary>在哪里打开真实跟练页 <small>4 种方式</small></summary>', preview)


    def test_repo_manifest_receipt_hashes_every_output(self):
        files = site_build.build(ROOT, use_releases=False)
        manifest = json.loads(files["site-manifest.json"])
        self.assertEqual(manifest["schema"], 1)
        self.assertEqual(set(manifest["outputs"]), set(files) - {"site-manifest.json"})
        for rel, digest in manifest["outputs"].items():
            self.assertEqual(digest, sha256(files[rel]).hexdigest(), rel)
        self.assertIn("site.json", manifest["inputs"])
        self.assertIn("README.md", manifest["inputs"])
        self.assertIn("courses/catalog.json", manifest["inputs"])
        course_ids = site_build.Plan(ROOT, site_build.load_manifest(ROOT), None).course_ids
        self.assertEqual({p for p in manifest["inputs"] if p.endswith("/catalog-entry.json")},
                         {f"courses/{cid}/catalog-entry.json" for cid in course_ids
                          if (ROOT / "courses" / cid / "catalog-entry.json").is_file()})


    def test_public_repo_build_does_not_leak_local_archive_links(self):
        """Public/Pages build must not point at the machine-local releases/ archive."""
        public = site_build.build(ROOT, use_releases=False)
        local_href = re.compile(r'href="(?!https?://)[^"]*/releases/')
        leaked = []
        for rel, data in public.items():
            if not rel.endswith(".html"):
                continue
            text = data.decode("utf-8")
            if local_href.search(text) or "本机发布包" in text:
                leaked.append(rel)
        self.assertEqual(leaked, [], "public build leaks local archive links")


    def test_manifest_rejects_bad_site_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_root(tmp)
            base = json.loads((root / "site.json").read_text(encoding="utf-8"))
            cases = {"repository": "not a repo", "base_url": "ftp://example.org/site", "description": "  "}
            for key, value in cases.items():
                bad = dict(base, **{key: value})
                (root / "site.json").write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
                with self.assertRaises(ValueError, msg=key):
                    site_build.build(root, use_releases=False)


    def test_cli_writes_checks_and_refuses_foreign_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_root(tmp)
            command = [sys.executable, str(SCRIPT), "--root", str(root), "--no-releases"]
            done = subprocess.run(command, cwd=root, capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertIn("4 pages", done.stdout)  # index, docs/GUIDE, courses index, 404
            out = root / "_site"
            self.assertTrue((out / "index.html").is_file())
            self.assertTrue((out / "site-manifest.json").is_file())

            check = subprocess.run([*command, "--check"], cwd=root, capture_output=True, text=True)
            self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
            self.assertIn("up to date", check.stdout)

            (out / "stray.txt").write_text("stray", encoding="utf-8")
            stale = subprocess.run([*command, "--check"], cwd=root, capture_output=True, text=True)
            self.assertNotEqual(stale.returncode, 0)
            self.assertIn("extra: stray.txt", stale.stdout)
            (out / "stray.txt").unlink()

            (root / "README.md").write_text(README + "\n新增一行。\n", encoding="utf-8")
            changed = subprocess.run([*command, "--check"], cwd=root, capture_output=True, text=True)
            self.assertNotEqual(changed.returncode, 0)
            self.assertIn("changed: index.html", changed.stdout)

            (root / "foreign").mkdir()
            (root / "foreign/index.html").write_text("my original", encoding="utf-8")
            refuse = subprocess.run([*command, "--out", str(root / "foreign")], cwd=root, capture_output=True, text=True)
            self.assertNotEqual(refuse.returncode, 0)
            self.assertIn("refusing to replace", refuse.stderr)
            self.assertEqual((root / "foreign/index.html").read_text(encoding="utf-8"), "my original")


class MirrorEntryMergeTest(unittest.TestCase):
    def test_newer_version_wins_and_same_version_uses_release_or_rejects_conflict(self):
        release = {"chair": {"course": "chair", "version": "V2", "from": "release"}}
        artifact_old = {"chair": {"course": "chair", "version": "V1", "from": "artifact"}}
        merged = site_build.merge_mirror_entries(release, artifact_old)
        self.assertEqual(merged["chair"]["version"], "V2")
        self.assertEqual(merged["chair"]["from"], "release")

        release_new = {"chair": {"course": "chair", "version": "V10", "from": "release"}}
        artifact = {"chair": {"course": "chair", "version": "V3", "from": "artifact"}}
        merged = site_build.merge_mirror_entries(release_new, artifact)
        self.assertEqual(merged["chair"]["version"], "V10")
        self.assertEqual(merged["chair"]["from"], "release")

        release_same = {"chair": {"course": "chair", "version": "V3", "from": "release"}}
        merged = site_build.merge_mirror_entries(release_same, artifact)
        self.assertEqual(merged["chair"]["from"], "release")
        release_same["chair"]["assets"] = {"lesson.mp4": {"sha256":"old"}}
        artifact["chair"]["assets"] = {"lesson.mp4": {"sha256":"different"}}
        with self.assertRaisesRegex(ValueError, "conflicting live publication"):
            site_build.merge_mirror_entries(release_same, artifact)


if __name__ == "__main__":
    unittest.main()
