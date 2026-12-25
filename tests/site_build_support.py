"""Shared fixtures and imports for split static-site contract tests.

The legacy entry point tests/test_site_build.py discovers site helpers by marker; new fixtures belong here only, never copied into each test file.
"""
from html.parser import HTMLParser
from hashlib import sha256
import hashlib
import json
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
for module_dir in (ROOT / "engine", ROOT / "scripts", TESTS):
    if str(module_dir) not in sys.path:
        sys.path.insert(0, str(module_dir))
import site_build  # noqa: E402
import course_artifacts  # noqa: E402
import course_catalog  # noqa: E402
import releases_index  # noqa: E402
import viewer_shell  # noqa: E402
import viewer_split  # noqa: E402
import test_docs  # noqa: E402
import presentation  # noqa: E402

SCRIPT = ROOT / "scripts" / "site_build.py"
DEFAULT_REPO = course_artifacts.DEFAULT_REPO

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


class SiteBuildCase(unittest.TestCase):
    """Shared filesystem/browser-independent fixtures for site-build contracts."""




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

    def declare_online_index(self, root):
        manifest = json.loads((root / "site.json").read_text(encoding="utf-8"))
        manifest["releases_index"] = "releases.index.json"
        (root / "site.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")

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
                {"title": "学习", "primary": True, "items": ["index", "courses", "learn", "projects"]},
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
                # One publishing channel: a pinned GitHub Release tag for this course version.
                # The retired git-branch source is refused by course_artifacts on purpose.
                "source": source or {"kind": "github-release", "repo": DEFAULT_REPO,
                                     "tag": releases_index.tag_name(course, version)},
                "assets": assets,
                "viewer": {"html": "index.html", "video": "lesson.mp4", "poster": "cover.jpg"},
            }],
        }
        (root / "artifacts.index.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return payload


def rule_blocks(css, selector):
    """Declaration bodies of every rule whose selector list contains `selector` verbatim.

    Rules are matched as selector lists, so a shared panel rule such as
    `.learn-tabs>input:nth-of-type(1):checked~.learn-tab-panel:nth-of-type(1),...{display:block}`
    resolves for each of its selectors.
    """
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)  # comments carry text but no rules
    blocks = []
    for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        if selector in (item.strip() for item in selectors.split(",")):
            blocks.append(body)
    return blocks


def assert_rule(case, css, selector, *decls, msg=""):
    """Assert some `selector` rule carries every one of `decls`.

    Site tests used to pin whole rule strings (".card-foot{margin:auto 0 0;display:flex;").
    That fails when an unrelated property is added or the declarations are reordered,
    which is not a regression anyone can see. Matching per block keeps the distinction
    that matters (the phone strip rule and the desktop grid rule share a selector but
    not their declarations) without pinning the exact text. Takes the TestCase as first
    argument because plain unittest.TestCase subclasses share these checks too.
    """
    blocks = rule_blocks(css, selector)
    case.assertTrue(blocks, f"{selector} has no rule{msg}")
    case.assertTrue(any(all(decl in block for decl in decls) for block in blocks),
                    f"{selector} lacks {' / '.join(decls)}: {blocks}{msg}")
