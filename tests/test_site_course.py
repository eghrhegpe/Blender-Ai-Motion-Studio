# test-suite: helper
"""Course index/detail page contracts.

Runnable directly or imported by tests/test_site_build.py; shared fixtures live in
site_build_support.py. Not auto-added to fast gate (compatibility aggregator stays audited).
"""
try:
    from .site_build_support import *
except ImportError:  # direct execution: python tests/test_site_*.py
    from site_build_support import *



class SiteCourseContractTest(SiteBuildCase):

    def test_quarry_display_changes_do_not_mutate_bound_release_source(self):
        import hashlib
        import json
        import course_library
        cid = "quarry-procedural"
        root=ROOT
        source=root/"courses"/cid/f"{cid}.json"
        registry=json.loads((root/"releases.index.json").read_text(encoding="utf-8"))
        row=next(x for x in registry["artifacts"] if x["course"]==cid)
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),row["course_sha256"])
        _,_,displays,metas=course_library.load_catalog(root/"courses")
        info=site_build.course_info(root,cid,displays[cid],metas[cid])
        self.assertEqual(info["title"],"矿坑零件成批生长")
        self.assertEqual(info["closing"],"地形、岩块、塔架、板材共 2,675 件一次生成")

    def test_course_project_discovery_validates_ownership_and_stable_ties(self):
        from site_build import course_projects
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base = root / "courses"
            for cid in ("alpha", "beta"):
                folder=base / cid
                folder.mkdir(parents=True)
                (folder / (cid + ".json")).write_text("{}")
            central = {"schema": 1, "projects": [], "discover_course_projects": True}
            alpha = base / "alpha/projects.json"
            beta = base / "beta/projects.json"
            def write(path, row):
                path.write_text(json.dumps({"schema": 1, "projects": [row]}))
            a = {"id": "task-z", "course": "alpha", "order": 10}
            b = {"id": "task-a", "course": "beta", "order": 10}
            write(alpha, a)
            write(beta, b)
            data, inputs = course_projects.assemble(root, central)
            self.assertEqual([row["id"] for row in data["projects"]], ["task-a", "task-z"])
            self.assertEqual(inputs, ("courses/alpha/projects.json", "courses/beta/projects.json"))
            self.assertTrue(all("order" not in row for row in data["projects"]))
            legacy = {"schema": 1, "projects": [a]}
            for mixed in (legacy, central | {"discover_course_projects": False}):
                with self.assertRaisesRegex(ValueError, "course-local fragments require discovery"):
                    course_projects.assemble(root, mixed)
            with self.assertRaises(ValueError):
                course_projects.assemble(root, central | {"projects": [a]})
            for broken in (b | {"id":"task-z"},b | {"course":"alpha"},b | {"order":True}):
                write(beta, broken)
                with self.assertRaises(ValueError):
                    course_projects.assemble(root, central)
            write(beta,b)
            (base/"catalog.json").write_text(json.dumps({"schema":1,"courses":{"beta":{"hidden":True}}}))
            with self.assertRaises(ValueError):
                course_projects.assemble(root,central)
            alpha.unlink()
            beta.unlink()
            self.assertEqual(course_projects.assemble(root, legacy), (legacy, ()))


    def test_goblet_practice_task_closes_course_method_goal_checklist_loop(self):
        files = site_build.build(ROOT, use_releases=False)
        projects = site_build.course_projects.assemble(ROOT, site_build.load_declared_data(ROOT, "courses/projects.json", "projects"))[0]["projects"]
        goblet = [row for row in projects if row["id"] == "goblet-variant"]
        self.assertEqual(len(goblet), 1)
        task = goblet[0]
        self.assertEqual(task["course"], "goblet")
        self.assertEqual(projects[0]["id"], "goblet-variant")  # featured on the home screen

        projects_html = files["projects/index.html"].decode("utf-8")
        for marker in ('id="project-goblet-variant"', 'class="task-cols"', "先修：",
                       "《高脚花器（薄壳版）》",
                       task["goal"], task["requirements"][0], task["checklist"][0]):
            self.assertIn(marker, projects_html)
        # every declared task keeps concise goal/requirements/checklist and a prerequisite link
        self.assertEqual(projects_html.count('<article class="task"'), len(projects))
        self.assertNotIn("<dt>学习方法</dt>", projects_html)
        # task index jumps to each task; checklists use checkbox markers
        self.assertIn('class="task-index"', projects_html)
        self.assertEqual(projects_html.count('class="task-check"'), len(projects))
        for row in projects:
            self.assertIn(f'href="#project-{row["id"]}"', projects_html)
        self.assertNotIn("旋转90度", projects_html)

        course_html = files["courses/goblet/index.html"].decode("utf-8")
        for marker in ('id="practice-task"', "学完之后的独立实践",
                       'href="../../projects/index.html#project-goblet-variant"',
                       task["goal"], task["checklist"][0]):
            self.assertIn(marker, course_html)
        self.assertNotIn("学习方法：", course_html)

        index = files["index.html"].decode("utf-8")
        self.assertIn('href="projects/index.html#project-goblet-variant"', index)
        self.assertIn(task["title"], index)


    def test_card_compact_attribution_and_detail_roles(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_root(tmp)
            self.write_course(root, "chair", "斜背椅", 8)
            self.write_course(root, "unregistered", "旧物", 8)
            original = site_build.Plan.__init__
            def with_credit(plan, *args, **kwargs):
                original(plan, *args, **kwargs)
                plan.attributions = {"chair": {
                    "creators": [{"name": "审定作者", "model": None, "source": "公开原始证据"}],
                    "contributors": [{"name": "后续修订者", "model": "实际版本",
                                      "role": "teaching_presentation", "source": "更新记录"}],
                    "evidence": ["只证明署名，不证明模型"]
                }}
            with patch.object(site_build.Plan, "__init__", with_credit):
                files = site_build.build(root, use_releases=False)
            index = files["courses/index.html"].decode()
            self.assertIn("创建：审定作者 · 模型未登记", index)
            self.assertIn("创建：未登记 · 模型未登记", index)
            self.assertNotIn("后续修订者", index)
            self.assertNotIn("实际版本", index)
            detail = files["courses/chair/index.html"].decode()
            self.assertIn("创建：审定作者 · 模型未登记", detail)
            self.assertIn('<details class="small attribution-details">', detail)
            self.assertIn("教学呈现", detail)
            self.assertIn("后续修订者 · 模型：实际版本", detail)
            self.assertIn("公开原始证据", detail)
            self.assertIn("只证明署名，不证明模型", detail)
            self.assertIn("创建：未登记 · 模型未登记",
                          files["courses/unregistered/index.html"].decode())

    def test_courses_index_and_pages_derive_from_course_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_root(tmp)
            self.write_course(root, "chair", "斜背椅", 37)
            self.write_course(root, "desk", "抽屉办公桌", 64)
            self.write_course(root, "mystery", "未分类物", 8)
            catalog = {
                "schema": 1,
                "categories": [{"id": "furniture", "title": "家具", "description": "椅、桌、柜"}],
                "courses": {"chair": {"category": "furniture"}, "desk": {"category": "furniture"}},
            }
            (root / "courses/catalog.json").write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")
            files = site_build.build(root, use_releases=False)

            index = files["courses/index.html"].decode("utf-8")
            self.assertIn("<h1>课程目录</h1>", index)
            self.assertIn("<b>3</b> 门课程", index)
            self.assertLess(index.index("斜背椅"), index.index("抽屉办公桌"))
            self.assertIn("入门", index)
            self.assertIn("进阶", index)
            self.assertIn("挑战", index)
            self.assertLess(index.index("家具"), index.index("未分类"))
            self.assertIn('href="chair/index.html"', index)
            self.assertIn("椅、桌、柜", index)

            chair = files["courses/chair/index.html"].decode("utf-8")
            self.assertIn("<h1>斜背椅</h1>", chair)
            self.assertIn("斜背椅副标题", chair)
            self.assertIn("斜背椅摘要", chair)
            self.assertIn("37 步", chair)
            self.assertIn("操作量 145", chair)  # 37 steps + 36 x len("0.3") typed characters
            self.assertIn("No. 03", chair)
            self.assertIn("<summary>01　形状", chair)
            self.assertIn("准备起形", chair)
            self.assertIn("得到一个方块", chair)
            self.assertIn("添加方块 <code>ADD</code>", chair)
            self.assertIn("步骤35 <code>S Z 0.3</code>", chair)
            self.assertIn('href="../../index.html"', chair)
            self.assertIn('href="../index.html"', chair)
            self.assertIn("尚无发布包", chair)

            # broken course source still yields a placeholder page
            (root / "courses/chair/chair.json").write_text("{broken", encoding="utf-8")
            broken = site_build.build(root, use_releases=False)
            self.assertIn("课程源无法解析", broken["courses/chair/index.html"].decode("utf-8"))


    def test_hidden_courses_are_skipped_and_superseded_baselines_keep_a_reachable_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_root(tmp)
            self.write_course(root, "formal", "正式课", 60)
            self.write_course(root, "baseline", "对照课", 10)
            self.write_course(root, "experiment", "实验课", 5)
            catalog = {
                "schema": 1,
                "categories": [{"id": "apparel", "title": "服饰织物"}],
                "courses": {
                    "formal": {"category": "apparel", "status": "formal"},
                    "baseline": {"category": "apparel", "status": "baseline", "superseded_by": "formal"},
                    "experiment": {"category": "apparel", "status": "experiment",
                                   "superseded_by": "formal", "hidden": True},
                },
            }
            (root / "courses/catalog.json").write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")
            files = site_build.build(root, use_releases=False)
            index = files["courses/index.html"].decode("utf-8")
            self.assertIn("<b>1</b> 门课程", index)
            self.assertNotIn("实验课", index)
            self.assertNotIn("courses/experiment/index.html", files)
            # A superseded baseline is a comparison artefact: no card next to the version
            # that replaced it, but its page stays readable and points both ways.
            self.assertNotIn("对照课", index)
            self.assertIn("courses/baseline/index.html", files)
            baseline = files["courses/baseline/index.html"].decode("utf-8")
            self.assertIn("对照基线 · 已由 formal 取代", baseline)
            self.assertIn("对照版，不是另一门课", baseline)
            self.assertIn('href="../formal/index.html"', baseline)
            formal = files["courses/formal/index.html"].decode("utf-8")
            self.assertNotIn("对照基线", formal)
            self.assertIn("对照版（同一件东西的另一条做法）", formal)
            self.assertIn('href="../baseline/index.html"', formal)
            if "sitemap.xml" in files:
                self.assertNotIn("baseline/", files["sitemap.xml"].decode("utf-8"))


    def test_local_releases_list_versions_with_relative_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_root(tmp)
            self.write_course(root, "chair", "斜背椅", 12)
            (root / "courses/catalog.json").write_text(json.dumps({
                "schema": 1, "categories": [{"id": "furniture", "title": "家具"}],
                "courses": {"chair": {"category": "furniture"}},
            }, ensure_ascii=False), encoding="utf-8")
            self.write_release(root, "chair-V9", "9", receipt=False)
            self.write_release(root, "chair-V10", "10", receipt=True)
            files = site_build.build(root)
            chair = files["courses/chair/index.html"].decode("utf-8")
            self.assertLess(chair.index("<strong>V10</strong>"), chair.index("<strong>V9</strong>"))
            self.assertIn("附构建回执 · 未重验", chair)
            self.assertIn("旧版或未附构建回执", chair)
            self.assertIn('href="../../../releases/chair-V10/index.html"', chair)
            self.assertIn('href="../../../releases/chair-V10/chair-V10-offline.zip"', chair)
            self.assertIn("本地 2 个版本", files["courses/index.html"].decode("utf-8"))
            # the emitted relative path really points at the release file when _site sits next to releases/
            for href in ("../../../releases/chair-V10/index.html", "../../../releases/chair-V10/chair-V10-offline.zip"):
                self.assertTrue((root / "_site/courses/chair" / href).resolve().is_file(), href)
            # public build drops local release links
            public = site_build.build(root, use_releases=False)
            self.assertNotIn("releases/", public["courses/chair/index.html"].decode("utf-8"))


    def test_online_releases_from_index_show_even_without_local_releases(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_root(tmp)
            self.write_course(root, "chair", "斜背椅", 12)
            self.declare_online_index(root)

            # declared but not yet published: no online block, no error
            empty = site_build.build(root, use_releases=False)
            self.assertIn("尚无发布包", empty["courses/chair/index.html"].decode("utf-8"))

            index = releases_index.empty_index()
            index = releases_index.upsert(index, self.online_entry(root, "chair", "V10", seed="a", receipt=True))
            index = releases_index.upsert(index, self.online_entry(root, "chair", "V2", seed="b", receipt=False))
            releases_index.write_index(root / "releases.index.json", index)

            # public/CI build (--no-releases) still shows the online manifest
            online = site_build.build(root, use_releases=False)
            chair = online["courses/chair/index.html"].decode("utf-8")
            self.assertLess(chair.index("<strong>V10</strong>"), chair.index("<strong>V2</strong>"))
            self.assertIn("线上发布 · 附构建回执", chair)
            self.assertIn("线上发布 · 未附构建回执", chair)
            self.assertIn('href="https://github.com/owner/repo/releases/download/course-chair-V10/chair-V10-offline.zip"', chair)
            self.assertIn('href="https://github.com/owner/repo/releases/download/course-chair-V10/index.html"', chair)
            self.assertIn(">离线 ZIP</a>", chair)
            self.assertIn(">校验清单</a>", chair)
            self.assertNotIn("../../../releases/", chair)
            self.assertIn("线上 2 个版本", online["courses/index.html"].decode("utf-8"))
            manifest = json.loads(online["site-manifest.json"])
            self.assertIn("releases.index.json", manifest["inputs"])

            # local releases still render in their own block alongside the online one
            self.write_release(root, "chair-V9", "9", receipt=True)
            local = site_build.build(root)["courses/chair/index.html"].decode("utf-8")
            self.assertIn("线上发布：", local)
            self.assertIn("本机发布包：", local)
            self.assertIn('href="../../../releases/chair-V9/index.html"', local)
            self.assertIn("本地 1 个版本", site_build.build(root)["courses/index.html"].decode("utf-8"))
            self.assertIn("线上 2 个版本", site_build.build(root)["courses/index.html"].decode("utf-8"))

            # removing the declaration hides the manifest again
            manifest = json.loads((root / "site.json").read_text(encoding="utf-8"))
            del manifest["releases_index"]
            (root / "site.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
            dropped = site_build.build(root, use_releases=False)["courses/chair/index.html"].decode("utf-8")
            self.assertNotIn("github.com/owner/repo/releases", dropped)


    def test_broken_or_unknown_online_index_fails_loudly(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = self.make_root(tmp)
            self.write_course(root, "chair", "斜背椅", 12)
            self.declare_online_index(root)
            (root / "releases.index.json").write_text("{broken", encoding="utf-8")
            with self.assertRaises(ValueError):
                site_build.build(root, use_releases=False)

            index = releases_index.empty_index()
            entry = self.online_entry(root, "chair", "V1")
            ghost = dict(entry, course="ghost", version="V1", tag="course-ghost-V1",
                         release_url="https://github.com/owner/repo/releases/tag/course-ghost-V1",
                         files={name.replace("chair-V1", "ghost-V1"): url.replace("chair-V1", "ghost-V1")
                                for name, url in entry["files"].items()},
                         assets={name.replace("chair-V1", "ghost-V1"): meta
                                 for name, meta in entry.get("assets", {}).items()})
            index["releases"] = [ghost]
            releases_index.write_index(root / "releases.index.json", index)
            with self.assertRaisesRegex(ValueError, "unknown course"):
                site_build.build(root, use_releases=False)


class LearningFirstCoursePageTest(unittest.TestCase):
    def test_goblet_page_puts_learning_path_first_and_folds_engineering_evidence(self):
        files = site_build.build(ROOT, use_releases=False)
        page = files["courses/goblet/index.html"].decode("utf-8")
        order = [
            'id="course-chapters"',
            'id="practice-task"',
            "练习检查清单",
            'id="releases"',
            'id="expert-judgment-archive"',
        ]
        positions = [page.index(anchor) for anchor in order]
        self.assertEqual(positions, sorted(positions))
        self.assertNotIn('<nav class="toc"', page)
        self.assertNotIn("如何开始", page)
        self.assertIn("<h2>课程章节 <small>5 章 · 35 步</small></h2>", page)
        for index in range(1, 6):
            self.assertEqual(page.count(f'<details id="chapter-{index}"'), 1)
        self.assertIn('<details id="chapter-1" open>', page)
        # The chapter list is the only section map in the main column: no duplicate
        # 学习目标 milestone list repeating chapter titles / step counts / anchors.
        self.assertNotIn('id="learning-goals"', page)
        self.assertNotIn('class="goal-milestones"', page)
        data = json.loads((ROOT / "courses" / "goblet" / "goblet.json").read_text(encoding="utf-8"))
        chapters_block = page[page.index('id="course-chapters"'):page.index('id="practice-task"')]
        for index, chapter in enumerate(data["chapters"][:5], 1):
            self.assertEqual(chapters_block.count(f'href="#chapter-{index}"'), 0)
            self.assertEqual(chapters_block.count(f'<summary>{index:02d}　{chapter["title"]}'), 1)
        self.assertIn("按顺序完成全部章节", chapters_block)
        self.assertNotIn("杯脚从 z=0.02 的半径 0.55 m 外翻边", page[:page.index('id="course-chapters"')])
        # Secondary checklist and release inventory are folded by default to keep the learning page short
        self.assertIn('<details class="course-fold" id="practice-checklist">', page)
        self.assertIn('<details class="course-fold" id="releases">', page)
        self.assertNotIn('id="practice-checklist" open', page)
        self.assertNotIn('id="releases" open', page)
        for index in range(2, 6):
            self.assertNotIn(f'<details id="chapter-{index}" open>', page)
        # Chapter 1 opens with real steps and its result; collapsed chapters still carry
        # a one-line real result excerpt from the course source.
        self.assertIn('id="step-1-1"', page)
        self.assertIn("添加圆环起底", page)
        self.assertIn("半径 0.55 m 外翻边，经 0.11 m 高的弧面收到", page)
        self.assertNotIn('class="chapter-preview"', page)
        self.assertEqual(chapters_block.count("结果：细梗从 z="), 1)
        self.assertIn('半径 0.095 m', page)
        # Full expert evidence is kept, but the archive <details> is closed by default.
        archive = page.index('<details class="judgment-archive" id="expert-judgment-archive">')
        tag_end = page.index(">", archive)
        self.assertNotIn("open", page[archive:tag_end])
        self.assertIn('id="expert-judgment"', page[archive:])
        self.assertIn('id="judgment-vessel-mouth-profile"', page[archive:])
        self.assertIn("goblet-neck-not-pinched", page[archive:])
        self.assertIn("scripts/judgment_gate.py", page[archive:])


class CourseCopyAuditTest(unittest.TestCase):
    def test_outcome_phrases_have_no_doubled_neng_and_baseline_release_avoids_dev_commands(self):
        files = site_build.build(ROOT, use_releases=False)
        home = files["index.html"].decode("utf-8")
        courses = files["courses/index.html"].decode("utf-8")
        for page in (home, courses):
            self.assertNotIn("学完能能够", page)
            self.assertNotIn("<span>学完能</span>能够", page)
        self.assertIn("<span>成品</span>杯口与杯把完成", courses)
        self.assertIn("<span>成品</span>靠背向后倾斜 15°", courses)
        # The tier sentence is a function of the load tier; a row of same-tier cards must not
        # repeat it. Each card spends the line on its own closing instead.
        lines = re.findall(r'card-outcome"[^>]*><span>[^<]+</span>([^<]+)</p>', courses)
        self.assertGreaterEqual(len(set(lines)), 15)
        baseline = files["courses/goblet_cavity/index.html"].decode("utf-8")
        self.assertIn("对照基线课程不单独发布文件", baseline)
        self.assertNotIn("python studio.py build goblet_cavity", baseline)

    def test_knowledge_center_links_open_rendered_pages_and_stays_learner_focused(self):
        files = site_build.build(ROOT, use_releases=False)
        learn = files["learn/index.html"].decode("utf-8")
        # Data-source links in the learner doc resolve to rendered pages instead of raw JSON.
        for href in ('href="../courses/cup/index.html"', 'href="../courses/chair/index.html"',
                     'href="../projects/index.html"', 'href="../courses/index.html"'):
            self.assertIn(href, learn)
        for raw in ('courses/cup/cup.json', 'courses/chair/chair.json',
                    'courses/projects.json', 'courses/paths.json'):
            self.assertNotIn(f'href="../{raw}"', learn)
        # Engineering/meta copy is trimmed out of the learner introduction.
        for jargon in ("88rem", "68rem", "不再重复一遍", "不再绕到底部", "build/site-preview"):
            self.assertNotIn(jargon, learn)
        # Knowledge center sections are split into script-free CSS tabs.
        self.assertEqual(learn.count('class="learn-tab-panel"'), 5)
        self.assertEqual(learn.count('<label for="learn-tab-'), 5)
        self.assertIn('<input type="radio" name="learn-tab" id="learn-tab-1" checked', learn)
        self.assertIn('class="learn-tabs-nav"', learn)
        for title in ("怎么开始", "怎么看跟练页", "常用建模术语", "怎么检查自己的作品", "常见问题"):
            self.assertIn(f'>{title}</label>', learn)
            self.assertIn(f'aria-label="{title}"', learn)
        css = files["site.css"].decode("utf-8")
        assert_rule(self, css, ".learn-tabs>input:nth-of-type(1):checked~.learn-tab-panel:nth-of-type(1)",
                         "display:block")
        # Basic key operations embed the keyboard-driven lab instead of looping GIFs.
        self.assertIn('src="../docs/media/basic-ops/lab.html"', learn)
        self.assertIn('title="五个基础按键交互练习台"', learn)
        for name in ("lab.html", "lab.css", "lab.js", "lab-data.js"):
            self.assertIn(f"docs/media/basic-ops/{name}", files)
        for name in ("extrude", "loopcut", "inset", "bevel", "proportional"):
            for side in ("before", "after"):
                self.assertIn(f"docs/media/basic-ops/{name}-{side}.webp", files)
        lab_data = files["docs/media/basic-ops/lab-data.js"].decode("utf-8")
        lab_js = files["docs/media/basic-ops/lab.js"].decode("utf-8")
        self.assertTrue(lab_data.startswith("window.BASIC_OPS="))
        self.assertIn("Ctrl+R", lab_data)
        self.assertIn('addEventListener("keydown", handleKey', lab_js)
        self.assertIn('event.key === "Tab"', lab_js)
        self.assertIn('aria-current', lab_js)
        self.assertIn('role="tabpanel"', files["docs/media/basic-ops/lab.html"].decode("utf-8"))
        self.assertIn('aria-hidden', lab_js)
        self.assertIn("@media (forced-colors:active)", files["docs/media/basic-ops/lab.css"].decode("utf-8"))
        self.assertNotIn('src="../docs/media/basic-ops/extrude.webp"', learn)
        assert_rule(self, css, ".basic-lab-frame", "height:360px")
        self.assertNotIn("basic-ops/extrude.webp", learn)
        self.assertNotIn("<script", learn)


if __name__ == "__main__":
    unittest.main()
