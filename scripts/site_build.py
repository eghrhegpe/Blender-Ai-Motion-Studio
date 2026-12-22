"""Derive a static, offline-portable website from the repository's own sources.

Single manifest: site.json. Nothing in the output is hand-written:
  docs pages    <- Markdown listed in site.json (links/anchors rewritten to the output layout)
  course index  <- courses/catalog.json + courses/<id>/<id>.json (shared logic: course_library.py)
  course pages  <- courses/<id>/<id>.json + optional local releases/ (course_library.release_entry)
                   + optional releases.index.json declared by site.json: releases_index (online releases)
  assets        <- repo files linked from Markdown, copied at the same relative path

    python site_build.py                 # build into _site/ (gitignored)
    python site_build.py --check         # rebuild in memory and diff against _site/
    python site_build.py --out DIR       # another output directory
    python site_build.py --no-releases   # ignore local releases/ (public / CI build)

Optional site.json fields: description / base_url / repository add page metadata, canonical/OG
tags, 404.html, sitemap.xml + robots.txt and "view/edit source on GitHub" footer links.
"""
import argparse
from fnmatch import fnmatch
from hashlib import sha256
from html import escape
import json
import posixpath
from pathlib import Path
import re
import shutil
import sys
import tempfile
from urllib.parse import quote, unquote

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent
ENGINE_DIR = ROOT / "engine"
for module_dir in (SCRIPT_DIR, ENGINE_DIR):
    if str(module_dir) not in sys.path:
        sys.path.insert(0, str(module_dir))
import course_projects  # noqa: E402
import course_library as library  # noqa: E402  (lives beside this script)
import mirror_budget  # noqa: E402
import releases_index  # noqa: E402  (validates releases.index.json)
import presentation  # noqa: E402  (pure-stdlib Presentation System registry)
from site_styles import STYLE  # noqa: E402  (static stylesheet resource)
from site_common import (  # noqa: E402  (shared rendering primitives)
    MARKER,
    COVER_EXTS,
    LEVEL_KEYS,
    rel_url,
    normalize,
    load_declared_data,
    _check_course_ref,
    _is_text,
    register_asset,
    nav_html,
    _footer_html,
    render_shell,
    difficulty_text,
    cover_repo_path,
    cover_mirror_path,
    cover_src,
    cover_html,
    course_card,
    path_neighbors,
    load_paths_data,
    ready_course_ids,
    ordered_ready_courses,
)
from site_home import _home_kicker, _home_projects, render_home  # noqa: E402
from site_course import (  # noqa: E402
    _course_rail_actions_html, describe_probe, render_course_page, render_judgment,
    render_selection, render_selection_callout, resolve_selection,
)
from site_docs import (  # noqa: E402
    _doc_description, _doc_group_title, doc_pager, render_dev_index,
)

MANIFEST = "site-manifest.json"
OUTPUT = "_site"

# Markdown parsing remains a pure renderer; re-export the established helpers.
from site_markdown import (  # noqa: E402
    AUTOLINK, CJK, EMPHASIS, FENCE, HEADING, HR, IMAGE, INLINE_CODE, LINK,
    LIST_ITEM, Markdown, QUOTE, STRIKE, STRONG, TABLE_DELIMITER,
    first_heading, join_lines, markdown_lead, plain, slug, split_table_row,
)

# ---------------------------------------------------------------------------
# Layout, links and assets
# ---------------------------------------------------------------------------


import play_mirror  # noqa: E402  (lives beside this script; verifies Release viewer assets)
import course_artifacts  # noqa: E402  (Pages-consumed course artifacts, independent from Releases)
import split_viewer  # noqa: E402  (historical course source lookup for split viewer data)
import viewer_split  # noqa: E402  (latest player shell over versioned published lesson data)


# ---------------------------------------------------------------------------
# Online releases + mirror state
# ---------------------------------------------------------------------------
def load_online_index(root, rel):
    """Read releases.index.json (site.json: releases_index); None means "no release published yet".

    A broken file raises ValueError so CI fails loudly instead of silently dropping download links.
    """
    if not rel:
        return None
    clean = normalize(rel.strip())
    if clean.startswith("../") or clean.startswith("/"):
        raise ValueError(f"site.json: releases_index escapes the repository: {rel}")
    path = root / clean
    if not path.is_file():
        return None
    return releases_index.load_index(path)


def load_artifacts_index(root, rel):
    """Read artifacts.index.json (site.json: artifacts_index); None means "no Pages artifacts declared".

    A broken file raises ValueError so CI fails loudly instead of silently dropping course assets.
    """
    if not rel:
        return None
    clean = normalize(rel.strip())
    if clean.startswith("../") or clean.startswith("/"):
        raise ValueError(f"site.json: artifacts_index escapes the repository: {rel}")
    path = root / clean
    if not path.is_file():
        return None
    return course_artifacts.load_manifest(path)


def group_online_releases(index, root):
    """{course: [row, ...]} newest first; each row keeps the manifest entry for downloads."""
    grouped = {}
    if not index:
        return grouped
    for item in index["releases"]:
        cid, version = item["course"], item["version"]
        if not (root / "courses" / cid / f"{cid}.json").is_file():
            raise ValueError(f"releases.index.json: release {item['tag']} names unknown course {cid!r}")
        package = f"{cid}-{version}-offline.zip"
        known = [(pattern.format(package=package), label) for pattern, label in library.FILES]
        files = item["files"]
        links = [(label, files[pattern]) for pattern, label in known if pattern in files]
        seen = {pattern for pattern, _ in known}
        links += [(name, files[name]) for name in sorted(files) if name not in seen]
        grouped.setdefault(cid, []).append({
            "version": version,
            "status": "线上发布 · 附构建回执" if item["receipt"] else "线上发布 · 未附构建回执",
            "links": links,
            "entry": item,
        })
    for rows in grouped.values():
        rows.sort(key=lambda row: releases_index.version_key(row["version"]), reverse=True)
    return grouped


# ---------------------------------------------------------------------------
# Plan: everything the render pass needs to agree on
# ---------------------------------------------------------------------------
class Plan:
    """Everything the render pass needs to agree on: page slugs, course ids, exclusions."""

    def __init__(self, root, manifest, releases_dir):
        self.root = Path(root)
        self.manifest = manifest
        self.base_url = (manifest.get("base_url") or "").strip().rstrip("/")
        self.exclude = [pat for pat in manifest.get("exclude", []) if isinstance(pat, str)]
        self.docs = []            # [(source repo path, output path, entry)]
        self.doc_pages = {}       # source repo path -> output path
        self.titles = {}          # output path -> display title
        for entry in manifest["docs"]:
            source = normalize(entry["source"])
            if source in self.doc_pages:
                raise ValueError(f"site.json: duplicate doc source {source}")
            if self.excluded(source):
                raise ValueError(f"site.json: doc source is also excluded: {source}")
            slug_ = entry.get("slug") or (source[:-3] if source.endswith(".md") else source)
            out = f"{normalize(slug_)}.html"
            if out.startswith("../") or out.startswith("/"):
                raise ValueError(f"site.json: doc slug escapes output: {slug_}")
            self.doc_pages[source] = out
            self.docs.append((source, out, entry))

        self.redirects = {}       # retired output path -> canonical output path
        for key, value in (manifest.get("redirects") or {}).items():
            from_out = normalize(key.strip())
            to_out = normalize(value.strip())
            if not from_out.endswith(".html"):
                from_out += ".html"
            if not to_out.endswith(".html"):
                to_out += ".html"
            if from_out in self.doc_pages.values():
                raise ValueError(f"site.json: redirect source is also a published doc: {key}")
            if from_out in self.redirects:
                raise ValueError(f"site.json: duplicate redirect source: {key}")
            self.redirects[from_out] = to_out

        self.home = manifest.get("home")
        self.home_out = "index.html" if self.home else None
        if self.home and "index.html" in self.doc_pages.values():
            raise ValueError("site.json: home page occupies index.html; give the docs entry another slug (e.g. dev/README)")
        self.paths_conf = manifest.get("paths")
        self.projects_conf = manifest.get("projects")
        self.projects_data, self.project_fragments = ({}, ())
        if self.projects_conf:
            self.projects_data, self.project_fragments = course_projects.assemble(
                self.root, load_declared_data(self.root, self.projects_conf["source"], "projects"))
        self.practice_conf = manifest.get("practice")
        self.split_viewer = bool((self.practice_conf or {}).get("split_viewer"))
        self.presentation_conf = manifest.get("presentation")
        self.dev_conf = manifest.get("dev")
        self.paths_out = None  # learning paths are embedded in the course library, not a standalone page
        self.projects_out = "projects/index.html" if self.projects_conf else None
        self.practice_out = "practice/index.html" if self.practice_conf else None
        self.presentation_out = "presentation/index.html" if self.presentation_conf else None
        self.dev_out = "dev/index.html" if self.dev_conf else None

        courses_conf = manifest.get("courses") or {}
        self.course_slug = normalize(courses_conf.get("slug") or "courses")
        self.course_index_out = f"{self.course_slug}/index.html"
        courses_dir = self.root / "courses"
        self.course_ids = []
        if courses_dir.is_dir():
            self.course_ids = [path.stem for path in library.course_catalog.source_paths(courses_dir)]
        self.course_out = {cid: f"{self.course_slug}/{cid}/index.html" for cid in self.course_ids}
        self.releases = library.release_folders(Path(releases_dir)) if releases_dir else {}
        for cid in self.releases:
            if cid not in self.course_out:
                self.course_ids.append(cid)
                self.course_out[cid] = f"{self.course_slug}/{cid}/index.html"
        self.course_ids.sort()
        known_outputs = (set(self.doc_pages.values()) | set(self.course_out.values()) | {self.course_index_out}
                         | {out for out in (self.home_out, self.paths_out, self.projects_out, self.practice_out,
                                            self.presentation_out, self.dev_out) if out})
        for from_out, to_out in self.redirects.items():
            if from_out in known_outputs:
                raise ValueError(f"site.json: redirect source collides with a page: {from_out}")
            if to_out not in known_outputs:
                raise ValueError(f"site.json: redirect target is not a page: {to_out}")
        # Online releases come from the committed manifest; group_online_releases guarantees every
        # referenced course has a source JSON, so no extra course page is needed here.
        self.online_index = load_online_index(self.root, manifest.get("releases_index"))
        self.online = group_online_releases(self.online_index, self.root)
        self.artifacts_index = load_artifacts_index(self.root, manifest.get("artifacts_index"))
        if self.artifacts_index:
            for item in self.artifacts_index["artifacts"]:
                if item["course"] not in self.course_out:
                    raise ValueError(
                        f"artifacts.index.json: artifact {item['course']} {item['version']} names unknown course {item['course']!r}")
        self.mirror = {}          # course id -> play_mirror.inspect_entries() info
        self.hidden = set()       # catalog entries hidden from the learner-facing index
        self.assets = {}          # repo path -> True (copied to the same relative path)

        self.page_titles = {
            "index": "首页",
            "courses": courses_conf.get("title") or "课程库",
        }
        if self.paths_conf:
            self.page_titles["paths"] = self.paths_conf.get("title") or "学习路线"
        if self.projects_conf:
            self.page_titles["projects"] = self.projects_conf.get("title") or "作品实践"
        if self.practice_conf:
            self.page_titles["practice"] = self.practice_conf.get("title") or "跟练中心"
        if self.presentation_conf:
            self.page_titles["presentation"] = self.presentation_conf.get("title") or "界面预览"
        if self.dev_conf:
            self.page_titles["dev"] = self.dev_conf.get("title") or "开发者文档"

    def excluded(self, repo_path):
        for pat in self.exclude:
            pat = pat.strip()
            if not pat:
                continue
            if fnmatch(repo_path, pat):
                return True
            clean = pat.rstrip("/*")
            if clean and (repo_path == clean or repo_path.startswith(clean + "/")):
                return True
        return False

    def doc_title(self, source, out, entry):
        title = entry.get("title")
        if not title:
            path = self.root / source
            if path.is_file():
                title = first_heading(path.read_text(encoding="utf-8"))
        return title or entry.get("nav") or posixpath.basename(source)

    def out_for(self, repo_path, want_dir=False):
        repo_path = repo_path.rstrip("/")
        if repo_path in self.doc_pages:
            return self.doc_pages[repo_path]
        if repo_path.endswith(".md") and repo_path[:-3] + ".html" in self.redirects:
            return repo_path[:-3] + ".html"
        if repo_path == self.course_slug:
            return self.course_index_out
        prefix = self.course_slug + "/"
        if repo_path.startswith(prefix):
            rest = repo_path[len(prefix):]
            if "/" not in rest and rest in self.course_out and rest not in self.hidden:
                return self.course_out[rest]
        if not want_dir and (self.root / repo_path).is_file():
            self.assets[repo_path] = True
            return repo_path
        return None

    def resolver(self, source, out):
        base = posixpath.dirname(source)

        def resolve(target, is_image=False):
            raw = target
            if raw.startswith("<") and raw.endswith(">"):
                raw = raw[1:-1].strip()
            if not raw:
                return None
            if raw.startswith("#"):
                return raw
            if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", raw) or raw.startswith("//"):
                return raw
            path_part, sep, anchor = raw.partition("#")
            path_part = unquote(path_part)
            want_dir = path_part.endswith("/")
            repo_path = normalize(posixpath.join(base, path_part)) if base else normalize(path_part)
            if repo_path == "." or repo_path.startswith(".."):
                return raw
            if self.excluded(repo_path.rstrip("/")):
                return None
            target_out = self.out_for(repo_path, want_dir)
            if target_out is None:
                return raw
            url = rel_url(out, target_out)
            return url + ("#" + anchor if sep else "")

        return resolve

    def nav_target(self, item):
        if item == "index" and self.home_out:
            return self.home_out, self.page_titles["index"]
        if item == self.course_slug or item == f"{self.course_slug}.index" or item == "courses":
            return self.course_index_out, self.page_titles["courses"]
        for key in ("paths", "projects", "practice", "presentation", "dev"):
            if item == key:
                out = getattr(self, f"{key}_out")
                if not out:
                    raise ValueError(f"site.json: nav item {item!r} is not declared in site.json")
                return out, self.page_titles[key]
        if item == "learn":
            for source, out, entry in self.docs:
                if out == "learn/index.html":
                    return out, entry.get("nav") or self.titles.get(out) or "知识中心"
        for source, out, entry in self.docs:
            doc_slug = out[:-len(".html")]
            if item == doc_slug:
                return out, entry.get("nav") or self.titles.get(out, doc_slug)
        raise ValueError(f"site.json: nav item {item!r} does not match a page")


# ---------------------------------------------------------------------------
# HTML shell
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Shared course helpers
# ---------------------------------------------------------------------------
def course_info(root, cid, display=None, meta=None):
    """Metadata for one course; mirrors course_library.source_meta fallbacks."""
    path = root / "courses" / cid / f"{cid}.json"
    meta = meta or {}
    info = {"id": cid, "title": cid, "subtitle": "", "summary": "", "number": "",
            "chapters": [], "steps": 0, "load": 0, "broken": False,
            "status": meta.get("status", "formal"), "rank": meta.get("rank", 0),
            "hidden": bool(meta.get("hidden", False)), "superseded_by": meta.get("superseded_by", "")}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("course source must be an object")
    except (OSError, UnicodeError, ValueError):
        info["broken"] = True
        return info
    title, _, load = library.source_meta(path)
    info["title"] = display or title
    info["load"] = load
    if isinstance(data.get("subtitle"), str):
        info["subtitle"] = data["subtitle"]
    if isinstance(data.get("summary"), str):
        info["summary"] = data["summary"]
    number = data.get("number")
    if isinstance(number, (str, int)) and not isinstance(number, bool):
        info["number"] = str(number).strip()
    chapters = data.get("chapters")
    if isinstance(chapters, list):
        for chapter in chapters:
            if not isinstance(chapter, dict):
                continue
            steps = chapter.get("steps") if isinstance(chapter.get("steps"), list) else []
            info["chapters"].append({
                "title": chapter.get("title") if isinstance(chapter.get("title"), str) else "",
                "prep": chapter.get("prep") if isinstance(chapter.get("prep"), str) else "",
                "result": chapter.get("result") if isinstance(chapter.get("result"), str) else "",
                "steps": [{"cmd": step.get("cmd", ""), "title": step.get("title", ""),
                           "object": step.get("object", "")}
                          for step in steps if isinstance(step, dict)],
            })
    info["steps"] = sum(len(chapter["steps"]) for chapter in info["chapters"])
    return info


def category_info(root):
    courses_dir = root / "courses"
    categories, assignments, displays, metas = library.load_catalog(courses_dir)
    return categories, assignments, displays, metas


def release_download_urls(row):
    """(label, url) pairs for one online release row, preferring the common download labels."""
    return list(row["links"])


# ---------------------------------------------------------------------------
# Derived pages: home, course library, course detail
# ---------------------------------------------------------------------------


DEFAULT_MIRROR_BUDGET_MB = 850.0


def mirror_budget_bytes(plan):
    """Optional Pages practice-mirror budget from site.json practice.mirror_budget_mb."""
    conf = plan.practice_conf or {}
    value = conf.get("mirror_budget_mb")
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        raise ValueError("site.json: practice.mirror_budget_mb must be a positive number")
    return int(value * 1024 * 1024)


def apply_mirror_budget(plan, infos):
    """Keep only ready practices that fit the configured Pages mirror budget.

    Uses the same shared selection as play_mirror.py (learn-path order first, then course id),
    so budget-excluded courses are neither fetched nor copied into the Pages artifact.  They stay
    downloadable from GitHub Releases and get a clear degraded page.  Mutates plan.mirror in place.
    """
    budget = mirror_budget_bytes(plan)
    if budget is None:
        return
    entries = {
        cid: mirror.get("entry") or {}
        for cid, mirror in plan.mirror.items()
        if mirror.get("state") == "ready" and not (infos.get(cid) or {}).get("hidden")
    }
    if not entries:
        return
    path_order = []
    for row in load_paths_data(plan, infos):
        path_order.extend(row["courses"])
    selected, _excluded = mirror_budget.select(entries, budget, order_prefix=path_order)
    selected = set(selected)
    for cid in entries:
        if cid in selected:
            continue
        mirror = dict(plan.mirror[cid])
        mirror["state"] = "unavailable"
        mirror["mirror_excluded"] = True
        mirror["reason"] = (
            f"未纳入 Pages 在线镜像：已超出 {budget / (1024 * 1024):g} MB 镜像预算"
            "（离线包与成片仍可从 GitHub Release 下载）"
        )
        plan.mirror[cid] = mirror


def render_courses_index(plan, infos, categories, assignments):
    out = plan.course_index_out
    title = plan.page_titles["courses"]
    uncategorized = library.UNCATEGORIZED
    grouped = {cid: [] for cid, _, _ in categories}
    grouped[uncategorized[0]] = []
    total = 0
    for cid in plan.course_ids:
        info = infos[cid]
        if info["hidden"]:
            continue
        total += 1
        key = assignments.get(cid, uncategorized[0])
        grouped.setdefault(key, []).append(info)

    # Learning paths are a compact recommendation strip at the top, not a separate page
    path_rows = load_paths_data(plan, infos)
    path_section = ""
    if path_rows:
        mini = []
        notes = []
        for row in path_rows:
            level = f' <span class="badge warn">{escape(row["level"])}</span>' if row["level"] else ""
            chain = []
            for cid in row["courses"]:
                href = rel_url(out, plan.course_out[cid])
                chain.append(f'<li><a href="{escape(href, quote=True)}">{escape(infos[cid]["title"])}</a></li>')
            mini.append(
                f'<article class="path-mini" id="path-{escape(row["id"], quote=True)}">'
                f'<h3>{escape(row["title"])}{level}</h3>'
                f'<ol class="path-chain">{"".join(chain)}</ol></article>')
            notes.append(f'<li><strong>{escape(row["title"])}</strong>：{escape(row["summary"])}</li>')
        path_section = (
            f'<section class="paths-embed" id="paths" aria-labelledby="paths-title">'
            f'<div class="paths-head"><h2 id="paths-title">{escape(plan.paths_conf.get("title") or "学习路线")} <small>{len(path_rows)} 条推荐</small></h2>'
            f'<details class="paths-more"><summary>路线说明</summary><ul class="path-notes">{"".join(notes)}</ul></details></div>'
            f'<div class="path-mini-grid">{"".join(mini)}</div></section>')

    legend = ("学习难度按练习量分档（入门：认识建模工具 · 进阶：能够控制模型形状 · 挑战：能够处理复杂结构）；"
              "操作量 = 步数 + 数值输入字符数，作为工程指标列在卡片次要信息里。")
    nav = []
    sections = []
    shown_categories = 0
    for cid, cat_title, description in [*categories, uncategorized]:
        items = grouped.get(cid)
        if not items:
            continue
        shown_categories += 1
        nav.append(f'<li><a href="#cat-{escape(cid, quote=True)}">{escape(cat_title)} · {len(items)}</a></li>')
        items = sorted(items, key=lambda item: (item["steps"] == 0, item["rank"], item["load"], item["id"]))
        cards = [course_card(plan, out, info, categories, assignments, category_title=cat_title, outcome=True)
                 for info in items]
        intro = f'<p class="small">{escape(description)}</p>' if description else ""
        sections.append(f'<section class="group" id="cat-{escape(cid, quote=True)}">'
                        f'<h2>{escape(cat_title)} <small>{len(items)} 门</small></h2>{intro}'
                        f'<div class="course-grid">{"".join(cards)}</div></section>')
    ready_count = len(ready_course_ids(plan, infos))
    actions = []
    if plan.practice_out and ready_count:
        actions.append(f'<a class="btn primary" href="{escape(rel_url(out, plan.practice_out), quote=True)}">立即跟练 {ready_count} 门 →</a>')
    if plan.projects_out:
        actions.append(f'<a class="btn" href="{escape(rel_url(out, plan.projects_out), quote=True)}">独立创作任务</a>')
    level_filter = (
        '<div class="filter-row"><span class="small">按难度筛选</span>'
        '<div class="level-filter" role="radiogroup" aria-label="按难度筛选">'
        '<input type="radio" name="course-level" id="level-all" checked><label for="level-all">全部</label>'
        '<input type="radio" name="course-level" id="level-beginner"><label for="level-beginner">入门</label>'
        '<input type="radio" name="course-level" id="level-intermediate"><label for="level-intermediate">进阶</label>'
        '<input type="radio" name="course-level" id="level-advanced"><label for="level-advanced">挑战</label>'
        '</div></div>')
    summary = [f'<b>{total}</b> 门课程', f'<b>{shown_categories}</b> 个题材']
    if ready_count:
        summary.append(f'<b>{ready_count}</b> 门可在线跟练')
    body = (
        f'<header class="hub-head courses-head"><div class="courses-title-row">'
        f'<div><h1>{escape(title)}</h1><p class="courses-summary">{" · ".join(summary)}</p></div>'
        f'<div class="courses-head-actions">{"".join(actions)}</div></div></header>'
        + path_section
        + '<div class="catalog-bar">'
        + level_filter
        + f'<ul class="cat-nav">{"".join(nav)}</ul>'
        + f'<details class="legend-fold"><summary>难度说明</summary><p class="small">{escape(legend)} '
          '数据来自课程分类表、各课程的 <code>catalog-entry.json</code> 与课程源。</p></details></div>'
        + ("".join(sections) or "<p>没有找到课程源。</p>"))
    return render_shell(plan, out, title, body, source="courses/catalog.json", main_class="wide courses-page",
                        description=f"{title}：唯一课程总目录，共 {total} 门正式课程，含学习路线推荐、"
                                    "题材与难度筛选，以及每门课程的难度、步数、章节与学完能做到什么。")


def _attach_course_projects(plan, infos):
    """Map courses/projects.json tasks onto course infos so course pages can link back to them.

    Validation of malformed rows stays in render_projects (which fails loudly); here we only
    attach well-formed rows whose course exists and is visible.
    """
    conf = plan.projects_conf
    if not conf or not plan.projects_out:
        return
    data = plan.projects_data
    rows = data.get("projects")
    if not isinstance(rows, list):
        return
    for row in rows:
        if not isinstance(row, dict):
            continue
        cid = row.get("course")
        info = infos.get(cid) if isinstance(cid, str) else None
        if info is None or info["hidden"]:
            continue
        if not all(isinstance(row.get(key), str) and row[key].strip()
                   for key in ("id", "title", "goal")):
            continue
        checklist = row.get("checklist")
        if not isinstance(checklist, list) or not checklist:
            continue
        info.setdefault("projects", []).append({
            "id": row["id"], "title": row["title"], "goal": row["goal"],
            "level": row.get("level") if isinstance(row.get("level"), str) else "",
            "checklist": [item for item in checklist if isinstance(item, str) and item.strip()],
        })


# ---------------------------------------------------------------------------
# Portal pages: paths, projects, practice center, practice course page, dev hub
# ---------------------------------------------------------------------------


def render_projects(plan, infos, categories, assignments):
    out = plan.projects_out
    conf = plan.projects_conf
    title = plan.page_titles["projects"]
    data = plan.projects_data
    rows = data.get("projects")
    if not isinstance(rows, list) or not rows:
        raise ValueError("projects: projects must be a non-empty list")
    seen = set()
    blocks = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("projects: every project must be an object")
        pid = row.get("id")
        if not isinstance(pid, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", pid) or pid in seen:
            raise ValueError(f"projects: invalid or duplicate project id {pid!r}")
        seen.add(pid)
        for key in ("title", "goal", "start"):
            if not isinstance(row.get(key), str) or not row[key].strip():
                raise ValueError(f"projects: {pid} needs a non-empty {key}")
        cid = row.get("course")
        info = _check_course_ref(infos, cid, f"projects: {pid}") if isinstance(cid, str) else None
        if info is None:
            raise ValueError(f"projects: {pid} needs a course id")
        requirements = row.get("requirements")
        checklist = row.get("checklist")
        if not isinstance(requirements, list) or not requirements or not all(isinstance(x, str) for x in requirements):
            raise ValueError(f"projects: {pid} needs a non-empty requirements list")
        if not isinstance(checklist, list) or not checklist or not all(isinstance(x, str) for x in checklist):
            raise ValueError(f"projects: {pid} needs a non-empty checklist list")
        href = rel_url(out, plan.course_out[cid])
        level = f'<span class="badge warn">{escape(row["level"])}</span>' if isinstance(row.get("level"), str) else ""
        req_items = "".join(f"<li>{escape(item)}</li>" for item in requirements)
        check_items = "".join(f"<li>{escape(item)}</li>" for item in checklist)
        blocks.append(
            f'<article class="task" id="project-{escape(pid, quote=True)}">'
            f'<div class="task-head"><h2>{escape(row["title"])}</h2>{level}</div>'
            f'<p class="task-goal">{escape(row["goal"])}</p>'
            f'<div class="task-cols"><div><h3>技术要求</h3><ul>{req_items}</ul></div>'
            f'<div><h3>检查清单</h3><ul>{check_items}</ul></div></div>'
            f'<p class="small task-foot">先修：<a href="{escape(href, quote=True)}">《{escape(info["title"])}》→</a>'
            f' · 起始素材：{escape(row["start"])}</p></article>')
    body = (f'<h1>{escape(title)}</h1>'
            '<p class="lede">把课程里的方法迁移到变体任务：先完成对应课程，再按目标、技术要求与检查清单独立做一遍。</p>'
            + "".join(blocks))
    return render_shell(plan, out, title, body, source=conf["source"], main_class="wide",
                        description=conf.get("description"))


def _release_files_links(entry):
    """All download links for one release entry with friendly labels."""
    package = f"{entry['course']}-{entry['version']}-offline.zip"
    known = [(pattern.format(package=package), label) for pattern, label in library.FILES]
    links = [(label, entry["files"][pattern]) for pattern, label in known if pattern in entry["files"]]
    seen = {pattern for pattern, _ in known}
    links += [(name, entry["files"][name]) for name in sorted(entry["files"]) if name not in seen]
    return links


def render_practice_index(plan, infos, categories, assignments):
    out = plan.practice_out
    conf = plan.practice_conf
    title = plan.page_titles["practice"]
    name_map = {cid_: title_ for cid_, title_, _ in categories}
    ready = []
    for cid in ordered_ready_courses(plan, infos):
        info = infos[cid]
        mirror = plan.mirror[cid]
        category = name_map.get(assignments.get(cid, ""), library.UNCATEGORIZED[1])
        entry = mirror["entry"]
        links = _release_files_links(entry)
        chosen = [item for item in links if item[0] in ("离线 ZIP", "观看成片")]
        link_html = " ".join(f'<a href="{escape(url, quote=True)}">{escape(label)}</a>' for label, url in chosen)
        player_href = rel_url(out, f"learn/{cid}/index.html")
        course_href = rel_url(out, plan.course_out[cid])
        ready.append(
            f'<article class="play-card">{cover_html(plan, out, cid, info["title"], category, player_href)}'
            f'<div class="play-body"><span class="badge ok">完整在线跟练 · 资产 SHA-256 校验通过</span>'
            f'<h3><a href="{escape(player_href, quote=True)}">{escape(info["title"])}</a></h3>'
            f'<p>{escape(info["subtitle"] or info["summary"] or "")}</p>'
            f'<p class="small">版本 {escape(mirror["version"])} · {info["steps"]} 步 · {len(info["chapters"])} 章 · '
            f'{escape(category)}</p>'
            f'<p class="links"><a href="{escape(player_href, quote=True)}">进入在线跟练 →</a>'
            f'<a href="{escape(course_href, quote=True)}">课程详情</a>{link_html}</p></div></article>')

    parts = [f'<h1>{escape(title)}</h1>',
             '<p class="lede">这里只列出已通过资产校验、可以立即打开的在线跟练；打开后可在播放器上方切换已发布课程。</p>']
    if ready:
        parts.append(f'<h2>可立即跟练 <small>{len(ready)} 门</small></h2><div class="play-list">{"".join(ready)}</div>')
    else:
        parts.append('<h2>可立即跟练</h2><p class="small">还没有完成资产校验的在线跟练页。'
                     f'可以到<a href="{escape(rel_url(out, plan.course_index_out), quote=True)}">课程库</a>查看全部课程与学习方式。</p>')
    parts.append(f'<p class="small">尚未上线的课程只在<a href="{escape(rel_url(out, plan.course_index_out), quote=True)}">课程库</a>'
                 '与对应课程详情中说明学习方式，这里不重复维护未发布课程目录。</p>')
    body = "\n".join(parts)
    return render_shell(plan, out, title, body, source=plan.manifest.get("releases_index"),
                        main_class="wide", description=conf.get("description"))


def render_learn_shell(plan, infos, cid):
    """Learner-facing player shell: verified viewer in an iframe plus cross-course navigation.

    Only ready courses are listed; the embedded viewer bytes stay an untouched mirror asset.
    """
    info = infos[cid]
    mirror = plan.mirror[cid]
    out = f"learn/{cid}/index.html"
    title = info["title"]
    ready = ordered_ready_courses(plan, infos)
    if cid not in ready:
        ready = [cid] + ready
    index = ready.index(cid)
    prev_id = ready[index - 1] if index > 0 else None
    next_id = ready[index + 1] if index + 1 < len(ready) else None
    course_href = rel_url(out, plan.course_out[cid])
    player_src = rel_url(out, f"practice/{cid}/index.html")

    prevnext = []
    if prev_id:
        prev_href = rel_url(out, f"learn/{prev_id}/index.html")
        prevnext.append(f'<a href="{escape(prev_href, quote=True)}">← 上一门：{escape(infos[prev_id]["title"])}</a>')
    else:
        prevnext.append('<span>没有上一门在线课程</span>')
    if next_id:
        next_href = rel_url(out, f"learn/{next_id}/index.html")
        prevnext.append(f'<a href="{escape(next_href, quote=True)}">下一门：{escape(infos[next_id]["title"])} →</a>')
    else:
        prevnext.append('<span>没有下一门在线课程</span>')

    options = []
    for rid in ready:
        rinfo = infos[rid]
        if rid == cid:
            options.append(f'<li><span aria-current="page">{escape(rinfo["title"])} · 当前</span></li>')
        else:
            rhref = rel_url(out, f"learn/{rid}/index.html")
            options.append(f'<li><a href="{escape(rhref, quote=True)}">{escape(rinfo["title"])}</a></li>')
    bar = (
        f'<nav class="learn-bar" aria-label="在线跟练课程切换">'
        f'<a class="btn small" href="{escape(course_href, quote=True)}">← 课程详情</a>'
        f'<div class="learn-current"><span class="small">当前学习</span><strong>{escape(title)}</strong>'
        f'<span class="small">{escape(mirror["version"])} · {info["steps"]} 步 · {len(info["chapters"])} 章</span></div>'
        f'<div class="learn-prevnext">{"".join(prevnext)}</div>'
        f'<details class="learn-picker"><summary>切换课程 <small>{len(ready)} 门在线可用</small></summary>'
        f'<ul class="learn-picker-list">{"".join(options)}</ul></details></nav>')
    body = (
        f'<h1 class="learn-title">在线跟练 · {escape(title)}</h1>'
        f'{bar}'
        f'<div class="learn-frame-wrap"><iframe class="learn-frame" src="{escape(player_src, quote=True)}" '
        f'title="《{escape(title, quote=True)}》在线跟练" loading="eager" allow="autoplay; fullscreen" '
        f'allowfullscreen></iframe></div>'
        '<p class="small learn-hint">播放器内可查看真实几何变化、线框与时间线；这里只列出已通过资产校验的已发布课程。'
        f'离线包与工程文件在 <a href="{escape(course_href, quote=True)}#releases">课程详情 · 课程文件</a> 中。</p>')
    return render_shell(plan, out, f"在线跟练：{title}", body, source=None,
                        description=f"{title} 在线跟练：当前版本 {mirror['version']}，"
                                    f"{info['steps']} 步 {len(info['chapters'])} 章；播放器上方可切换已发布课程。",
                        main_class="wide learn-page")


def derive_split_practice(root, cid, mirror):
    """Rebuild a ready practice page from published HTML + course data with the latest player.

    Heavy assets stay versioned in the Release mirror; no Blender/ffmpeg is invoked.  Callers
    fall back to copying the published monolithic page when the HTML or historical source is
    unavailable.
    """
    html_item = (mirror.get("roles") or {}).get("html") or {}
    if html_item.get("status") != "ok" or not html_item.get("path"):
        raise ValueError("published viewer HTML is unavailable")
    html_text = Path(html_item["path"]).read_text(encoding="utf8")
    source_bytes, source_ref = split_viewer.resolve_course_source(
        cid, mirror.get("version"), None, root=root)
    derived = viewer_split.derive_split(cid, html_text, source_bytes, viewer_base="../../_viewer")
    return derived, source_ref


def render_practice_degraded(plan, info, mirror):
    cid = info["id"]
    out = f"practice/{cid}/index.html"
    entry = mirror["entry"]
    state = mirror["state"]
    excluded = bool(mirror.get("mirror_excluded"))
    if excluded:
        title = f"{info['title']} · 仅提供 Release 下载"
        lead = "该课程已发布，但未纳入 Pages 在线镜像预算。"
        explain = "为保证 GitHub Pages 容量可控，在线跟练镜像只保留镜像预算内的精选课程；离线包与成片仍可通过 GitHub Release 下载。"
        badge = "仅 Release · 未镜像"
        tone = "warn"
    elif state == "video_missing":
        title = f"{info['title']} · 视频不可用"
        lead = "演示视频不可用，当前不提供完整在线跟练。"
        explain = ("跟练页的 lesson.mp4 不只是装饰，它参与时间线与三维模型的同步；缺少视频时不会把页面当成完整体验展示。")
        badge = "视频缺失 · 已降级"
        tone = "warn"
    else:
        title = f"{info['title']} · 在线跟练未就绪"
        lead = "在线跟练镜像尚未就绪或下载失败。"
        explain = "镜像构建未能取得并通过校验的跟练页资产；这不会影响离线发布包的下载。"
        badge = "镜像未就绪 · 已降级"
        tone = "bad"
    links = " ".join(f'<a href="{escape(url, quote=True)}">{escape(label)}</a>' for label, url in _release_files_links(entry))
    if links:
        download = f'<p>版本 {escape(mirror["version"])} 仍可下载发布资产：</p><p>{links}</p>'
    else:
        download = ('<p>该版本尚未归档为离线下载包；在线镜像恢复前，可在课程页查看章节说明或稍后重试。</p>')
    retry = ("可以下载离线包在本地打开跟练；如需恢复在线跟练，请由维护者调整 site.json 的 "
             "practice.mirror_budget_mb 或移除其他课程后重新部署。") if excluded else (
            "可以先用离线包在本地打开跟练；下一次 Pages 构建会重新拉取或构建课程资产并校验 SHA-256。"
            "若持续失败，请对照 artifacts.index.json 里记录的 SHA-256 检查课程产物是否完整。")
    body = (f'<p class="small"><a href="{escape(rel_url(out, "index.html"), quote=True)}">首页</a> / '
            f'<a href="{escape(rel_url(out, plan.practice_out), quote=True)}">跟练中心</a> / {escape(info["title"])}</p>'
            f'<h1>{escape(title)}</h1>'
            f'<p><span class="badge {tone}">{escape(badge)}</span></p>'
            f'<div class="notice"><strong>{escape(lead)}</strong><p>{escape(mirror["reason"] or "")}</p>'
            f'<p>{escape(explain)}</p></div>'
            f'{download}'
            f'<p class="small">{escape(retry)}</p>'
            f'<p><a href="{escape(rel_url(out, plan.course_out[cid]), quote=True)}">← 返回课程详情</a></p>')
    return render_shell(plan, out, title, body, main_class="wide",
                        description=f"{title}：{lead} {mirror['reason'] or ''}".strip())


def _pres_toggle_id(toggle):
    """Preview mirrors the viewer's stable checkbox id without reusing the live DOM id."""
    stem = toggle["id"][3:] if toggle["id"].startswith("opt") else toggle["key"]
    return "pres-" + stem.lower()


def _pres_rate_suffix(value):
    return f"{value:g}".replace(".", "")


def _pres_rate_id(value):
    return "pres-rate-" + _pres_rate_suffix(value)


PRESENTATION_CSS = r"""
.pres-callout{display:flex;flex-wrap:wrap;align-items:center;gap:.5rem 1rem;margin:.8rem 0 1rem}
.pres-shot{max-width:58rem;margin:1rem 0 1.4rem}
.pres-shot img{width:100%;border:1px solid var(--line2)}
.pres-shot figcaption{font-size:.82rem;color:var(--muted);margin-top:.35rem}
.pres-demo{margin:1.2rem 0 1.8rem;padding:1rem;border:1px solid var(--line2);border-radius:1rem;background:var(--surface2);display:grid;gap:1rem}
.pres-demo-bar{display:flex;flex-wrap:wrap;align-items:center;gap:.5rem 1rem}
.pres-demo-bar strong{font-size:.95rem}
.pres-theme-pills{display:flex;flex-wrap:wrap;gap:.4rem}
.pres-theme-pills label{display:flex;align-items:center;gap:.4rem;border:1px solid var(--line2);background:var(--surface);border-radius:999px;padding:.25rem .75rem;cursor:pointer;font-size:.86rem}
.pres-theme-pills input{accent-color:var(--accent);margin:0}
.pres-swatch{width:.7rem;height:.7rem;border-radius:50%;display:inline-block;border:2px solid transparent}
.pres-demo:has(#pres-theme-studio:checked) label[for="pres-theme-studio"],
.pres-demo:has(#pres-theme-classroom:checked) label[for="pres-theme-classroom"],
.pres-demo:has(#pres-theme-minimal:checked) label[for="pres-theme-minimal"]{border-color:var(--accent);background:var(--accent-soft);font-weight:600}
.pres-grid{display:grid;grid-template-columns:minmax(0,2.2fr) minmax(15rem,1fr);gap:1rem;align-items:start}
.pres-workspace{font-family:system-ui,-apple-system,"Segoe UI","Noto Sans CJK SC","PingFang SC","Microsoft YaHei",sans-serif;background:var(--p-bg);color:var(--p-text);border:1px solid var(--p-rule);border-radius:var(--p-radius);padding:1rem;display:grid;gap:.8rem;min-width:0;transition:background .18s,color .18s,border-color .18s}
.pres-head{display:flex;align-items:center;gap:.7em;flex-wrap:wrap}
.pres-brand{font:700 .7em Arial,sans-serif;letter-spacing:.12em;color:var(--p-primary)}
.pres-head h2{font-size:1.4em;line-height:1.2;margin:0;padding:0;border:0;font-family:inherit;color:var(--p-text)}
.pres-chip{font-size:.8em;background:var(--p-button);border:1px solid var(--p-rule);border-radius:7px;padding:.3em .65em;color:var(--p-text);white-space:nowrap}
.pres-chip.primary{background:var(--p-primary);color:var(--p-bg);border-color:var(--p-primary)}
.pres-progress{margin-left:auto;font-family:ui-monospace,"SFMono-Regular",Consolas,monospace;color:var(--p-primary);font-size:1.05em;white-space:nowrap}
.pres-pair{display:grid;grid-template-columns:1.12fr .88fr;gap:.75em}
.pres-card{background:var(--p-surface);border:1px solid var(--p-rule);border-radius:calc(var(--p-radius) + 1px);overflow:hidden;min-width:0;display:flex;flex-direction:column}
.pres-card-head{display:flex;align-items:center;gap:.5em;padding:.55em .9em;font-size:.84em;color:var(--p-secondary)}
.pres-card-head b{color:var(--p-text);margin-right:auto;font-size:1em}
.pres-card-head b:before{content:"";display:inline-block;width:.45em;height:.45em;border-radius:50%;background:var(--p-primary);margin-right:.5em;vertical-align:.08em}
.pres-stage{position:relative;flex:1;display:grid;grid-template-columns:1.05fr .95fr;overflow:hidden;background:radial-gradient(ellipse at 45% 40%,var(--p-surface),var(--p-panel) 78%);min-height:11em}
.pres-stage-left{padding:7% 6%;display:flex;flex-direction:column;justify-content:center;gap:.5em;min-width:0}
.pres-stage-kicker{font-size:.66em;letter-spacing:.1em;color:var(--p-primary);font-weight:700}
.pres-stage-title{font-size:1.75em;line-height:1.12;font-weight:700;color:var(--p-text)}
.pres-stage-sub{font-size:.74em;color:var(--p-secondary);line-height:1.45}
.pres-hints{border-left:2px solid var(--p-accent);padding-left:.55em;color:var(--p-secondary);font-size:.76em;line-height:1.45}
.pres-side{background:var(--p-panel);border-left:1px solid var(--p-rule);padding:7% 8%;display:flex;flex-direction:column;justify-content:center;gap:.5em;min-width:0}
.pres-side-kicker{font-size:.66em;color:var(--p-primary);letter-spacing:.03em}
.pres-side h3{font-size:1.2em;line-height:1.25;margin:0 0 .15em;color:var(--p-text);font-family:inherit;display:block;white-space:normal}
.pres-keyhud{display:grid;gap:.3em}
.pres-keyrow{display:flex;align-items:center;gap:.5em}
.pres-key{min-width:4em;text-align:center;border-radius:var(--p-key-radius);padding:.28em .5em;font-family:ui-monospace,monospace;font-size:.82em;font-weight:600;background:var(--p-cap-done);color:var(--p-primary);border:2px solid transparent;white-space:nowrap}
.pres-key.lit{background:var(--p-accent);color:var(--p-on-accent);border-color:var(--p-cap-press)}
.pres-keyrow span:last-child{font-size:.72em;color:var(--p-secondary);line-height:1.3}
.pres-view{flex:1;display:grid;place-items:center;padding:1em;min-height:11em;background:radial-gradient(ellipse at 55% 42%,var(--p-surface),var(--p-panel) 78%)}
.pres-svg{width:78%;max-width:15em;height:auto;display:block}
.pres-svg .top{fill:var(--p-accent);opacity:.9}
.pres-svg .left{fill:var(--p-primary);opacity:.72}
.pres-svg .right{fill:var(--p-primary);opacity:.4}
.pres-svg .edge{fill:none;stroke:var(--p-primary);stroke-width:2;stroke-linejoin:round}
.pres-progressline{height:.35em;border-radius:999px;background:var(--p-rule);overflow:hidden}
.pres-progressline i{display:block;width:38%;height:100%;background:var(--p-primary)}
.pres-bar{display:flex;flex-wrap:wrap;align-items:center;gap:.45em;font-size:.82em}
.pres-bar .grow{margin-left:auto}
.pres-steps{display:flex;flex-wrap:wrap;gap:.45em;font-size:.8em}
.pres-step{flex:1 1 9em;min-width:8em;background:var(--p-surface);border:1px solid var(--p-rule);border-radius:calc(var(--p-radius) * .6);padding:.45em .6em}
.pres-step b{display:block;color:var(--p-text);font-weight:600}
.pres-step span{color:var(--p-secondary);font-size:.9em}
.pres-step.active{border-color:var(--p-primary);background:var(--p-highlight);color:var(--p-highlight-text)}
.pres-step.active span{color:var(--p-highlight-text);opacity:.85}
.pres-foot{color:var(--p-secondary);font-size:.74em;line-height:1.5;margin:0}
.pres-loop-on{display:none}
.pres-rate-v{display:none}
.pres-settings{background:var(--panel);border:1px solid var(--line2);border-radius:.8rem;padding:.9rem 1rem;display:grid;gap:.75rem;font-size:.9rem}
.pres-settings h3{margin:0;font-size:1rem;display:flex;justify-content:space-between;align-items:center;gap:.5rem}
.pres-tag{font-size:.72rem;color:var(--muted);border:1px solid var(--line2);border-radius:999px;padding:.1rem .5rem;font-weight:400;white-space:nowrap}
.pres-settings fieldset{border:0;margin:0;padding:0;display:grid;gap:.35rem}
.pres-settings legend{color:var(--muted);font-size:.82rem;margin-bottom:.1rem;padding:0}
.pres-opts{display:flex;flex-wrap:wrap;gap:.35rem .9rem}
.pres-opts label{display:flex;align-items:center;gap:.4rem;cursor:pointer;font-size:.88rem}
.pres-settings input{accent-color:var(--link);width:1rem;height:1rem;margin:0}
.pres-settings .note{color:var(--muted);font-size:.8rem;line-height:1.55;margin:0}
.pres-theme-notes{display:grid;grid-template-columns:repeat(auto-fit,minmax(14rem,1fr));gap:.7rem;margin:.8rem 0 1.2rem}
.pres-theme-notes div{border:1px solid var(--line2);background:var(--surface);border-radius:.7rem;padding:.7rem .85rem}
.pres-theme-notes dt{font-weight:700;font-size:.95rem}
.pres-theme-notes dd{margin:.2rem 0 0;color:var(--muted);font-size:.86rem;line-height:1.55}
@media(max-width:900px){.pres-grid{grid-template-columns:1fr}}
@media(max-width:680px){.pres-pair{grid-template-columns:1fr}.pres-stage{grid-template-columns:1fr}.pres-side{border-left:0;border-top:1px solid var(--p-rule)}}
@media print{.pres-demo,.pres-shot{break-inside:avoid}}
""".strip()


def _load_presentation_themes(root):
    """Read declarative theme presets; field names come from engine/presentation.py."""
    themes = {}
    for theme_id in presentation.THEME_IDS:
        path = Path(root) / "engine" / "themes" / f"{theme_id}.json"
        if not path.is_file():
            raise ValueError(f"presentation preview: missing theme file {path}")
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError) as error:
            raise ValueError(f"presentation preview: unreadable theme {theme_id}: {error}") from error
        if not isinstance(doc, dict) or doc.get("schema") != presentation.SCHEMA or doc.get("id") != theme_id:
            raise ValueError(f"presentation preview: theme {theme_id} must declare schema {presentation.SCHEMA} and matching id")
        colors = doc.get("colors")
        if not isinstance(colors, dict):
            raise ValueError(f"presentation preview: theme {theme_id} colors must be an object")
        clean_colors = {}
        for key in presentation.COLOR_KEYS:
            value = colors.get(key)
            if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
                raise ValueError(f"presentation preview: theme {theme_id} color {key} must be #rrggbb")
            clean_colors[key] = value
        shape = doc.get("shape")
        if not isinstance(shape, dict):
            raise ValueError(f"presentation preview: theme {theme_id} shape must be an object")
        radius, key_radius = shape.get("radius"), shape.get("key_radius")
        if not isinstance(radius, int) or isinstance(radius, bool) or not 0 <= radius <= 64:
            raise ValueError(f"presentation preview: theme {theme_id} shape.radius must be 0..64")
        if not isinstance(key_radius, int) or isinstance(key_radius, bool) or not 0 <= key_radius <= 64:
            raise ValueError(f"presentation preview: theme {theme_id} shape.key_radius must be 0..64")
        themes[theme_id] = {
            "label": str(doc.get("label") or theme_id),
            "description": str(doc.get("description") or ""),
            "colors": clean_colors,
            "shape": {"radius": radius, "key_radius": key_radius},
        }
    return themes


def _presentation_theme_rule(theme):
    decls = [f"{name}:{value}" for name, value in presentation.color_css_vars(theme["colors"], "--p-").items()]
    decls.append(f"--p-radius:{theme['shape']['radius']}px")
    decls.append(f"--p-key-radius:{theme['shape']['key_radius']}px")
    return ";".join(decls)


def _presentation_preference_css():
    """Preview rules generated from the canonical viewer-preference registry."""
    default_px = next(item["px"] for item in presentation.UI_SIZES if item["id"] == presentation.DEFAULT_UI_SIZE)
    rules = [f".pres-workspace{{font-size:{default_px}}}"]
    for item in presentation.UI_SIZES:
        rules.append(f".pres-demo:has(#pres-size-{item['id']}:checked) .pres-workspace{{font-size:{item['px']}}}")
    for toggle in presentation.PREF_TOGGLES:
        input_id = _pres_toggle_id(toggle)
        if toggle["key"] == "hints":
            rules.append(f".pres-demo:has(#{input_id}:not(:checked)) .pres-hints{{display:none}}")
        elif toggle["key"] == "keyHud":
            rules.append(f".pres-demo:has(#{input_id}:not(:checked)) .pres-keyhud{{display:none}}")
        elif toggle["key"] == "contrast":
            decls = ";".join(f"{name}:{value}" for name, value in presentation.high_contrast_css_vars("--p-").items())
            rules.append(f".pres-demo:has(#{input_id}:checked) .pres-workspace{{{decls};border-width:2px}}")
        elif toggle["key"] == "loop":
            rules.append(f".pres-demo:has(#{input_id}:checked) .pres-loop-on{{display:inline}}")
            rules.append(f".pres-demo:has(#{input_id}:checked) .pres-loop-off{{display:none}}")
        else:
            raise ValueError(f"presentation preview: no CSS rule for viewer preference {toggle['key']!r}")
    for item in presentation.RATES:
        suffix = _pres_rate_suffix(item["value"])
        rules.append(f".pres-demo:has(#{_pres_rate_id(item['value'])}:checked) .pres-rate-v.r{suffix}{{display:inline}}")
    return "\n".join(rules)


def render_presentation_preview(plan):
    """Script-free online preview of the Presentation System themes and player preferences."""
    out = plan.presentation_out
    conf = plan.presentation_conf
    title = plan.page_titles["presentation"]
    themes = _load_presentation_themes(plan.root)
    default_theme = presentation.DEFAULT_THEME

    token_css = [".pres-workspace{" + _presentation_theme_rule(themes[default_theme]) + "}"]
    for theme_id in presentation.THEME_IDS:
        if theme_id == default_theme:
            continue
        token_css.append(f".pres-demo:has(#pres-theme-{theme_id}:checked) .pres-workspace{{"
                         + _presentation_theme_rule(themes[theme_id]) + "}")

    pills = []
    notes = []
    for theme_id in presentation.THEME_IDS:
        theme = themes[theme_id]
        colors = theme["colors"]
        checked = " checked" if theme_id == default_theme else ""
        role = presentation.THEME_ROLES[theme_id]
        label = f'{theme["label"]} · {role}'
        pills.append(
            f'<label for="pres-theme-{theme_id}"><input type="radio" id="pres-theme-{theme_id}" name="pres-theme"{checked}>'
            f'<span class="pres-swatch" style="background:{colors["background"]};border-color:{colors["accent"]}" aria-hidden="true"></span>'
            f'{escape(label)}</label>')
        notes.append(f'<div><dt>{escape(theme["label"])} · {escape(role)}</dt>'
                     f'<dd>{escape(theme["description"])}</dd></div>')

    size_controls = []
    for item in presentation.UI_SIZES:
        checked = " checked" if item["id"] == presentation.DEFAULT_UI_SIZE else ""
        size_controls.append(
            f'<label for="pres-size-{item["id"]}"><input type="radio" name="pres-size" '
            f'id="pres-size-{item["id"]}"{checked}> {escape(item["label"])}</label>')
    toggle_controls = []
    for toggle in presentation.PREF_TOGGLES:
        input_id = _pres_toggle_id(toggle)
        checked = " checked" if toggle["default"] else ""
        toggle_controls.append(
            f'<label for="{input_id}"><input type="checkbox" id="{input_id}"{checked}> {escape(toggle["label"])}</label>')
    rate_controls = []
    for item in presentation.RATES:
        input_id = _pres_rate_id(item["value"])
        checked = " checked" if item["value"] == presentation.DEFAULT_RATE else ""
        rate_controls.append(
            f'<label for="{input_id}"><input type="radio" name="pres-rate" id="{input_id}"{checked}> {escape(item["label"])}</label>')
    rate_spans = "".join(
        f'<span class="pres-rate-v r{_pres_rate_suffix(item["value"])}">{escape(item["label"])}</span>'
        for item in presentation.RATES)

    shot = ""
    if conf.get("image"):
        src = register_asset(plan, out, conf["image"])
        caption = conf.get("image_caption") or ""
        shot = (f'<figure class="pres-shot"><img src="{escape(src, quote=True)}" '
                f'alt="{escape(conf.get("image_alt") or "跟练页播放设置实拍", quote=True)}" loading="lazy">'
                f'<figcaption>{escape(caption)}</figcaption></figure>')

    body = f'''<style>
{''.join(token_css)}
{_presentation_preference_css()}
{PRESENTATION_CSS}
</style>
<p class="eyebrow">Motion Studio Presentation System · V1 在线预览</p>
<h1>{escape(title)}</h1>
<p class="lede">同一份课程内容，换一个导出主题就换一种视觉语言；在浏览器里还能按自己的习惯调整字号、提示、对比度、单步循环和速度。下面是无脚本的交互预览，点选即可查看效果。</p>
{shot}
<section class="pres-demo" aria-label="主题与播放设置交互预览">
  <div class="pres-demo-bar"><strong>导出主题（制作者偏好）</strong><div class="pres-theme-pills">{''.join(pills)}</div></div>
  <div class="pres-grid">
    <div class="pres-workspace">
      <div class="pres-head"><span class="pres-brand">MOTION STUDIO / BLENDER</span><h2>方块</h2><span class="pres-chip primary">播放设置</span><span class="pres-progress">02 / 03</span></div>
      <div class="pres-pair">
        <div class="pres-card">
          <div class="pres-card-head"><b>操作演示</b><span>0:00 / 0:14 · F 00042</span></div>
          <div class="pres-stage">
            <div class="pres-stage-left">
              <div class="pres-stage-kicker">BLENDER / 建模练习 01</div>
              <div class="pres-stage-title">方块</div>
              <div class="pres-stage-sub">从基础几何体开始</div>
              <div class="pres-hints">当前操作：拉长方块 — 沿 X 轴缩放 1.4 倍，回车确认。</div>
            </div>
            <div class="pres-side">
              <div class="pres-side-kicker">形状 / 拉长方块</div>
              <h3>拉长方块</h3>
              <div class="pres-keyhud">
                <div class="pres-keyrow"><span class="pres-key lit">S</span><span>缩放</span></div>
                <div class="pres-keyrow"><span class="pres-key">X</span><span>沿 X 轴</span></div>
                <div class="pres-keyrow"><span class="pres-key">回车</span><span>确认 1.4</span></div>
              </div>
            </div>
          </div>
        </div>
        <div class="pres-card">
          <div class="pres-card-head"><b>成品预览</b><span>整体 · 1 件</span></div>
          <div class="pres-view">
            <svg class="pres-svg" viewBox="0 0 240 140" role="img" aria-label="三维方块示意">
              <polygon class="top" points="70,32 168,18 204,44 106,60"/><polygon class="left" points="70,32 106,60 106,118 70,88"/><polygon class="right" points="106,60 204,44 204,102 106,118"/>
              <polygon class="edge" points="70,32 168,18 204,44 204,102 106,118 70,88"/>
            </svg>
          </div>
        </div>
      </div>
      <div class="pres-progressline" aria-hidden="true"><i></i></div>
      <div class="pres-bar"><span class="pres-chip">−1 帧</span><span class="pres-chip">+1 帧</span><span class="pres-chip">上一步</span><span class="pres-chip">重播本步</span><span class="pres-chip primary">下一步</span><span class="pres-chip">连续播放 ▾</span><span class="pres-chip">速度 {rate_spans}</span><span class="grow">拉长方块 · S → X → 1.4 → 回车</span><span class="pres-loop">单步循环：<span class="pres-loop-on">开</span><span class="pres-loop-off">关</span></span></div>
      <div class="pres-steps"><span class="pres-step"><b>01 添加方块</b><span>Shift+A → 网格 → 立方体</span></span><span class="pres-step"><b>02 压薄方块</b><span>S → Z → 0.3 → 回车</span></span><span class="pres-step active"><b>03 拉长方块</b><span>S → X → 1.4 → 回车</span></span></div>
      <p class="pres-foot">空格播放或暂停 · 左右方向键逐帧查看 · 黄色提示目标边，橙色为当前选区 · 此页为界面示意预览，不是视频截图</p>
    </div>
    <aside class="pres-settings" aria-label="播放设置预览">
      <h3>播放设置 <span class="pres-tag">观看者偏好</span></h3>
      <fieldset><legend>显示字号</legend><div class="pres-opts">
        {''.join(size_controls)}
      </div></fieldset>
      <fieldset><legend>显示选项</legend><div class="pres-opts">
        {''.join(toggle_controls)}
      </div></fieldset>
      <fieldset><legend>播放速度</legend><div class="pres-opts">
        {''.join(rate_controls)}
      </div></fieldset>
      <p class="note">此页不用脚本，点选即可看外观变化。真实跟练页在右上角「播放设置」中提供同样选项，并把偏好写入浏览器 localStorage（<code>{escape(presentation.PREF_STORAGE_KEY)}</code>），不会重新编码视频；导出主题由 <code>--theme</code> 决定。</p>
    </aside>
  </div>
</section>
<h2>三套导出主题</h2>
<dl class="pres-theme-notes">{''.join(notes)}</dl>
<h2>在哪里打开真实跟练页</h2>
<div class="cards">
  <article class="card"><h3>在线跟练（Pages 课程产物）</h3><p>由 Pages 直接消费的 <code>artifacts.index.json</code> 驱动：构建流水线校验资产 SHA-256 后自动镜像到跟练中心，发布后即可直接打开跟练。</p><p><a href="../practice/index.html">查看跟练中心 →</a></p></article>
  <article class="card"><h3>GitHub Release（可选归档）</h3><p>可选的正式归档与下载出口，登记在 <code>releases.index.json</code>；它不再是 Pages 在线跟练的前置条件。</p></article>
  <article class="card"><h3>本地构建（开发者预览）</h3><p>独立的开发者预览流程：在仓库根目录运行 <code>python studio.py build block --theme classroom</code>，打开 <code>build/block/output/block/index.html</code>，点右上角「播放设置」。</p></article>
  <article class="card"><h3>换主题重新导出</h3><p><code>--theme studio|classroom|minimal</code> 或自定义主题 JSON；主视频、GIF/WebP/竖屏和页面 CSS 共用同一份主题 Token。</p><p><a href="../dev/README.html">主题与字体说明 →</a></p></article>
</div>'''
    return render_shell(plan, out, title, body, description=conf.get("description"), main_class="wide")


def render_redirect(plan, out, target_out):
    """Static, script-free redirect shell for a retired page (GitHub Pages has no 301s)."""
    manifest = plan.manifest
    site_title = manifest["title"]
    target_title = plan.titles.get(target_out)
    if not target_title:
        for key in ("index", "courses", "paths", "projects", "practice", "presentation", "dev"):
            if getattr(plan, f"{key}_out", None) == target_out or (
                    key == "courses" and plan.course_index_out == target_out):
                target_title = plan.page_titles.get(key)
                break
    target_title = target_title or target_out
    href = rel_url(out, target_out)
    canonical = f"{plan.base_url}/{target_out}" if plan.base_url else href
    lang = manifest.get("lang", "zh-CN")
    return f"""<!doctype html>
{MARKER}
<html lang="{escape(lang, quote=True)}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>已合并：{escape(target_title)} · {escape(site_title)}</title>
<meta name="robots" content="noindex,follow">
<link rel="canonical" href="{escape(canonical, quote=True)}">
<meta http-equiv="refresh" content="0; url={escape(href, quote=True)}">
<style>{STYLE}</style>
</head>
<body>
<main class="wide">
<h1>页面已合并</h1>
<p>这个地址的内容已经并入 <a href="{escape(href, quote=True)}">{escape(target_title)}</a>。</p>
<p class="small">正在自动跳转；如果没有跳转，请点击上面的链接。</p>
</main>
</body>
</html>
"""


def render_404(plan):
    base = plan.base_url
    home = f"{base}/" if base else "index.html"
    courses = f"{base}/{plan.course_index_out}" if base else plan.course_index_out
    second = plan.docs[1] if len(plan.docs) > 1 else plan.docs[0]
    docs_out = second[1]
    docs_title = plan.titles.get(docs_out) or "文档"
    docs_href = f"{base}/{docs_out}" if base else docs_out
    practice = ""
    if plan.practice_out:
        href = f"{base}/{plan.practice_out}" if base else plan.practice_out
        practice = f'<li><a href="{escape(href, quote=True)}">进入跟练中心</a></li>'
    body = ('<h1>404 · 页面不存在</h1>'
            '<p>你打开的地址没有对应页面，可能是链接过期或路径拼写有误。</p>'
            f'<ul><li><a href="{escape(home, quote=True)}">返回首页</a></li>'
            f'<li><a href="{escape(courses, quote=True)}">浏览课程库</a></li>{practice}'
            f'<li><a href="{escape(docs_href, quote=True)}">阅读文档：{escape(docs_title)}</a></li></ul>')
    return render_shell(plan, "404.html", "页面不存在", body, noindex=True)


def render_sitemap(base_url, outs):
    rows = "\n".join(f"  <url><loc>{escape(f'{base_url}/{rel}')}</loc></url>" for rel in outs)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + rows + "\n</urlset>\n")


def render_robots(base_url):
    return f"User-agent: *\nAllow: /\nSitemap: {base_url}/sitemap.xml\n"


# ---------------------------------------------------------------------------
# Manifest validation
# ---------------------------------------------------------------------------


def _validate_home(home):
    if not isinstance(home, dict):
        raise ValueError("site.json: home must be an object")
    for key in ("headline", "subheadline"):
        if not _is_text(home.get(key)):
            raise ValueError(f"site.json: home.{key} must be a non-empty string")
    for key in ("showcase_title", "showcase_lead", "practice_title", "practice_lead",
                "practice_alt", "projects_title"):
        if key in home and not _is_text(home[key]):
            raise ValueError(f"site.json: home.{key} must be a non-empty string")
    ctas = home.get("ctas")
    if not isinstance(ctas, list) or not ctas:
        raise ValueError("site.json: home.ctas must be a non-empty list")
    for cta in ctas:
        if not isinstance(cta, dict) or not _is_text(cta.get("label")) or not _is_text(cta.get("target")):
            raise ValueError("site.json: every home.ctas entry needs label and target")
    for key in ("featured",):
        if key in home:
            values = home[key]
            if not isinstance(values, list) or not all(isinstance(v, str) and v.strip() for v in values):
                raise ValueError(f"site.json: home.{key} must be a list of strings")
    for key in ("why",):
        if key in home:
            items = home[key]
            if not isinstance(items, list):
                raise ValueError(f"site.json: home.{key} must be a list")
            for item in items:
                if not isinstance(item, dict) or not _is_text(item.get("title")) or not _is_text(item.get("text")):
                    raise ValueError(f"site.json: every home.{key} entry needs title and text")
    for key in ("hero_image", "practice_image"):
        if key in home:
            if not _is_text(home[key]):
                raise ValueError(f"site.json: home.{key} must be a non-empty repo path")
            clean = normalize(home[key].strip())
            if clean.startswith("../") or clean.startswith("/"):
                raise ValueError(f"site.json: home.{key} escapes the repository: {home[key]}")
    compare = home.get("compare")
    if compare is not None:
        if not isinstance(compare, dict):
            raise ValueError("site.json: home.compare must be an object")
        for key in ("title", "lead"):
            if key in compare and not _is_text(compare[key]):
                raise ValueError(f"site.json: home.compare.{key} must be a non-empty string")
        strip = compare.get("strip")
        sheet = compare.get("sheet")
        if strip is None and sheet is None:
            raise ValueError("site.json: home.compare needs strip or sheet")
        if strip is not None:
            if not isinstance(strip, dict):
                raise ValueError("site.json: home.compare.strip must be an object")
            for key in ("title", "note"):
                if key in strip and not _is_text(strip[key]):
                    raise ValueError(f"site.json: home.compare.strip.{key} must be a non-empty string")
            frames = strip.get("frames")
            if not isinstance(frames, list) or not frames:
                raise ValueError("site.json: home.compare.strip.frames must be a non-empty list")
            for frame in frames:
                if not isinstance(frame, dict) or not _is_text(frame.get("image")) or not _is_text(frame.get("label")):
                    raise ValueError("site.json: every home.compare.strip frame needs image and label")
                if "step" in frame and not _is_text(frame["step"]):
                    raise ValueError("site.json: home.compare.strip frame step must be a non-empty string")
                clean = normalize(frame["image"].strip())
                if clean.startswith("../") or clean.startswith("/"):
                    raise ValueError(f"site.json: home.compare.strip image escapes the repository: {frame['image']}")
        if sheet is not None:
            if not isinstance(sheet, dict) or not _is_text(sheet.get("image")) or not _is_text(sheet.get("title")):
                raise ValueError("site.json: home.compare.sheet needs image and title")
            clean = normalize(sheet["image"].strip())
            if clean.startswith("../") or clean.startswith("/"):
                raise ValueError(f"site.json: home.compare.sheet image escapes the repository: {sheet['image']}")
            for key in ("note", "alt", "badge", "course"):
                if key in sheet and not _is_text(sheet[key]):
                    raise ValueError(f"site.json: home.compare.sheet.{key} must be a non-empty string")


def load_manifest(root):
    path = Path(root) / "site.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema") != 1:
        raise ValueError("site.json: schema must be 1")
    if not _is_text(data.get("title")):
        raise ValueError("site.json: title is required")
    docs = data.get("docs")
    if not isinstance(docs, list) or not docs:
        raise ValueError("site.json: docs must be a non-empty list")
    for entry in docs:
        if not isinstance(entry, dict) or not isinstance(entry.get("source"), str):
            raise ValueError("site.json: every docs entry needs a string source")
    if not isinstance(data.get("nav", []), list):
        raise ValueError("site.json: nav must be a list")
    if not isinstance(data.get("exclude", []), list):
        raise ValueError("site.json: exclude must be a list")
    if "releases_index" in data and not _is_text(data["releases_index"]):
        raise ValueError("site.json: releases_index must be a non-empty string")
    if "description" in data and not _is_text(data["description"]):
        raise ValueError("site.json: description must be a non-empty string")
    if "base_url" in data and (not isinstance(data["base_url"], str)
                               or not re.fullmatch(r"https?://[^\s/]+(?:/[^\s]*)?", data["base_url"].strip())):
        raise ValueError("site.json: base_url must start with http:// or https://")
    if "repository" in data and (not isinstance(data["repository"], str)
                                 or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", data["repository"])):
        raise ValueError("site.json: repository must look like owner/name")
    if "home" in data:
        _validate_home(data["home"])
    for key in ("paths", "projects", "practice", "presentation", "dev"):
        if key not in data:
            continue
        section = data[key]
        if not isinstance(section, dict):
            raise ValueError(f"site.json: {key} must be an object")
        if key in ("paths", "projects"):
            source = section.get("source")
            if not _is_text(source):
                raise ValueError(f"site.json: {key}.source must be a non-empty string")
            clean = normalize(source.strip())
            if clean.startswith("../") or clean.startswith("/"):
                raise ValueError(f"site.json: {key}.source escapes the repository: {source}")
        if "title" in section and not _is_text(section["title"]):
            raise ValueError(f"site.json: {key}.title must be a non-empty string")
        if "description" in section and not _is_text(section["description"]):
            raise ValueError(f"site.json: {key}.description must be a non-empty string")
        if key == "presentation":
            for field in ("image", "image_alt", "image_caption"):
                if field in section and not _is_text(section[field]):
                    raise ValueError(f"site.json: presentation.{field} must be a non-empty string")
            if "image" in section:
                clean = normalize(section["image"].strip())
                if clean.startswith("../") or clean.startswith("/"):
                    raise ValueError(f"site.json: presentation.image escapes the repository: {section['image']}")
                section["image"] = clean
    redirects = data.get("redirects", {})
    if not isinstance(redirects, dict):
        raise ValueError("site.json: redirects must be an object")
    for key, value in redirects.items():
        if not _is_text(key) or not _is_text(value):
            raise ValueError("site.json: redirects keys and targets must be non-empty strings")
        for raw in (key, value):
            clean = normalize(raw.strip())
            if clean.startswith("../") or clean.startswith("/"):
                raise ValueError(f"site.json: redirect path escapes output: {raw}")
            if clean.endswith("/"):
                raise ValueError(f"site.json: redirects use a page slug without trailing slash: {raw}")
    return data


# ---------------------------------------------------------------------------
# Build, receipt, check, write
# ---------------------------------------------------------------------------
def merge_mirror_entries(release_entries, artifact_entries):
    """Merge Release viewer entries with Pages artifact entries.

    For the same course the newer version wins, so registering a newer GitHub Release makes
    Pages pick it up automatically. For the same version the Pages artifact entry stays
    authoritative (it is what the Pages cache was seeded from).
    """
    merged = dict(release_entries or {})
    for cid, entry in (artifact_entries or {}).items():
        current = merged.get(cid)
        if current is None or (releases_index.version_key(entry["version"])
                               >= releases_index.version_key(current["version"])):
            merged[cid] = entry
    return merged


def build(root=ROOT, releases_dir=None, use_releases=True, release_assets=None):
    """Pure derivation: repository sources -> {output relative path: bytes}."""
    root = Path(root).resolve()
    manifest = load_manifest(root)
    if not use_releases:
        releases_dir = None
    elif releases_dir is None:
        candidate = root / "releases"
        releases_dir = candidate if candidate.is_dir() else None
    if releases_dir is not None and not Path(releases_dir).is_dir():
        raise ValueError(f"releases directory does not exist: {releases_dir}")
    if release_assets is not None and not Path(release_assets).is_dir():
        raise ValueError(f"release assets directory does not exist: {release_assets}")
    plan = Plan(root, manifest, releases_dir)

    categories, assignments, displays, metas = category_info(root)
    infos = {cid: course_info(root, cid, displays.get(cid), metas.get(cid)) for cid in plan.course_ids}
    plan.hidden = {cid for cid, info in infos.items() if info["hidden"]}
    _attach_course_projects(plan, infos)
    for source, out, entry in plan.docs:
        plan.titles[out] = plan.doc_title(source, out, entry)
    mirror_entries = merge_mirror_entries(
        play_mirror.mirror_entries(plan.online_index) if plan.online_index else {},
        course_artifacts.artifact_entries(plan.artifacts_index),
    )
    plan.mirror = play_mirror.inspect_entries(mirror_entries, release_assets) if mirror_entries else {}
    apply_mirror_budget(plan, infos)

    files, pages = {}, {}

    # 1) Docs pages (also registers referenced assets)
    for index, (source, out, entry) in enumerate(plan.docs):
        path = root / source
        if not path.is_file():
            raise ValueError(f"site.json: doc source not found: {source}")
        source_text = path.read_text(encoding="utf-8")
        md = Markdown(plan.resolver(source, out))
        body = md.render(source_text)
        title = plan.titles[out]
        description = None if out in (plan.home_out, "index.html") else _doc_description(plan, source, entry, title, source_text)
        group = _doc_group_title(plan, out)
        crumb = ""
        if group and plan.dev_out and out != plan.dev_out:
            group_span = ('' if group == "开发者" else
                          f'<span class="sep" aria-hidden="true">/</span><span>{escape(group)}</span>')
            crumb = (f'<nav class="doc-crumb" aria-label="面包屑">'
                     f'<a href="{escape(rel_url(out, plan.dev_out), quote=True)}">开发者文档</a>'
                     f'{group_span}<code class="doc-source">{escape(source)}</code></nav>')
        pager = "" if out == plan.home_out else doc_pager(plan, index, out)
        body = f'<div class="doc-page">{crumb}{body}{pager}</div>'
        pages[out] = render_shell(plan, out, title, body, source=source, description=description)

    # 2) Course pages + index (after docs so titles are known for nav)
    plan.titles[plan.course_index_out] = plan.page_titles["courses"]
    for cid in plan.course_ids:
        if infos[cid]["hidden"]:
            continue
        selection = resolve_selection(plan, root, cid, displays, metas)
        if selection is not None:
            infos[cid]["selection"] = selection
            infos[cid]["contrast"] = selection.get("contrast")
        judgment = library.load_judgment(root / "courses", cid)
        if judgment is not None:
            infos[cid]["judgment"] = judgment
        pages[plan.course_out[cid]] = render_course_page(plan, infos[cid], categories, assignments, infos)
    pages[plan.course_index_out] = render_courses_index(plan, infos, categories, assignments)

    # 3) Portal pages derived from site.json declarations
    if plan.home_out:
        pages[plan.home_out] = render_home(plan, infos, categories, assignments)
    if plan.projects_out:
        pages[plan.projects_out] = render_projects(plan, infos, categories, assignments)
    split_reports = {}
    if plan.practice_out:
        pages[plan.practice_out] = render_practice_index(plan, infos, categories, assignments)
        for cid, mirror in sorted(plan.mirror.items()):
            info = infos.get(cid)
            if info is None or info["hidden"] or cid not in plan.course_out:
                continue
            if mirror["state"] == "ready":
                split_done = False
                if plan.split_viewer:
                    try:
                        derived, source_ref = derive_split_practice(root, cid, mirror)
                    except Exception as error:  # best-effort: keep the published viewer functional
                        reason = f"{type(error).__name__}: {error}".replace(str(root) + "/", "")
                        split_reports[cid] = {"state": "fallback", "reason": reason[:300]}
                    else:
                        data_js = derived["data_js"].encode("utf-8")
                        pages[f"practice/{cid}/index.html"] = derived["page"]
                        files[f"practice/{cid}/lesson.data.js"] = data_js
                        for role, filename in (("css", "viewer.css"), ("js", "player.js")):
                            shared_path = f"_viewer/{derived['fingerprint']}/{filename}"
                            shared_data = derived[role].encode("utf-8")
                            existing = files.get(shared_path)
                            if existing is not None and existing != shared_data:
                                raise ValueError(f"conflicting shared viewer asset: {shared_path}")
                            files[shared_path] = shared_data
                        for role, item in mirror["roles"].items():
                            if role == "html" or item["status"] != "ok":
                                continue
                            files[f"practice/{cid}/{item['name']}"] = Path(item["path"]).read_bytes()
                        split_reports[cid] = {
                            "state": "split",
                            "fingerprint": derived["fingerprint"],
                            "source": source_ref,
                            "data_bytes": len(data_js),
                            "steps": len(derived["data"]["steps"]),
                        }
                        split_done = True
                if not split_done:
                    for role, item in mirror["roles"].items():
                        if item["status"] != "ok":
                            continue
                        files[f"practice/{cid}/{item['name']}"] = Path(item["path"]).read_bytes()
            else:
                pages[f"practice/{cid}/index.html"] = render_practice_degraded(plan, info, mirror)
        for cid in ordered_ready_courses(plan, infos):
            pages[f"learn/{cid}/index.html"] = render_learn_shell(plan, infos, cid)
    if plan.presentation_out:
        pages[plan.presentation_out] = render_presentation_preview(plan)
    if plan.dev_out:
        pages[plan.dev_out] = render_dev_index(plan)
    for from_out, to_out in sorted(plan.redirects.items()):
        pages[from_out] = render_redirect(plan, from_out, to_out)
    pages["404.html"] = render_404(plan)

    for out, html in pages.items():
        if out in plan.assets or out in files:
            raise ValueError(f"output path collision: {out}")
        files[out] = html.encode("utf-8")
    for repo_path in sorted(plan.assets):
        path = root / repo_path
        if not path.is_file():
            raise ValueError(f"linked asset is not a file: {repo_path}")
        if repo_path in files:
            raise ValueError(f"output path collision: {repo_path}")
        files[repo_path] = path.read_bytes()
    if plan.base_url:
        html_pages = sorted(rel for rel in files if rel.endswith(".html")
                            and rel != "404.html" and rel not in plan.redirects)
        files["sitemap.xml"] = render_sitemap(plan.base_url, html_pages).encode("utf-8")
        files["robots.txt"] = render_robots(plan.base_url).encode("utf-8")

    # 4) Content-addressed receipt (no timestamps, so builds are reproducible)
    inputs = {"site.json": sha256((root / "site.json").read_bytes()).hexdigest()}
    for source, _, _ in plan.docs:
        inputs[source] = sha256((root / source).read_bytes()).hexdigest()
    for path in plan.project_fragments:
        inputs[path] = sha256((root / path).read_bytes()).hexdigest()
    for source in (plan.paths_conf.get("source") if plan.paths_conf else None,
                   plan.projects_conf.get("source") if plan.projects_conf else None):
        if source:
            key = normalize(source)
            inputs[key] = sha256((root / key).read_bytes()).hexdigest()
    if (root / "courses" / library.CATALOG).is_file():
        inputs[f"courses/{library.CATALOG}"] = sha256((root / "courses" / library.CATALOG).read_bytes()).hexdigest()
    for entry in sorted((root / "courses").glob(f"*/{library.course_catalog.ENTRY}")):
        inputs[entry.relative_to(root).as_posix()] = sha256(entry.read_bytes()).hexdigest()
    for cid in plan.course_ids:
        if infos[cid]["hidden"]:
            continue
        course_file = f"courses/{cid}/{cid}.json"
        if (root / course_file).is_file():
            inputs[course_file] = sha256((root / course_file).read_bytes()).hexdigest()
        selection_file = f"courses/{cid}/{library.SELECTION_FILE}"
        if (root / selection_file).is_file():
            inputs[selection_file] = sha256((root / selection_file).read_bytes()).hexdigest()
        judgment_file = f"courses/{cid}/{library.JUDGMENT_FILE}"
        if (root / judgment_file).is_file():
            inputs[judgment_file] = sha256((root / judgment_file).read_bytes()).hexdigest()
    if plan.presentation_out:
        presentation_file = "engine/presentation.py"
        if (root / presentation_file).is_file():
            inputs[presentation_file] = sha256((root / presentation_file).read_bytes()).hexdigest()
        for theme_id in presentation.THEME_IDS:
            theme_file = f"engine/themes/{theme_id}.json"
            if (root / theme_file).is_file():
                inputs[theme_file] = sha256((root / theme_file).read_bytes()).hexdigest()
        if plan.presentation_conf.get("image"):
            image = plan.presentation_conf["image"]
            inputs[image] = sha256((root / image).read_bytes()).hexdigest()
    online_path = manifest.get("releases_index")
    if online_path and (root / normalize(online_path.strip())).is_file():
        key = normalize(online_path.strip())
        inputs[key] = sha256((root / key).read_bytes()).hexdigest()
    artifacts_path = manifest.get("artifacts_index")
    if artifacts_path and (root / normalize(artifacts_path.strip())).is_file():
        key = normalize(artifacts_path.strip())
        inputs[key] = sha256((root / key).read_bytes()).hexdigest()
    for rows in plan.releases.values():
        for _, _, folder in rows:
            receipt = folder / "build-inputs.json"
            if receipt.is_file():
                key = f"releases/{folder.name}/build-inputs.json"
                inputs[key] = sha256(receipt.read_bytes()).hexdigest()
    manifest_doc = {
        "schema": 1,
        "generator": "site_build.py",
        "inputs": dict(sorted(inputs.items())),
        "mirror": {cid: {"version": info["version"], "state": info["state"], "reason": info["reason"]}
                   for cid, info in sorted(plan.mirror.items())},
        **({"split": dict(sorted(split_reports.items()))} if plan.split_viewer else {}),
        "outputs": {path: sha256(data).hexdigest() for path, data in sorted(files.items())},
    }
    files[MANIFEST] = (json.dumps(manifest_doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    return files


def compare(out, files):
    """List differences between an existing output directory and a fresh build."""
    out = Path(out)
    if not out.is_dir():
        return [f"missing output directory: {out}"]
    actual = {}
    for path in sorted(out.rglob("*")):
        if path.is_file():
            actual[path.relative_to(out).as_posix()] = path
    problems = []
    for rel in sorted(set(actual) | set(files)):
        if rel not in actual:
            problems.append(f"missing: {rel}")
        elif rel not in files:
            problems.append(f"extra: {rel}")
        elif actual[rel].read_bytes() != files[rel]:
            problems.append(f"changed: {rel}")
    return problems


def write_site(out, files):
    out = Path(out)
    if out.exists():
        if not out.is_dir() or out.is_symlink():
            raise SystemExit(f"refusing to replace {out}: not a directory")
        if any(out.iterdir()) and not (out / MANIFEST).is_file():
            raise SystemExit(f"refusing to replace {out}: no {MANIFEST} marker from site_build.py")
    out.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=out.name + ".staging-", dir=out.parent))
    backup = out.parent / (out.name + ".old")
    try:
        for rel, data in files.items():
            target = staging / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        if backup.exists():
            shutil.rmtree(backup)
        if out.exists():
            out.replace(backup)
        staging.replace(out)
        shutil.rmtree(backup, ignore_errors=True)
    except BaseException:
        if backup.exists() and not out.exists():
            backup.replace(out)
        shutil.rmtree(staging, ignore_errors=True)
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", type=Path, default=ROOT, help="repository root (default: script directory)")
    parser.add_argument("--out", type=Path, help="output directory (default: <root>/<site.json output>)")
    parser.add_argument("--releases", type=Path, help="local releases directory (default: <root>/releases if present)")
    parser.add_argument("--no-releases", action="store_true", help="ignore local releases/ (public / CI build)")
    parser.add_argument("--release-assets", type=Path,
                        help="directory of downloaded Release assets (<tag>/<file>), verified before mirroring the viewer")
    parser.add_argument("--check", action="store_true", help="rebuild in memory and compare with the existing output")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    manifest = load_manifest(root)
    out = (args.out or root / manifest.get("output", OUTPUT)).resolve()
    try:
        files = build(root, releases_dir=args.releases, use_releases=not args.no_releases,
                      release_assets=args.release_assets)
    except ValueError as exc:
        parser.error(str(exc))
    if args.check:
        problems = compare(out, files)
        if problems:
            print("site is out of date:")
            for line in problems:
                print(" ", line)
            return 1
        print(f"site is up to date ({len(files)} files)")
        return 0
    write_site(out, files)
    pages = sum(1 for rel in files if rel.endswith(".html"))
    print(f"{out}: {pages} pages, {len(files)} files")
    return 0

if __name__ == "__main__":
    sys.exit(main())
