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
from html import escape, unescape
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
import course_attribution  # noqa: E402
from attribution_display import render_attribution_summary, render_attribution_details, attribution_summary_text  # noqa: E402
import course_library as library  # noqa: E402  (lives beside this script)
import mirror_budget  # noqa: E402
import releases_index  # noqa: E402  (validates releases.index.json)
import presentation  # noqa: E402  (pure-stdlib Presentation System registry)
from site_styles import FAVICON_FILE, FAVICON_SVG, SITE_CSS, STYLE, ORIGINAL_MEDIA_CSS  # noqa: E402  (static stylesheet resource)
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
    title_frame_repo_cover,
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
ORIGINAL_MEDIA_SHA256 = sha256(ORIGINAL_MEDIA_CSS.encode("utf-8")).hexdigest()
ORIGINAL_MEDIA_FILE = f"_viewer/{ORIGINAL_MEDIA_SHA256[:12]}/original-media.css"


def derive_original_media_page(html, out, split=False):
    """Online-only stylesheet link; no reconstruction, script or media mutation.

    Generated split shells hydrate their video later. A monolithic fallback
    must instead expose the ordinary BAMS player video before any derivation.
    Unknown historical documents are left byte-identical.
    """
    start = html.find("<header>")
    if start < 0:
        return None
    if not split:
        # Only the static chrome, not strings inside the monolith's JS template.
        end = html.find("<script", start)
        chrome = html[start:end] if end >= 0 else html[start:]
        if not re.search(r'<video\b[^>]*\sid\s*=\s*["\']v["\']', chrome, flags=re.I):
            return None
    href = escape(rel_url(out, ORIGINAL_MEDIA_FILE), quote=True)
    link = f'<link rel="stylesheet" href="{href}" id="original-media-fit">'
    # Normal HTML gets the link at the end of its head. The compact
    # historical viewer omits head tags; put it before its first static header,
    # after its embedded styles and before its script templates.
    end_head = html.find("</head>", 0, start)
    insertion = end_head if end_head >= 0 else start
    return html[:insertion] + link + html[insertion:]

# Markdown parsing remains a pure renderer; re-export the established helpers.
from site_markdown import (  # noqa: E402
    AUTOLINK, CJK, EMPHASIS, FENCE, HEADING, HR, IMAGE, INLINE_CODE, LINK,
    LIST_ITEM, Markdown, QUOTE, STRIKE, STRONG, TABLE_DELIMITER,
    first_heading, join_lines, markdown_lead, plain, slug, split_table_row,
)

# ---------------------------------------------------------------------------
# Layout, links and assets
# ---------------------------------------------------------------------------


from site_presentation import (  # noqa: E402  (theme preview compatibility exports)
    PRESENTATION_CSS,
    PRESENTATION_CSS_FILE,
    presentation_css,
    _load_presentation_themes,
    _pres_rate_id,
    _pres_rate_suffix,
    _pres_toggle_id,
    _presentation_preference_css,
    _presentation_theme_rule,
    render_presentation_preview,
)
import play_mirror  # noqa: E402  (lives beside this script; verifies Release viewer assets)
import course_artifacts  # noqa: E402  (Pages-consumed course artifacts, independent from Releases)
import split_viewer  # noqa: E402  (historical course source lookup for split viewer data)
import site_course_actions  # noqa: E402
import site_arachne  # noqa: E402
import site_source_lessons  # noqa: E402
import arachne_release_index  # noqa: E402
import arachne_full_player  # noqa: E402
import arachne_scene_presentation  # noqa: E402
import viewer_split  # noqa: E402  (latest player shell over versioned published lesson data)
import viewer_shell  # noqa: E402  (lesson data serialization for the progressive base payload)
import lesson_chunks  # noqa: E402  (R7-A progressive geometry chunk plan + reconstruction check)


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
    """Read the typed artifact projection from the configured release registry.

    A broken file raises ValueError so CI fails loudly instead of silently dropping course assets.
    """
    if not rel:
        return None
    clean = normalize(rel.strip())
    if clean.startswith("../") or clean.startswith("/"):
        raise ValueError(f"site.json: artifacts_index escapes the repository: {rel}")
    canonical = root / releases_index.INDEX
    if canonical.is_file() and "artifacts" in releases_index.load_index(canonical) and clean != releases_index.INDEX:
        raise ValueError("site.json: secondary live artifact index is forbidden")
    path = root / clean
    if not path.is_file():
        return None
    if clean == releases_index.INDEX:
        return course_artifacts.load_public_manifest(root)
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

    def __init__(self, root, manifest, releases_dir, extra_courses=()):
        self.root = Path(root)
        self.manifest = manifest
        self.extra_courses = tuple(extra_courses or ())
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
        self.gallery_conf = manifest.get("gallery")
        self.gallery_works = site_arachne.read_gallery(self.root, self.gallery_conf)
        self.paths_out = None  # learning paths are embedded in the course library, not a standalone page
        self.projects_out = "projects/index.html" if self.projects_conf else None
        self.practice_out = "practice/index.html" if self.practice_conf else None
        self.presentation_out = "presentation/index.html" if self.presentation_conf else None
        self.dev_out = "dev/index.html" if self.dev_conf else None
        self.gallery_out = "arachne/index.html" if self.gallery_conf else None

        courses_conf = manifest.get("courses") or {}
        self.course_slug = normalize(courses_conf.get("slug") or "courses")
        self.course_index_out = f"{self.course_slug}/index.html"
        courses_dir = self.root / "courses"
        self.course_ids = []
        if courses_dir.is_dir():
            self.course_ids = [path.stem for path in library.course_catalog.source_paths(courses_dir, extra=self.extra_courses)]
        self.course_out = {cid: f"{self.course_slug}/{cid}/index.html" for cid in self.course_ids}
        self.releases = library.release_folders(Path(releases_dir)) if releases_dir else {}
        for cid in self.releases:
            if cid not in self.course_out:
                self.course_ids.append(cid)
                self.course_out[cid] = f"{self.course_slug}/{cid}/index.html"
        self.course_ids.sort()
        credit_ids=course_attribution.ids_for_root(self.root) | set(self.course_ids) | {w["id"] for w in self.gallery_works}
        self.attributions=course_attribution.load(self.root,credit_ids)
        known_outputs = (set(self.doc_pages.values()) | set(self.course_out.values()) | {self.course_index_out}
                         | {site_arachne.detail_output(w["id"]) for w in self.gallery_works}
                         | {out for out in (self.home_out, self.paths_out, self.projects_out, self.practice_out,
                                            self.presentation_out, self.dev_out, self.gallery_out) if out})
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
        self.source_entries, self.film_artifact_entries = site_source_lessons.classify(
            self.root, self.artifacts_index, set(self.course_out) | {w["id"] for w in self.gallery_works})
        if self.source_entries and normalize(manifest.get("artifacts_index", "").strip()) != releases_index.INDEX:
            raise ValueError("源码研习只能通过统一 releases.index.json 登记")
        if self.artifacts_index:
            for item in self.artifacts_index["artifacts"]:
                if item.get("kind") != course_artifacts.SOURCE_VIEWER_KIND and item["course"] not in self.course_out:
                    raise ValueError(
                        f"releases.index.json artifacts: artifact {item['course']} {item['version']} names unknown course {item['course']!r}")
        self.source_lessons = {}  # verified source packages, independent of DSL practice
        self.mirror = {}          # course id -> play_mirror.inspect_entries() info
        self.hidden = set()       # catalog entries hidden from the learner-facing index
        self.assets = {}          # repo path -> True (copied to the same relative path)

        self.page_titles = {
            "index": "首页",
            "courses": courses_conf.get("title") or "全部课程",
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
        if self.gallery_conf:
            self.page_titles["gallery"] = self.gallery_conf.get("title") or "Arachne 作品"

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
            path_part, query_sep, query = path_part.partition("?")
            suffix = (("?" + query) if query_sep else "") + (("#" + anchor) if sep else "")
            path_part = unquote(path_part)
            if not path_part:
                return raw
            want_dir = path_part.endswith("/")
            repo_path = normalize(posixpath.join(base, path_part)) if base else normalize(path_part)
            if repo_path == "." or repo_path.startswith(".."):
                return raw
            if self.excluded(repo_path.rstrip("/")):
                return None
            # Learner-facing knowledge center links to course data sources should open the
            # rendered pages, not raw JSON files; engineering docs keep source links as-is.
            if source == "docs/LEARN.md":
                learner_target = None
                if repo_path == self.course_slug + "/paths.json":
                    learner_target = self.course_index_out
                elif repo_path == self.course_slug + "/projects.json" and self.projects_out:
                    learner_target = self.projects_out
                else:
                    m = re.fullmatch(rf"{re.escape(self.course_slug)}/([a-z0-9][a-z0-9-]*)/\1\.json", repo_path)
                    if m and m.group(1) in self.course_out:
                        learner_target = self.course_out[m.group(1)]
                if learner_target:
                    return rel_url(out, learner_target) + suffix
            target_out = self.out_for(repo_path, want_dir)
            if target_out is None:
                # Source exercises live in Git and are not copied into the static site.
                repository = self.manifest.get("repository")
                if repository and repo_path in {"scripts/course_sources", "scripts/course_sources/README.md"}:
                    kind = "tree" if want_dir else "blob"
                    return f"https://github.com/{repository}/{kind}/master/{repo_path}" + suffix
                return raw
            url = rel_url(out, target_out)
            return url + suffix

        return resolve

    def nav_target(self, item):
        if item == "index" and self.home_out:
            return self.home_out, self.page_titles["index"]
        if item == self.course_slug or item == f"{self.course_slug}.index" or item == "courses":
            return self.course_index_out, self.page_titles["courses"]
        for key in ("paths", "projects", "practice", "presentation", "dev", "gallery"):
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
    info = {"id": cid, "title": cid, "subtitle": "", "summary": "", "closing": "", "number": "",
            "chapters": [], "steps": 0, "load": 0, "broken": False,
            "status": meta.get("status", "formal"), "rank": meta.get("rank", 0),
            "hidden": bool(meta.get("hidden", False)), "superseded_by": meta.get("superseded_by", ""),
            "archived": bool(meta.get("archived", False))}
    # listed = takes a catalog card and appears in counts; archived comparison versions
    # keep their page so old links survive, but never compete with the surviving version.
    info["listed"] = not info["hidden"] and not info["archived"]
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
    if meta.get("subtitle"):
        info["subtitle"] = meta["subtitle"]
        # Old title-frame pixels are immutable evidence, not the new HTML heading.
        info["display_title_changed"] = bool(display and display != title)
    if isinstance(data.get("summary"), str):
        info["summary"] = data["summary"]
    if isinstance(data.get("closing"), str):
        info["closing"] = data["closing"]
    if meta.get("closing"):
        info["closing"] = meta["closing"]
    number = data.get("number")
    if isinstance(number, (str, int)) and not isinstance(number, bool):
        info["number"] = str(number).strip()
    chapters = data.get("chapters")
    if data.get("kind") == "procedural":
        source = data.get("source") or {}
        film = data.get("film") or {}
        info["kind"] = "procedural"
        info["engine"] = procedural_engine(root, source.get("script"),
                                            course_file=path, source_entry=source.get("entry"))
        info["steps"] = source.get("steps", 0) if type(source.get("steps")) is int else 0
        info["shots"] = film.get("shots", 0) if type(film.get("shots")) is int else 0
        info["load"] = 0  # not comparable with DSL command difficulty
        info["chapters"] = [{"title": ch.get("title", ""), "steps": []}
                            for ch in chapters or [] if isinstance(ch, dict)]
        return info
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


def procedural_engine(root, script, *, course_file=None, source_entry=None):
    """Classify native archive courses by bound evidence, not marker words.

    For existing non-archive scripts preserve the old lightweight engine hint.
    A literal archived_recipe is a different source form: it does not import
    native_studio, and a comment claiming Arachne cannot establish provenance.
    """
    if source_entry == "archived_recipe":
        if course_file is None:
            return None
        try:
            from procedural_contract import load_bound
            from teaching_facts import archive_replay_context
            bound = load_bound(course_file, source_only=True)
            if bound["course"]["source"]["script"] != script:
                return None
            return "arachne" if archive_replay_context(course_file, bound) else None
        except (OSError, ValueError, TypeError, KeyError, IndexError, SyntaxError):
            return None
    if not isinstance(script, str) or not script:
        return None
    try:
        text = (root / script).read_text(encoding="utf-8", errors="replace")[:4000]
    except OSError:
        return None
    if "native_studio" in text or "arachne" in text.lower():
        return "arachne"
    if "blender" in text.lower():
        return "blender"
    return None


def category_info(root, extra=()):
    courses_dir = root / "courses"
    categories, assignments, displays, metas = library.load_catalog(courses_dir, extra=extra)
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
        if mirror.get("state") == "ready" and (infos.get(cid) or {}).get("listed", True)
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
        if not info["listed"]:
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
              "操作量 = 步数 + 数值输入字符数，作为工程指标列在卡片次要信息里。"
              "代码建模、原生场景和源码研习不参与人工练习难度分档。")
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
    scene_section = site_arachne.scene_group(plan, out) if plan.gallery_works else ""
    if scene_section:
        nav.append(f'<li><a href="#{site_arachne.SCENE_GROUP_ID}">'
                   f'{site_arachne.SCENE_GROUP_TITLE} · {len(plan.gallery_works)}</a></li>')
        sections.append(scene_section)
    source_section = site_source_lessons.render_group(plan.source_lessons, out)
    if source_section:
        nav.append(f'<li><a href="#{site_source_lessons.GROUP_ID}">'
                   f'{site_source_lessons.GROUP_TITLE} · {len(plan.source_lessons)}</a></li>')
        sections.append(source_section)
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
        '<input type="radio" name="course-level" id="level-unrated"><label for="level-unrated">未分级</label>'
        '</div></div>')
    summary = [f'<b>{total}</b> 门课程', f'<b>{shown_categories}</b> 个题材']
    if scene_section:
        summary.append(f'<b>{len(plan.gallery_works)}</b> 件原生场景')
    if source_section:
        summary.append(f'<b>{len(plan.source_lessons)}</b> 门源码研习')
    if ready_count:
        summary.append(f'<b>{ready_count}</b> 门有跟练页')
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
        if info is None or not info["listed"]:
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
    nav_rows = []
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
        nav_rows.append(
            f'<li><a href="#project-{escape(pid, quote=True)}">{escape(row["title"])}</a>'
            + (f' {level}' if level else "") + '</li>')
        blocks.append(
            f'<article class="task" id="project-{escape(pid, quote=True)}">'
            f'<div class="task-head"><h2>{escape(row["title"])}</h2>{level}</div>'
            f'<p class="task-goal">{escape(row["goal"])}</p>'
            f'<div class="task-cols"><div><h3>技术要求</h3><ul>{req_items}</ul></div>'
            f'<div class="task-check"><h3>检查清单</h3><ul>{check_items}</ul></div></div>'
            f'<p class="small task-foot">先修：<a href="{escape(href, quote=True)}">《{escape(info["title"])}》→</a>'
            f' · 起始素材：{escape(row["start"])}</p></article>')
    task_nav = (f'<nav class="task-index" aria-label="实践任务目录"><span class="small">任务目录</span>'
                f'<ol>{"".join(nav_rows)}</ol></nav>') if len(blocks) > 1 else ""
    body = (f'<h1>{escape(title)}</h1>'
            '<p class="lede">把课程里的方法迁移到变体任务：先完成对应课程，再按目标、技术要求与检查清单独立做一遍。</p>'
            + task_nav + "".join(blocks))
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
        notice = site_course_actions.source_notice(mirror)
        summary = notice or info["subtitle"] or info["summary"] or ""
        version_text = site_course_actions.published_version_text(mirror)
        ready.append(
            f'<article class="play-card">{cover_html(plan, out, cid, info["title"], category, player_href)}'
            f'<div class="play-body"><span class="badge ok">跟练页 · 资产 SHA-256 校验通过</span>'
            f'<h3><a href="{escape(player_href, quote=True)}">{escape(info["title"])}</a></h3>'
            f'<p>{escape(summary)}</p>'
            f'{render_attribution_summary(plan.attributions.get(cid))}'
            f'<p class="small">版本 {escape(version_text)} · '
            f'{escape(category)}</p>'
            f'<p class="links"><a href="{escape(player_href, quote=True)}">进入跟练页 →</a>'
            f'<a href="{escape(course_href, quote=True)}">课程详情</a>{link_html}</p></div></article>')

    parts = [f'<h1>{escape(title)}</h1>',
             '<p class="lede">这里只列出已通过资产校验、可以立即打开的跟练页；打开后可在播放器上方切换已发布课程。</p>']
    course_index_href = escape(rel_url(out, plan.course_index_out), quote=True)
    if ready:
        parts.append(f'<h2>已就绪的跟练页 <small>{len(ready)} 门</small></h2><div class="play-list">{"".join(ready)}</div>')
        parts.append(f'<p class="small">尚未上线的课程只在<a href="{course_index_href}">全部课程</a>'
                     '与对应课程详情中说明学习方式，这里不重复维护未发布课程目录。</p>')
    else:
        parts.append('<h2>已就绪的跟练页</h2><p class="small">还没有完成资产校验的跟练页；'
                     f'尚未上线的课程在<a href="{course_index_href}">全部课程</a>与对应课程详情中说明学习方式，'
                     '这里不重复维护未发布课程目录。</p>')
    body = "\n".join(parts)
    return render_shell(plan, out, title, body, source=plan.manifest.get("releases_index"),
                        main_class="wide", description=conf.get("description"))


def render_learn_shell(plan, infos, cid):
    """Learner-facing player shell: verified viewer in an iframe plus cross-course navigation.

    Only ready courses are listed; the embedded viewer may be a presentation-only
    Pages derivative of verified Release assets.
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
    version_text = site_course_actions.published_version_text(mirror)
    notice = site_course_actions.source_notice(mirror)
    player_notice = "兼容回退：沿用已发布播放器。" if mirror.get("player_state") == "fallback" else ""
    note_html = f'<p class="small">{escape(notice + player_notice)}</p>' if notice or player_notice else ""
    bar = (
        f'<nav class="learn-bar" aria-label="跟练页课程切换">'
        f'<a class="btn small" href="{escape(course_href, quote=True)}">← 课程详情</a>'
        f'<a class="btn small" href="{escape(player_src, quote=True)}">独立播放器</a>'
        f'<div class="learn-current"><span class="small">当前学习</span><strong>{escape(title)}</strong>'
        f'<span class="small">{escape(version_text)} · {escape(attribution_summary_text(plan.attributions.get(cid)))}</span></div>'
        f'<div class="learn-prevnext">{"".join(prevnext)}</div>'
        f'<details class="learn-picker"><summary>切换课程 <small>{len(ready)} 门在线可用</small></summary>'
        f'<ul class="learn-picker-list">{"".join(options)}</ul></details></nav>')
    body = (
        f'<h1 class="learn-title">跟练页 · {escape(title)}</h1>'
        f'{bar}{note_html}'
        f'<iframe class="learn-frame" src="{escape(player_src, quote=True)}" '
        f'title="《{escape(title, quote=True)}》跟练页" loading="eager" allow="autoplay; fullscreen" '
        f'allowfullscreen></iframe>'
        '<p class="small learn-hint">播放器内可查看真实几何变化、线框与时间线；这里只列出已通过资产校验的已发布课程。'
        f'离线包与工程文件在 <a href="{escape(course_href, quote=True)}#releases">课程详情 · 课程文件</a> 中。</p>')
    return render_shell(plan, out, f"跟练页：{title}", body, source=None,
                        description=f"{title} 跟练页：{version_text}；播放器上方可切换已发布课程。",
                        main_class="wide learn-page", bare=True)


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
        cid, mirror.get("version"), None, root=root, entry=mirror["entry"])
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
        explain = "为保证 GitHub Pages 容量可控，跟练页镜像只保留镜像预算内的精选课程；离线包与成片仍可通过 GitHub Release 下载。"
        badge = "仅 Release · 未镜像"
        tone = "warn"
    elif state == "video_missing":
        title = f"{info['title']} · 视频不可用"
        lead = "演示视频不可用，当前不提供跟练页。"
        explain = ("跟练页的 lesson.mp4 不只是装饰，它参与时间线与三维模型的同步；缺少视频时不会把页面当成完整体验展示。")
        badge = "视频缺失 · 已降级"
        tone = "warn"
    else:
        title = f"{info['title']} · 跟练页未就绪"
        lead = "跟练页镜像尚未就绪或下载失败。"
        explain = "镜像构建未能取得并通过校验的跟练页资产；这不会影响离线发布包的下载。"
        badge = "镜像未就绪 · 已降级"
        tone = "bad"
    all_links = _release_files_links(entry)
    primary = [(label, url) for label, url in all_links if label in ("离线 ZIP", "观看成片")]
    if not primary and all_links:
        primary = all_links[:2]
    if primary:
        links = " ".join(f'<a href="{escape(url, quote=True)}">{escape(label)}</a>' for label, url in primary)
        course_files = rel_url(out, plan.course_out[cid]) + "#releases"
        download = (f'<p>版本 {escape(mirror["version"])} 常用下载：{links}；'
                    f'其余文件与校验清单见 <a href="{escape(course_files, quote=True)}">课程详情「课程文件与发布包」</a>。</p>')
    else:
        download = ('<p>该版本尚未归档为离线下载包；在线镜像恢复前，可在课程页查看章节说明或稍后重试。</p>')
    retry = ("可以下载离线包在本地打开跟练；如需恢复跟练页，请由维护者调整 site.json 的 "
             "practice.mirror_budget_mb 或移除其他课程后重新部署。") if excluded else (
            "可以先用离线包在本地打开跟练；下一次 Pages 构建会重新拉取已登记的课程资产并校验 SHA-256。"
            "若持续失败，请对照 releases.index.json 里记录的 SHA-256 检查课程产物是否完整。")
    body = (f'<p class="small"><a href="{escape(rel_url(out, "index.html"), quote=True)}">首页</a> / '
            f'<a href="{escape(rel_url(out, plan.practice_out), quote=True)}">跟练中心</a> / {escape(info["title"])}</p>'
            f'<h1>{escape(title)}</h1>'
            f'<p><span class="badge {tone}">{escape(badge)}</span></p>'
            f'<div class="notice"><strong>{escape(lead)}</strong><p>{escape(mirror["reason"] or "")}</p>'
            f'<p>{escape(explain)}</p></div>'
            f'{download}'
            f'<p class="small">{escape(retry)}</p>'
            f'<p><a href="{escape(rel_url(out, plan.course_out[cid]), quote=True)}">← 返回课程详情</a></p>')
    return render_shell(plan, out, title, body, main_class="wide", bare=True,
                        description=f"{title}：{lead} {mirror['reason'] or ''}".strip())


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
    root_rel = "../" * out.count("/")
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
<link rel="stylesheet" href="{root_rel}{SITE_CSS}">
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
            f'<li><a href="{escape(courses, quote=True)}">浏览全部课程</a></li>{practice}'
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
    for key in ("paths", "projects", "practice", "presentation", "dev", "gallery"):
        if key not in data:
            continue
        section = data[key]
        if not isinstance(section, dict):
            raise ValueError(f"site.json: {key} must be an object")
        if key in ("paths", "projects", "gallery"):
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
    """A version has one authority. Historical newer versions may still win."""
    merged = dict(release_entries or {})
    for cid, entry in (artifact_entries or {}).items():
        current = merged.get(cid)
        if current is None:
            merged[cid] = entry
            continue
        a, b = releases_index.version_key(entry["version"]), releases_index.version_key(current["version"])
        if a == b:
            if (entry.get("assets") != current.get("assets") or entry.get("viewer") != current.get("viewer")):
                raise ValueError(f"{cid} {entry['version']}: conflicting live publication sources")
            continue  # exact historical alias: prefer the Release authority
        if a > b:
            merged[cid] = entry
    return merged


LEARN_TAB_LIMIT = 8


BASIC_LAB_IDS = ("extrude", "loopcut", "inset", "bevel", "proportional")
BASIC_LAB_ASSETS = (
    "docs/media/basic-ops/lab.html",
    "docs/media/basic-ops/lab.css",
    "docs/media/basic-ops/lab.js",
    "docs/media/basic-ops/lab-data.js",
) + tuple(
    f"docs/media/basic-ops/{demo}-{side}.webp"
    for demo in BASIC_LAB_IDS for side in ("before", "after")
)
BASIC_LAB_HTML = (
    '<div class="basic-lab">'
    '<iframe class="basic-lab-frame" src="../docs/media/basic-ops/lab.html" '
    'title="五个基础按键交互练习台" loading="lazy"></iframe>'
    '<p class="small basic-lab-fallback">练习台无法操作时，可以'
    '<a href="../docs/media/basic-ops/lab.html">在新页面打开基础按键练习台</a>。</p>'
    '</div>'
)


def render_doc_toc(body):
    """Collapsible on-page TOC derived from h2/h3 headings in a rendered doc."""
    matches = list(re.finditer(r'<h([23]) id="([^"]+)">(.*?)</h\1>', body, flags=re.S))
    if len(matches) < 4:
        return ""
    items = []
    for match in matches:
        level, anchor, label = match.groups()
        text = unescape(re.sub(r"<[^>]+>", "", label)).strip()
        items.append(f'<li class="toc-h{level}"><a href="#{escape(anchor, quote=True)}">{escape(text)}</a></li>')
    return (f'<details class="doc-toc"><summary>本页目录 <small>{len(items)} 节</small></summary>'
            f'<nav aria-label="本页目录"><ul class="doc-toc-list">{"".join(items)}</ul></nav></details>')


def render_learn_tabs(body):
    """Split the learner knowledge-center body into CSS-only tabs (one per h2).

    Generated pages stay script-free, so tabs are radio inputs + labels paired
    with sibling selectors in site.css. The heading id moves onto the panel so
    existing ``#怎么...`` anchors still land on the right section.
    """
    matches = list(re.finditer(r"<h2[^>]*>(.*?)</h2>", body, flags=re.S))
    if not (2 <= len(matches) <= LEARN_TAB_LIMIT):
        return body
    intro = body[:matches[0].start()]
    inputs, labels, panels = [], [], []
    for index, match in enumerate(matches, 1):
        title = re.sub(r"<[^>]+>", "", match.group(1)).strip()
        end = matches[index].start() if index < len(matches) else len(body)
        content = body[match.end():end]
        id_match = re.search(r'id="([^"]+)"', match.group(0))
        anchor = id_match.group(1) if id_match else f"learn-tab-section-{index}"
        checked = " checked" if index == 1 else ""
        inputs.append(f'<input type="radio" name="learn-tab" id="learn-tab-{index}"{checked} aria-label="{escape(title, quote=True)}">')
        labels.append(f'<label for="learn-tab-{index}">{escape(title)}</label>')
        panels.append(f'<section class="learn-tab-panel" id="{escape(anchor, quote=True)}" aria-label="{escape(title, quote=True)}">{content}</section>')
    return (f'{intro}<div class="learn-tabs">{"".join(inputs)}'
            f'<div class="learn-tabs-nav">{"".join(labels)}</div>{"".join(panels)}</div>')


def build(root=ROOT, releases_dir=None, use_releases=True, release_assets=None, extra_courses=(),
          require_declared_assets=False):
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
    plan = Plan(root, manifest, releases_dir, extra_courses=extra_courses)
    for rel in BASIC_LAB_ASSETS:
        if (root / rel).is_file():
            plan.assets[rel] = True

    categories, assignments, displays, metas = category_info(root, extra=extra_courses)
    infos = {cid: course_info(root, cid, displays.get(cid), metas.get(cid)) for cid in plan.course_ids}
    plan.hidden = {cid for cid, info in infos.items() if info["hidden"]}
    _attach_course_projects(plan, infos)
    for source, out, entry in plan.docs:
        plan.titles[out] = plan.doc_title(source, out, entry)
    mirror_entries = merge_mirror_entries(
        play_mirror.mirror_entries(plan.online_index) if plan.online_index else {},
        plan.film_artifact_entries,
    )
    plan.mirror = play_mirror.inspect_entries(mirror_entries, release_assets) if mirror_entries else {}
    plan.source_lessons, source_package_files = site_source_lessons.stage(
        root, plan.source_entries, release_assets, strict=require_declared_assets)
    # Procedural recordings never enter the DSL practice/learn mirror. A release
    # video may serve as the exact bound media instead; explicit local extra
    # courses may use their local build, but CI (--no-releases) cannot.
    procedural_media, procedural_geometry, procedural_posters, procedural_intros = {}, {}, {}, {}
    procedural_geometry_aliases = set()
    procedural_releases = {}
    procedural_archives = {}
    plan.procedural_covers = {}
    plan.concept_covers = {}
    for cid, info in infos.items():
        if info.get("kind") != "procedural":
            continue
        recorded = plan.mirror.pop(cid, None) or {}
        roles = recorded.get("roles") or {}
        bound_source = ((recorded.get("entry") or {}).get("inputs") or {}).get("course_sha256")
        if bound_source:
            source = root / "courses" / cid / f"{cid}.json"
            if sha256(source.read_bytes()).hexdigest() != bound_source:
                if require_declared_assets:
                    raise ValueError(f"{cid}: 课程源与唯一发布版本不一致")
                continue
        entry = recorded.get("entry") or {}
        if course_artifacts.native_teaching_archive(entry):
            archive = (Path(release_assets) / entry["tag"] / "final.arcd"
                       if release_assets is not None else None)
            if archive is not None and play_mirror.verify_file(archive, entry["assets"]["final.arcd"]) == "ok":
                procedural_archives[cid] = (archive, entry)
            elif require_declared_assets:
                raise ValueError(f"{cid}: 发布存档教学证据缺失或 SHA 不匹配")
        if recorded.get("release_url"):
            procedural_releases[cid] = recorded["release_url"]
        video = roles.get("video", {})
        if video.get("status") == "ok":
            procedural_media[cid] = Path(video["path"])
        poster = roles.get("poster", {})
        if poster.get("status") == "ok":
            procedural_posters[cid] = {**poster, "cover_provenance": (recorded.get("entry") or {}).get("cover_provenance")}
        # An optional panel-free cut of the same frames; the bound film is still
        # lesson.mp4 and remains the evidence.
        geometry = roles.get("geometry", {})
        if geometry.get("status") == "ok":
            procedural_geometry[cid] = Path(geometry["path"])
            viewer = (recorded.get("entry") or {}).get("viewer") or {}
            if viewer.get("geometry") is not None and viewer["geometry"] == viewer.get("video"):
                procedural_geometry_aliases.add(cid)
        elif "geometry" in ((recorded.get("entry") or {}).get("viewer") or {}):
            # Declared but absent: a local build can still render the page on the
            # bound film, but CI asks for the cut the page is supposed to open on
            # and must not ship a quietly downgraded page.
            if require_declared_assets:
                raise ValueError(f"{cid}: 清单声明了几何版成片，但没有取到通过校验的字节")
            print(f"[site] {cid}: 几何版成片未取到，本次退回完整版", file=sys.stderr)
        elif use_releases and cid in extra_courses:
            local = root / "build" / cid / "output" / cid / "lesson.mp4"
            if local.is_file():
                procedural_media[cid] = local
        # An intro is a separately verified presentation of the SAME geometry
        # teaching track, not an extra event or a replacement for source evidence.
        entry = recorded.get("entry") or {}
        intro = roles.get("intro", {})
        if (intro.get("status") == "ok" and geometry.get("status") == "ok"
                and geometry.get("sha256") == entry.get("intro_source_sha256")):
            procedural_intros[cid] = {**intro, "lead": entry["intro_frames"],
                                      "source_sha256": entry["intro_source_sha256"]}
        elif "intro" in (entry.get("viewer") or {}):
            if require_declared_assets:
                raise ValueError(f"{cid}: 声明的片头教学版或同源几何成片校验失败")
            print(f"[site] {cid}: 片头版未取到，本次退回原教学时间轴", file=sys.stderr)
    # The Release registry preserves history even for unlisted comparison courses.
    # Only listed courses get Pages practice routes; prune the verified mirror
    # projection before *any* presentation consumes it (counts, posters, notices,
    # player navigation and the site receipt). Historical downloads stay in plan.online.
    plan.mirror = {
        cid: mirror for cid, mirror in plan.mirror.items()
        if cid in plan.course_out and cid in infos and infos[cid]["listed"]
    }
    # Keep bookmarked practice URLs of published comparison courses reachable,
    # but redirect to the history page, never synthesize a retired viewer.
    # The existing registry + catalog are the only inputs (no duplicate list).
    for cid, info in infos.items():
        if (not info["archived"] or info["hidden"] or info.get("kind") == "procedural"
                or not plan.online.get(cid)):
            continue
        target = plan.course_out[cid]
        plan.titles[target] = info["title"]
        for prefix in ("learn", "practice"):
            retired = f"{prefix}/{cid}/index.html"
            if plan.redirects.setdefault(retired, target) != target:
                raise ValueError(f"conflicting archived course redirect: {retired}")
    apply_mirror_budget(plan, infos)
    for cid, mirror in plan.mirror.items():
        if mirror["state"] == "ready":
            expected = split_viewer.selected_course_sha(cid, mirror["version"], root=root,
                                                        entry=mirror["entry"])
            source = root / "courses" / cid / f"{cid}.json"
            current = sha256(source.read_bytes()).hexdigest() if source.is_file() else None
            mirror["source_state"] = ("unknown" if not expected or not current
                                      else "current" if expected == current else "stale")

    files, pages = dict(source_package_files), {}

    # 1) Docs pages (also registers referenced assets)
    for index, (source, out, entry) in enumerate(plan.docs):
        path = root / source
        if not path.is_file():
            raise ValueError(f"site.json: doc source not found: {source}")
        source_text = path.read_text(encoding="utf-8")
        md = Markdown(plan.resolver(source, out))
        body = md.render(source_text)
        if source == "docs/LEARN.md":
            if "<p>BASIC_KEYS_LAB</p>" in body:
                missing = [rel for rel in BASIC_LAB_ASSETS if not (root / rel).is_file()]
                if missing:
                    raise ValueError(f"basic-key lab asset missing: {missing[0]}")
            body = body.replace("<p>BASIC_KEYS_LAB</p>", BASIC_LAB_HTML)
            body = render_learn_tabs(body)
            toc = ""
        else:
            toc = render_doc_toc(body)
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
        body = f'<div class="doc-page">{crumb}{toc}{body}{pager}</div>'
        pages[out] = render_shell(plan, out, title, body, source=source, description=description)

    # 2) Course pages + index (after docs so titles are known for nav)
    procedural_reports = {}
    plan.titles[plan.course_index_out] = plan.page_titles["courses"]
    for cid in plan.course_ids:
        if infos[cid]["hidden"]:
            continue
        info = infos[cid]
        if info.get("kind") == "procedural":
            out = plan.course_out[cid]
            course_file = root / "courses" / cid / f"{cid}.json"
            media = procedural_media.get(cid)
            state = "unavailable"
            if media is not None:
                try:
                    # Import lazily so a DSL-only site build is unchanged.
                    if str(ROOT) not in sys.path:
                        sys.path.insert(0, str(ROOT))
                    from tools.build_procedural_player import build_player, ArchiveTeachingEvidenceError
                    with tempfile.TemporaryDirectory(prefix="bams-procedural-") as tmp:
                        folder = Path(tmp) / "player"
                        repository = manifest.get("repository") or ""
                        source_repo_href = (f"https://github.com/{repository}/tree/master/courses/{cid}"
                                            if re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository)
                                            else None)
                        poster = procedural_posters.get(cid)
                        intro = procedural_intros.get(cid)
                        report = build_player(course_file, folder, media_path=media,
                                              geometry_path=procedural_geometry.get(cid),
                                              geometry_alias=cid in procedural_geometry_aliases,
                                              archive_replay_projection=True,
                                              registered_archive=procedural_archives.get(cid, (None,None))[0],
                                              registered_entry=procedural_archives.get(cid, (None,None))[1],
                                              require_archive_teaching=require_declared_assets and cid in procedural_archives,
                                              poster_path=Path(poster["path"]) if poster else None,
                                              poster_binding={"sha256": poster["sha256"], "size": poster["size"]} if poster else None,
                                              intro_path=Path(intro["path"]) if intro else None,
                                              intro_binding={"sha256": intro["sha256"], "size": intro["size"],
                                                             "source_sha256": intro["source_sha256"]} if intro else None,
                                              intro_frames=intro["lead"] if intro else None,
                                              attribution=plan.attributions.get(cid),
                                              display_title=info["title"],
                                              display_subtitle=info["subtitle"] if metas.get(cid, {}).get("subtitle") else None,
                                              course_index_href=rel_url(out, plan.course_index_out),
                                              source_repo_href=source_repo_href,
                                              release_href=procedural_releases.get(cid))
                        payload = {p.name: p.read_bytes() for p in folder.iterdir() if p.is_file()}
                    pages[out] = payload.pop("index.html").decode("utf-8")
                    for name, content in payload.items():
                        files[posixpath.join(posixpath.dirname(out), name)] = content
                    if report.get("poster"):
                        plan.procedural_covers[cid] = posixpath.join(posixpath.dirname(out), report["poster"]["file"])
                        if intro and (intro.get("cover_provenance") or procedural_posters[cid].get("cover_provenance")):
                            plan.concept_covers[cid] = plan.procedural_covers[cid]
                    info["procedural_ready"] = True
                    procedural_reports[cid] = {k: v for k, v in report.items() if k != "output"} | {"state": "ready"}
                    continue
                except ArchiveTeachingEvidenceError:
                    raise
                except (ValueError, OSError) as exc:
                    state = "invalid_evidence"
            info["procedural_ready"] = False
            procedural_reports[cid] = {"state": state}
            body = ('<p class="small"><a href="' + escape(rel_url(out, plan.course_index_out), quote=True)
                    + '">返回全部课程</a></p><h1>' + escape(info["title"]) + '</h1>'
                    + (f'<p class="lede">{escape(info["subtitle"])}</p>' if info["subtitle"] else "")
                    + '<details class="small"><summary>原始课程与证据</summary><p>'
                    + escape(info["summary"]) + '</p></details>'
                    + render_attribution_summary(plan.attributions.get(cid)) + render_attribution_details(plan.attributions.get(cid))
                    + f'<p class="small">{info["steps"]} 个记录事件 · {info.get("shots", 0)} 个拍摄点'
                    + (f' · {escape(library.status_label(info))}' if library.status_label(info) else "")
                    + '</p><p>程序化建模记录（非快捷键跟练）。当前没有可核验的'
                    '完整源码、事件、拍摄时间轴和匹配成片，暂不提供播放。请使用原始证据重新导入并发布。</p>')
            pages[out] = render_shell(plan, out, info["title"], body,
                                      source=f"courses/{cid}/{cid}.json",
                                      description=info["summary"] or info["subtitle"] or (info["title"] + " · 程序化建模回放"))
            continue
        selection = resolve_selection(plan, root, cid, displays, metas)
        if selection is not None:
            infos[cid]["selection"] = selection
            infos[cid]["contrast"] = selection.get("contrast")
        judgment = library.load_judgment(root / "courses", cid)
        if judgment is not None:
            infos[cid]["judgment"] = judgment
        pages[plan.course_out[cid]] = render_course_page(plan, infos[cid], categories, assignments, infos)
    # Resolve the same verified release rows before either catalog or gallery uses them.
    if plan.gallery_out:
        plan.gallery_full = arachne_release_index.inspect(root, plan.gallery_works, release_assets)
    pages[plan.course_index_out] = render_courses_index(plan, infos, categories, assignments)

    # 3) Portal pages derived from site.json declarations
    if plan.home_out:
        pages[plan.home_out] = render_home(plan, infos, categories, assignments)
    if plan.projects_out:
        pages[plan.projects_out] = render_projects(plan, infos, categories, assignments)
    split_reports = {}
    if plan.practice_out:
        for cid, mirror in sorted(plan.mirror.items()):
            info = infos[cid]
            if mirror["state"] == "ready":
                split_done = False
                # Shared presentations bind the renderer-specific layout and exact
                # decoded frame poster to the verified Release HTML. The current
                # split shell discards that style and hardcodes the JPEG, which can
                # crop the film and break the authoritative poster. Mirror these
                # self-contained pages verbatim until split supports the full contract.
                # Select by the published receipt, not today's course setting.
                shared_release = ((mirror["entry"].get("inputs") or {}).get("presentation") or {}).get("renderer") == "shared"
                if plan.split_viewer and shared_release:
                    mirror["player_state"] = "shared-release"
                    split_reports[cid] = {"state": "shared-release",
                                          "reason": "preserve verified shared presentation HTML and poster"}
                elif plan.split_viewer:
                    try:
                        derived, source_ref = derive_split_practice(root, cid, mirror)
                    except Exception as error:  # best-effort: keep the published viewer functional
                        reason = f"{type(error).__name__}: {error}".replace(str(root) + "/", "")
                        split_reports[cid] = {"state": "fallback", "reason": reason[:300]}
                        mirror["player_state"] = "fallback"
                    else:
                        chunk_plan = lesson_chunks.plan_chunks(derived["data"], strategy="auto")
                        base = chunk_plan["base"]
                        policy_id = chunk_plan["report"]["policy_id"]
                        derived["data"] = base
                        derived["data_js"] = viewer_shell.lesson_data_js(base)
                        mirror["published"] = {"steps": len(base["steps"]),
                                               "chapters": len(base["chapters"])}
                        mirror["player_state"] = "split"
                        pages[f"practice/{cid}/index.html"] = derived["page"]
                        for chunk in chunk_plan["chunks"]:
                            # Embedded chunks travel inside lesson.data.js; only
                            # on-demand chunks need an external script.
                            if chunk.get("embedded"):
                                continue
                            # Policy-id in the path makes every chunk immutable per build:
                            # a cached newer/older player can never mix mismatched geometry.
                            fname = f"{cid}-{policy_id}-chunk-{chunk['index']}.js"
                            chunk["file"] = f"chunks/{fname}"
                            base["chunks"][chunk["index"]]["file"] = chunk["file"]
                            files[f"practice/{cid}/chunks/{fname}"] = (
                                lesson_chunks.chunk_js(chunk["index"], chunk["payload"], policy_id).encode("utf-8"))
                        data_js = viewer_shell.lesson_data_js(base).encode("utf-8")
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
                            "steps": len(base["steps"]),
                            "chunks": chunk_plan["report"]["chunk_count"],
                            "single": chunk_plan["report"]["single"],
                            "strategy": chunk_plan["report"]["strategy"],
                            "policy_id": policy_id,
                            "base_bytes": chunk_plan["report"]["base_bytes"],
                            "chunk_bytes": chunk_plan["report"]["chunk_bytes"],
                        }
                        split_done = True
                if not split_done:
                    mirror.setdefault("player_state", "legacy")
                    # A verified legacy HTML can still tell us its own counts,
                    # even if enrichment from historical source failed. Never
                    # substitute current-source counts when it cannot be parsed.
                    try:
                        html_path = Path(mirror["roles"]["html"]["path"])
                        data = viewer_split.extract_legacy_data(html_path.read_text(encoding="utf-8"))
                        mirror["published"] = {"steps": len(data["steps"]),
                                               "chapters": len(data["chapters"])}
                        del data
                    except Exception:  # a summary failure must not hide verified playable bytes
                        pass
                    for role, item in mirror["roles"].items():
                        if item["status"] != "ok":
                            continue
                        files[f"practice/{cid}/{item['name']}"] = Path(item["path"]).read_bytes()
                # A registered and verified Release poster never gets replaced by
                # a repository file. A bound frame remains a fallback only.
                rel = cover_repo_path(plan, cid)
                poster = mirror["roles"].get("poster") or {}
                if poster.get("status") != "ok" and rel and title_frame_repo_cover(plan, cid, rel):
                    out = f"practice/{cid}/index.html"
                    url = register_asset(plan, out, rel)
                    if out in pages:
                        pages[out] = pages[out].replace('poster="cover.jpg"', f'poster="{escape(url, quote=True)}"', 1)
                    elif out in files:
                        html = files[out].decode("utf-8")
                        files[out] = html.replace('poster="cover.jpg"', f'poster="{escape(url, quote=True)}"', 1).encode("utf-8")
                # Add one content-addressed Pages stylesheet to ordinary ready
                # Blender players only, including historical monolithic fallbacks.
                # The Release html/video/poster and their registry digests remain
                # inputs; report the derived HTML explicitly rather than claiming
                # its bytes are the original. Shared releases already bind their
                # own presentation and must continue mirroring verbatim.
                if mirror["entry"].get("receipt") is True and not shared_release:
                    out = f"practice/{cid}/index.html"
                    original = pages[out] if out in pages else files[out].decode("utf-8")
                    derived_page = derive_original_media_page(original, out, split_done)
                    if derived_page is not None:
                        if out in pages:
                            pages[out] = derived_page
                        else:
                            files[out] = derived_page.encode("utf-8")
                        files[ORIGINAL_MEDIA_FILE] = ORIGINAL_MEDIA_CSS.encode("utf-8")
                        mirror.setdefault("published", {})["viewer_presentation"] = {
                            "kind": "pages-original-media",
                            "source_html_sha256": mirror["roles"]["html"]["sha256"],
                            "input_page_sha256": sha256(original.encode("utf-8")).hexdigest(),
                            "derived_html_sha256": sha256(derived_page.encode("utf-8")).hexdigest(),
                            "stylesheet": ORIGINAL_MEDIA_FILE,
                            "stylesheet_sha256": ORIGINAL_MEDIA_SHA256,
                        }
            else:
                pages[f"practice/{cid}/index.html"] = render_practice_degraded(plan, info, mirror)
        pages[plan.practice_out] = render_practice_index(plan, infos, categories, assignments)
        for cid in ordered_ready_courses(plan, infos):
            pages[f"learn/{cid}/index.html"] = render_learn_shell(plan, infos, cid)
    if plan.presentation_out:
        pages[plan.presentation_out] = render_presentation_preview(plan)
        files[posixpath.join(posixpath.dirname(plan.presentation_out), PRESENTATION_CSS_FILE)] = (
            presentation_css(plan).encode("utf-8"))
    if plan.gallery_out:
        files.update(arachne_scene_presentation.shared_assets(root))
        for item in plan.gallery_works:
            original = root / site_arachne.ASSET_ROOT / item["id"] / "player.html"
            derived = arachne_scene_presentation.short_page(original.read_text(encoding="utf-8"), item)
            files[arachne_scene_presentation.online_output(item["id"])] = derived.encode()
            files[arachne_scene_presentation.embed_output(item["id"])] = arachne_scene_presentation.embed_page(derived, item["title"]).encode()
        for entries in plan.gallery_full.values():
            for entry in entries:
                if entry["mirror"] is not None:
                    files[entry["out"]] = entry["mirror"].read_bytes()
                if entry.get("cover") is not None:
                    files[entry["coverOut"]] = entry["cover"].read_bytes()
                observation = entry.get("observation")
                if observation is not None:
                    files[observation["out"]] = observation["mirror"].read_bytes()
                    files[observation["receiptOut"]] = observation["receipt"].read_bytes()
        for item in plan.gallery_works:
            entries = plan.gallery_full.get(item["id"], [])
            for path, content in arachne_full_player.build_player(item, entries, attribution=plan.attributions.get(item["id"])).items():
                if path in files and files[path] != content:
                    raise ValueError(f"full player output collision: {path}")
                files[path] = content
        pages[plan.gallery_out] = site_arachne.render_gallery(plan)
        for item in plan.gallery_works:
            detail = site_arachne.detail_output(item["id"])
            pages[detail] = site_arachne.render_detail(plan, detail, item)
    if plan.dev_out:
        pages[plan.dev_out] = render_dev_index(plan)
    for from_out, to_out in sorted(plan.redirects.items()):
        if from_out in pages or from_out in files:
            raise ValueError(f"redirect collides with a published output: {from_out}")
        pages[from_out] = render_redirect(plan, from_out, to_out)
    pages["404.html"] = render_404(plan)

    files[SITE_CSS] = (STYLE + "\n").encode("utf-8")
    files[FAVICON_FILE] = (FAVICON_SVG + "\n").encode("utf-8")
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
        # A comparison version keeps a readable page for incoming links, but listing it
        # in sitemap.xml would advertise it as a second course of the same subject.
        archived_outs = {plan.course_out[cid] for cid, info in infos.items()
                         if info.get("archived") and cid in plan.course_out}
        html_pages = [rel for rel in html_pages if rel not in archived_outs]
        # The embedded player viewport is an iframe target, not a page of its own.
        viewports = {arachne_scene_presentation.online_output(w["id"]) for w in plan.gallery_works}
        viewports |= {arachne_scene_presentation.embed_output(w["id"]) for w in plan.gallery_works}
        html_pages = [rel for rel in html_pages if rel not in viewports]
        files["sitemap.xml"] = render_sitemap(plan.base_url, html_pages).encode("utf-8")
        files["robots.txt"] = render_robots(plan.base_url).encode("utf-8")

    # 4) Content-addressed receipt (no timestamps, so builds are reproducible)
    inputs = {"site.json": sha256((root / "site.json").read_bytes()).hexdigest()}
    if (root / course_attribution.INDEX).is_file():
        inputs[course_attribution.INDEX]=sha256((root/course_attribution.INDEX).read_bytes()).hexdigest()
    for source, _, _ in plan.docs:
        inputs[source] = sha256((root / source).read_bytes()).hexdigest()
    if plan.gallery_out:
        inputs[site_arachne.CATALOG] = sha256((root / site_arachne.CATALOG).read_bytes()).hexdigest()
        if (root / arachne_release_index.INDEX).is_file():
            inputs[arachne_release_index.INDEX] = sha256((root / arachne_release_index.INDEX).read_bytes()).hexdigest()
        for path in plan.assets:
            if path.startswith(site_arachne.ASSET_ROOT + "/"):
                inputs[path] = sha256(files[path]).hexdigest()
    for path in plan.project_fragments:
        inputs[path] = sha256((root / path).read_bytes()).hexdigest()
    for source in (plan.paths_conf.get("source") if plan.paths_conf else None,
                   plan.projects_conf.get("source") if plan.projects_conf else None):
        if source:
            key = normalize(source)
            inputs[key] = sha256((root / key).read_bytes()).hexdigest()
    for rel in (f"courses/{library.CATALOG}", f"courses/{library.course_catalog.MANIFEST}"):
        if (root / rel).is_file():
            inputs[rel] = sha256((root / rel).read_bytes()).hexdigest()
    for cid in plan.course_ids:
        entry = root / "courses" / cid / library.course_catalog.ENTRY
        if entry.is_file():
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
    for path in site_source_lessons.reviewed_inputs(plan.source_lessons):
        inputs[path] = sha256((root / path).read_bytes()).hexdigest()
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
        "published": {cid: {"version": mirror["version"], "source_state": mirror.get("source_state"),
                             "player_state": mirror.get("player_state"), **(mirror.get("published") or {})}
                      for cid, mirror in sorted(plan.mirror.items()) if mirror["state"] == "ready"},
        **({"split": dict(sorted(split_reports.items()))} if plan.split_viewer else {}),
        **({"procedural": procedural_reports} if procedural_reports else {}),
        **({"source_lessons": site_source_lessons.receipt(plan.source_lessons)} if plan.source_lessons else {}),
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
    parser.add_argument("--require-declared-assets", action="store_true",
                        help="fail when a registered viewer role is missing from the verified mirror")
    parser.add_argument("--release-assets", type=Path,
                        help="directory of downloaded Release assets (<tag>/<file>), verified before mirroring the viewer")
    parser.add_argument("--check", action="store_true", help="rebuild in memory and compare with the existing output")
    parser.add_argument("--extra-course", action="append", default=[], metavar="ID",
                        help="explicitly include an experiment course outside courses/manifest.json (repeatable)")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    manifest = load_manifest(root)
    out = (args.out or root / manifest.get("output", OUTPUT)).resolve()
    try:
        files = build(root, releases_dir=args.releases, use_releases=not args.no_releases,
                      require_declared_assets=args.require_declared_assets,
                      release_assets=args.release_assets, extra_courses=args.extra_course)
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
    published = json.loads(files[MANIFEST]).get("published", {})
    for cid, row in published.items():
        if row.get("source_state") != "current" or row.get("player_state") == "fallback":
            print(f"[pages] {cid} {row['version']}: source={row.get('source_state')}; "
                  f"player={row.get('player_state')} (published viewer, not a newly built course)")
    return 0

if __name__ == "__main__":
    sys.exit(main())
