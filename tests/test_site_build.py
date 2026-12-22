# test-suite: audit strict_site script order=2
"""Contract tests for site_build.py: deterministic derivation, links, anchors, exclusions, CLI."""
from html.parser import HTMLParser
import hashlib
import json
from hashlib import sha256
import posixpath
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(TESTS))
import site_build  # noqa: E402
import course_catalog  # noqa: E402
import releases_index  # noqa: E402
import viewer_shell  # noqa: E402
import viewer_split  # noqa: E402
import test_docs  # noqa: E402
import presentation  # noqa: E402

SCRIPT = ROOT / "scripts" / "site_build.py"

README = """# 测试站

[指南](docs/GUIDE.md#安装) · [私有文档](docs/private.md) · [资产](data.txt) · [外部](https://example.com/?a=1&b=2) · <https://example.org/x>

| 名称 | 说明 |
| --- | :---: |
| `a|b` | **粗体** 与 *斜体* 与 ~~删~~ |

## 重复

## 重复

- 一级
  - 二级 `code`
- [x](docs/GUIDE.md)

1. 第一
2. 第二

> 引用 **内容**

```python
x = "<tag>"
```

~~~sh
echo hi
~~~

![图解](pic.gif)
"""

GUIDE = """# 指南

[首页](../README.md#重复-1)

## 安装

运行 `python studio.py`。
"""


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.links = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.add(attrs["id"])
        if tag == "a" and "href" in attrs:
            self.links.append(attrs["href"])
        if tag in ("img", "script", "link", "iframe") and "src" in attrs:
            self.links.append(attrs["src"])


def parse(html):
    page = Page()
    page.feed(html)
    return page.ids, page.links


class SiteBuildTest(unittest.TestCase):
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


    # -- repository-level contracts ---------------------------------------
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
                self.assertIn(target, first, f"{rel} -> {href}: target missing")
                if parts.fragment and target.endswith(".html"):
                    self.assertIn(unquote(parts.fragment), pages[target][0], f"{rel} -> {href}: anchor missing")
        self.assertGreater(checked, 200)
        for rel, data in first.items():
            if rel.endswith(".html"):
                html = data.decode("utf-8")
                self.assertNotIn("<script", html, f"{rel} should stay script-free")
                self.assertNotIn('src="http', html, f"{rel} should not load remote assets")

    def test_repo_portal_contracts_converged_entries_and_new_pages(self):
        files = site_build.build(ROOT, use_releases=False)
        index = files["index.html"].decode("utf-8")
        for marker in ('<section class="hero">', 'class="why"', 'class="course-grid"',
                       'class="practice-shot"', 'class="home-teasers"'):
            self.assertIn(marker, index)
        self.assertNotIn('class="dirs"', index)
        self.assertNotIn('class="flow"', index)
        nav = index[index.index("<nav"):index.index("</nav>")]
        for target in ("index.html", "courses/index.html", "projects/index.html"):
            self.assertIn(f'href="{target}"', nav)
        for retired in ("paths/index.html", "practice/index.html", "presentation/index.html", "learn/index.html"):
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
        self.assertIn("已合并：课程库", redirect)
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
                       "在线跟练（Pages 课程产物）", "artifacts.index.json",
                       "GitHub Release（可选归档）", "releases.index.json",
                       "本地构建（开发者预览）", "独立的开发者预览流程"):
            self.assertIn(marker, preview)
        self.assertNotIn("课程成片发布到 GitHub Release 并登记", preview)
        self.assertNotIn("当前清单为空", preview)
        self.assertIn("--p-bg:" + studio["colors"]["background"], preview)
        self.assertIn("--p-bg:" + classroom["colors"]["background"], preview)
        self.assertIn("--p-bg:" + minimal["colors"]["background"], preview)
        self.assertIn("--p-radius:" + str(classroom["shape"]["radius"]) + "px", preview)
        for name, value in presentation.high_contrast_css_vars("--p-").items():
            self.assertIn(f"{name}:{value}", preview)
        self.assertNotIn("<script", preview)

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
        self.assertIn('.home-page .course-grid{display:flex;align-items:flex-start;', index)
        self.assertIn('.home-page .course-card{flex:0 0 82%;scroll-snap-align:start}', index)
        featured_html = index[index.index('id="courses-showcase"'):index.index('id="teaching-difference"')]
        self.assertNotIn('loading="lazy"', featured_html)
        self.assertNotIn("<script", index)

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

        course_html = files["courses/goblet/index.html"].decode("utf-8")
        for marker in ('id="practice-task"', "学完之后的独立实践",
                       'href="../../projects/index.html#project-goblet-variant"',
                       task["goal"], task["checklist"][0]):
            self.assertIn(marker, course_html)
        self.assertNotIn("学习方法：", course_html)

        index = files["index.html"].decode("utf-8")
        self.assertIn('href="projects/index.html#project-goblet-variant"', index)
        self.assertIn(task["title"], index)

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
        self.assertEqual({p for p in manifest["inputs"] if p.endswith("/catalog-entry.json")},
                         {p.relative_to(ROOT).as_posix() for p in (ROOT / "courses").glob("*/catalog-entry.json")})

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

    # -- fixture-level contracts ------------------------------------------
    def make_root(self, tmp):
        root = Path(tmp)
        (root / "docs").mkdir(parents=True)
        (root / "courses").mkdir()
        (root / "README.md").write_text(README, encoding="utf-8")
        (root / "docs/GUIDE.md").write_text(GUIDE, encoding="utf-8")
        (root / "docs/private.md").write_text("# 秘密\n", encoding="utf-8")
        (root / "data.txt").write_text("asset", encoding="utf-8")
        (root / "pic.gif").write_bytes(b"GIF89a")
        manifest = {
            "schema": 1,
            "title": "Fixtures & <Test>",
            "lang": "zh-CN",
            "nav": [
                {"title": "开始", "items": ["index", "courses"]},
                {"title": "文档", "items": ["docs/GUIDE"]},
            ],
            "docs": [
                {"source": "README.md", "slug": "index", "nav": "首页"},
                {"source": "docs/GUIDE.md"},
            ],
            "courses": {"slug": "courses", "title": "课程目录"},
            "exclude": ["docs/private.md"],
        }
        (root / "site.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        return root

    def write_course(self, root, cid, title, steps):
        folder = root / "courses" / cid
        folder.mkdir(parents=True, exist_ok=True)
        data = {
            "title": title, "subtitle": f"{title}副标题", "summary": f"{title}摘要", "number": "03",
            "chapters": [{
                "title": "形状", "prep": "准备起形", "result": "得到一个方块",
                "steps": [{"cmd": "ADD", "title": "添加方块", "object": "Cube"}]
                         + [{"cmd": "S Z 0.3", "title": f"步骤{i}"} for i in range(steps - 1)],
            }],
        }
        (folder / f"{cid}.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def write_release(self, root, folder, version, receipt):
        release = root / "releases" / folder
        release.mkdir(parents=True, exist_ok=True)
        for name in ("index.html", "lesson.mp4", f"{folder}-offline.zip", "model.blend", "replay.py", "replay.json"):
            (release / name).write_text("x", encoding="utf-8")
        if receipt:
            (release / "build-inputs.json").write_text(json.dumps({
                "schema": 1,
                "artifacts": {"model.blend": "x", "replay.py": "x", "index.html": "x", "lesson.mp4": "x"},
            }), encoding="utf-8")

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

    def test_hidden_courses_are_skipped_and_superseded_courses_are_labeled(self):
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
            self.assertIn("<b>2</b> 门课程", index)
            self.assertNotIn("实验课", index)
            self.assertNotIn("courses/experiment/index.html", files)
            # formal sorts before baseline even though its practice load is larger
            self.assertLess(index.index("正式课"), index.index("对照课"))
            self.assertIn("对照基线 · 已由 formal 取代", index)
            self.assertNotIn("已由 formal 取代", files["courses/formal/index.html"].decode("utf-8"))
            baseline = files["courses/baseline/index.html"].decode("utf-8")
            self.assertIn("对照基线 · 已由 formal 取代", baseline)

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

    def declare_online_index(self, root):
        manifest = json.loads((root / "site.json").read_text(encoding="utf-8"))
        manifest["releases_index"] = "releases.index.json"
        (root / "site.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")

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

    def online_entry(self, root, course, version, seed="a", receipt=True):
        folder = root / "staging" / f"{course}-{version}"
        folder.mkdir(parents=True, exist_ok=True)
        for name in ("index.html", "lesson.mp4", f"{course}-{version}-offline.zip", "SHA256SUMS.txt"):
            (folder / name).write_text("x", encoding="utf-8")
        (folder / "build-inputs.json").write_text(json.dumps({
            "schema": 1, "course_sha256": seed * 64, "pipeline_sha256": "b" * 64,
            "engine": {"page.py": "c" * 64},
        }), encoding="utf-8")
        entry = releases_index.entry_from_folder(folder, course, version, "owner/repo")
        entry["receipt"] = receipt
        return entry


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
            self.assertIn('href="#step-1-1"', chair)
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

            # theme variables: light scheme + print rules live in the single inline style block
            self.assertIn("@media (prefers-color-scheme:light)", index)
            self.assertIn("@media print", index)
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

    def make_portal_root(self, tmp):
        root = self.make_root(tmp)
        self.write_course(root, "chair", "斜背椅", 12)
        self.write_course(root, "desk", "抽屉办公桌", 64)
        (root / "docs/LEARN.md").write_text("# 学习中心\n\n怎么开始跟练。\n", encoding="utf-8")
        media = root / "docs/media/covers"
        media.mkdir(parents=True)
        (media / "chair.webp").write_bytes(b"RIFF0000WEBP")
        catalog = {
            "schema": 1,
            "categories": [{"id": "furniture", "title": "家具", "description": "椅、桌、柜"}],
            "courses": {"chair": {"category": "furniture"}, "desk": {"category": "furniture"}},
        }
        (root / "courses/catalog.json").write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")
        (root / "courses/paths.json").write_text(json.dumps({
            "schema": 1, "paths": [{"id": "wood", "title": "家具入门线", "level": "入门 → 进阶",
                       "summary": "先做椅子，再做办公桌。", "courses": ["chair", "desk"], "note": "按顺序跟练。"}]
        }, ensure_ascii=False), encoding="utf-8")
        (root / "courses/projects.json").write_text(json.dumps({
            "schema": 1, "projects": [{
                "id": "chair-variant", "title": "改一把椅子", "level": "挑战", "course": "chair",
                "goal": "把椅背改窄。", "start": "从椅子工程开始。",
                "requirements": ["保持四腿对称"], "checklist": ["椅背宽度正确"], "reference": "参考椅子成品。",
            }]
        }, ensure_ascii=False), encoding="utf-8")
        manifest = json.loads((root / "site.json").read_text(encoding="utf-8"))
        manifest.update({
            "releases_index": "releases.index.json",
            "home": {
                "eyebrow": "测试眉题", "headline": "测试首页标题", "subheadline": "测试副标题",
                "hero_image": "docs/media/covers/chair.webp", "hero_alt": "椅子封面", "hero_caption": "椅子成品",
                "ctas": [{"label": "开始选课", "target": "courses"}, {"label": "直接在线跟练", "target": "practice"}],
                "featured": ["chair"],
                "why": [{"title": "理由一", "text": "理由说明"}],
                "practice_image": "docs/media/covers/chair.webp", "practice_caption": "跟练界面说明",
            },
            "nav": [
                {"title": "学习", "primary": True, "items": ["index", "courses", "projects"]},
                {"title": "开发者", "items": ["dev", "docs/GUIDE"]},
            ],
            "docs": [
                {"source": "README.md", "slug": "dev/README", "nav": "项目说明"},
                {"source": "docs/GUIDE.md"},
                {"source": "docs/LEARN.md", "slug": "learn/index", "nav": "知识中心"},
            ],
            "paths": {"title": "学习路线", "source": "courses/paths.json", "description": "路线描述"},
            "projects": {"title": "作品实践", "source": "courses/projects.json", "description": "实践描述"},
            "practice": {"title": "跟练中心", "description": "跟练描述"},
            "dev": {"title": "开发者总览", "description": "开发说明"},
            "redirects": {"paths/index": "courses/index"},
        })
        (root / "site.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        return root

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
            for target in ("index.html", "courses/index.html", "projects/index.html"):
                self.assertIn(f'href="{target}"', nav)
            for retired in ("paths/index.html", "practice/index.html", "learn/index.html"):
                self.assertNotIn(f'href="{retired}"', nav)
            self.assertIn("<summary>开发者</summary>", nav)
            self.assertIn('href="dev/index.html"', nav)

            # course library is the single catalogue, with embedded lightweight paths + difficulty filter
            courses = files["courses/index.html"].decode("utf-8")
            self.assertIn("<h1>课程目录</h1>", courses)
            self.assertIn('class="paths-embed" id="paths"', courses)
            self.assertIn('.path-mini-grid{display:flex;align-items:flex-start;', courses)
            self.assertIn('.path-mini{flex:0 0 84%;scroll-snap-align:start}', courses)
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
            self.assertIn(".table-scroll td::before{content:attr(data-label)", guide)
            self.assertIn("details.nav-more{position:static", guide)
            self.assertIn('<div class="nav-docs">', guide)
            self.assertIn("header.top details.nav-more{position:relative;margin:0;padding:0;border:0", guide)
            self.assertIn("@media (max-width:980px)", guide)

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
            self.assertIn(".course-card .card-cover.fallback{aspect-ratio:auto", courses)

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
            self.assertIn("完整在线跟练 · 资产 SHA-256 校验通过", ready["practice/index.html"].decode("utf-8"))
            chair = ready["courses/chair/index.html"].decode("utf-8")
            self.assertIn("打开在线跟练", chair)
            self.assertIn('href="../../learn/chair/index.html"', chair)
            self.assertNotIn('id="start-learning"', chair)
            self.assertNotIn('class="entry-grid"', chair)
            self.assertIn(">观看成片</a>", chair)
            practice_ready = ready["practice/index.html"].decode("utf-8")
            self.assertIn("<h2>可立即跟练 <small>1 门</small></h2>", practice_ready)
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
            self.assertIn("1 门在线可用", shell)
            self.assertIn("没有上一门在线课程", shell)
            self.assertIn("没有下一门在线课程", shell)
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
            self.assertNotIn("practice/chair/lesson.mp4", degraded)
            self.assertNotIn("<script", page)
            manifest = json.loads(degraded["site-manifest.json"])
            self.assertEqual(manifest["mirror"]["chair"]["state"], "video_missing")
            self.assertEqual(manifest["mirror"]["chair"]["reason"], "演示视频缺失")
            # degraded players are explained on the course/practice detail page, never listed as ready
            practice_degraded = degraded["practice/index.html"].decode("utf-8")
            self.assertNotIn("视频缺失 · 降级", practice_degraded)
            self.assertNotIn("可立即跟练 <small>1 门</small>", practice_degraded)
            self.assertNotIn("learn/chair/index.html", degraded)
            self.assertIn("还没有完成资产校验的在线跟练页", practice_degraded)
            degraded_course = degraded["courses/chair/index.html"].decode("utf-8")
            self.assertIn("查看镜像说明", degraded_course)
            self.assertIn('href="../../practice/chair/index.html"', degraded_course)
            self.assertNotIn("打开在线跟练", degraded_course)

            # 3) no assets dir / failed download: unavailable state with retry instructions
            missing = site_build.build(root, use_releases=False)
            page = missing["practice/chair/index.html"].decode("utf-8")
            self.assertIn("在线跟练未就绪", page)
            self.assertIn("镜像未就绪 · 已降级", page)
            self.assertIn("下一次 Pages 构建会重新拉取或构建课程资产并校验 SHA-256", page)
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

    def _split_legacy_html(self, root, cid):
        source_bytes = (root / "courses" / cid / f"{cid}.json").read_bytes()
        compiled = viewer_split.compile_course_steps(source_bytes, cid)
        steps = []
        timeline_steps = []
        for index, source in enumerate(compiled["steps"]):
            keys = str(source["keys"]).replace("Enter", "回车")
            steps.append({
                "index": index, "chapter": source["chapter"], "title": source["title"],
                "keys": keys, "hints": list(source.get("hints") or []),
                "at": float(index), "d": 0.5,
            })
            timeline_steps.append({"start": index * 10, "length": 5})
        timeline = {"fps": 10, "length": len(steps) * 10, "steps": timeline_steps}
        data = {
            "schema": 1, "title": "斜背椅", "chapters": compiled["chapters"],
            "steps": steps, "stops": [0.1] * len(steps), "total": float(len(steps)),
            "start_hint": "从空场景和原点游标开始", "geometry": [{}, [], timeline],
        }
        geometry_js = "const geometry=" + json.dumps(data["geometry"], separators=(",", ":"), ensure_ascii=False)
        body = ("<script>" + geometry_js + "\nconst stops=" +
                json.dumps(data["stops"], separators=(",", ":")) + "\nslider.max=" + str(data["total"]) +
                "</script>")
        return viewer_shell.viewer_document(
            title=data["title"], chapters=data["chapters"], steps=steps,
            at=[s["at"] for s in steps], lengths=[s["d"] for s in steps],
            start_hint=data["start_hint"], layout_id="test", layout_fp="0123456789abcdef",
            body_scripts=body,
        )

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
            self.assertIn('id="movesToggle"', page)
            self.assertNotIn("const geometry=", page)
            data_js = files["practice/chair/lesson.data.js"].decode("utf-8")
            self.assertTrue(data_js.startswith("window.MOTION_LESSON_DATA="))
            payload = json.loads(data_js[len("window.MOTION_LESSON_DATA="):].rstrip().rstrip(";"))
            self.assertEqual(payload["title"], "斜背椅")
            self.assertEqual(len(payload["steps"]), 12)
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

    def write_artifacts_index(self, root, files_by_name, course="chair", version="V1", source=None):
        manifest = json.loads((root / "site.json").read_text(encoding="utf-8"))
        manifest["artifacts_index"] = "artifacts.index.json"
        (root / "site.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        assets = {}
        for name, data in files_by_name.items():
            assets[name] = {"sha256": hashlib.sha256(data).hexdigest(), "size": len(data)}
        payload = {
            "schema": 1,
            "artifacts": [{
                "course": course, "version": version,
                "source": source or {"kind": "git-branch", "ref": "ci-artifacts", "path": f"course-{course}-{version}"},
                "assets": assets,
                "viewer": {"html": "index.html", "video": "lesson.mp4", "poster": "cover.jpg"},
            }],
        }
        (root / "artifacts.index.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return payload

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
            self.assertIn("完整在线跟练 · 资产 SHA-256 校验通过", built["practice/index.html"].decode("utf-8"))
            self.assertIn("learn/chair/index.html", built)
            chair = built["courses/chair/index.html"].decode("utf-8")
            self.assertIn("打开在线跟练", chair)
            self.assertIn('href="../../learn/chair/index.html"', chair)
            self.assertNotIn("线上发布", chair)  # Release archive is a separate outlet and stays empty

            # video missing -> explicit degraded page without broken Release download links
            (assets / "lesson.mp4").unlink()
            degraded = site_build.build(root, use_releases=False, release_assets=root / "release-assets")
            page = degraded["practice/chair/index.html"].decode("utf-8")
            self.assertIn("视频不可用", page)
            self.assertIn("下一次 Pages 构建会重新拉取或构建课程资产并校验 SHA-256", page)
            self.assertIn("该版本尚未归档为离线下载包", page)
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
        source = SCRIPT.read_text(encoding="utf-8")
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
        preview_source = source[source.index("def _pres_toggle_id"):source.index("def render_404")]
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
        # ready: one primary action in the overview rail; secondary downloads live once in #releases
        self.assertNotIn('id="start-learning"', page)
        self.assertNotIn('class="entry-grid"', page)
        rail = page[page.index('class="course-rail-actions"'):page.index('</aside>')]
        self.assertIn('class="btn small', rail)
        self.assertTrue(any(text in rail for text in ("打开在线跟练", "查看镜像说明", "查看课程文件")))
        self.assertNotIn("观看课程成片", rail)
        self.assertNotIn("下载离线跟练包", rail)
        release_block = page[page.index('id="releases"'):page.index('id="expert-judgment-archive"')]
        self.assertIn("课程文件与发布包", release_block)
        release_hrefs = re.findall(r'href="([^"]*releases/download/[^"]+)"', page)
        self.assertTrue(release_hrefs)
        self.assertEqual(len(release_hrefs), len(set(release_hrefs)))
        self.assertNotIn('id="releases" open', page)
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

    def test_practice_center_lists_ready_players_only_and_keeps_courses_in_library(self):
        catalog = course_catalog.read(ROOT / "courses")["courses"]
        visible = sorted(cid for cid, entry in catalog.items() if not entry.get("hidden"))
        files = site_build.build(ROOT, use_releases=False)
        page = files["practice/index.html"].decode("utf-8")
        main = page[page.index("<main"):page.index("</main>")]
        self.assertIn("<h1>跟练中心</h1>", main)
        self.assertIn("还没有完成资产校验的在线跟练页", main)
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


class SiteDedupContractTest(unittest.TestCase):
    def test_retired_docs_page_redirects_and_public_pages_have_unique_metadata(self):
        files = site_build.build(ROOT, use_releases=False)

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
        self.assertEqual(report["summary"]["redirect_pages"], 2)
        redirect_rows = {row["from"]: row for row in report["redirects"]}
        for source, target in (("docs/INDEX.html", "dev/index.html"),
                               ("paths/index.html", "courses/index.html")):
            row = redirect_rows[source]
            self.assertTrue(row["ok"], row)
            self.assertTrue(row["canonical_target"])
            self.assertEqual(row["to"], target)
            self.assertIn(target, row["expected_canonical"])

        # Negative sample: refresh target stays correct, but canonical points at another page.
        wrong = dict(files)
        wrong["docs/INDEX.html"] = redirect.replace("/dev/index.html\"", "/courses/chair/index.html\"", 1).encode("utf-8")
        bad_report = audit_site_dedup.analyze(wrong)
        row = bad_report["redirects"][0]
        self.assertTrue(row["target_exists"])
        self.assertFalse(row["canonical_target"])
        self.assertFalse(row["ok"])
        self.assertFalse(bad_report["summary"]["ok"])


class MirrorEntryMergeTest(unittest.TestCase):
    def test_newer_version_wins_across_outlets_and_artifacts_win_ties(self):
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
        self.assertEqual(merged["chair"]["from"], "artifact")




class CoverSourceContractTest(unittest.TestCase):
    def test_repo_cover_wins_otherwise_uses_verified_mirror_poster(self):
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
                             "../docs/media/covers/nightstand.webp")
            self.assertIn("docs/media/covers/nightstand.webp", plan.assets)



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
