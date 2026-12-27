# test-suite: helper
"""Docs/tables/theme/preview/cover visual and resource contracts.

Runnable directly or imported by tests/test_site_build.py; shared fixtures live in
site_build_support.py. Not auto-added to fast gate (compatibility aggregator stays audited).
"""
try:
    from .site_build_support import *
except ImportError:  # direct execution: python tests/test_site_*.py
    from site_build_support import *



class SiteVisualContractTest(SiteBuildCase):

    def test_markdown_document_query_is_preserved_without_raw_markdown_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_root(tmp)
            readme = root / "README.md"
            readme.write_text(readme.read_text(encoding="utf-8").replace(
                "docs/GUIDE.md#安装", "docs/GUIDE.md?download=1#安装"), encoding="utf-8")
            index = site_build.build(root, use_releases=False)["index.html"].decode("utf-8")
            self.assertIn('href="docs/GUIDE.html?download=1#安装"', index)
            self.assertNotIn("docs/GUIDE.md?download=1", index)

    def test_markdown_query_only_and_github_fallback_preserve_url_suffix(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_root(tmp)
            manifest = json.loads((root / "site.json").read_text(encoding="utf-8"))
            manifest["repository"] = "owner/repo"
            (root / "site.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
            readme = root / "README.md"
            readme.write_text(readme.read_text(encoding="utf-8").replace(
                "[指南](docs/GUIDE.md#安装)",
                "[指南](docs/GUIDE.md#安装) · [下载](?download=1#安装) · "
                "[源码](scripts/course_sources?download=1#安装)"), encoding="utf-8")
            index = site_build.build(root, use_releases=False)["index.html"].decode("utf-8")
            self.assertIn('href="?download=1#安装"', index)
            self.assertIn('href="https://github.com/owner/repo/blob/master/scripts/course_sources'
                          '?download=1#安装"', index)

    def test_slug_matches_github_anchor_rules_used_by_docs(self):
        samples = ["V21 分享素材体积", "明确五条禁区：", "一、看课与跟练", "`geometry OK`", "1. 仓库固定位置"]
        for text in samples:
            self.assertEqual(site_build.slug(text), test_docs.slug(text), text)
        for path in [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]:
            for line in path.read_text(encoding="utf-8").splitlines():
                match = site_build.HEADING.match(line)
                if match:
                    self.assertEqual(site_build.slug(match.group(2)), test_docs.slug(match.group(2)),
                                     f"{path.name}: {line}")


    def test_markdown_syntax_links_assets_and_exclusions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_root(tmp)
            files = site_build.build(root, use_releases=False)
            html = files["index.html"].decode("utf-8")

            # blocks and inline syntax
            self.assertIn("<h1 id=\"测试站\">测试站</h1>", html)
            self.assertIn('<h2 id="重复">重复</h2>', html)
            self.assertIn('<h2 id="重复-1">重复</h2>', html)
            self.assertIn("<table><thead><tr><th>名称</th><th style=\"text-align:center\">说明</th></tr></thead>", html)
            self.assertIn("<code>a|b</code>", html)
            self.assertIn("<strong>粗体</strong>", html)
            self.assertIn("<em>斜体</em>", html)
            self.assertIn("<del>删</del>", html)
            self.assertIn("<ul><li>一级<ul><li>二级 <code>code</code></li></ul></li>", html)
            self.assertIn("<ol><li>第一</li><li>第二</li></ol>", html)
            self.assertIn("<blockquote><p>引用 <strong>内容</strong></p></blockquote>", html)
            self.assertIn('<pre><code class="language-python">x = &quot;&lt;tag&gt;&quot;</code></pre>', html)
            self.assertIn('<pre><code class="language-sh">echo hi</code></pre>', html)
            self.assertIn('<img src="pic.gif" alt="图解"', html)
            self.assertIn('href="https://example.com/?a=1&amp;b=2"', html)
            self.assertIn('href="https://example.org/x"', html)

            # link rewriting and asset copying
            self.assertIn('href="docs/GUIDE.html#安装"', html)
            self.assertIn('<span>文档</span><a href="docs/GUIDE.html">指南</a>', html)
            self.assertIn('href="data.txt"', html)
            self.assertEqual(files["data.txt"], b"asset")
            self.assertEqual(files["pic.gif"], b"GIF89a")

            # exclusions: page not built, asset not copied, link degraded to plain text
            self.assertNotIn("docs/private.html", files)
            self.assertNotIn("docs/private.md", files)
            self.assertNotIn("private.md", html)
            self.assertIn("私有文档", html)

            # cross-page link + anchor back to a duplicated heading
            guide = files["docs/GUIDE.html"].decode("utf-8")
            self.assertIn('href="../index.html#重复-1"', guide)
            self.assertIn('href="../index.html"', guide)

            ids, links = parse(html)
            self.assertIn("重复-1", ids)
            for href in links:
                parts = urlsplit(href)
                if parts.scheme:
                    continue
                target = posixpath.normpath(posixpath.join(unquote(parts.path))) if parts.path else "index.html"
                self.assertIn(target, files, href)


    def test_experience_contracts_meta_pager_anchors_404_sitemap_and_theme(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_root(tmp)
            self.write_course(root, "chair", "斜背椅", 37)
            manifest = json.loads((root / "site.json").read_text(encoding="utf-8"))
            manifest.update({"description": "站点描述", "base_url": "https://example.github.io/demo/",
                             "repository": "owner/repo"})
            (root / "site.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
            files = site_build.build(root, use_releases=False)

            index = files["index.html"].decode("utf-8")
            self.assertIn('<meta name="description" content="站点描述">', index)
            self.assertIn('<link rel="canonical" href="https://example.github.io/demo/index.html">', index)
            self.assertIn('<meta property="og:url" content="https://example.github.io/demo/index.html">', index)
            self.assertIn('<meta property="og:title" content="Fixtures &amp; &lt;Test&gt;">', index)
            self.assertIn('https://github.com/owner/repo/blob/master/README.md', index)
            self.assertIn('https://github.com/owner/repo/edit/master/README.md', index)
            # pager: README is first (no previous), next is docs/GUIDE
            self.assertIn('href="docs/GUIDE.html">下一篇：指南 →</a>', index)
            self.assertNotIn("← 上一篇", index)

            guide = files["docs/GUIDE.html"].decode("utf-8")
            self.assertIn('href="../index.html">← 上一篇：测试站</a>', guide)
            self.assertNotIn("下一篇：", guide)
            self.assertIn("https://github.com/owner/repo/blob/master/docs/GUIDE.md", guide)
            self.assertIn("https://github.com/owner/repo/edit/master/docs/GUIDE.md", guide)
            self.assertIn('<link rel="canonical" href="https://example.github.io/demo/docs/GUIDE.html">', guide)

            chair = files["courses/chair/index.html"].decode("utf-8")
            self.assertIn('name="description" content="斜背椅摘要"', chair)
            self.assertNotIn('aria-label="章节导航"', chair)
            self.assertIn('<details id="chapter-1" open>', chair)
            self.assertIn('<li id="step-1-1">', chair)
            # Step rows keep their ids for deep links, but no longer append a self-link "#"
            # to every step (which bloated copied outlines into 37 extra URLs).
            self.assertNotIn('href="#step-1-1"', chair)
            self.assertNotIn('aria-label="链接到第 1 章第 1 步"', chair)
            self.assertIn('id="step-1-37"', chair)
            self.assertIn("https://github.com/owner/repo/edit/master/courses/chair/chair.json", chair)

            missing = files["404.html"].decode("utf-8")
            self.assertIn('<meta name="robots" content="noindex">', missing)
            self.assertIn('href="https://example.github.io/demo/"', missing)
            self.assertIn('href="https://example.github.io/demo/courses/index.html"', missing)
            self.assertIn('href="https://example.github.io/demo/docs/GUIDE.html"', missing)
            self.assertNotIn('rel="canonical"', missing)

            sitemap = files["sitemap.xml"].decode("utf-8")
            self.assertTrue(sitemap.startswith('<?xml version="1.0" encoding="UTF-8"?>'))
            for rel in files:
                if rel.endswith(".html") and rel != "404.html":
                    self.assertIn(f"<loc>https://example.github.io/demo/{rel}</loc>", sitemap)
            self.assertNotIn("404.html", sitemap)
            self.assertEqual(files["robots.txt"].decode("utf-8"),
                             "User-agent: *\nAllow: /\nSitemap: https://example.github.io/demo/sitemap.xml\n")

            # theme variables live in the single external stylesheet linked by every page
            site_css = files["site.css"].decode("utf-8")
            self.assertIn('<link rel="stylesheet" href="site.css">', index)
            self.assertIn('<link rel="icon" type="image/svg+xml" href="favicon.svg">', index)
            self.assertIn("<svg", files["favicon.svg"].decode("utf-8"))
            self.assertIn("@media (prefers-color-scheme:light)", site_css)
            self.assertIn("@media print", site_css)
            for rel, raw in files.items():
                if not rel.endswith(".html"):
                    continue
                html = raw.decode("utf-8")
                self.assertNotIn("<style>", html, rel)
                self.assertNotIn("data:image/svg+xml;base64", html, rel)
                icon = re.search(r'<link rel="icon"[^>]*href="([^"]+)"', html)
                if icon:
                    icon_out = posixpath.normpath(posixpath.join(posixpath.dirname(rel), icon.group(1)))
                    self.assertEqual(icon_out, "favicon.svg", rel)
                links = re.findall(r'<link rel="stylesheet" href="([^"]+)">', html)
                self.assertTrue(links, rel)
                resolved = [posixpath.normpath(posixpath.join(posixpath.dirname(rel), href))
                            for href in links]
                self.assertEqual(resolved[0], "site.css", rel)
                for target in resolved[1:]:
                    self.assertIn(target, files, rel)
            self.assertNotIn("<script", chair)

            # fixture without base_url / repository: no absolute extras, 404 still links home relatively
            with tempfile.TemporaryDirectory() as plain_tmp:
                plain = self.make_root(plain_tmp)
                outputs = site_build.build(plain, use_releases=False)
                self.assertNotIn("sitemap.xml", outputs)
                self.assertNotIn("robots.txt", outputs)
                plain_index = outputs["index.html"].decode("utf-8")
                self.assertNotIn('rel="canonical"', plain_index)
                self.assertNotIn("github.com/owner/repo", plain_index)
                self.assertIn('name="description" content="Fixtures &amp; &lt;Test&gt;"', plain_index)
                plain_404 = outputs["404.html"].decode("utf-8")
                self.assertIn('href="index.html"', plain_404)
                self.assertIn('href="courses/index.html"', plain_404)


    def test_narrow_docs_tables_and_groups_hub_design_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_portal_root(tmp)
            (root / "docs/GUIDE.md").write_text(
                "# 指南\n\n[首页](../README.md) · [说明](LEARN.md)\n\n"
                "这是指南正文，用来验证开发者文档卡片摘要会自动取自第一段正文。\n\n"
                "| 列一 | 列二 |\n| --- | --- |\n| 值一 | 很长的值二 |\n",
                encoding="utf-8")
            files = site_build.build(root, use_releases=False)

            guide = files["docs/GUIDE.html"].decode("utf-8")
            self.assertIn('<div class="doc-page">', guide)
            self.assertIn('<nav class="doc-crumb" aria-label="面包屑">', guide)
            self.assertIn('<code class="doc-source">docs/GUIDE.md</code>', guide)
            self.assertIn('<div class="table-scroll" role="region" aria-label="表格" tabindex="0">'
                          '<table><thead><tr><th>列一</th><th>列二</th></tr></thead>', guide)
            self.assertIn('<td data-label="列一">值一</td>', guide)
            self.assertIn('<td data-label="列二">很长的值二</td>', guide)
            css = files["site.css"].decode("utf-8")
            assert_rule(self, css, ".table-scroll td::before", "content:attr(data-label")
            self.assertIn("details.nav-more{position:static", css)
            self.assertIn('<div class="nav-docs">', guide)
            self.assertIn("details.nav-more{position:relative;margin:0;padding:0;border:0", css)
            self.assertIn("@media (max-width:720px)", css)

            dev = files["dev/index.html"].decode("utf-8")
            self.assertIn('class="hub-head"', dev)
            self.assertIn('class="doc-grid"', dev)
            self.assertIn("开发者文档", dev)
            self.assertIn("这是指南正文", dev)
            self.assertIn('<summary aria-current="true">开发者</summary>', dev)
            self.assertEqual(dev.count('class="doc-card"'), 2)  # README + GUIDE, learn hub excluded

            learn = files["learn/index.html"].decode("utf-8")
            self.assertNotIn('class="doc-crumb"', learn)

            courses = files["courses/index.html"].decode("utf-8")
            self.assertIn('class="hub-head courses-head"', courses)
            self.assertIn('class="courses-title-row"', courses)
            self.assertIn('class="courses-summary"', courses)
            self.assertIn("独立创作任务", courses)
            self.assertNotIn("课程库 · 唯一课程总目录", courses)
            self.assertNotIn("按顺序推荐先修与下一步", courses)
            self.assertNotIn('class="small hub-note"', courses)
            self.assertIn('class="paths-embed" id="paths"', courses)
            self.assertIn('<details class="paths-more"><summary>路线说明</summary>', courses)
            self.assertIn('class="catalog-bar"', courses)
            self.assertIn('<details class="legend-fold"><summary>难度说明</summary>', courses)
            self.assertIn('id="level-all"', courses)
            self.assertEqual(courses.count('class="course-card"'), courses.count('class="card-outcome"'))
            self.assertIn('class="card-cover fallback"', courses)
            assert_rule(self, css, ".course-card .card-cover.fallback", "aspect-ratio:auto")


class PresentationPreviewThemeTest(unittest.TestCase):
    def test_theme_presets_are_the_single_source_and_malformed_theme_is_rejected(self):
        themes = site_build._load_presentation_themes(ROOT)
        self.assertEqual(tuple(themes), presentation.THEME_IDS)
        for theme_id in themes:
            raw = json.loads((ROOT / "engine/themes" / f"{theme_id}.json").read_text(encoding="utf-8"))
            self.assertEqual(themes[theme_id]["colors"], raw["colors"])
            self.assertEqual(themes[theme_id]["shape"], raw["shape"])
        with tempfile.TemporaryDirectory() as tmp:
            theme_dir = Path(tmp) / "engine/themes"
            theme_dir.mkdir(parents=True)
            for theme_id in presentation.THEME_IDS:
                raw = json.loads((ROOT / "engine/themes" / f"{theme_id}.json").read_text(encoding="utf-8"))
                if theme_id == "classroom":
                    raw["colors"]["background"] = "not-a-color"
                (theme_dir / f"{theme_id}.json").write_text(
                    json.dumps(raw, ensure_ascii=False), encoding="utf-8")
            with self.assertRaises(ValueError):
                site_build._load_presentation_themes(tmp)

    def test_preview_markup_and_css_are_generated_from_the_shared_registry(self):
        import site_presentation
        self.assertIs(site_build.render_presentation_preview, site_presentation.render_presentation_preview)
        self.assertIs(site_build._load_presentation_themes, site_presentation._load_presentation_themes)
        self.assertIs(site_build.PRESENTATION_CSS, site_presentation.PRESENTATION_CSS)
        source = SCRIPT.with_name("site_presentation.py").read_text(encoding="utf-8")
        self.assertIn("import presentation", source)
        self.assertIn("presentation.THEME_IDS", source)
        self.assertIn("presentation.UI_SIZES", source)
        self.assertIn("presentation.PREF_TOGGLES", source)
        self.assertIn("presentation.RATES", source)
        self.assertIn("presentation.high_contrast_css_vars", source)
        # The old private copies of theme ids, colour keys and high-contrast palette must stay gone.
        for stale in ("PRESENTATION_THEMES", "PRESENTATION_THEME_ROLES", "PRESENTATION_COLOR_KEYS",
                      "PRESENTATION_CSS_TOKENS"):
            self.assertNotIn(stale, source)
        preview_source = source
        for value in presentation.HIGH_CONTRAST_COLORS.values():
            self.assertNotIn(value, preview_source, value)

        css = site_build._presentation_preference_css()
        for item in presentation.UI_SIZES:
            self.assertIn(f".pres-demo:has(#pres-size-{item['id']}:checked) .pres-workspace{{font-size:{item['px']}}}", css)
        for item in presentation.RATES:
            suffix = site_build._pres_rate_suffix(item["value"])
            self.assertIn(f".pres-demo:has(#{site_build._pres_rate_id(item['value'])}:checked) .pres-rate-v.r{suffix}", css)
        for name, value in presentation.high_contrast_css_vars("--p-").items():
            self.assertIn(f"{name}:{value}", css)
        for toggle in presentation.PREF_TOGGLES:
            self.assertIn(site_build._pres_toggle_id(toggle), css)

        # Patching the registry must flow through to generated preview CSS (no private cache).
        with mock.patch.object(presentation, "UI_SIZES",
                               presentation.UI_SIZES + ({"id": "xl", "label": "超大", "px": "22px"},)):
            patched = site_build._presentation_preference_css()
            self.assertIn("pres-size-xl", patched)
            self.assertIn("font-size:22px", patched)


class MarkdownLeadTest(unittest.TestCase):
    def test_long_lead_cuts_at_sentence_boundary_when_available(self):
        from site_markdown import markdown_lead
        text = "第一句说明站点怎么派生导航、页面和发布清单，内容足够长。第二句继续解释其他工程细节，直到超过限制。"
        lead = markdown_lead(text, limit=32)
        self.assertTrue(lead.endswith("。"), lead)
        self.assertEqual(lead, "第一句说明站点怎么派生导航、页面和发布清单，内容足够长。")
        short_limit = markdown_lead("没有任何句末标点的很长很长很长很长很长很长的摘要文字", limit=12)
        self.assertTrue(short_limit.endswith("…"))


class DocTocAndWideTableTest(unittest.TestCase):
    def test_long_docs_get_toc_and_wide_tables_scroll_on_mobile(self):
        from site_markdown import Markdown
        md = Markdown(lambda src: src)
        html = md.render("## A\n\nx\n\n## B\n\ny\n\n## C\n\nz\n\n## D\n\nw\n\n"
                         "| a | b | c |\n| --- | --- | --- |\n| 1 | 2 | 3 |\n")
        self.assertIn('data-wide="1"', html)
        toc = site_build.render_doc_toc(html)
        self.assertIn('<details class="doc-toc"><summary>本页目录 <small>4 节</small></summary>', toc)
        self.assertIn('href="#a"', toc)
        self.assertEqual(site_build.render_doc_toc("## A\n\nx"), "")


class SiteDedupContractTest(unittest.TestCase):
    def test_retired_docs_page_redirects_and_public_pages_have_unique_metadata(self):
        files = site_build.build(ROOT, use_releases=False)
        pres = files["presentation/index.html"].decode("utf-8")
        self.assertNotIn("<style", pres)
        self.assertIn('<link rel="stylesheet" href="../site.css">', pres)
        self.assertIn('<link rel="stylesheet" href="presentation.css">', pres)
        pres_css = files["presentation/presentation.css"].decode("utf-8")
        assert_rule(self, pres_css, ".pres-workspace")
        assert_rule(self, pres_css, ".pres-demo")

        redirect = files["docs/INDEX.html"].decode("utf-8")
        self.assertIn("<title>已合并：开发者文档 · ", redirect)
        self.assertIn('<meta name="robots" content="noindex,follow">', redirect)
        self.assertIn(f'<link rel="canonical" href="https://eghrhegpe.github.io/Blender-Ai-Motion-Studio/dev/index.html">', redirect)
        self.assertIn('<meta http-equiv="refresh" content="0; url=../dev/index.html">', redirect)
        self.assertIn('<a href="../dev/index.html">开发者文档</a>', redirect)
        self.assertNotIn("文档索引与职责边界", redirect)

        sitemap = files["sitemap.xml"].decode("utf-8")
        self.assertNotIn("docs/INDEX.html", sitemap)

        dev = files["dev/index.html"].decode("utf-8")
        self.assertIn("文档状态与职责表", dev)
        self.assertIn("/blob/master/docs/INDEX.md", dev)
        self.assertNotIn('<h3><a href="../docs/INDEX.html"', dev)
        self.assertNotIn('href="../docs/INDEX.html"', dev[dev.index("<header"):dev.index("</header>")])

        groups = {}
        for rel, raw in files.items():
            if not rel.endswith(".html"):
                continue
            text = raw.decode("utf-8")
            robots = re.search(r'<meta name="robots" content="([^"]*)"', text)
            if robots and "noindex" in robots.group(1).lower():
                continue
            match = re.search(r'<meta name="description" content="([^"]*)">', text)
            self.assertIsNotNone(match, rel)
            self.assertTrue(match.group(1).strip(), rel)
            groups.setdefault(match.group(1), []).append(rel)
        duplicates = {desc: paths for desc, paths in groups.items() if len(paths) > 1}
        self.assertEqual(duplicates, {}, "public pages must not share a meta description")

        sys.path.insert(0, str(ROOT / "tools"))
        import audit_site_dedup
        report = audit_site_dedup.analyze(files)
        self.assertTrue(report["summary"]["ok"], report["summary"])
        self.assertEqual(report["summary"]["duplicate_descriptions"], 0)
        expected_redirects = {
            "docs/INDEX.html": "dev/index.html",
            "paths/index.html": "courses/index.html",
            "learn/tshirt-b/index.html": "courses/tshirt-b/index.html",
            "practice/tshirt-b/index.html": "courses/tshirt-b/index.html",
        }
        self.assertEqual(report["summary"]["redirect_pages"], len(expected_redirects))
        redirect_rows = {row["from"]: row for row in report["redirects"]}
        self.assertEqual(set(redirect_rows), set(expected_redirects))
        for source, target in expected_redirects.items():
            row = redirect_rows[source]
            self.assertTrue(row["ok"], row)
            self.assertTrue(row["canonical_target"])
            self.assertEqual(row["to"], target)
            self.assertIn(target, row["expected_canonical"])

        # Negative sample: refresh target stays correct, but canonical points at another page.
        wrong = dict(files)
        wrong["docs/INDEX.html"] = redirect.replace("/dev/index.html\"", "/courses/chair/index.html\"", 1).encode("utf-8")
        bad_report = audit_site_dedup.analyze(wrong)
        row = next(row for row in bad_report["redirects"] if row["from"] == "docs/INDEX.html")
        self.assertTrue(row["target_exists"])
        self.assertFalse(row["canonical_target"])
        self.assertFalse(row["ok"])
        self.assertFalse(bad_report["summary"]["ok"])


class CoverSourceContractTest(unittest.TestCase):
    def test_verified_mirror_poster_wins_over_unbound_old_cover(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plan = SimpleNamespace(root=root, assets={}, mirror={
                "nightstand": {"state": "ready", "roles": {"poster": {"status": "ok", "name": "cover.jpg"}}},
                "shelf": {"state": "ready", "roles": {"poster": {"status": "missing", "name": ""}}},
            })
            self.assertEqual(site_build.cover_src(plan, "practice/index.html", "nightstand"),
                             "nightstand/cover.jpg")
            self.assertIsNone(site_build.cover_src(plan, "practice/index.html", "shelf"))
            markup = site_build.cover_html(plan, "practice/index.html", "nightstand", "床头柜", "家具", "nightstand/index.html")
            self.assertIn('src="nightstand/cover.jpg"', markup)
            fallback = site_build.cover_html(plan, "practice/index.html", "shelf", "书架", "家具", "shelf/index.html")
            self.assertIn("card-cover fallback", fallback)

            repo_cover = root / "docs/media/covers/nightstand.webp"
            repo_cover.parent.mkdir(parents=True)
            repo_cover.write_bytes(b"RIFF0000WEBP")
            self.assertEqual(site_build.cover_src(plan, "practice/index.html", "nightstand"),
                             "nightstand/cover.jpg")
            self.assertNotIn("docs/media/covers/nightstand.webp", plan.assets)
            # Even a valid historical frame sidecar cannot override the current
            # public Release poster once it is ready.
            from unittest.mock import patch
            with patch("site_common.title_frame_repo_cover", return_value=True):
                self.assertEqual(site_build.cover_src(plan, "practice/index.html", "nightstand"),
                                 "nightstand/cover.jpg")
            plan.mirror["nightstand"]["roles"]["poster"]["status"] = "missing"
            self.assertEqual(site_build.cover_src(plan, "practice/index.html", "nightstand"),
                             "../docs/media/covers/nightstand.webp")
            self.assertIn("docs/media/covers/nightstand.webp", plan.assets)


if __name__ == "__main__":
    unittest.main()
