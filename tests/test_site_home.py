# test-suite: helper
"""Home page visual and content contracts.

Runnable directly or imported by tests/test_site_build.py; shared fixtures live in
site_build_support.py. Not auto-added to fast gate (compatibility aggregator stays audited).
"""
try:
    from .site_build_support import *
except ImportError:  # direct execution: python tests/test_site_*.py
    from site_build_support import *



class SiteHomeContractTest(SiteBuildCase):

    def test_repo_home_five_screens_use_real_assets_and_derived_numbers(self):
        files = site_build.build(ROOT, use_releases=False)
        index = files["index.html"].decode("utf-8")
        # five visual screens in reading order
        markers = ('<section class="hero">', 'id="courses-showcase"', 'id="teaching-difference"',
                   'id="practice"', 'id="projects-showcase"')
        positions = [index.index(marker) for marker in markers]
        self.assertEqual(positions, sorted(positions))
        # first screen: primary CTA leads to the single course catalogue
        self.assertIn('class="btn primary" href="courses/index.html">开始选课</a>', index)
        self.assertNotIn('class="dirs"', index)
        self.assertNotIn('class="flow"', index)
        self.assertNotIn("按方向浏览", index)
        self.assertIn('<figure class="hero-art"><img src="docs/media/covers/goblet.webp"', index)
        # teaching difference uses real course frames, not placeholders
        for asset in ("docs/media/showcase/bow-step08.webp", "docs/media/showcase/bow-step11.webp",
                      "docs/media/showcase/skirt-process.webp", "docs/media/covers/bow.webp",
                      "docs/media/practice-view.webp"):
            self.assertIn(asset, files)
            self.assertEqual(files[asset][:4], b"RIFF", asset)  # WebP
            self.assertLessEqual(len(files[asset]), 40 * 1024, f"{asset} should stay small for Pages")
            self.assertIn(asset, index, asset)
        self.assertEqual(index.count('class="compare-step"'), 3)
        self.assertIn('src="docs/media/practice-view.webp"', index)
        self.assertIn('class="practice-shot"', index)
        self.assertEqual(index.count('class="compare-case-head"'), 1)
        self.assertEqual(index.count('class="compare-case compare-split"'), 1)
        # screen 5: compact project teaser list from courses/projects.json (no duplicate cover grid)
        projects = site_build.course_projects.assemble(ROOT, site_build.load_declared_data(ROOT, "courses/projects.json", "projects"))[0]["projects"]
        self.assertGreaterEqual(index.count('<ul class="home-teasers">'), 1)
        self.assertNotIn('class="project-card"', index)
        for row in projects[:4]:
            self.assertIn(f'href="projects/index.html#project-{row["id"]}"', index)
            self.assertIn(row["title"], index)
        # proof numbers are derived but deliberately limited to courses
        courses = files["courses/index.html"].decode("utf-8")
        card_count = courses.count('<article class="course-card"')
        self.assertIn(f'<b>{card_count}</b> 门课程', index)
        self.assertNotIn("条学习路线", index)
        self.assertNotIn("个作品任务", index)
        self.assertIn('class="home-kicker"', index)
        # phone layout: featured courses and route recommendations become swipeable card strips
        self.assertIn('.home-page .course-grid{display:flex;align-items:flex-start;', files["site.css"].decode("utf-8"))
        self.assertIn('.home-page .course-card{flex:0 0 82%;scroll-snap-align:start}', files["site.css"].decode("utf-8"))
        featured_html = index[index.index('id="courses-showcase"'):index.index('id="teaching-difference"')]
        self.assertNotIn('loading="lazy"', featured_html)
        self.assertNotIn("<script", index)


    def test_wide_desktop_layout_is_compact_and_steps_have_no_self_links(self):
        files = site_build.build(ROOT, use_releases=False)
        index = files["index.html"].decode("utf-8")
        courses = files["courses/index.html"].decode("utf-8")
        css = files["site.css"].decode("utf-8")
        # desktop breakpoint widens the page and fits the featured cards / catalogue groups
        self.assertIn("@media (min-width:1400px)", css)
        self.assertIn("main.wide{max-width:96rem}", css)
        self.assertIn(".home-page .course-grid{grid-template-columns:repeat(4,minmax(0,1fr))", css)
        # auto-fill (not auto-fit): a category with one card must keep one column width
        # instead of stretching that lone card across the whole row.
        self.assertIn(".courses-page .course-grid{grid-template-columns:repeat(auto-fill,minmax(15.5rem,1fr))", css)
        # cards fold meta + CTA into one footer row instead of stacking two blocks
        self.assertIn('<div class="card-foot"><p class="card-meta">操作量 ', courses)
        self.assertEqual(courses.count('class="card-foot"'), courses.count('class="course-card"') + courses.count('class="course-card scene-card"'))
        self.assertIn(".card-foot{margin:auto 0 0;display:flex;", css)
        # teaching-difference puts the frame strip and the process sheet side by side
        self.assertIn('<div class="compare-board">', index)
        self.assertIn(".compare-board{display:grid;", css)
        self.assertIn(".compare-board .compare-sheet img{width:auto;max-width:100%;max-height:15rem;", css)
        # practice screenshot keeps a bounded height instead of blowing up to full content width
        self.assertIn("grid-template-columns:minmax(0,50rem) minmax(0,1fr)", css)
        # course step rows keep deep-link ids without a per-step "#" anchor link
        chair = files["courses/chair/index.html"].decode("utf-8")
        self.assertNotIn('href="#step-', chair)
        self.assertIn('<li id="step-1-1">', chair)

    def test_home_compare_validates_and_renders(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_portal_root(tmp)
            manifest = json.loads((root / "site.json").read_text(encoding="utf-8"))
            manifest["home"]["compare"] = {
                "title": "看懂几何怎么变", "lead": "真实画面",
                "strip": {"title": "同一模型", "note": "课程截帧", "frames": [
                    {"image": "docs/media/covers/chair.webp", "step": "01 / 12", "label": "起形"},
                    {"image": "docs/media/covers/chair.webp", "step": "12 / 12", "label": "完成"},
                ]},
                "sheet": {"title": "六阶段", "image": "docs/media/covers/chair.webp",
                          "alt": "真实界面", "note": "阶段说明", "course": "chair"},
            }
            # legacy home keys are ignored after the IA collapse and never rendered
            manifest["home"]["practice_features"] = [{"title": "操作演示", "text": "旧能力卡"}]
            manifest["home"]["flow"] = [{"title": "旧步骤", "text": "旧学习流程"}]
            (root / "site.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
            files = site_build.build(root, use_releases=False)
            index = files["index.html"].decode("utf-8")
            self.assertIn("看懂几何怎么变", index)
            self.assertIn('class="compare-strip"', index)
            self.assertEqual(index.count('class="compare-step"'), 2)
            self.assertIn("六阶段", index)
            self.assertIn('href="courses/chair/index.html">看完整课程 →</a>', index)
            self.assertNotIn("旧能力卡", index)
            self.assertNotIn("旧学习流程", index)
            self.assertIn('href="projects/index.html#project-chair-variant"', index)

            # broken compare frame -> loud failure
            bad = json.loads(json.dumps(manifest))
            bad["home"]["compare"]["strip"]["frames"] = [{"label": "缺图"}]
            (root / "site.json").write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
            with self.assertRaises(ValueError):
                site_build.build(root, use_releases=False)

            # unknown sheet course -> loud failure
            bad = json.loads(json.dumps(manifest))
            bad["home"]["compare"]["sheet"]["course"] = "ghost"
            (root / "site.json").write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
            with self.assertRaises(ValueError):
                site_build.build(root, use_releases=False)


    def test_portal_home_nav_paths_embedded_projects_practice_learn_dev(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_portal_root(tmp)
            files = site_build.build(root, use_releases=False)
            index = files["index.html"].decode("utf-8")

            # home: hero, featured works, teaching why, one practice shot, compact projects teaser
            self.assertIn('<section class="hero">', index)
            self.assertIn("<h1>测试首页标题</h1>", index)
            self.assertIn("测试副标题", index)
            self.assertIn("测试眉题", index)
            self.assertIn('href="courses/index.html">开始选课</a>', index)
            self.assertIn('href="practice/index.html">直接在线跟练</a>', index)
            self.assertIn('src="docs/media/covers/chair.webp"', index)
            self.assertEqual(files["docs/media/covers/chair.webp"], b"RIFF0000WEBP")
            self.assertNotIn('class="dirs"', index)
            self.assertNotIn('class="flow"', index)
            self.assertIn('class="why"', index)
            self.assertIn("理由一", index)
            self.assertIn('class="course-grid"', index)
            self.assertIn('<h3><a href="courses/chair/index.html">斜背椅</a></h3>', index)
            self.assertIn("斜背椅副标题", index)
            self.assertIn("12 步", index)
            self.assertIn("入门", index)
            self.assertIn('class="practice-shot"', index)
            self.assertIn('class="home-teasers"', index)
            self.assertIn('href="projects/index.html#project-chair-variant"', index)
            self.assertNotIn('href="paths/index.html"', index)

            # converged primary navigation: home / course library / independent creation
            nav = index[index.index("<nav"):index.index("</nav>")]
            for target in ("index.html", "courses/index.html", "learn/index.html", "projects/index.html"):
                self.assertIn(f'href="{target}"', nav)
            self.assertIn('href="learn/index.html">知识中心</a>', nav)
            for retired in ("paths/index.html", "practice/index.html"):
                self.assertNotIn(f'href="{retired}"', nav)
            self.assertIn("<summary>开发者</summary>", nav)
            self.assertIn('href="dev/index.html"', nav)

            # course library is the single catalogue, with embedded lightweight paths + difficulty filter
            courses = files["courses/index.html"].decode("utf-8")
            self.assertIn("<h1>课程目录</h1>", courses)
            self.assertIn('class="paths-embed" id="paths"', courses)
            self.assertIn('.path-mini-grid{display:flex;align-items:flex-start;', files["site.css"].decode("utf-8"))
            self.assertIn('.path-mini{flex:0 0 84%;scroll-snap-align:start}', files["site.css"].decode("utf-8"))
            self.assertIn("家具入门线", courses)
            self.assertIn('<details class="paths-more"><summary>路线说明</summary>', courses)
            self.assertIn("先做椅子，再做办公桌。", courses)
            self.assertIn('href="chair/index.html"', courses)
            self.assertIn('href="desk/index.html"', courses)
            self.assertIn('id="level-all"', courses)
            self.assertIn('id="level-beginner"', courses)
            self.assertIn('id="level-intermediate"', courses)
            self.assertIn('id="level-advanced"', courses)
            self.assertIn('data-level="beginner"', courses)
            self.assertIn('id="cat-furniture"', courses)
            self.assertIn('href="#cat-furniture"', courses)
            self.assertIn('class="course-card"', courses)
            self.assertIn("学习难度按练习量分档", courses)
            self.assertIn("操作量 45", courses)
            self.assertIn("认识建模工具", courses)
            self.assertIn("处理复杂结构", courses)
            self.assertIn('class="card-cover fallback"', courses)  # desk has no cover asset yet
            self.assertNotIn("paths/index.html", courses)

            # old standalone paths URL is a script-free redirect to the course library
            self.assertIn("paths/index.html", files)
            paths_redirect = files["paths/index.html"].decode("utf-8")
            self.assertIn("已合并：课程目录", paths_redirect)
            self.assertIn('content="0; url=../courses/index.html"', paths_redirect)

            # course detail: one chapter map + three ways to start + folded checklist;
            # no duplicated 学习目标 milestone list above the chapters.
            chair = files["courses/chair/index.html"].decode("utf-8")
            for marker in ("课程章节", "课程文件与发布包", "练习检查清单", "得到一个方块", "尚无发布包"):
                self.assertIn(marker, chair)
            self.assertNotIn('id="start-learning"', chair)
            self.assertIn("查看课程文件", chair)
            self.assertNotIn("学习目标", chair)
            self.assertNotIn("goal-milestones", chair)
            self.assertNotIn("如何开始", chair)
            self.assertNotIn('href="../../paths/index.html"', chair)

            # compact projects page keeps goal / requirements / checklist / prerequisite link
            projects = files["projects/index.html"].decode("utf-8")
            for marker in ("改一把椅子", "把椅背改窄。", "保持四腿对称", "椅背宽度正确",
                           "先修：", 'href="../courses/chair/index.html"'):
                self.assertIn(marker, projects)
            self.assertNotIn("<dt>学习方法</dt>", projects)
            learn = files["learn/index.html"].decode("utf-8")
            self.assertIn("学习中心", learn)
            self.assertIn("怎么开始跟练", learn)
            dev = files["dev/index.html"].decode("utf-8")
            self.assertIn("开发者总览", dev)
            self.assertIn('href="../docs/GUIDE.html"', dev)
            self.assertNotIn('<article class="dev-card"><h3><a href="../learn/index.html">', dev)

            # practice centre lists ready players only, never a second unpublished course catalogue
            practice = files["practice/index.html"].decode("utf-8")
            self.assertIn("跟练中心", practice)
            self.assertIn("这里不重复维护未发布课程目录", practice)
            self.assertNotIn('<details class="unpublished-courses"', practice)
            self.assertNotIn('id="unpublished-courses"', practice)
            self.assertNotIn('href="../courses/chair/index.html"', practice)
            self.assertNotIn('href="../courses/desk/index.html"', practice)
            self.assertNotIn('class="course-card"', practice)
            self.assertNotIn("presentation/index.html", practice[practice.index("<main"):practice.index("</main>")])

            # every generated page stays script-free and local
            for rel, data in files.items():
                if rel.endswith(".html"):
                    html = data.decode("utf-8")
                    self.assertNotIn("<script", html, rel)
                    self.assertNotIn('src="http', html, rel)


if __name__ == "__main__":
    unittest.main()
