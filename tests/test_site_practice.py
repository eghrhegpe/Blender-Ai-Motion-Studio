# test-suite: helper
"""Practice mirror, player shell, paths, and project-task contracts.

Runnable directly or imported by tests/test_site_build.py; shared fixtures live in
site_build_support.py. Not auto-added to fast gate (compatibility aggregator stays audited).
"""
try:
    from .site_build_support import *
except ImportError:  # direct execution: python tests/test_site_*.py
    from site_build_support import *



class SitePracticeContractTest(SiteBuildCase):

    def test_archived_and_hidden_releases_cannot_create_online_practice_or_poster_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_portal_root(tmp)
            self.write_course(root, "tshirt-b", "归档 T 恤 B", 10)
            self.write_course(root, "hidden-variant", "隐藏实验", 3)
            self.write_course(root, "never-published", "未发布对照", 4)
            site_path = root / "site.json"
            config = json.loads(site_path.read_text(encoding="utf-8"))
            config["base_url"] = "https://example.test"
            site_path.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
            catalog_path = root / "courses/catalog.json"
            catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
            catalog["courses"].update({
                "tshirt-b": {"category": "furniture", "status": "baseline", "superseded_by": "chair"},
                "hidden-variant": {"category": "furniture", "status": "experiment", "hidden": True},
                "never-published": {"category": "furniture", "status": "baseline", "superseded_by": "chair"},
            })
            catalog_path.write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")
            releases = releases_index.empty_index()
            assets = root / "release-assets"
            for cid in ("chair", "desk", "tshirt-b", "hidden-variant"):
                self.online_entry(root, cid, "V1")
                source = root / "staging" / f"{cid}-V1"
                (source / "cover.jpg").write_bytes(b"test cover")
                entry = releases_index.entry_from_folder(source, cid, "V1", "owner/repo")
                entry["receipt"] = True
                releases = releases_index.upsert(releases, entry)
                tag_dir = assets / entry["tag"]
                tag_dir.mkdir(parents=True)
                for name in ("index.html", "lesson.mp4", "cover.jpg"):
                    (tag_dir / name).write_bytes((source / name).read_bytes())
            releases_index.write_index(root / "releases.index.json", releases)

            # Fully verified archive and experiment bytes are NOT eligible Pages players.
            # Missing/corrupt archived bytes must not generate a degraded route either.
            for invalidate in (False, True):
                if invalidate:
                    (assets / "course-tshirt-b-V1/lesson.mp4").write_bytes(b"corrupt")
                with self.subTest(invalidate=invalidate):
                    files = site_build.build(root, use_releases=False, release_assets=assets)
                    manifest = json.loads(files["site-manifest.json"])
                    self.assertEqual(set(manifest["mirror"]), {"chair", "desk"})
                    self.assertEqual(set(manifest["published"]), {"chair", "desk"})
                    self.assertEqual(site_build.site_course_actions.discover_ready_courses(manifest), ["chair", "desk"])
                    self.assertIn("<b>2</b> 门有跟练页", files["courses/index.html"].decode("utf-8"))
                    practice = files["practice/index.html"].decode("utf-8")
                    self.assertIn("已就绪的跟练页 <small>2 门</small>", practice)
                    # Historical bookmarks resolve through script-free noindex redirects,
                    # never through a player or copied lesson media. They are not sitemap entries.
                    archived_routes = {f"{prefix}/tshirt-b/index.html" for prefix in ("learn", "practice")}
                    self.assertEqual({path for path in files if path.startswith(("practice/tshirt-b/", "learn/tshirt-b/"))},
                                     archived_routes)
                    for path in archived_routes:
                        redirect = files[path].decode("utf-8")
                        self.assertIn('<meta name="robots" content="noindex,follow">', redirect)
                        self.assertIn('<meta http-equiv="refresh" content="0; url=../../courses/tshirt-b/index.html">', redirect)
                        self.assertIn('href="../../courses/tshirt-b/index.html"', redirect)
                        self.assertNotIn("<iframe", redirect)
                        self.assertNotIn("<video", redirect)
                        self.assertNotIn(path, files["sitemap.xml"].decode("utf-8"))
                    for cid in ("hidden-variant", "never-published"):
                        self.assertFalse(any(path.startswith(f"practice/{cid}/") or path.startswith(f"learn/{cid}/")
                                             for path in files), cid)
                    for cid in ("tshirt-b", "hidden-variant", "never-published"):
                        self.assertNotIn(f"/learn/{cid}/", practice)
                    for cid in ("chair", "desk"):
                        self.assertIn(f"practice/{cid}/index.html", files)
                        self.assertIn(f"practice/{cid}/cover.jpg", files)
                        self.assertIn(f"learn/{cid}/index.html", files)
                        shell = files[f"learn/{cid}/index.html"].decode("utf-8")
                        self.assertIn("2 门在线可用", shell)
                        self.assertNotIn("归档 T 恤 B", shell)
                        self.assertNotIn("隐藏实验", shell)
                        self.assertNotIn("/learn/tshirt-b/", shell)
                    archived = files["courses/tshirt-b/index.html"].decode("utf-8")
                    self.assertIn("打开正式版", archived)
                    self.assertIn('href="../chair/index.html"', archived)
                    self.assertIn("历史发布：保留对照版真实下载，未提供独立在线跟练页", archived)
                    self.assertIn("https://github.com/owner/repo/releases/download/course-tshirt-b-V1/tshirt-b-V1-offline.zip", archived)
                    self.assertIn("https://github.com/owner/repo/releases/download/course-tshirt-b-V1/lesson.mp4", archived)
                    self.assertIn('id="course-chapters"', archived)
                    self.assertNotIn("跟练页仍为", archived)
                    self.assertNotIn("/practice/tshirt-b/", archived)
                    self.assertNotIn("/learn/tshirt-b/", archived)
                    self.assertNotIn("courses/hidden-variant/index.html", files)


    def test_practice_mirror_ready_video_missing_and_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_portal_root(tmp)
            entry = self.online_entry(root, "chair", "V1")
            releases_index.write_index(root / "releases.index.json",
                                       releases_index.upsert(releases_index.empty_index(), entry))
            source = root / "staging" / "chair-V1"
            assets = root / "release-assets"
            tag_dir = assets / entry["tag"]
            tag_dir.mkdir(parents=True)
            for name in ("index.html", "lesson.mp4"):
                (tag_dir / name).write_bytes((source / name).read_bytes())

            # 1) ready: verified assets are copied byte-for-byte and reported as complete
            ready = site_build.build(root, use_releases=False, release_assets=assets)
            self.assertEqual(ready["practice/chair/index.html"], (source / "index.html").read_bytes())
            self.assertEqual(ready["practice/chair/lesson.mp4"], (source / "lesson.mp4").read_bytes())
            self.assertNotIn("practice/chair/cover.jpg", ready)
            manifest = json.loads(ready["site-manifest.json"])
            self.assertEqual(manifest["mirror"]["chair"],
                             {"version": "V1", "state": "ready", "reason": ""})
            self.assertIn("跟练页 · 资产 SHA-256 校验通过", ready["practice/index.html"].decode("utf-8"))
            chair = ready["courses/chair/index.html"].decode("utf-8")
            self.assertIn("打开跟练页", chair)
            self.assertIn('href="../../learn/chair/index.html"', chair)
            self.assertNotIn('id="start-learning"', chair)
            self.assertNotIn('class="entry-grid"', chair)
            self.assertIn(">观看成片</a>", chair)
            practice_ready = ready["practice/index.html"].decode("utf-8")
            self.assertIn("<h2>已就绪的跟练页 <small>1 门</small></h2>", practice_ready)
            self.assertIn('href="../learn/chair/index.html"', practice_ready)
            self.assertNotIn('<details class="unpublished-courses"', practice_ready)
            self.assertNotIn('id="unpublished-courses"', practice_ready)
            self.assertNotIn("尚未发布线上跟练", practice_ready)
            self.assertNotIn("抽屉办公桌", practice_ready)
            self.assertNotIn('href="../courses/desk/index.html"', practice_ready)
            self.assertNotIn('class="course-card"', practice_ready)
            # the verified viewer stays a wrapper shell; only ready courses appear in navigation
            shell = ready["learn/chair/index.html"].decode("utf-8")
            self.assertIn('<iframe class="learn-frame" src="../../practice/chair/index.html"', shell)
            self.assertNotIn("learn-frame-wrap", shell)
            self.assertIn('<link rel="stylesheet" href="../../site.css">', shell)
            self.assertNotIn("<style>", shell)
            site_css = ready["site.css"].decode("utf-8")
            assert_rule(self, site_css, "main.learn-page", "max-width:88rem")
            assert_rule(self, site_css, "main.learn-page", "height:100vh", "height:100dvh")
            assert_rule(self, site_css, ".learn-frame", "min-height:340px")
            self.assertIn("1 门在线可用", shell)
            self.assertIn("没有上一门在线课程", shell)
            self.assertIn("没有下一门在线课程", shell)
            self.assertIn("← 课程详情", shell)
            self.assertNotIn('<header class="top">', shell)
            self.assertNotIn("<footer>", shell)
            self.assertNotIn("抽屉办公桌", shell)
            self.assertNotIn("<script", shell)

            # 2) video missing: explicit degraded page instead of a fake complete lesson
            (tag_dir / "lesson.mp4").unlink()
            degraded = site_build.build(root, use_releases=False, release_assets=assets)
            page = degraded["practice/chair/index.html"].decode("utf-8")
            self.assertNotEqual(degraded["practice/chair/index.html"], (source / "index.html").read_bytes())
            self.assertIn("视频不可用", page)
            self.assertIn("视频缺失 · 已降级", page)
            self.assertIn("lesson.mp4 不只是装饰", page)
            self.assertIn('href="https://github.com/owner/repo/releases/download/course-chair-V1/lesson.mp4"', page)
            self.assertIn('href="../../courses/chair/index.html#releases"', page)
            self.assertIn("其余文件与校验清单见", page)
            self.assertEqual(page.count("releases/download/"), 2)
            self.assertNotIn(">打开跟练</a>", page)
            self.assertIn('<a href="../../index.html">首页</a>', page)
            self.assertIn('<a href="../index.html">跟练中心</a>', page)
            self.assertNotIn('<header class="top">', page)
            self.assertNotIn("<footer>", page)
            self.assertNotIn("practice/chair/lesson.mp4", degraded)
            self.assertNotIn("<script", page)
            manifest = json.loads(degraded["site-manifest.json"])
            self.assertEqual(manifest["mirror"]["chair"]["state"], "video_missing")
            self.assertEqual(manifest["mirror"]["chair"]["reason"], "演示视频缺失")
            # degraded players are explained on the course/practice detail page, never listed as ready
            practice_degraded = degraded["practice/index.html"].decode("utf-8")
            self.assertNotIn("视频缺失 · 降级", practice_degraded)
            self.assertNotIn("已就绪的跟练页 <small>1 门</small>", practice_degraded)
            self.assertNotIn("learn/chair/index.html", degraded)
            self.assertIn("还没有完成资产校验的跟练页", practice_degraded)
            degraded_course = degraded["courses/chair/index.html"].decode("utf-8")
            self.assertIn("查看镜像说明", degraded_course)
            self.assertIn('href="../../practice/chair/index.html"', degraded_course)
            self.assertNotIn("打开跟练页", degraded_course)

            # 3) no assets dir / failed download: unavailable state with retry instructions
            missing = site_build.build(root, use_releases=False)
            page = missing["practice/chair/index.html"].decode("utf-8")
            self.assertIn("跟练页未就绪", page)
            self.assertIn("镜像未就绪 · 已降级", page)
            self.assertIn("下一次 Pages 构建会重新拉取已登记的课程资产并校验 SHA-256", page)
            self.assertIn("未提供跟练资产目录", page)
            self.assertNotIn("practice/chair/lesson.mp4", missing)
            manifest = json.loads(missing["site-manifest.json"])
            self.assertEqual(manifest["mirror"]["chair"]["state"], "unavailable")
            self.assertNotIn("镜像未就绪 · 降级", missing["practice/index.html"].decode("utf-8"))
            self.assertNotIn("learn/chair/index.html", missing)
            self.assertIn("镜像未就绪 · 已降级", page)

            # 4) hash mismatch is treated as missing, never copied
            (tag_dir / "lesson.mp4").write_bytes(b"corrupted")
            (tag_dir / "index.html").write_bytes((source / "index.html").read_bytes())
            corrupt = site_build.build(root, use_releases=False, release_assets=assets)
            manifest = json.loads(corrupt["site-manifest.json"])
            self.assertEqual(manifest["mirror"]["chair"]["state"], "video_missing")
            self.assertIn("校验失败", manifest["mirror"]["chair"]["reason"])
            self.assertIn("视频缺失 · 已降级", corrupt["practice/chair/index.html"].decode("utf-8"))


    def test_practice_split_viewer_derives_latest_shell_from_legacy_release_html(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_portal_root(tmp)
            manifest = json.loads((root / "site.json").read_text(encoding="utf-8"))
            manifest["practice"]["split_viewer"] = True
            (root / "site.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
            entry = self.online_entry(root, "chair", "V1")
            folder = root / "staging" / "chair-V1"
            legacy = self._split_legacy_html(root, "chair")
            (folder / "index.html").write_text(legacy, encoding="utf-8")
            receipt = json.loads((folder / "build-inputs.json").read_text(encoding="utf-8"))
            receipt["course_sha256"] = sha256((root / "courses/chair/chair.json").read_bytes()).hexdigest()
            (folder / "build-inputs.json").write_text(json.dumps(receipt), encoding="utf-8")
            entry = releases_index.entry_from_folder(folder, "chair", "V1", "owner/repo")
            entry["receipt"] = True
            releases_index.write_index(root / "releases.index.json",
                                       releases_index.upsert(releases_index.empty_index(), entry))
            assets = root / "release-assets"
            tag_dir = assets / entry["tag"]
            tag_dir.mkdir(parents=True)
            for name in ("index.html", "lesson.mp4"):
                (tag_dir / name).write_bytes((folder / name).read_bytes())

            files = site_build.build(root, use_releases=False, release_assets=assets)
            page = files["practice/chair/index.html"].decode("utf-8")
            self.assertNotEqual(page.encode("utf-8"), legacy.encode("utf-8"))
            match = re.search(r'src="(\.\./\.\./_viewer/[0-9a-f]+/player\.js)"', page)
            self.assertIsNotNone(match, page[:400])
            self.assertIn(posixpath.normpath(posixpath.join("practice/chair", match.group(1))), files)
            self.assertIn('<script src="lesson.data.js"></script>', page)
            self.assertIn("<header></header><main></main>", page)
            self.assertNotIn('id="movesToggle"', page)
            player_rel = posixpath.normpath(posixpath.join("practice/chair", match.group(1)))
            self.assertIn('movesToggle', files[player_rel].decode("utf-8"))
            self.assertNotIn("const geometry=", page)
            data_js = files["practice/chair/lesson.data.js"].decode("utf-8")
            self.assertTrue(data_js.startswith("window.MOTION_LESSON_DATA="))
            payload = json.loads(data_js[len("window.MOTION_LESSON_DATA="):].rstrip().rstrip(";"))
            self.assertEqual(payload["title"], "斜背椅")
            self.assertEqual(len(payload["steps"]), 12)
            # R8: this small fixture stays in one embedded chunk: no external
            # chunk scripts are published and the single base carries all steps.
            self.assertTrue(payload["chunk_policy"]["single"])
            self.assertEqual(len(payload["chunks"]), 1)
            self.assertTrue(payload["chunks"][0]["embedded"])
            self.assertEqual([c for c in files if c.startswith("practice/chair/chunks/")], [])
            compiled = viewer_split.compile_course_steps(
                (root / "courses/chair/chair.json").read_bytes(), "chair")
            self.assertEqual(payload["steps"][0]["hints"], compiled["steps"][0]["hints"])
            self.assertIn("打开添加菜单", payload["steps"][0]["hints"])
            self.assertEqual(files["practice/chair/lesson.mp4"], (folder / "lesson.mp4").read_bytes())
            shared = [rel for rel in files if rel.startswith("_viewer/") and rel.endswith("/viewer.css")]
            players = [rel for rel in files if rel.startswith("_viewer/") and rel.endswith("/player.js")]
            self.assertEqual(len(shared), 1)
            self.assertEqual(len(players), 1)
            info = json.loads(files["site-manifest.json"])["split"]["chair"]
            self.assertEqual(info["state"], "split")
            self.assertEqual(info["single"], True)
            self.assertEqual(info["chunks"], 1)
            self.assertIn(info["fingerprint"], page)
            self.assertEqual(site_build.build(root, use_releases=False, release_assets=assets), files)

            # A non-viewer HTML payload falls back to the untouched published page.
            (folder / "index.html").write_text("<html><body>legacy fixture</body></html>", encoding="utf-8")
            (tag_dir / "index.html").write_text("<html><body>legacy fixture</body></html>", encoding="utf-8")
            entry = releases_index.entry_from_folder(folder, "chair", "V1", "owner/repo")
            entry["receipt"] = True
            releases_index.write_index(root / "releases.index.json",
                                       releases_index.upsert(releases_index.empty_index(), entry))
            fallback = site_build.build(root, use_releases=False, release_assets=assets)
            self.assertEqual(fallback["practice/chair/index.html"], b"<html><body>legacy fixture</body></html>")
            self.assertNotIn("practice/chair/lesson.data.js", fallback)
            report = json.loads(fallback["site-manifest.json"])["split"]["chair"]
            self.assertEqual(report["state"], "fallback")
            self.assertTrue(report["reason"])


    def test_shared_release_preserves_verified_player_and_poster_without_resplitting(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_portal_root(tmp)
            cfg = json.loads((root / "site.json").read_text(encoding="utf-8"))
            cfg["practice"]["split_viewer"] = True
            (root / "site.json").write_text(json.dumps(cfg), encoding="utf-8")
            self.online_entry(root, "chair", "V1")
            folder = root / "staging" / "chair-V1"
            legacy_html = self._split_legacy_html(root, "chair")
            style = '<style id="shared-film-fit">video#v{object-fit:contain}</style>'
            shared_html = legacy_html.replace("<header>", style+"<header>", 1).replace(
                'poster="cover.jpg"', 'poster="cover-source.png"', 1)
            (folder / "index.html").write_bytes(shared_html.encode("utf-8"))
            for name, value in (("cover-source.png", b"exact frame"),
                                ("cover.jpg", b"jpeg derivative"),
                                ("silent.mp4", b"silent")):
                (folder / name).write_bytes(value)
            h = lambda name: sha256((folder / name).read_bytes()).hexdigest()
            receipt = json.loads((folder / "build-inputs.json").read_text(encoding="utf-8"))
            receipt["course_sha256"] = sha256(
                (root / "courses/chair/chair.json").read_bytes()).hexdigest()
            receipt["presentation"] = {"renderer":"shared", "dependencies":{"tools/f.py":"a"*64},
                                       "v8_git_blob":"a"*40, "v8_sha256":"b"*64}
            commit = "a"*40
            receipt["build_identity"] = {"source_commit": commit}
            receipt["silent_sha256"] = h("silent.mp4")
            proof = {"schema":"bams.formal.shared.v1", "sourceCommit":commit,
                     "inputSourceCommit":commit, "export":{"sourceCommit":commit},
                     "verifiedGui":False, "v8Sha256":"b"*64,
                     "lessonSha256":h("lesson.mp4"), "silentSha256":h("silent.mp4"),
                     "cover":{"frame":0,"sourcePngSha256":h("cover-source.png"),
                              "jpegSha256":h("cover.jpg")}}
            (folder / "shared-render-proof.json").write_text(json.dumps(proof))
            receipt["shared_proof_sha256"] = h("shared-render-proof.json")
            receipt["artifacts"] = {n:h(n) for n in ("index.html","lesson.mp4",
                "cover-source.png","cover.jpg","shared-render-proof.json")}
            (folder / "build-inputs.json").write_text(json.dumps(receipt))
            entry = releases_index.entry_from_folder(folder, "chair", "V1", "owner/repo")
            index_path = root / "releases.index.json"
            releases_index.write_index(index_path, releases_index.upsert(releases_index.empty_index(), entry))
            assets = root / "release-assets"
            tag_dir = assets / entry["tag"]
            tag_dir.mkdir(parents=True)
            for name in ("index.html","lesson.mp4","cover-source.png","cover.jpg"):
                (tag_dir / name).write_bytes((folder / name).read_bytes())

            shared = site_build.build(root, use_releases=False, release_assets=assets)
            self.assertEqual(shared["practice/chair/index.html"], shared_html.encode("utf-8"))
            self.assertNotIn(site_build.ORIGINAL_MEDIA_FILE, shared)
            self.assertNotIn("viewer_presentation", json.loads(shared["site-manifest.json"])["published"]["chair"])
            self.assertEqual(shared["practice/chair/lesson.mp4"], (folder / "lesson.mp4").read_bytes())
            self.assertEqual(shared["practice/chair/cover-source.png"], b"exact frame")
            self.assertNotIn("practice/chair/cover.jpg", shared)
            self.assertNotIn("practice/chair/lesson.data.js", shared)
            manifest = json.loads(shared["site-manifest.json"])
            self.assertEqual(manifest["split"]["chair"]["state"], "shared-release")
            self.assertIn('src="../../practice/chair/index.html"',
                          shared["learn/chair/index.html"].decode("utf-8"))

            # A damaged authoritative poster cannot quietly fall back to the JPEG.
            (tag_dir / "cover-source.png").write_bytes(b"damaged")
            bad = site_build.build(root, use_releases=False, release_assets=assets)
            self.assertEqual(json.loads(bad["site-manifest.json"])["mirror"]["chair"]["state"], "unavailable")
            self.assertNotIn("practice/chair/lesson.mp4", bad)
            self.assertNotIn("practice/chair/cover.jpg", bad)

            # A legacy release stays split even if its HTML happens to have a
            # style marker; never guess publication mode from HTML or poster name.
            receipt.pop("presentation")
            (folder / "build-inputs.json").write_text(json.dumps(receipt))
            (folder / "index.html").write_text(legacy_html.replace("<header>", style+"<header>", 1), encoding="utf-8")
            (tag_dir / "index.html").write_bytes((folder / "index.html").read_bytes())
            legacy = releases_index.entry_from_folder(folder, "chair", "V1", "owner/repo")
            releases_index.write_index(index_path, releases_index.upsert(releases_index.empty_index(), legacy))
            old = site_build.build(root, use_releases=False, release_assets=assets)
            self.assertEqual(json.loads(old["site-manifest.json"])["split"]["chair"]["state"], "split")
            self.assertIn("practice/chair/lesson.data.js", old)
            self.assertNotIn("shared-film-fit", old["practice/chair/index.html"].decode("utf-8"))
            self.assertEqual(old["practice/chair/cover.jpg"], b"jpeg derivative")

    def test_pages_original_media_policy_derives_only_verified_ordinary_players(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_portal_root(tmp)
            cfg = json.loads((root / "site.json").read_text(encoding="utf-8"))
            cfg["practice"]["split_viewer"] = True
            (root / "site.json").write_text(json.dumps(cfg), encoding="utf-8")
            self.online_entry(root, "chair", "V1")
            folder = root / "staging" / "chair-V1"
            original = self._split_legacy_html(root, "chair").encode("utf-8")
            (folder / "index.html").write_bytes(original)
            (folder / "cover.jpg").write_bytes(b"registered poster")
            entry = releases_index.entry_from_folder(folder, "chair", "V1", "owner/repo")
            index = root / "releases.index.json"
            releases_index.write_index(index, releases_index.upsert(releases_index.empty_index(), entry))
            index_bytes = index.read_bytes()
            assets = root / "release-assets"
            tag_dir = assets / entry["tag"]
            tag_dir.mkdir(parents=True)
            for name in ("index.html", "lesson.mp4", "cover.jpg"):
                (tag_dir / name).write_bytes((folder / name).read_bytes())
            # Fixture has deliberately unmatched historical source: real fallback path.
            files = site_build.build(root, use_releases=False, release_assets=assets)
            mirror_html = files["practice/chair/index.html"]
            css_path = site_build.ORIGINAL_MEDIA_FILE
            link = f'<link rel="stylesheet" href="../../{css_path}" id="original-media-fit">'.encode()
            self.assertEqual(mirror_html.count(link), 1)
            self.assertEqual(mirror_html.replace(link, b""), original)
            self.assertEqual((tag_dir / "index.html").read_bytes(), original)
            self.assertEqual(index.read_bytes(), index_bytes)
            self.assertEqual(files["practice/chair/lesson.mp4"], (tag_dir / "lesson.mp4").read_bytes())
            self.assertEqual(files["practice/chair/cover.jpg"], b"registered poster")
            self.assertEqual(files[css_path].decode(), site_build.ORIGINAL_MEDIA_CSS)
            manifest = json.loads(files["site-manifest.json"])
            self.assertEqual(manifest["split"]["chair"]["state"], "fallback")
            provenance = manifest["published"]["chair"]["viewer_presentation"]
            self.assertEqual(provenance["source_html_sha256"], sha256(original).hexdigest())
            self.assertEqual(provenance["input_page_sha256"], sha256(original).hexdigest())
            self.assertEqual(provenance["derived_html_sha256"], sha256(mirror_html).hexdigest())
            self.assertEqual(provenance["stylesheet_sha256"], sha256(files[css_path]).hexdigest())
            self.assertIn('href="../../practice/chair/index.html">独立播放器</a>',
                          files["learn/chair/index.html"].decode())
            # Match the source to enable normal split output, but keep the
            # separate policy hash path; do not change the split bundle fingerprint.
            receipt = json.loads((folder / "build-inputs.json").read_text(encoding="utf-8"))
            receipt["course_sha256"] = sha256((root / "courses/chair/chair.json").read_bytes()).hexdigest()
            (folder / "build-inputs.json").write_text(json.dumps(receipt))
            entry = releases_index.entry_from_folder(folder, "chair", "V1", "owner/repo")
            releases_index.write_index(index, releases_index.upsert(releases_index.empty_index(), entry))
            split = site_build.build(root, use_releases=False, release_assets=assets)
            split_doc = split["practice/chair/index.html"]
            self.assertEqual(split_doc.count(link), 1)
            split_manifest = json.loads(split["site-manifest.json"])
            self.assertEqual(split_manifest["split"]["chair"]["state"], "split")
            self.assertEqual(split_manifest["split"]["chair"]["fingerprint"],
                             viewer_split.player_assets()["fingerprint"])
            self.assertEqual(split[css_path], files[css_path])
            self.assertIn("practice/chair/lesson.data.js", split)
            # Unknown/non-BAMS historical HTML (including script-only marker) unchanged.
            self.assertIsNone(site_build.derive_original_media_page(
                '<header></header><script>var template=`<video id="v">`</script>',
                "practice/chair/index.html"))
            self.assertIsNone(site_build.derive_original_media_page(
                '<header></header><video data-id="v"></video>',
                "practice/chair/index.html"))

    def test_published_counts_do_not_follow_newer_course_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_portal_root(tmp)
            cfg = json.loads((root / "site.json").read_text(encoding="utf-8"))
            cfg["practice"]["split_viewer"] = True
            (root / "site.json").write_text(json.dumps(cfg), encoding="utf-8")
            entry = self.online_entry(root, "chair", "V1")
            folder = root / "staging/chair-V1"
            legacy = self._split_legacy_html(root, "chair")
            (folder / "index.html").write_text(legacy, encoding="utf-8")
            source = root / "courses/chair/chair.json"
            receipt = json.loads((folder / "build-inputs.json").read_text(encoding="utf-8"))
            receipt["course_sha256"] = sha256(source.read_bytes()).hexdigest()
            (folder / "build-inputs.json").write_text(json.dumps(receipt))
            entry = releases_index.entry_from_folder(folder, "chair", "V1", "owner/repo")
            releases_index.write_index(root / "releases.index.json",
                releases_index.upsert(releases_index.empty_index(), entry))
            assets = root / "release-assets" / entry["tag"]
            assets.mkdir(parents=True)
            for name in ("index.html", "lesson.mp4"):
                (assets / name).write_bytes((folder / name).read_bytes())
            # Preserve an actual historical source before changing HEAD, as Pages does.
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            for key, value in (("user.name", "Test"), ("user.email", "test@example.com")):
                subprocess.run(["git", "-C", str(root), "config", key, value], check=True)
            subprocess.run(["git", "-C", str(root), "add", "courses/chair/chair.json"], check=True)
            subprocess.run(["git", "-C", str(root), "commit", "-qm", "old course"], check=True)
            data = json.loads(source.read_text(encoding="utf-8"))
            data["chapters"].append({"title": "新版", "steps": [{"cmd": "S Z 0.5", "title": "新步骤"}]})
            source.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            files = site_build.build(root, use_releases=False, release_assets=assets.parent)
            for page in ("learn/chair/index.html", "practice/index.html"):
                html = files[page].decode()
                self.assertIn("V1 · 12 步 · 1 章", html)
                self.assertNotIn("V1 · 13 步 · 2 章", html)
                self.assertIn("源码已更新", html)
            self.assertIn("源码已更新", files["courses/chair/index.html"].decode())
            self.assertEqual(files["practice/chair/lesson.mp4"], (folder / "lesson.mp4").read_bytes())
            self.assertEqual(json.loads(files["site-manifest.json"])["published"]["chair"]["steps"], 12)
            # Unparseable, although byte-verified legacy HTML must not borrow HEAD counts.
            (folder / "index.html").write_text("<html>opaque</html>")
            (assets / "index.html").write_bytes((folder / "index.html").read_bytes())
            entry = releases_index.entry_from_folder(folder, "chair", "V1", "owner/repo")
            releases_index.write_index(root / "releases.index.json",
                releases_index.upsert(releases_index.empty_index(), entry))
            files = site_build.build(root, use_releases=False, release_assets=assets.parent)
            for page in ("learn/chair/index.html", "practice/index.html"):
                html = files[page].decode()
                self.assertNotIn("V1 · 13 步 · 2 章", html)
                self.assertIn("步骤未核实", html)


    def test_pages_artifact_source_identity_is_not_a_version_alias(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_portal_root(tmp)
            cfg = json.loads((root / "site.json").read_text(encoding="utf-8"))
            cfg["practice"]["split_viewer"] = True
            (root / "site.json").write_text(json.dumps(cfg))
            source = root / "courses/chair/chair.json"
            expected = sha256(source.read_bytes()).hexdigest()
            entry = self.online_entry(root, "chair", "V1")
            folder = root / "staging/chair-V1"
            legacy = self._split_legacy_html(root, "chair").encode()
            (folder / "index.html").write_bytes(legacy)
            receipt = json.loads((folder / "build-inputs.json").read_text(encoding="utf-8"))
            receipt["course_sha256"] = expected
            (folder / "build-inputs.json").write_text(json.dumps(receipt))
            entry = releases_index.entry_from_folder(folder, "chair", "V1", "owner/repo")
            releases_index.write_index(root / "releases.index.json",
                releases_index.upsert(releases_index.empty_index(), entry))
            assets = root / "release-assets" / entry["tag"]
            assets.mkdir(parents=True)
            for name in ("index.html", "lesson.mp4"):
                (assets / name).write_bytes((folder / name).read_bytes())
            # 同一个版本由两个来源各说一套：一个版本只能有一个权威，构建直接拒绝。
            viewer = {"index.html": legacy, "lesson.mp4": b"other video", "cover.jpg": b"poster"}
            payload = self.write_artifacts_index(root, viewer)
            for name, content in viewer.items():
                (assets / name).write_bytes(content)
            with self.assertRaisesRegex(ValueError, "conflicting live publication sources"):
                site_build.build(root, use_releases=False, release_assets=assets.parent)
            # 撤掉 Release 这一路来源，同一份产物由 artifacts.index.json 单独供出：
            # 页面用的是它自己声明的字节，不借用旧回执。
            releases_index.write_index(root / "releases.index.json", releases_index.empty_index())
            files = site_build.build(root, use_releases=False, release_assets=assets.parent)
            self.assertEqual(files["practice/chair/index.html"], legacy)
            self.assertNotIn("practice/chair/lesson.data.js", files)
            self.assertIn("V1 · 12 步 · 1 章", files["learn/chair/index.html"].decode())
            self.assertIn("源码身份未核实", files["learn/chair/index.html"].decode())
            self.assertIn("兼容回退", files["learn/chair/index.html"].decode())
            # 回到两路来源都在的状态：下面这几个断言查的是按字节认身份，不经过构建合并。
            releases_index.write_index(root / "releases.index.json",
                releases_index.upsert(releases_index.empty_index(), entry))
            # The inverse mismatch also fails. Identical bytes can safely inherit
            # the archive evidence; same-version identity by itself cannot.
            selected = {"source": payload["artifacts"][0]["source"],
                        "viewer": payload["artifacts"][0]["viewer"],
                        "assets": dict(payload["artifacts"][0]["assets"])}
            selected["assets"]["lesson.mp4"] = entry["assets"]["lesson.mp4"]
            selected["assets"]["index.html"] = {"sha256": "0"*64, "size": 1}
            self.assertIsNone(site_build.split_viewer.selected_course_sha("chair", "V1", root=root, entry=selected))
            selected["assets"]["index.html"] = entry["assets"]["index.html"]
            self.assertEqual(site_build.split_viewer.selected_course_sha("chair", "V1", root=root, entry=selected), expected)
            # An independent online-only receipt enables the latest player without a Release.
            payload["artifacts"][0]["course_sha256"] = expected
            (root / "artifacts.index.json").write_text(json.dumps(payload))
            (root / "releases.index.json").unlink()
            files = site_build.build(root, use_releases=False, release_assets=assets.parent)
            self.assertIn("practice/chair/lesson.data.js", files)
            self.assertEqual(files["practice/chair/lesson.mp4"], viewer["lesson.mp4"])
            published = json.loads(files["site-manifest.json"])["published"]["chair"]
            self.assertEqual(published["source_state"], "current")
            self.assertEqual(published["player_state"], "split")


    def test_ready_player_shell_offers_cross_course_navigation_in_path_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_portal_root(tmp)
            entries = {}
            assets = root / "release-assets"
            for course, version, seed in (("chair", "V2", "a"), ("desk", "V1", "b")):
                entry = self.online_entry(root, course, version, seed)
                entries[course] = entry
                source = root / "staging" / f"{course}-{version}"
                tag_dir = assets / entry["tag"]
                tag_dir.mkdir(parents=True)
                for name in ("index.html", "lesson.mp4"):
                    (tag_dir / name).write_bytes((source / name).read_bytes())
            index = releases_index.empty_index()
            for entry in entries.values():
                index = releases_index.upsert(index, entry)
            releases_index.write_index(root / "releases.index.json", index)
            files = site_build.build(root, use_releases=False, release_assets=assets)

            chair = files["learn/chair/index.html"].decode("utf-8")
            self.assertIn('<iframe class="learn-frame" src="../../practice/chair/index.html"', chair)
            self.assertIn("2 门在线可用", chair)
            self.assertIn('href="../desk/index.html">下一门：抽屉办公桌 →</a>', chair)
            self.assertIn("没有上一门在线课程", chair)
            self.assertIn("斜背椅 · 当前", chair)
            self.assertIn('href="../desk/index.html">抽屉办公桌</a>', chair)
            self.assertNotIn('href="../practice/desk/index.html"', chair)
            desk = files["learn/desk/index.html"].decode("utf-8")
            self.assertIn('href="../chair/index.html">← 上一门：斜背椅</a>', desk)
            self.assertIn("没有下一门在线课程", desk)
            self.assertIn("2 门在线可用", desk)
            self.assertIn('href="../../learn/chair/index.html"', files["courses/chair/index.html"].decode("utf-8"))
            practice = files["practice/index.html"].decode("utf-8")
            self.assertEqual(practice.count('class="play-card"'), 2)
            self.assertEqual(practice.count('class="course-card"'), 0)


    def test_practice_mirror_from_artifacts_index_without_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_portal_root(tmp)
            release = {
                "index.html": b"<html>viewer</html>",
                "lesson.mp4": b"video-bytes",
                "cover.jpg": b"cover-bytes",
            }
            self.write_artifacts_index(root, release)
            assets = root / "release-assets" / "course-chair-V1"
            assets.mkdir(parents=True)
            for name, data in release.items():
                (assets / name).write_bytes(data)

            # no releases.index.json at all: the Pages artifact manifest alone drives the mirror
            built = site_build.build(root, use_releases=False, release_assets=root / "release-assets")
            self.assertEqual(built["practice/chair/index.html"], release["index.html"])
            self.assertEqual(built["practice/chair/lesson.mp4"], release["lesson.mp4"])
            self.assertEqual(built["practice/chair/cover.jpg"], release["cover.jpg"])
            manifest = json.loads(built["site-manifest.json"])
            self.assertEqual(manifest["mirror"]["chair"], {"version": "V1", "state": "ready", "reason": ""})
            self.assertIn("artifacts.index.json", manifest["inputs"])
            self.assertIn("跟练页 · 资产 SHA-256 校验通过", built["practice/index.html"].decode("utf-8"))
            self.assertIn("learn/chair/index.html", built)
            chair = built["courses/chair/index.html"].decode("utf-8")
            self.assertIn("打开跟练页", chair)
            self.assertIn('href="../../learn/chair/index.html"', chair)
            self.assertNotIn("线上发布", chair)  # Release archive is a separate outlet and stays empty

            # video missing -> explicit degraded page without broken Release download links
            (assets / "lesson.mp4").unlink()
            degraded = site_build.build(root, use_releases=False, release_assets=root / "release-assets")
            page = degraded["practice/chair/index.html"].decode("utf-8")
            self.assertIn("视频不可用", page)
            self.assertIn("下一次 Pages 构建会重新拉取已登记的课程资产并校验 SHA-256", page)
            self.assertIn("演示视频不可用，当前不提供跟练页", page)
            self.assertNotIn("仍可下载发布资产", page)
            self.assertEqual(json.loads(degraded["site-manifest.json"])["mirror"]["chair"]["state"], "video_missing")

            # unknown course in artifacts.index.json fails loudly
            payload = json.loads((root / "artifacts.index.json").read_text(encoding="utf-8"))
            payload["artifacts"][0]["course"] = "ghost"
            (root / "artifacts.index.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            with self.assertRaises(ValueError):
                site_build.build(root, use_releases=False)


    def test_embedded_paths_must_reference_a_visible_course(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_portal_root(tmp)
            paths_file = root / "courses/paths.json"
            payload = json.loads(paths_file.read_text(encoding="utf-8"))
            payload["paths"][0]["courses"] = ["chair", "ghost"]
            paths_file.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            with self.assertRaises(ValueError):
                site_build.build(root, use_releases=False)


class PracticeCenterContractTest(unittest.TestCase):
    def test_practice_center_lists_ready_players_only_and_keeps_courses_in_library(self):
        catalog = course_catalog.read(ROOT / "courses")["courses"]
        # Comparison versions (baseline superseded by another course) keep a page but
        # no catalog slot, so they are excluded from the discoverability sweep.
        visible = sorted(
            cid for cid, entry in catalog.items()
            if not entry.get("hidden")
            and not (entry.get("status") == "baseline" and entry.get("superseded_by")))
        files = site_build.build(ROOT, use_releases=False)
        page = files["practice/index.html"].decode("utf-8")
        main = page[page.index("<main"):page.index("</main>")]
        self.assertIn("<h1>跟练中心</h1>", main)
        self.assertIn("还没有完成资产校验的跟练页", main)
        self.assertNotIn('<details class="unpublished-courses"', main)
        self.assertNotIn('id="unpublished-courses"', main)
        self.assertNotIn('class="course-card"', main)
        self.assertNotIn('class="play-card"', main)
        self.assertNotIn("<img", main)
        for cid in visible:
            self.assertNotIn(f'href="../courses/{cid}/index.html"', main)
        # every visible course stays discoverable in the single course library
        courses = files["courses/index.html"].decode("utf-8")
        for cid in visible:
            self.assertIn(f'href="{cid}/index.html"', courses)
        paths = json.loads((ROOT / "courses/paths.json").read_text(encoding="utf-8"))["paths"]
        for row in paths:
            self.assertIn(row["title"], courses)


class MirrorBudgetContractTest(unittest.TestCase):
    def _mirror(self, size):
        return {
            "state": "ready",
            "version": "V1",
            "reason": "",
            "entry": {
                "course": "x", "version": "V1", "tag": "course-x-V1",
                "assets": {
                    "index.html": {"size": size, "sha256": "a" * 64},
                    "lesson.mp4": {"size": 0, "sha256": "b" * 64},
                },
                "viewer": {"html": "index.html", "video": "lesson.mp4"},
                "files": {"index.html": "https://example.invalid/index.html",
                          "lesson.mp4": "https://example.invalid/lesson.mp4"},
            },
            "roles": {},
        }

    def test_budget_keeps_fitting_prefix_and_marks_overflow_as_release_only(self):
        from types import SimpleNamespace
        budget_mb = 100 / (1024 * 1024)
        plan = SimpleNamespace(
            root=ROOT, paths_conf=None, course_ids=["alpha", "beta", "gamma"],
            course_out={cid: f"courses/{cid}/index.html" for cid in ("alpha", "beta", "gamma")},
            practice_conf={"mirror_budget_mb": budget_mb},
            mirror={"alpha": self._mirror(60), "beta": self._mirror(50), "gamma": self._mirror(30)},
        )
        infos = {cid: {"id": cid, "hidden": False, "title": cid, "steps": 1, "chapters": [],
                       "summary": "", "subtitle": ""} for cid in plan.course_ids}
        site_build.apply_mirror_budget(plan, infos)
        self.assertEqual(plan.mirror["alpha"]["state"], "ready")
        self.assertEqual(plan.mirror["gamma"]["state"], "ready")
        self.assertEqual(plan.mirror["beta"]["state"], "unavailable")
        self.assertTrue(plan.mirror["beta"]["mirror_excluded"])
        self.assertIn("镜像预算", plan.mirror["beta"]["reason"])
        self.assertIn("离线包与成片仍可从 GitHub Release 下载", plan.mirror["beta"]["reason"])

    def test_invalid_budget_is_rejected(self):
        from types import SimpleNamespace
        plan = SimpleNamespace(practice_conf={"mirror_budget_mb": 0})
        with self.assertRaises(ValueError):
            site_build.mirror_budget_bytes(plan)


if __name__ == "__main__":
    unittest.main()
