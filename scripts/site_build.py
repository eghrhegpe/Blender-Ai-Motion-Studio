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
import course_library as library  # noqa: E402  (lives beside this script)
import releases_index  # noqa: E402  (validates releases.index.json)
import presentation  # noqa: E402  (pure-stdlib Presentation System registry)

MARKER = "<!-- Motion Studio site_build.py -->"
MANIFEST = "site-manifest.json"
OUTPUT = "_site"

# ---------------------------------------------------------------------------
# Markdown -> HTML (stdlib only; covers the constructs used in this repo)
# ---------------------------------------------------------------------------
FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})\s*([\w+-]*)\s*$")
HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
LIST_ITEM = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")
HR = re.compile(r"^\s{0,3}([-*_])(?:\s*\1){2,}\s*$")
QUOTE = re.compile(r"^\s{0,3}>\s?(.*)$")
TABLE_DELIMITER = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)+\|?\s*$")
INLINE_CODE = re.compile(r"(`+)(.+?)\1", re.S)
AUTOLINK = re.compile(r"&lt;((?:https?|mailto):[^\s]+?)&gt;")
IMAGE = re.compile(r'!\[([^\]]*)\]\(\s*(&lt;.*?&gt;|[^\s)]+)(?:\s+"([^"]*)")?\s*\)')
LINK = re.compile(r'\[([^\]]*)\]\(\s*(&lt;.*?&gt;|[^\s)]+)(?:\s+"([^"]*)")?\s*\)')
STRONG = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", re.S)
STRIKE = re.compile(r"~~(?=\S)(.+?)(?<=\S)~~", re.S)
EMPHASIS = re.compile(r"(?<![\w*])\*(?=\S)([^*\n]+?)(?<=\S)\*(?![\w*])")
CJK = re.compile(r"[\u2e80-\u9fff\uf900-\ufaff\uff00-\uffef\u3000-\u303f]")


def slug(text):
    """GitHub-style heading anchor: lowercase, drop punctuation, spaces -> hyphens."""
    text = re.sub(r"[^\w\s-]", "", text.strip().lower())
    return re.sub(r"\s", "-", text)


def plain(text):
    """Strip inline Markdown syntax for labels and titles."""
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    return re.sub(r"[`*_~]", "", text).strip()


def first_heading(text, level=1):
    """First ATX heading of the given level outside fenced code, as plain text."""
    fence = None
    for line in text.splitlines():
        m = FENCE.match(line)
        if m:
            char = m.group(1)[0]
            fence = None if fence == char else (fence or char)
            continue
        if fence:
            continue
        h = HEADING.match(line)
        if h and len(h.group(1)) == level:
            return plain(h.group(2))
    return None


def markdown_lead(text, limit=104):
    """First prose paragraph of a Markdown doc, stripped to a short card summary."""
    fence = None
    blocks, current = [], []
    def flush():
        if current:
            blocks.append(" ".join(current))
            current.clear()
    for line in text.splitlines():
        m = FENCE.match(line)
        if m:
            flush()
            char = m.group(1)[0]
            fence = None if fence == char else (fence or char)
            continue
        if fence:
            continue
        if not line.strip():
            flush()
            continue
        stripped = line.strip()
        if HEADING.match(stripped) or HR.match(stripped) or stripped.startswith("|"):
            flush()
            continue
        if stripped.startswith(">") or LIST_ITEM.match(stripped):
            flush()
            continue
        current.append(stripped)
    flush()
    for block in blocks:
        if re.fullmatch(r"(\s*\[[^\]]+\]\([^)]+\)\s*[·|/]?\s*)+", block):
            continue
        cleaned = re.sub(r"\s+", " ", plain(block)).strip()
        if len(cleaned) < 8:
            continue
        if len(cleaned) > limit:
            cleaned = cleaned[:limit - 1].rstrip() + "…"
        return cleaned
    return ""


def split_table_row(line):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    cells, cur, in_code, i = [], [], False, 0
    while i < len(s):
        ch = s[i]
        if ch == "`":
            in_code = not in_code
            cur.append(ch)
        elif ch == "|" and not in_code:
            cells.append("".join(cur).strip())
            cur = []
        elif ch == "\\" and i + 1 < len(s) and s[i + 1] == "|":
            cur.append("|")
            i += 1
        else:
            cur.append(ch)
        i += 1
    cells.append("".join(cur).strip())
    return cells


def join_lines(lines):
    out = ""
    for raw in lines:
        piece = raw.strip()
        if not piece:
            continue
        if out and not (CJK.match(out[-1]) or CJK.match(piece[0])):
            out += " "
        out += piece
    return out


class Markdown:
    """Render one Markdown document. `resolve(target, is_image)` returns a URL,
    None to drop the link (excluded), or the raw target to leave a broken link visible."""

    def __init__(self, resolve):
        self.resolve = resolve
        self.ids = {}

    # -- inline ------------------------------------------------------------
    def inline(self, text):
        store = []

        def stash(html):
            store.append(html)
            return f"\x00{len(store) - 1}\x00"

        text = INLINE_CODE.sub(lambda m: stash(f"<code>{escape(m.group(2))}</code>"), text)
        text = escape(text, quote=False)

        def restore(value, passes=6):
            for _ in range(passes):
                new = re.sub(r"\x00(\d+)\x00", lambda m: store[int(m.group(1))], value)
                if new == value:
                    break
                value = new
            return value

        def target_of(raw):
            if raw.startswith("&lt;") and raw.endswith("&gt;"):
                raw = raw[4:-4]
            return raw.replace("&amp;", "&")

        def autolink(m):
            url = m.group(1)
            return stash(f'<a href="{url}">{url}</a>')

        def image(m):
            alt, raw, title = m.group(1), target_of(m.group(2)), m.group(3)
            url = self.resolve(raw, True)
            if url is None:
                return stash(restore(alt))
            attrs = f'src="{escape(url, quote=True)}" alt="{restore(alt)}"'
            if title:
                attrs += f' title="{title}"'
            return stash(f"<img {attrs} loading=\"lazy\">")

        def link(m):
            label, raw, title = m.group(1), target_of(m.group(2)), m.group(3)
            url = self.resolve(raw, False)
            if url is None:
                return stash(restore(label))
            attrs = f'href="{escape(url, quote=True)}"'
            if title:
                attrs += f' title="{title}"'
            return stash(f"<a {attrs}>{label}</a>")

        text = IMAGE.sub(image, text)
        text = LINK.sub(link, text)
        text = AUTOLINK.sub(autolink, text)
        text = STRONG.sub(r"<strong>\1</strong>", text)
        text = STRIKE.sub(r"<del>\1</del>", text)
        text = EMPHASIS.sub(r"<em>\1</em>", text)
        return restore(text)

    # -- blocks ------------------------------------------------------------
    def render(self, text):
        lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        return self.blocks(lines)

    def heading_id(self, raw):
        base = slug(raw)
        key, n = base, 0
        while key in self.ids:
            n += 1
            key = f"{base}-{n}"
        self.ids[key] = True
        return key

    def blocks(self, lines):
        out, i, n = [], 0, len(lines)
        while i < n:
            line = lines[i]
            if not line.strip():
                i += 1
                continue
            fence = FENCE.match(line)
            if fence:
                mark, lang = fence.group(1), fence.group(2)
                closer = re.compile(r"^\s{0,3}" + re.escape(mark[0]) + "{" + str(len(mark)) + r",}\s*$")
                body, i = [], i + 1
                while i < n and not closer.match(lines[i]):
                    body.append(lines[i])
                    i += 1
                i += 1  # skip closing fence (or run past the end)
                content = escape("\n".join(body))
                cls = f' class="language-{escape(lang, quote=True)}"' if lang else ""
                out.append(f"<pre><code{cls}>{content}</code></pre>")
                continue
            heading = HEADING.match(line)
            if heading:
                level, raw = len(heading.group(1)), heading.group(2)
                key = self.heading_id(raw)
                out.append(f'<h{level} id="{escape(key, quote=True)}">{self.inline(raw)}</h{level}>')
                i += 1
                continue
            if HR.match(line) and not line.lstrip().startswith("|"):
                out.append("<hr>")
                i += 1
                continue
            if QUOTE.match(line):
                inner = []
                while i < n and QUOTE.match(lines[i]):
                    inner.append(QUOTE.match(lines[i]).group(1))
                    i += 1
                out.append(f"<blockquote>{self.blocks(inner)}</blockquote>")
                continue
            if "|" in line and i + 1 < n and TABLE_DELIMITER.match(lines[i + 1]):
                head = split_table_row(line)
                align = []
                for cell in split_table_row(lines[i + 1]):
                    cell = cell.strip()
                    if cell.startswith(":") and cell.endswith(":"):
                        align.append("center")
                    elif cell.endswith(":"):
                        align.append("right")
                    elif cell.startswith(":"):
                        align.append("left")
                    else:
                        align.append(None)
                i += 2
                body = []
                while i < n and lines[i].strip() and "|" in lines[i]:
                    body.append(split_table_row(lines[i]))
                    i += 1

                def cell_html(tag, text, col):
                    style = f' style="text-align:{align[col]}"' if col < len(align) and align[col] else ""
                    label = ""
                    if tag == "td":
                        raw_label = head[col] if col < len(head) else ""
                        label = f' data-label="{escape(plain(raw_label), quote=True)}"'
                    return f"<{tag}{style}{label}>{self.inline(text)}</{tag}>"

                thead = "".join(cell_html("th", c, k) for k, c in enumerate(head))
                rows = "".join("<tr>" + "".join(cell_html("td", c, k) for k, c in enumerate(row)) + "</tr>"
                               for row in body)
                out.append(f'<div class="table-scroll" role="region" aria-label="表格" tabindex="0">'
                           f'<table><thead><tr>{thead}</tr></thead><tbody>{rows}</tbody></table></div>')
                continue
            if LIST_ITEM.match(line):
                html, i = self.list_block(lines, i)
                out.append(html)
                continue
            para = [line]
            i += 1
            while i < n:
                nxt = lines[i]
                if not nxt.strip() or FENCE.match(nxt) or HEADING.match(nxt) or HR.match(nxt) \
                        or QUOTE.match(nxt) or LIST_ITEM.match(nxt):
                    break
                if "|" in nxt and i + 1 < n and TABLE_DELIMITER.match(lines[i + 1]):
                    break
                para.append(nxt)
                i += 1
            out.append(f"<p>{self.inline(join_lines(para))}</p>")
        return "".join(out)

    def list_block(self, lines, start):
        first = LIST_ITEM.match(lines[start])
        base = len(first.group(1))
        ordered = first.group(2)[0].isdigit()
        items, i, n = [], start, len(lines)
        while i < n:
            m = LIST_ITEM.match(lines[i])
            if not m or len(m.group(1)) != base or m.group(2)[0].isdigit() != ordered:
                break
            content = [m.group(3)]
            i += 1
            while i < n:
                line = lines[i]
                if not line.strip():
                    j = i
                    while j < n and not lines[j].strip():
                        j += 1
                    if j < n:
                        nxt = lines[j]
                        nm = LIST_ITEM.match(nxt)
                        if len(nxt) - len(nxt.lstrip(" ")) > base:
                            content.append("")
                            i = j
                            continue
                        if nm and len(nm.group(1)) == base:
                            i = j
                    break
                indent = len(line) - len(line.lstrip(" "))
                if indent > base:
                    content.append(line[min(indent, base + 2):])
                    i += 1
                    continue
                break
            items.append(content)
        rendered = []
        for content in items:
            inner = self.blocks(content).strip()
            match = re.match(r"^<p>(.*?)</p>(.*)$", inner, re.S)
            if match and "<p>" not in match.group(2):
                inner = match.group(1) + match.group(2)
            rendered.append(f"<li>{inner}</li>")
        tag = "ol" if ordered else "ul"
        return f"<{tag}>{''.join(rendered)}</{tag}>", i


# ---------------------------------------------------------------------------
# Layout, links and assets
# ---------------------------------------------------------------------------
def rel_url(from_out, to_out):
    here = posixpath.dirname(from_out) or "."
    return posixpath.relpath(to_out, here)


def normalize(path):
    return posixpath.normpath(str(path).replace("\\", "/"))


import play_mirror  # noqa: E402  (lives beside this script; verifies Release viewer assets)
import course_artifacts  # noqa: E402  (Pages-consumed course artifacts, independent from Releases)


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
COVER_EXTS = (".webp", ".jpg", ".jpeg", ".png")
FLOW_DEFAULT = (
    {"title": "看演示", "text": "先在跟练页看一遍真实建模过程。"},
    {"title": "理解操作", "text": "看清本步的按键与几何变化。"},
    {"title": "Blender 跟练", "text": "在自己的 Blender 里照着做一遍。"},
    {"title": "检查成果", "text": "对照检查清单验证结果。"},
)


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
        self.practice_conf = manifest.get("practice")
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
            self.course_ids = sorted(path.stem for path in courses_dir.glob("*/*.json")
                                     if path.parent.name == path.stem)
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
STYLE = """
:root{color-scheme:dark;--bg:#10171e;--panel:#0d1319;--surface:#141f27;--surface2:#121c23;--code:#1b2a33;--pre:#0d151b;--th:#16222b;--line:#24343e;--line2:#2a3a44;--fg:#e9f2f4;--soft:#c3d2d8;--muted:#8fa3ad;--faint:#7f949f;--link:#8ce4db;--accent:#f2a65a;--accent-soft:#3a2a1d;--lead:#37515b;--ok:#7fe0b0;--warn:#f2a65a;--bad:#f08a8a;background:var(--bg);color:var(--fg);font:16px/1.65 system-ui,-apple-system,"Segoe UI","Noto Sans CJK SC","PingFang SC","Microsoft YaHei",sans-serif}
@media (prefers-color-scheme:light){:root{color-scheme:light;--bg:#f6f8fa;--panel:#eaeff3;--surface:#ffffff;--surface2:#fbfdfe;--code:#eceff2;--pre:#f1f4f6;--th:#eaeff3;--line:#d5dde3;--line2:#cfd8df;--fg:#16232b;--soft:#33444e;--muted:#5b6b75;--faint:#66757f;--link:#0b6e66;--accent:#b4611a;--accent-soft:#f7ead9;--lead:#9db3bd;--ok:#137a52;--warn:#a45a12;--bad:#a13a3a}}
*{box-sizing:border-box}body{margin:0}
a{color:var(--link);text-decoration:none}a:hover{text-decoration:underline}a:focus-visible,summary:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
header.top{display:flex;flex-wrap:wrap;align-items:center;gap:.5rem 1.4rem;padding:.85rem clamp(1rem,4vw,2.5rem);border-bottom:1px solid var(--line);background:var(--panel);position:relative}
.brand{font-weight:700;letter-spacing:.08em;color:var(--fg);font-size:.92rem;white-space:nowrap}
header.top nav{display:flex;flex-wrap:wrap;gap:.45rem 1rem;align-items:center;flex:1}
.nav-primary{display:flex;flex-wrap:wrap;gap:.35rem .2rem;align-items:center}
.nav-primary a{padding:.28rem .6rem;border-radius:.45rem;font-size:.92rem;color:var(--soft)}
.nav-primary a:hover{background:var(--surface);text-decoration:none;color:var(--fg)}
.nav-primary a[aria-current]{color:var(--fg);background:var(--surface);font-weight:600}
details.nav-more{position:relative;margin-left:auto}
details.nav-more+details.nav-more{margin-left:0}
details.nav-more>summary{cursor:pointer;color:var(--muted);font-size:.85rem;list-style:none;padding:.28rem .6rem;border:1px solid var(--line);border-radius:.45rem}
details.nav-more>summary::-webkit-details-marker{display:none}
details.nav-more[open]>summary{color:var(--fg);border-color:var(--line2)}
.nav-more-body{position:absolute;right:0;top:calc(100% + .35rem);z-index:20;background:var(--panel);border:1px solid var(--line2);border-radius:.6rem;padding:.6rem .8rem;min-width:15rem;display:grid;gap:.5rem;box-shadow:0 12px 30px rgba(0,0,0,.35)}
.nav-group{display:flex;flex-wrap:wrap;gap:.25rem .75rem;align-items:baseline}
.nav-group span{color:var(--faint);font-size:.76rem;letter-spacing:.08em}
.nav-group a{font-size:.88rem}
main{max-width:58rem;margin:0 auto;padding:1.6rem clamp(1rem,4vw,2.5rem) 3rem}
main.wide{max-width:68rem}
h1{font-size:1.9rem;line-height:1.3;margin:.4rem 0 .8rem}
h2{font-size:1.4rem;margin:2.2rem 0 .6rem;padding-bottom:.3rem;border-bottom:1px solid var(--line)}
h3{font-size:1.12rem;margin:1.6rem 0 .4rem}h4{font-size:1rem;margin:1.2rem 0 .3rem}
p{margin:.55rem 0}ul,ol{padding-left:1.4rem}li{margin:.25rem 0}
code{font:.88em/1.5 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;background:var(--code);border-radius:.3rem;padding:.08em .35em}
pre{background:var(--pre);border:1px solid var(--line);border-radius:.6rem;padding:.8rem 1rem;overflow:auto}
pre code{background:none;padding:0;font-size:.85rem}
blockquote{margin:.8rem 0;padding:.3rem .9rem;border-left:3px solid var(--lead);color:var(--soft);background:var(--surface);border-radius:0 .4rem .4rem 0}
table{border-collapse:collapse;width:100%;margin:.9rem 0;font-size:.93rem;display:block;overflow-x:auto}
th,td{border:1px solid var(--line2);padding:.4rem .6rem;text-align:left;vertical-align:top}th{background:var(--th)}
img{max-width:100%;height:auto;border-radius:.5rem}hr{border:0;border-top:1px solid var(--line);margin:1.8rem 0}
footer{border-top:1px solid var(--line);color:var(--faint);font-size:.82rem;padding:1rem clamp(1rem,4vw,2.5rem) 2rem;text-align:center}
footer .foot-links{margin:.3rem 0 0;display:flex;flex-wrap:wrap;gap:.4rem 1rem;justify-content:center}
.chips{display:flex;flex-wrap:wrap;gap:.4rem;margin:.6rem 0 1rem;padding:0;list-style:none}
.chips li{border:1px solid var(--line2);background:var(--th);border-radius:999px;padding:.12rem .7rem;font-size:.82rem;color:var(--soft)}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(16.5rem,1fr));gap:.9rem;margin:1rem 0}
.card{border:1px solid var(--line2);background:var(--surface);border-radius:.8rem;padding:1rem;display:flex;flex-direction:column;gap:.35rem}
.card h3{margin:0;font-size:1.08rem}.card p{margin:0;color:var(--muted);font-size:.9rem}
.group>h2{margin-top:2rem}
.group{scroll-margin-top:1rem}
details{border:1px solid var(--line);border-radius:.6rem;background:var(--surface2);margin:.5rem 0;padding:.5rem .9rem}
details summary{cursor:pointer;font-weight:600}details ol{margin:.5rem 0 .2rem}
.small{color:var(--muted);font-size:.85rem}.release{padding:.5rem 0;border-top:1px solid var(--line)}
.lede{font-size:1.05rem;color:var(--soft)}
.toc{border:1px solid var(--line);border-radius:.6rem;background:var(--surface2);padding:.6rem .9rem;margin:.6rem 0 1rem}
.toc ol{margin:.3rem 0 0}.toc li{margin:.15rem 0}.toc a{font-weight:600}.toc small{color:var(--muted)}
.pager{display:flex;flex-wrap:wrap;justify-content:space-between;gap:.6rem 1.5rem;margin:2.4rem 0 0;padding-top:1rem;border-top:1px solid var(--line)}
.pager a{font-weight:600}
a.anchor{color:var(--faint);margin-left:.4rem;font-weight:400}a.anchor:hover,a.anchor:focus-visible{color:var(--link);text-decoration:underline}
:target{scroll-margin-top:1rem}
.method-callout{border:1px solid var(--link);border-radius:.6rem;background:var(--th);padding:.55rem .85rem;margin:.8rem 0}
.method-callout a{font-weight:700}
.method-entry{border-left:3px solid var(--link);border-radius:0 .4rem .4rem 0;background:var(--surface2);padding:.35rem .7rem;margin-top:.2rem}
.method-entry a{font-weight:700}
.method-combine{border-left:3px solid var(--lead);background:var(--surface2);color:var(--soft);padding:.3rem .8rem;border-radius:0 .4rem .4rem 0}
.method-selection table th[scope=row]{min-width:8.5rem}
@media(max-width:640px){.method-selection table,.method-selection thead,.method-selection tbody,.method-selection tr,.method-selection th,.method-selection td{display:block;width:auto}.method-selection table{overflow:visible;font-size:.95rem}.method-selection thead{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}.method-selection tbody tr{border:1px solid var(--line2);border-radius:.7rem;background:var(--surface);margin:.8rem 0;padding:.5rem .8rem}.method-selection tbody th{background:none;border:0;border-bottom:1px solid var(--line);padding:.15rem 0 .45rem;font-size:1.05rem}.method-selection tbody td{border:0;padding:.3rem 0}.method-selection tbody td::before{content:attr(data-label);display:block;font-size:.78rem;color:var(--muted);font-weight:600;letter-spacing:.03em}.method-selection tbody td:empty{display:none}}
.eyebrow{font-size:.78rem;letter-spacing:.16em;text-transform:uppercase;color:var(--link);margin:0 0 .4rem}
.hero{display:grid;grid-template-columns:minmax(0,1.05fr) minmax(0,.95fr);gap:1.6rem;align-items:center;padding:1.4rem 0 1.8rem}
.hero h1{font-size:clamp(1.8rem,4vw,2.7rem);margin:.2rem 0 .7rem}
.hero .lede{font-size:1.06rem}
.hero-art{margin:0}
.hero-art img{width:100%;border:1px solid var(--line2);box-shadow:0 18px 45px rgba(0,0,0,.35)}
.hero-art figcaption{font-size:.8rem;color:var(--faint);margin-top:.45rem}
.cta-row{display:flex;flex-wrap:wrap;gap:.6rem;margin:1.1rem 0 .4rem}
.btn{display:inline-block;padding:.55rem 1.1rem;border-radius:.55rem;border:1px solid var(--line2);color:var(--fg);font-weight:600;font-size:.95rem;background:var(--surface)}
.btn:hover{text-decoration:none;border-color:var(--link)}
.btn.primary{background:var(--link);color:#062024;border-color:var(--link)}
.btn.small{padding:.35rem .8rem;font-size:.86rem}
.sec-head{display:flex;flex-wrap:wrap;align-items:baseline;justify-content:space-between;gap:.4rem 1rem}
.sec-head h2{margin-bottom:.4rem}
.dirs{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.9rem;margin:1rem 0}
.dir{border:1px solid var(--line2);border-radius:.8rem;background:var(--surface);overflow:hidden;display:flex;flex-direction:column;color:var(--fg)}
.dir:hover{text-decoration:none;border-color:var(--link)}
.dir img{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:0;border-bottom:1px solid var(--line)}
.dir-body{padding:.85rem 1rem 1rem}
.dir h3{margin:.1rem 0 .25rem;font-size:1.08rem}
.dir p{margin:0;color:var(--muted);font-size:.88rem}
.dir .count{margin-top:.5rem;font-size:.8rem;color:var(--link)}
.why{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.9rem;margin:1rem 0}
.why div{border:1px solid var(--line);border-radius:.8rem;padding:.9rem 1rem;background:var(--surface2)}
.why h3{margin:.1rem 0 .3rem;font-size:1rem;color:var(--link)}
.why p{margin:0;color:var(--soft);font-size:.9rem}
.flow{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:.7rem;margin:1rem 0;padding:0;list-style:none;counter-reset:flow}
.flow li{border:1px solid var(--line);border-radius:.7rem;padding:.75rem .85rem;background:var(--surface);counter-increment:flow}
.flow li::before{content:counter(flow,decimal-leading-zero);display:block;font-size:.75rem;letter-spacing:.12em;color:var(--accent);margin-bottom:.15rem}
.flow strong{display:block;font-size:.98rem}.flow span{font-size:.85rem;color:var(--muted)}
.course-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(17.5rem,1fr));gap:1rem;margin:1rem 0}
.course-card{border:1px solid var(--line2);border-radius:.85rem;background:var(--surface);overflow:hidden;display:flex;flex-direction:column}
.card-cover{display:block;aspect-ratio:16/9;background:linear-gradient(135deg,#17303a,#0f1a21);overflow:hidden;color:var(--fg)}
.card-cover img{width:100%;height:100%;object-fit:cover;border-radius:0;display:block}
.card-cover.fallback{display:flex;flex-direction:column;justify-content:flex-end;gap:.15rem;padding:.8rem .95rem;border-bottom:1px solid var(--line);background:radial-gradient(120% 120% at 15% 10%,#1c3a44 0%,#101a21 60%)}
.card-cover.fallback span{font-size:.72rem;letter-spacing:.14em;color:#8ce4db}
.card-cover.fallback strong{font-size:1.25rem;line-height:1.25;color:#eef4f5}
.card-body{padding:.9rem 1rem 1rem;display:flex;flex-direction:column;gap:.35rem;flex:1}
.card-body h3{margin:0;font-size:1.1rem}
.card-lede{margin:0;color:var(--soft);font-size:.9rem}
.card-body .chips{margin:.35rem 0 .1rem}
.card-body .chips li{font-size:.76rem;padding:.08rem .55rem}
.card-meta{margin:auto 0 0;color:var(--faint);font-size:.78rem}
.card-actions{margin-top:.35rem;font-size:.88rem;font-weight:600}
.cat-nav{display:flex;flex-wrap:wrap;gap:.45rem;margin:.8rem 0 1.2rem;padding:0;list-style:none}
.cat-nav a{border:1px solid var(--line2);border-radius:999px;padding:.2rem .8rem;font-size:.86rem;color:var(--soft);background:var(--surface2)}
.cat-nav a:hover{border-color:var(--link);text-decoration:none;color:var(--fg)}
.detail-hero{display:grid;grid-template-columns:minmax(0,1.05fr) minmax(0,.95fr);gap:1.2rem;align-items:start;margin:.4rem 0 1rem}
.detail-hero img{width:100%;border:1px solid var(--line2)}
.goals{border:1px solid var(--line);border-left:3px solid var(--link);border-radius:.5rem;background:var(--surface2);padding:.6rem .9rem}
.goals li{margin:.3rem 0}
.chapters details>summary{display:flex;flex-wrap:wrap;align-items:baseline;gap:.1rem .55rem}
.chapters details>summary small{color:var(--muted);font-weight:400}
.chapter-preview{flex:1 1 100%;min-width:0;color:var(--muted);font-size:.82rem;font-weight:400;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.chapters details[open]>summary .chapter-preview{display:none}
.judgment-archive>summary{font-size:1.02rem}.judgment-archive>summary small{color:var(--muted);font-weight:400}
.judgment-archive>section{margin-top:.8rem}
.entry-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.8rem;margin:1rem 0}
.entry{border:1px solid var(--line2);border-radius:.8rem;background:var(--surface);padding:.85rem .95rem;display:flex;flex-direction:column;gap:.3rem}
.entry h3{margin:0;font-size:1rem}.entry p{margin:0;color:var(--muted);font-size:.86rem}
.badge{display:inline-block;font-size:.76rem;border-radius:999px;padding:.08rem .55rem;border:1px solid var(--line2);color:var(--soft);background:var(--th);width:fit-content}
.badge.ok{color:var(--ok);border-color:var(--ok)}
.badge.warn{color:var(--warn);border-color:var(--warn)}
.badge.bad{color:var(--bad);border-color:var(--bad)}
.notice{border:1px solid var(--line2);border-left:3px solid var(--warn);border-radius:.55rem;background:var(--surface2);padding:.75rem 1rem;margin:1rem 0}
.notice strong{color:var(--fg)}
.task{border:1px solid var(--line2);border-radius:.85rem;background:var(--surface);padding:1rem 1.1rem;margin:1rem 0}
.task h2{border:0;margin:.1rem 0 .3rem;padding:0;font-size:1.2rem}
.task dl{display:grid;grid-template-columns:6.5rem minmax(0,1fr);gap:.35rem .8rem;margin:.7rem 0 0}
.task dt{color:var(--muted);font-size:.86rem}.task dd{margin:0}
.task ul{margin:.2rem 0}
.path{border:1px solid var(--line2);border-radius:.85rem;background:var(--surface);padding:1rem 1.1rem;margin:1.1rem 0}
.path h2{border:0;margin:.1rem 0 .3rem;padding:0;font-size:1.25rem}
.path-list{list-style:none;padding:0;margin:.8rem 0 0;display:grid;gap:.65rem;counter-reset:step}
.path-list>li{display:flex;gap:.8rem;align-items:flex-start;border-top:1px solid var(--line);padding-top:.65rem;margin:0}
.path-list>li::before{counter-increment:step;content:counter(step);flex:none;width:1.7rem;height:1.7rem;border-radius:999px;background:var(--accent-soft);color:var(--accent);display:grid;place-items:center;font-weight:700;font-size:.85rem}
.path-item{flex:1;min-width:0}
.path-item .chips{margin:.45rem 0 0}
.path-item .chips li{display:inline-block;width:auto;height:auto;background:var(--th);color:var(--soft);font-weight:400;font-size:.82rem}
.path-item .chips li::before{content:none}
.practice-art{max-width:58rem;margin:1rem 0 1.4rem}
.practice-art img{width:100%;border:1px solid var(--line2)}
.practice-art figcaption{font-size:.82rem;color:var(--muted);margin-top:.35rem}
.practice-art .lede{margin:0}
.play-list{display:grid;gap:.9rem;margin:1rem 0}
.play-card{border:1px solid var(--line2);border-radius:.85rem;background:var(--surface);overflow:hidden;display:grid;grid-template-columns:15rem minmax(0,1fr)}
.play-card .card-cover{aspect-ratio:auto;min-height:100%}
.play-card .card-cover.fallback{min-height:8.5rem}
.play-body{padding:.9rem 1rem;display:flex;flex-direction:column;gap:.35rem}
.play-body h3{margin:0;font-size:1.12rem}
.play-body p{margin:0;color:var(--soft);font-size:.9rem}
.play-body .links{display:flex;flex-wrap:wrap;gap:.35rem 1rem;margin-top:.2rem;font-size:.9rem}
.play-body .links a{font-weight:600}
/* Course library: difficulty filter (no scripts), embedded paths */
.courses-page .filter-row{display:flex;flex-wrap:wrap;align-items:center;gap:.45rem .8rem;margin:.9rem 0 .2rem}
.level-filter{display:flex;flex-wrap:wrap;gap:.4rem;align-items:center;margin:0}
.level-filter input{position:absolute;opacity:0;pointer-events:none;width:1px;height:1px}
.level-filter label{cursor:pointer;border:1px solid var(--line2);border-radius:999px;padding:.22rem .75rem;font-size:.86rem;color:var(--soft);background:var(--surface)}
.level-filter label:hover{border-color:var(--link);color:var(--fg)}
.level-filter input:focus-visible+label{outline:2px solid var(--accent);outline-offset:2px}
.level-filter input:checked+label{background:var(--link);border-color:var(--link);color:#062024;font-weight:600}
.courses-page:has(#level-beginner:checked) .course-card:not([data-level="beginner"]){display:none}
.courses-page:has(#level-intermediate:checked) .course-card:not([data-level="intermediate"]){display:none}
.courses-page:has(#level-advanced:checked) .course-card:not([data-level="advanced"]){display:none}
.courses-page:has(#level-beginner:checked) .group:not(:has(.course-card[data-level="beginner"])){display:none}
.courses-page:has(#level-intermediate:checked) .group:not(:has(.course-card[data-level="intermediate"])){display:none}
.courses-page:has(#level-advanced:checked) .group:not(:has(.course-card[data-level="advanced"])){display:none}
.paths-embed{margin:1.1rem 0 .4rem;padding:1rem 1.1rem;border:1px solid var(--line2);border-radius:.85rem;background:var(--surface2)}
.paths-embed h2{border:0;margin:0 0 .15rem;padding:0;font-size:1.18rem}
.path-mini-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.7rem;margin-top:.7rem}
.path-mini{border:1px solid var(--line);border-radius:.7rem;background:var(--surface);padding:.7rem .85rem}
.path-mini h3{margin:0 0 .2rem;font-size:1rem;display:flex;flex-wrap:wrap;align-items:center;gap:.35rem}
.path-mini p{margin:.15rem 0 .45rem;font-size:.84rem;color:var(--muted)}
.path-chain{list-style:none;padding:0;margin:0;display:flex;flex-wrap:wrap;align-items:center;gap:.2rem .35rem;font-size:.88rem}
.path-chain li{margin:0}
.path-chain li+li::before{content:"→";color:var(--faint);margin-right:.35rem}
/* Independent creation: compact project page */
.task-head{display:flex;flex-wrap:wrap;align-items:baseline;gap:.25rem .65rem}
.task-goal{margin:.25rem 0 .65rem}
.task-cols{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.8rem}
.task-cols h3{margin:.1rem 0 .2rem;font-size:.92rem;color:var(--soft)}
.task-cols ul{margin:.15rem 0 .1rem}
.task-foot{margin:.65rem 0 0;padding-top:.5rem;border-top:1px solid var(--line)}
.home-teasers{list-style:none;padding:0;margin:1rem 0 0;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.7rem}
.home-teasers li{margin:0;border:1px solid var(--line);border-radius:.7rem;background:var(--surface);padding:.7rem .85rem}
.home-teasers a{font-weight:600}
.home-teasers p{margin:.2rem 0 0;font-size:.84rem;color:var(--muted)}
/* Online player shell: cross-course navigation above the verified viewer */
.learn-page main{padding-top:1rem}
.learn-title{font-size:1.25rem;margin:0 0 .45rem}
.learn-bar{display:flex;flex-wrap:wrap;align-items:center;gap:.45rem .7rem;margin:0 0 .6rem}
.learn-current{display:flex;flex-wrap:wrap;align-items:baseline;gap:.15rem .5rem;flex:1 1 16rem;min-width:0}
.learn-current strong{font-size:1rem}
.learn-prevnext{display:flex;flex-wrap:wrap;gap:.35rem}
.learn-prevnext a,.learn-prevnext span{border:1px solid var(--line2);border-radius:.5rem;padding:.28rem .6rem;font-size:.85rem;background:var(--surface);color:var(--fg)}
.learn-prevnext span{color:var(--faint)}
.learn-picker{margin:0;padding:.24rem .6rem;border-radius:.5rem}
.learn-picker>summary{font-size:.85rem;white-space:nowrap}
.learn-picker>summary small{color:var(--muted);font-weight:400}
.learn-picker-list{list-style:none;margin:.45rem 0 .1rem;padding:0;display:grid;gap:.25rem;min-width:15rem}
.learn-picker-list li{margin:0;display:flex;flex-wrap:wrap;align-items:baseline;gap:.2rem .5rem}
.learn-picker-list a,.learn-picker-list span{font-size:.88rem}
.learn-frame-wrap{border:1px solid var(--line2);border-radius:.8rem;overflow:hidden;background:#0b1116}
.learn-frame{display:block;width:100%;height:min(78vh,760px);min-height:560px;border:0;background:#0b1116}
.learn-hint{margin:.45rem 0 0}
@media (max-width:900px){.path-mini-grid{grid-template-columns:minmax(0,1fr)}.task-cols{grid-template-columns:minmax(0,1fr)}.home-teasers{grid-template-columns:minmax(0,1fr)}}
@media (max-width:640px){.learn-frame{height:72vh;min-height:420px}.learn-bar{gap:.4rem}.learn-prevnext{width:100%}.learn-picker{width:100%}.learn-picker-list{min-width:0}}
.dev-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(17rem,1fr));gap:.8rem;margin:1rem 0}
.dev-card{border:1px solid var(--line);border-radius:.7rem;background:var(--surface2);padding:.75rem .9rem}
.dev-card h3{margin:0 0 .2rem;font-size:1rem}
.dev-card p{margin:0;color:var(--muted);font-size:.8rem}
@media (max-width:900px){.hero,.detail-hero,.play-card{grid-template-columns:minmax(0,1fr)}.dirs,.why{grid-template-columns:repeat(2,minmax(0,1fr))}.flow{grid-template-columns:repeat(2,minmax(0,1fr))}.entry-grid{grid-template-columns:minmax(0,1fr)}}
@media (max-width:640px){.dirs,.why{grid-template-columns:minmax(0,1fr)}header.top{gap:.4rem .8rem}.brand{font-size:.84rem}main{padding-top:1.1rem}.hero{padding-top:.6rem}.nav-primary a{padding:.24rem .45rem;font-size:.88rem}details.nav-more{margin-left:0}.nav-more-body{left:0;right:auto;min-width:0;width:min(86vw,18rem)}h1{font-size:1.55rem}}
@media (prefers-reduced-motion:reduce){*{scroll-behavior:auto!important;transition:none!important;animation:none!important}}
@media print{:root{color-scheme:light;--bg:#ffffff;--panel:#ffffff;--surface:#ffffff;--surface2:#ffffff;--code:#f2f2f2;--pre:#f7f7f7;--th:#f2f2f2;--line:#bbbbbb;--line2:#bbbbbb;--fg:#000000;--soft:#222222;--muted:#444444;--faint:#444444;--link:#000000;--accent:#000000;--lead:#999999}
header.top,footer,.pager,.toc,a.anchor{display:none!important}
main{max-width:none;padding:0}a{text-decoration:underline}
details{border:0;padding:0;margin:.5rem 0;break-inside:avoid}
h2,h3{break-after:avoid}pre{white-space:pre-wrap}}
/* ---- Home page: five visual screens (real assets, no scripts) ---- */
@media (prefers-color-scheme:light){.btn.primary{color:#ffffff}}
.home-page{padding-top:0}
.home-page .hero{grid-template-columns:minmax(0,.98fr) minmax(0,1.02fr);gap:clamp(1.4rem,4vw,3rem);padding:clamp(1.4rem,3.4vw,2.8rem) 0 clamp(1.4rem,3vw,2.4rem);align-items:center}
.home-page .hero h1{font-size:clamp(2rem,4.5vw,3.05rem);line-height:1.14;letter-spacing:-.015em;margin:.25rem 0 .85rem}
.home-page .hero .lede{font-size:clamp(1rem,1.5vw,1.1rem);max-width:36em}
.home-page .hero-art img{width:100%;display:block;border-radius:1.1rem;border:1px solid var(--line2);box-shadow:0 26px 64px rgba(0,0,0,.42)}
.home-page .hero-art figcaption{font-size:.8rem;color:var(--muted);margin-top:.5rem}
.hero-stats{list-style:none;display:flex;flex-wrap:wrap;gap:.45rem;margin:1.05rem 0 0;padding:0}
.hero-stats li{font-size:.8rem;color:var(--muted);border:1px solid var(--line);background:var(--surface2);border-radius:999px;padding:.2rem .7rem}
.hero-stats b{color:var(--fg);font-weight:700;margin-right:.18rem}
.home-section{margin-top:clamp(2.6rem,6vw,4.2rem)}
.home-kicker{display:inline-flex;align-items:center;gap:.5rem;font-size:.74rem;letter-spacing:.15em;text-transform:uppercase;color:var(--link);margin:0 0 .4rem;font-weight:600}
.home-kicker span{display:inline-grid;place-items:center;width:1.65rem;height:1.65rem;border-radius:.5rem;background:var(--th);border:1px solid var(--line2);font-size:.72rem;letter-spacing:0;color:var(--accent);font-weight:700}
.home-page .sec-head{display:flex;flex-wrap:wrap;align-items:flex-end;justify-content:space-between;gap:.4rem 1.2rem}
.home-page .sec-head h2{border:0;padding:0;margin:0 0 .25rem;font-size:clamp(1.35rem,2.6vw,1.85rem);line-height:1.25}
.home-page .sec-lead{color:var(--soft);max-width:48rem;margin:.15rem 0 .2rem;font-size:.98rem}
.home-page .home-subhead{margin:1.7rem 0 .6rem;font-size:1.02rem;color:var(--soft);letter-spacing:.01em}
.home-page .course-grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:1.15rem;margin-top:1.1rem}
.home-page .course-card{border-radius:1rem;transition:transform .16s ease,border-color .16s ease,box-shadow .16s ease}
.home-page .course-card:hover{transform:translateY(-2px);border-color:var(--link);box-shadow:0 18px 44px rgba(0,0,0,.3)}
.home-page .course-card .card-cover{aspect-ratio:16/9}
.home-page .course-card .card-body{padding:1rem 1.1rem 1.15rem;gap:.4rem}
.home-page .course-card .card-body h3{font-size:1.22rem}
.home-page .course-card .card-lede{font-size:.92rem}
.card-outcome{display:flex;flex-wrap:wrap;align-items:baseline;gap:.45rem;margin:.1rem 0 0;padding:.4rem .65rem;border-radius:.55rem;background:var(--surface2);border:1px solid var(--line);color:var(--fg);font-size:.86rem;font-weight:600}
.card-outcome span{font-size:.72rem;letter-spacing:.08em;color:var(--link);font-weight:600}
.home-page .card-body .chips{margin:.2rem 0 .1rem}
.home-page .dirs{margin-top:.2rem}
.home-page .dir{transition:transform .16s ease,border-color .16s ease}
.home-page .dir:hover{transform:translateY(-2px)}
.home-page .dir img{aspect-ratio:16/9}
.home-page .dir-body{padding:.8rem .95rem .95rem}
.compare-case{border:1px solid var(--line);border-radius:1rem;background:var(--surface2);padding:1rem 1.05rem 1.05rem;margin:1rem 0;display:grid;gap:.9rem}
.compare-case-head{display:flex;flex-wrap:wrap;align-items:baseline;justify-content:space-between;gap:.25rem 1rem}
.compare-case h3{margin:0;font-size:1.08rem}
.compare-note{margin:0;color:var(--muted);font-size:.84rem}
.compare-strip{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.8rem;list-style:none;margin:0;padding:0}
.compare-strip li{margin:0}
.compare-strip figure{margin:0;background:var(--panel);border:1px solid var(--line);border-radius:.75rem;overflow:hidden;display:flex;flex-direction:column;height:100%}
.compare-strip img{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:0;display:block}
.compare-strip figcaption{padding:.55rem .7rem .65rem;display:flex;flex-direction:column;gap:.12rem;font-size:.86rem}
.compare-step{font-size:.72rem;letter-spacing:.08em;color:var(--accent);font-weight:600}
.compare-label{color:var(--fg);font-weight:600;line-height:1.4}
.compare-split{grid-template-columns:minmax(0,1.15fr) minmax(0,.85fr);align-items:center;gap:1.1rem}
.compare-sheet{margin:0}
.compare-sheet img{width:100%;display:block;border-radius:.75rem;border:1px solid var(--line)}
.compare-sheet-copy{display:flex;flex-direction:column;align-items:flex-start;gap:.35rem}
.compare-sheet-copy h3{margin:0;font-size:1.08rem;line-height:1.4}
.compare-sheet-copy p{margin:0;color:var(--muted);font-size:.86rem;line-height:1.6}
.practice-shot{margin:1.1rem 0 0;border:1px solid var(--line2);border-radius:1rem;overflow:hidden;background:var(--panel);box-shadow:0 24px 60px rgba(0,0,0,.35)}
.practice-shot img{width:100%;display:block;border-radius:0}
.practice-shot figcaption{padding:.6rem .9rem;border-top:1px solid var(--line);font-size:.82rem;color:var(--muted)}
.practice-features{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.8rem;margin:1rem 0 .2rem}
.practice-features div{border:1px solid var(--line);border-radius:.8rem;background:var(--surface2);padding:.75rem .9rem}
.practice-features h3{margin:0 0 .15rem;font-size:.96rem;color:var(--link)}
.practice-features p{margin:0;color:var(--muted);font-size:.84rem}
.home-page .flow{margin-top:.3rem}
.home-page .flow li{background:var(--surface)}
.project-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:1rem;margin:1.1rem 0 0}
.project-card{border:1px solid var(--line2);border-radius:1rem;background:var(--surface);overflow:hidden;display:grid;grid-template-columns:9.5rem minmax(0,1fr);color:var(--fg);transition:transform .16s ease,border-color .16s ease}
.project-card:hover{text-decoration:none;border-color:var(--link);transform:translateY(-2px)}
.project-card>img{width:100%;height:100%;object-fit:cover;border-radius:0;display:block;min-height:100%}
.pc-cover.fallback{display:grid;place-items:center;padding:.8rem;background:radial-gradient(120% 120% at 15% 10%,#1c3a44 0%,#101a21 60%);color:#eef4f5;font-weight:600;font-size:.9rem;text-align:center}
.pc-body{padding:.85rem .95rem 1rem;display:flex;flex-direction:column;gap:.3rem;min-width:0}
.pc-body h3{margin:0;font-size:1.02rem;line-height:1.4}
.pc-goal{margin:0;color:var(--soft);font-size:.86rem;line-height:1.55}
.pc-check{margin:0;color:var(--muted);font-size:.8rem;line-height:1.5}
.pc-check span{display:inline-block;margin-right:.35rem;color:var(--link);font-weight:600}
.project-card .card-meta{margin-top:auto;padding-top:.35rem}
@media (max-width:900px){
  .home-page .hero{grid-template-columns:minmax(0,1fr)}
  .home-page .course-grid,.project-grid{grid-template-columns:minmax(0,1fr)}
  .compare-split{grid-template-columns:minmax(0,1fr)}
  .practice-features{grid-template-columns:minmax(0,1fr)}
  .home-page .why{grid-template-columns:repeat(2,minmax(0,1fr))}
}
@media (max-width:640px){
  header.top{gap:.45rem .7rem;padding:.6rem .95rem}
  .brand{flex:0 0 100%;font-size:.86rem;letter-spacing:.06em}
  header.top nav{flex:1 1 100%;min-width:0;gap:.4rem .5rem}
  .nav-primary{flex:1 1 100%;flex-wrap:nowrap;overflow-x:auto;gap:.1rem;padding-bottom:2px;scrollbar-width:none;-webkit-overflow-scrolling:touch}
  .nav-primary::-webkit-scrollbar{display:none}
  .nav-primary a{white-space:nowrap;padding:.3rem .55rem;font-size:.86rem}
  details.nav-more{margin-left:0}
  details.nav-more>summary{padding:.24rem .55rem;font-size:.8rem}
  .home-page .hero{padding-top:.5rem;gap:1.1rem}
  .home-page .hero h1{font-size:clamp(1.72rem,8vw,2.1rem)}
  .home-page .hero .cta-row .btn{flex:1 1 auto;text-align:center}
  .home-page .course-grid{gap:1rem}
  .home-page .dir{display:grid;grid-template-columns:6.2rem minmax(0,1fr);align-items:center}
  .home-page .dir img{height:100%;min-height:4.8rem;aspect-ratio:auto;border-bottom:0;border-right:1px solid var(--line)}
  .home-page .dir-body{padding:.6rem .8rem}
  .home-page .dir p{display:none}
  .home-page .dir .count{margin-top:.25rem}
  .home-page .why{grid-template-columns:minmax(0,1fr)}
  .compare-strip{grid-template-columns:minmax(0,1fr)}
  .compare-strip figure{flex-direction:row;align-items:stretch}
  .compare-strip img{width:7.4rem;flex:none;aspect-ratio:16/10;height:auto}
  .compare-strip figcaption{justify-content:center;padding:.45rem .6rem}
  .project-card{grid-template-columns:6.4rem minmax(0,1fr)}
  .project-card .pc-goal{font-size:.83rem}
  .practice-shot{border-radius:.8rem}
  .home-page .flow{grid-template-columns:repeat(2,minmax(0,1fr))}
  .home-page .cta-row .btn{flex:1 1 auto;text-align:center}
}
/* ---- Developer / reference hubs, docs pages, responsive tables ---- */
details.nav-more>summary::after{content:"▾";display:inline-block;margin-left:.3rem;font-size:.72em;opacity:.75;line-height:1}
details.nav-more[open]>summary::after{transform:rotate(180deg)}
details.nav-more>summary[aria-current="true"]{color:var(--fg);border-color:var(--link);background:var(--surface)}
.hub-head{padding:.35rem 0 .15rem}
.hub-head h1{font-size:clamp(1.85rem,4vw,2.55rem);line-height:1.18;letter-spacing:-.015em;margin:.1rem 0 .55rem}
.hub-head .lede{max-width:46rem;color:var(--soft);font-size:1.02rem}
.hub-stats{display:flex;flex-wrap:wrap;gap:.4rem;list-style:none;padding:0;margin:.8rem 0 .1rem}
.hub-stats li{font-size:.8rem;color:var(--muted);border:1px solid var(--line);background:var(--surface2);border-radius:999px;padding:.18rem .68rem}
.hub-stats b{color:var(--fg);margin-right:.15rem}
.hub-actions{display:flex;flex-wrap:wrap;gap:.45rem;margin:.85rem 0 .2rem}
.hub-note{border-left:3px solid var(--line2);padding:.12rem 0 .12rem .7rem;margin:.7rem 0 1rem;max-width:54rem}
.doc-group{margin-top:1.55rem}
.doc-group>h2{font-size:1.12rem;margin:0 0 .2rem;padding:0;border:0}
.doc-group>p.small{margin:.1rem 0 .55rem}
.doc-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,19rem),1fr));gap:.75rem;margin:.7rem 0 0}
.doc-card{border:1px solid var(--line2);border-radius:.8rem;background:var(--surface);padding:.85rem .95rem;display:flex;flex-direction:column;gap:.28rem;min-width:0;transition:border-color .15s ease,transform .15s ease}
.doc-card:hover{border-color:var(--link);transform:translateY(-1px)}
.doc-card .doc-meta{display:flex;flex-wrap:wrap;align-items:center;gap:.35rem .5rem;margin:0;font-size:.74rem;color:var(--faint)}
.doc-card .doc-kind{font-size:.68rem;letter-spacing:.08em;color:var(--link);border:1px solid var(--line);border-radius:999px;padding:.04rem .48rem;background:var(--surface2)}
.doc-card h3{margin:0;font-size:1rem;line-height:1.4}
.doc-card h3 a{color:var(--fg)}
.doc-card h3 a:hover{color:var(--link)}
.doc-card p.doc-desc{margin:0;color:var(--muted);font-size:.85rem;line-height:1.55}
.doc-card code{font-size:.72rem;color:var(--faint);background:transparent;padding:0;overflow-wrap:anywhere}
.doc-foot{margin-top:1.6rem;padding-top:.9rem;border-top:1px solid var(--line);font-size:.9rem;color:var(--muted)}
.doc-crumb{display:flex;flex-wrap:wrap;align-items:center;gap:.4rem .55rem;font-size:.82rem;color:var(--muted);margin:0 0 .65rem}
.doc-crumb a{font-weight:600}
.doc-crumb .sep{color:var(--faint)}
.doc-crumb .doc-source{margin-left:auto;font-size:.78rem;color:var(--muted);background:var(--surface2);border:1px solid var(--line);padding:.05rem .4rem}
.doc-page{overflow-wrap:anywhere}
.doc-page pre{max-width:100%}
.doc-page pre code{display:block;min-width:0}
.doc-page code{overflow-wrap:anywhere}
.doc-page td,.doc-page th{overflow-wrap:anywhere}
.doc-page>h1:first-of-type{font-size:clamp(1.75rem,3.4vw,2.3rem);line-height:1.22;letter-spacing:-.01em;margin:.15rem 0 .7rem}
.table-scroll{max-width:100%;overflow-x:auto;-webkit-overflow-scrolling:touch}
.table-scroll table{display:table;width:100%;margin:0;overflow:visible}
.table-scroll:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.card-cover.fallback{position:relative;overflow:hidden;background:radial-gradient(90% 95% at 88% 8%,rgba(140,228,219,.2),transparent 55%),linear-gradient(135deg,#193842,#101c24 66%)}
.card-cover.fallback::before{content:"";position:absolute;inset:0;background-image:linear-gradient(rgba(140,228,219,.08) 1px,transparent 1px),linear-gradient(90deg,rgba(140,228,219,.08) 1px,transparent 1px);background-size:22px 22px;-webkit-mask-image:linear-gradient(135deg,#000 12%,transparent 76%);mask-image:linear-gradient(135deg,#000 12%,transparent 76%)}
.card-cover.fallback::after{content:"";position:absolute;right:-1.2rem;top:-1.6rem;width:9rem;height:9rem;border-radius:50%;border:1px solid rgba(140,228,219,.3);box-shadow:0 0 0 1.2rem rgba(140,228,219,.05),0 0 0 2.4rem rgba(140,228,219,.035)}
.card-cover.fallback span,.card-cover.fallback strong{position:relative;z-index:1}
@media (max-width:640px){
  header.top{position:relative}
  details.nav-more{position:static;margin-left:0}
  .nav-more-body{left:.95rem;right:.95rem;top:100%;width:auto;min-width:0;max-height:70vh;overflow:auto}
  .hub-head{padding-top:.2rem}
  .hub-actions .btn{flex:1 1 auto;text-align:center}
  .doc-grid{grid-template-columns:minmax(0,1fr)}
  .doc-crumb .doc-source{margin-left:0}
  .table-scroll{overflow:visible}
  .table-scroll table{display:block;border-collapse:separate;border-spacing:0}
  .table-scroll thead{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}
  .table-scroll tbody{display:grid;gap:.6rem}
  .table-scroll tr{display:block;border:1px solid var(--line2);border-radius:.7rem;background:var(--surface);padding:.45rem .75rem .55rem}
  .table-scroll td{display:block;border:0;padding:.24rem 0;text-align:left!important;min-width:0;overflow-wrap:anywhere}
  .table-scroll td::before{content:attr(data-label);display:block;font-size:.72rem;letter-spacing:.05em;color:var(--muted);font-weight:600;margin-bottom:.05rem}
  .table-scroll td:empty{display:none}
  .table-scroll td[data-label=""]::before{display:none}
  .doc-page pre{white-space:pre-wrap;overflow-wrap:anywhere}
  .doc-page pre code{white-space:pre-wrap}
  .course-card .card-cover.fallback{aspect-ratio:auto;min-height:6.2rem}
}
/* ---- Header navigation: inline docs menus, no orphaned pill buttons ---- */
header.top{gap:.5rem .9rem}
header.top nav{display:flex;flex-wrap:nowrap;align-items:center;gap:.35rem .9rem;flex:1;min-width:0}
.nav-primary{display:flex;flex-wrap:wrap;align-items:center;gap:.2rem .15rem;flex:1 1 auto;min-width:0}
.nav-docs{display:flex;align-items:center;gap:.1rem;margin-left:auto;flex:none}
header.top details.nav-more{position:relative;margin:0;padding:0;border:0;border-radius:0;background:transparent;flex:none}
header.top details.nav-more>summary{display:inline-flex;align-items:center;gap:.2rem;padding:.28rem .5rem;border:1px solid transparent;border-radius:.45rem;color:var(--soft);font-size:.92rem;font-weight:500;line-height:1.4;background:transparent;white-space:nowrap}
header.top details.nav-more>summary:hover{background:var(--surface);color:var(--fg);text-decoration:none}
header.top details.nav-more[open]>summary{background:var(--surface);color:var(--fg);border-color:var(--line)}
header.top details.nav-more>summary[aria-current="true"]{background:var(--surface);color:var(--fg);border-color:var(--line2);font-weight:600}
header.top details.nav-more>summary::after{content:"▾";margin-left:0;font-size:.7em;opacity:.7}
@media (max-width:980px){
  header.top{position:relative;display:flex;flex-wrap:wrap;align-items:center;gap:.45rem .75rem;padding:.6rem clamp(1rem,4vw,2.5rem)}
  .brand{flex:0 1 auto;min-width:0;max-width:calc(100% - 7.2rem);overflow:hidden;text-overflow:ellipsis;font-size:.86rem;letter-spacing:.05em}
  header.top nav{flex:1 1 100%;display:flex;flex-wrap:nowrap;min-width:0;gap:0}
  .nav-primary{flex:1 1 auto;flex-wrap:nowrap;overflow-x:auto;gap:.1rem;padding-bottom:2px;scrollbar-width:none;-webkit-overflow-scrolling:touch}
  .nav-primary::-webkit-scrollbar{display:none}
  .nav-primary a{white-space:nowrap;padding:.3rem .5rem;font-size:.86rem}
  .nav-docs{position:absolute;top:.5rem;right:clamp(1rem,4vw,2.5rem);margin:0;gap:.1rem}
  header.top details.nav-more{position:static}
  header.top details.nav-more>summary{padding:.26rem .48rem;font-size:.82rem}
  .nav-more-body{left:clamp(1rem,4vw,2.5rem);right:clamp(1rem,4vw,2.5rem);top:100%;width:auto;min-width:0;max-height:70vh;overflow:auto}
}

""".strip()


def nav_html(plan, out):
    primary = []
    menus = []
    for group in plan.manifest.get("nav", []):
        links = []
        targets = []
        for item in group.get("items", []):
            target, label = plan.nav_target(item)
            targets.append(target)
            href = rel_url(out, target)
            current = ' aria-current="page"' if target == out else ""
            links.append(f'<a href="{escape(href, quote=True)}"{current}>{escape(label)}</a>')
        if group.get("primary"):
            primary.append(f'<div class="nav-primary">{"".join(links)}</div>')
        else:
            inner = f'<div class="nav-group"><span>{escape(group["title"])}</span>{"".join(links)}</div>'
            active = ' aria-current="true"' if out in targets else ""
            menus.append(f'<details class="nav-more"><summary{active}>{escape(group["title"])}</summary>'
                         f'<div class="nav-more-body">{inner}</div></details>')
    if not primary and not menus:
        return ""
    docs = f'<div class="nav-docs">{"".join(menus)}</div>' if menus else ""
    return f'<nav aria-label="站点导航">{"".join(primary)}{docs}</nav>'


def _footer_html(plan, out, note):
    links = []
    if plan.dev_out and out != plan.dev_out:
        links.append(f'<a href="{escape(rel_url(out, plan.dev_out), quote=True)}">开发者文档</a>')
    courses = plan.course_index_out
    if out != courses:
        links.append(f'<a href="{escape(rel_url(out, courses), quote=True)}">课程库</a>')
    if plan.presentation_out and out != plan.presentation_out:
        links.append(f'<a href="{escape(rel_url(out, plan.presentation_out), quote=True)}">{escape(plan.page_titles.get("presentation") or "界面预览")}</a>')
    repo = plan.manifest.get("repository")
    if repo:
        links.append(f'<a href="https://github.com/{escape(repo, quote=True)}">GitHub 源码</a>')
    extra = f'<p class="foot-links">{"".join(links)}</p>' if links else ""
    return (f'<footer><div>本页由 <code>site_build.py</code> 从仓库源自动派生，请勿手改。{note}</div>'
            f'{extra}</footer>')


def render_shell(plan, out, title, body, source=None, description=None, noindex=False, main_class="wide"):
    manifest = plan.manifest
    site_title = manifest["title"]
    lang = manifest.get("lang", "zh-CN")
    root_rel = "../" * out.count("/")
    doc_title = site_title if out == "index.html" else f"{title} · {site_title}"
    desc = description or manifest.get("description") or manifest.get("tagline") or site_title
    base = plan.base_url
    head = [f'<meta name="description" content="{escape(desc, quote=True)}">']
    if noindex:
        head.append('<meta name="robots" content="noindex">')
    if base and not noindex:
        url = escape(f"{base}/{out}", quote=True)
        head.append(f'<link rel="canonical" href="{url}">')
        head.append(f'<meta property="og:url" content="{url}">')
    head.append(f'<meta property="og:title" content="{escape(doc_title, quote=True)}">')
    head.append(f'<meta property="og:description" content="{escape(desc, quote=True)}">')
    head.append('<meta property="og:type" content="website">')
    head.append(f'<meta property="og:site_name" content="{escape(site_title, quote=True)}">')
    head.append(f'<meta property="og:locale" content="{escape(lang.replace("-", "_"), quote=True)}">')
    head.append('<meta name="twitter:card" content="summary">')
    head.append('<link rel="icon" href="data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAzMiAzMiI+PHJlY3Qgd2lkdGg9IjMyIiBoZWlnaHQ9IjMyIiByeD0iNyIgZmlsbD0iIzBmNzY2ZSIvPjxwYXRoIGQ9Ik05IDIyIDE2IDggMjMgMjJaIiBmaWxsPSIjZjhmYWZjIi8+PC9zdmc+">')
    if plan.home and manifest.get("home", {}).get("hero_image") and out == "index.html":
        hero = manifest["home"]["hero_image"]
        if (plan.root / hero).is_file():
            url = f"{base}/{hero}" if base else hero
            head.append(f'<meta property="og:image" content="{escape(url, quote=True)}">')
    note = f" 源文件：<code>{escape(source)}</code>" if source else ""
    repo = manifest.get("repository")
    if source and repo:
        path = escape(quote(source, safe="/"), quote=True)
        owner = escape(repo, quote=True)
        note += (f' · <a href="https://github.com/{owner}/blob/master/{path}">查看源码</a>'
                 f' · <a href="https://github.com/{owner}/edit/master/{path}">在 GitHub 编辑</a>')
    head_html = "\n".join(head)
    main_attr = f' class="{escape(main_class, quote=True)}"' if main_class else ""
    return f"""<!doctype html>
{MARKER}
<html lang="{escape(lang, quote=True)}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(doc_title)}</title>
{head_html}
<style>{STYLE}</style>
</head>
<body>
<header class="top"><a class="brand" href="{root_rel}index.html">{escape(site_title)}</a>{nav_html(plan, out)}</header>
<main{main_attr}>
{body}
</main>
{_footer_html(plan, out, note)}
</body>
</html>
"""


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


LEVEL_KEYS = {"入门": "beginner", "进阶": "intermediate", "挑战": "advanced"}


def difficulty_text(load):
    """Learner-facing meaning of the engineering load tiers."""
    tier = library.difficulty(load)
    if tier == "入门":
        return "入门", "认识建模工具"
    if tier == "进阶":
        return "进阶", "能够控制模型形状"
    return "挑战", "能够处理复杂结构"


def cover_repo_path(plan, cid):
    for ext in COVER_EXTS:
        rel = f"docs/media/covers/{cid}{ext}"
        if (plan.root / rel).is_file():
            return rel
    return None


def register_asset(plan, out, rel):
    """Copy a repo image into the output and return its relative URL."""
    if not (plan.root / rel).is_file():
        raise ValueError(f"site.json: referenced image not found: {rel}")
    plan.assets[rel] = True
    return rel_url(out, rel)


def cover_mirror_path(plan, cid):
    """Use the verified Release/Pages poster (already in output) when no repo cover exists."""
    mirror = (getattr(plan, "mirror", None) or {}).get(cid) or {}
    if mirror.get("state") != "ready":
        return None
    poster = (mirror.get("roles") or {}).get("poster") or {}
    if poster.get("status") != "ok" or not poster.get("name"):
        return None
    return f"practice/{cid}/{poster['name']}"


def cover_src(plan, out, cid):
    cover = cover_repo_path(plan, cid)
    if cover:
        return register_asset(plan, out, cover)
    mirror_cover = cover_mirror_path(plan, cid)
    if mirror_cover:
        return rel_url(out, mirror_cover)
    return None


def cover_html(plan, out, cid, title, category_title, href):
    src = cover_src(plan, out, cid)
    if src:
        return (f'<a class="card-cover" href="{escape(href, quote=True)}" tabindex="-1" aria-hidden="true">'
                f'<img src="{escape(src, quote=True)}" alt="" loading="lazy"></a>')
    return (f'<a class="card-cover fallback" href="{escape(href, quote=True)}" tabindex="-1" aria-hidden="true">'
            f'<span>{escape(category_title)}</span><strong>{escape(title)}</strong></a>')


def course_card(plan, out, info, categories, assignments, category_title=None, compact=False, outcome=False):
    cid = info["id"]
    href = rel_url(out, plan.course_out[cid])
    names = {cid_: title_ for cid_, title_, _ in categories}
    category = category_title or names.get(assignments.get(cid, ""), library.UNCATEGORIZED[1])
    tier, _meaning = difficulty_text(info["load"])
    level_key = LEVEL_KEYS.get(tier, "beginner")
    chips = [tier, f'{info["steps"]} 步', f'{len(info["chapters"])} 章']
    note = library.status_label(info)
    if note:
        chips.append(note)
    releases = plan.releases.get(cid, [])
    if releases:
        chips.append(f'本地 {len(releases)} 个版本')
    online = plan.online.get(cid, [])
    if online:
        chips.append(f'线上 {len(online)} 个版本')
    mirror = plan.mirror.get(cid)
    if mirror and mirror["state"] == "ready":
        chips.append("可在线跟练")
    lede = info["subtitle"] or info["summary"] or cid
    titles = (f'<h3><a href="{escape(href, quote=True)}">{escape(info["title"])}</a></h3>')
    entry = ""
    selection = info.get("selection")
    if selection:
        sentence = library.contrast_sentence(info.get("contrast"))
        entry = (f'<p class="method-entry"><a href="{escape(href, quote=True)}#method-selection">'
                 f'{escape(selection["entry"])} →</a>'
                 + (f'<br><span class="small">{escape(sentence)}</span>' if sentence else "") + "</p>")
    outcome_html = (f'<p class="card-outcome"><span>学完能</span>{escape(_meaning)}</p>' if outcome else "")
    body = (f'<div class="card-body">{titles}<p class="card-lede">{escape(lede)}</p>{outcome_html}'
            f'<ul class="chips">{"".join(f"<li>{escape(chip)}</li>" for chip in chips)}</ul>{entry}'
            f'<p class="card-meta">操作量 {info["load"]} · {escape(category)}</p>'
            f'<p class="card-actions"><a href="{escape(href, quote=True)}">查看课程 →</a></p></div>')
    return (f'<article class="course-card" data-level="{level_key}">{cover_html(plan, out, cid, info["title"], category, href)}{body}'
            f'</article>')


def release_download_urls(row):
    """(label, url) pairs for one online release row, preferring the common download labels."""
    return list(row["links"])


# ---------------------------------------------------------------------------
# Derived pages: home, course library, course detail
# ---------------------------------------------------------------------------
def _home_projects(plan, infos):
    """Validated project rows for the home 'independent creation' screen."""
    conf = plan.projects_conf
    if not conf or not plan.projects_out:
        return []
    data = load_declared_data(plan.root, conf["source"], "projects")
    rows = data.get("projects")
    if not isinstance(rows, list):
        raise ValueError("projects: projects must be a list")
    out = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("projects: every project must be an object")
        pid = row.get("id")
        if not isinstance(pid, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", pid):
            raise ValueError(f"projects: invalid project id {pid!r}")
        for key in ("title", "goal", "start"):
            if not _is_text(row.get(key)):
                raise ValueError(f"projects: {pid} needs a non-empty {key}")
        cid = row.get("course")
        info = infos.get(cid) if isinstance(cid, str) else None
        if info is None or info["hidden"]:
            raise ValueError(f"projects: {pid} references unknown or hidden course {cid!r}")
        checklist = row.get("checklist")
        if not isinstance(checklist, list) or not checklist or not all(isinstance(x, str) for x in checklist):
            raise ValueError(f"projects: {pid} needs a non-empty checklist list")
        out.append({
            "id": pid,
            "title": row["title"].strip(),
            "goal": row["goal"].strip(),
            "level": row["level"].strip() if isinstance(row.get("level"), str) else "",
            "check": checklist[0].strip(),
            "info": info,
        })
    return out


def _home_kicker(number, text):
    return f'<p class="home-kicker"><span>{escape(number)}</span>{escape(text)}</p>'


def load_paths_data(plan, infos):
    """Validated learning-path rows from courses/paths.json (embedded in the course library)."""
    conf = plan.paths_conf
    if not conf:
        return []
    data = load_declared_data(plan.root, conf["source"], "paths")
    rows = data.get("paths")
    if not isinstance(rows, list) or not rows:
        raise ValueError("paths: paths must be a non-empty list")
    out = []
    seen = set()
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("paths: every path must be an object")
        pid = row.get("id")
        if not isinstance(pid, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", pid) or pid in seen:
            raise ValueError(f"paths: invalid or duplicate path id {pid!r}")
        seen.add(pid)
        for key in ("title", "summary"):
            if not isinstance(row.get(key), str) or not row[key].strip():
                raise ValueError(f"paths: {pid} needs a non-empty {key}")
        course_ids = row.get("courses")
        if not isinstance(course_ids, list) or not course_ids:
            raise ValueError(f"paths: {pid} needs a non-empty courses list")
        for cid in course_ids:
            _check_course_ref(infos, cid, f"paths: {pid}")
        out.append({
            "id": pid,
            "title": row["title"],
            "summary": row["summary"],
            "level": row.get("level") if isinstance(row.get("level"), str) else "",
            "note": row.get("note") if isinstance(row.get("note"), str) else "",
            "courses": course_ids,
        })
    return out


def ready_course_ids(plan, infos):
    """Published, verified online players visible to learners (never degraded or hidden)."""
    return [cid for cid in plan.course_ids
            if cid in plan.course_out and cid in infos and not infos[cid]["hidden"]
            and cid in plan.mirror and plan.mirror[cid].get("state") == "ready"]


def ordered_ready_courses(plan, infos):
    """Ready courses in learning-path order, then any remaining ready courses by course id."""
    ready = set(ready_course_ids(plan, infos))
    ordered = []
    for row in load_paths_data(plan, infos):
        for cid in row["courses"]:
            if cid in ready and cid not in ordered:
                ordered.append(cid)
    for cid in ready_course_ids(plan, infos):
        if cid not in ordered:
            ordered.append(cid)
    return ordered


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


def _mirror_viewer_bytes(mirror):
    entry = mirror.get("entry") or {}
    assets = entry.get("assets") if isinstance(entry.get("assets"), dict) else {}
    viewer = entry.get("viewer") if isinstance(entry.get("viewer"), dict) else {}
    total = 0
    for name in viewer.values():
        if isinstance(name, str):
            total += int((assets.get(name) or {}).get("size", 0) or 0)
    return total


def apply_mirror_budget(plan, infos):
    """Keep only ready practices that fit the configured Pages mirror budget.

    Selection follows learn-path order first, then remaining ready courses by id.  Courses that
    do not fit stay downloadable from GitHub Releases but get a clear degraded page instead of
    being copied into the Pages artifact.  Mutates plan.mirror in place.
    """
    budget = mirror_budget_bytes(plan)
    if budget is None:
        return
    used = 0
    for cid in list(ordered_ready_courses(plan, infos)):
        mirror = plan.mirror[cid]
        size = _mirror_viewer_bytes(mirror)
        if used + size <= budget:
            used += size
            continue
        excluded = dict(mirror)
        excluded["state"] = "unavailable"
        excluded["mirror_excluded"] = True
        excluded["reason"] = (
            f"未纳入 Pages 在线镜像：已超出 {budget / (1024 * 1024):g} MB 镜像预算"
            "（离线包与成片仍可从 GitHub Release 下载）"
        )
        plan.mirror[cid] = excluded


def path_neighbors(plan, infos, cid):
    """The path row containing cid plus its previous/next course ids, if any."""
    for row in load_paths_data(plan, infos):
        if cid in row["courses"]:
            index = row["courses"].index(cid)
            prev_id = row["courses"][index - 1] if index > 0 else None
            next_id = row["courses"][index + 1] if index + 1 < len(row["courses"]) else None
            return {"path": row, "prev": prev_id, "next": next_id}
    return None


def render_home(plan, infos, categories, assignments):
    out = plan.home_out
    home = plan.home

    def nav_href(target):
        target_out, _label = plan.nav_target(target)
        return rel_url(out, target_out)

    # Derived proof numbers: only what helps a new learner decide (course count + ready now)
    visible_courses = sum(1 for info in infos.values() if not info["hidden"])
    projects = _home_projects(plan, infos)
    ready_ids = ordered_ready_courses(plan, infos)
    ready_courses = [(cid, plan.mirror[cid]) for cid in ready_ids]

    hero_art = ""
    if home.get("hero_image"):
        src = register_asset(plan, out, normalize(home["hero_image"]))
        caption = home.get("hero_caption")
        cap = f"<figcaption>{escape(caption)}</figcaption>" if caption else ""
        hero_art = (f'<figure class="hero-art"><img src="{escape(src, quote=True)}" '
                    f'alt="{escape(home.get("hero_alt") or home["headline"], quote=True)}">{cap}</figure>')
    ctas = "".join(
        f'<a class="btn {"primary" if index == 0 else ""}" href="{escape(nav_href(cta["target"]), quote=True)}">'
        f'{escape(cta["label"])}</a>' for index, cta in enumerate(home.get("ctas", [])))
    stats = [f'<li><b>{visible_courses}</b> 门课程</li>']
    if ready_courses:
        stats.append(f'<li><b>{len(ready_courses)}</b> 门可在线跟练</li>')
    parts = [f'<section class="hero"><div class="hero-copy"><p class="eyebrow">{escape(home.get("eyebrow") or plan.manifest["title"])}</p>'
             f'<h1>{escape(home["headline"])}</h1><p class="lede">{escape(home["subheadline"])}</p>'
             f'<div class="cta-row">{ctas}</div><ul class="hero-stats">{"".join(stats)}</ul></div>{hero_art}</section>']

    # 2) Featured works: a curated preview, not a second course catalogue
    featured_ids = home.get("featured") or []
    featured_cards = []
    for cid in featured_ids:
        info = infos.get(cid)
        if info is None or info["hidden"]:
            raise ValueError(f"site.json: home.featured names unknown or hidden course {cid!r}")
        featured_cards.append(course_card(plan, out, info, categories, assignments, outcome=True))
    explore_head = (f'<div class="sec-head home-head"><div>{_home_kicker("02", "精选作品")}'
                    f'<h2>{escape(home.get("showcase_title") or "从真实作品出发选课")}</h2>'
                    f'<p class="sec-lead">{escape(home.get("showcase_lead") or "每张卡片都是一件真实渲染的成品；难度、步数与学习成果从课程源实时派生。")}</p></div>'
                    f'<a class="small" href="{escape(rel_url(out, plan.course_index_out), quote=True)}">浏览全部课程 →</a></div>')
    explore_html = [f'<section class="home-section" id="courses-showcase">{explore_head}']
    if featured_cards:
        explore_html.append(f'<div class="course-grid">{"".join(featured_cards)}</div>')
    explore_html.append('</section>')
    parts.append("".join(explore_html))

    # 3) Teaching difference: real step frames from one model, then the mechanism claims
    compare = home.get("compare") or {}
    why = home.get("why") or []
    if compare or why:
        cmp_parts = ['<section class="home-section" id="teaching-difference">']
        if compare:
            cmp_parts.append(
                f'<div class="sec-head home-head"><div>{_home_kicker("03", "教学差异")}'
                f'<h2>{escape(compare.get("title") or "不是背快捷键，是看懂几何怎么变")}</h2>'
                f'<p class="sec-lead">{escape(compare.get("lead") or "")}</p></div></div>')
        strip = compare.get("strip")
        if strip:
            frames = strip.get("frames") or []
            figs = []
            for frame in frames:
                src = register_asset(plan, out, normalize(frame["image"]))
                step = f'<span class="compare-step">{escape(frame["step"])}</span>' if frame.get("step") else ""
                figs.append(
                    f'<li><figure><img src="{escape(src, quote=True)}" alt="{escape(frame["label"], quote=True)}" loading="lazy">'
                    f'<figcaption>{step}<span class="compare-label">{escape(frame["label"])}</span></figcaption></figure></li>')
            note = f'<p class="compare-note">{escape(strip["note"])}</p>' if strip.get("note") else ""
            cmp_parts.append(
                f'<div class="compare-case"><div class="compare-case-head"><h3>{escape(strip.get("title") or "同一个模型，从初始形态到最终几何")}</h3>{note}</div>'
                f'<ol class="compare-strip">{"".join(figs)}</ol></div>')
        sheet = compare.get("sheet")
        if sheet:
            src = register_asset(plan, out, normalize(sheet["image"]))
            note = f'<p>{escape(sheet["note"])}</p>' if sheet.get("note") else ""
            link = ""
            cid = sheet.get("course")
            if cid:
                info = infos.get(cid)
                if info is None or info["hidden"]:
                    raise ValueError(f"site.json: home.compare.sheet.course is unknown or hidden: {cid!r}")
                link = (f'<a class="small" href="{escape(rel_url(out, plan.course_out[cid]), quote=True)}">'
                        f'看完整课程 →</a>')
            cmp_parts.append(
                f'<div class="compare-case compare-split"><figure class="compare-sheet">'
                f'<img src="{escape(src, quote=True)}" alt="{escape(sheet.get("alt") or sheet.get("title") or "", quote=True)}" loading="lazy"></figure>'
                f'<div class="compare-sheet-copy"><span class="badge">{escape(sheet.get("badge") or "真实操作画面")}</span>'
                f'<h3>{escape(sheet.get("title") or "")}</h3>{note}{link}</div></div>')
        if why:
            cards = "".join(f'<div><h3>{escape(item["title"])}</h3><p>{escape(item["text"])}</p></div>' for item in why)
            cmp_parts.append(f'<h3 class="home-subhead">为什么这里的课程不同</h3><div class="why">{cards}</div>')
        cmp_parts.append('</section>')
        parts.append("".join(cmp_parts))
    elif why:
        cards = "".join(f'<div><h3>{escape(item["title"])}</h3><p>{escape(item["text"])}</p></div>' for item in why)
        parts.append(f'<section class="home-section"><h2>为什么这里的课程不同</h2><div class="why">{cards}</div></section>')

    # 4) Online practice: one real screenshot + direct start links (no second catalogue)
    practice_parts = ['<section class="home-section" id="practice">']
    practice_parts.append(
        f'<div class="sec-head home-head"><div>{_home_kicker("04", "在线跟练")}'
        f'<h2>{escape(home.get("practice_title") or "打开页面，直接跟练")}</h2>'
        f'<p class="sec-lead">{escape(home.get("practice_lead") or "左侧操作演示，右侧同步三维模型，下方时间线与逐步操作：看清这一步到底改了什么。")}</p></div></div>')
    if home.get("practice_image"):
        src = register_asset(plan, out, normalize(home["practice_image"]))
        caption = home.get("practice_caption")
        cap = f"<figcaption>{escape(caption)}</figcaption>" if caption else ""
        practice_parts.append(
            f'<figure class="practice-shot"><img src="{escape(src, quote=True)}" '
            f'alt="{escape(home.get("practice_alt") or "跟练页真实界面", quote=True)}" loading="lazy">{cap}</figure>')
    practice_ctas = []
    if ready_ids:
        first = ready_ids[0]
        practice_ctas.append(f'<a class="btn primary" href="{escape(rel_url(out, f"learn/{first}/index.html"), quote=True)}">'
                             f'打开《{escape(infos[first]["title"])}》在线跟练 →</a>')
        for cid in ready_ids[1:3]:
            practice_ctas.append(f'<a class="btn small" href="{escape(rel_url(out, f"learn/{cid}/index.html"), quote=True)}">'
                                 f'《{escape(infos[cid]["title"])}》</a>')
    elif plan.practice_out:
        practice_ctas.append(f'<a class="btn primary" href="{escape(rel_url(out, plan.practice_out), quote=True)}">查看在线跟练 →</a>')
    if plan.practice_out and ready_ids:
        practice_ctas.append(f'<a class="small" href="{escape(rel_url(out, plan.practice_out), quote=True)}">'
                             f'查看全部 {len(ready_ids)} 门可在线跟练 →</a>')
    if practice_ctas:
        practice_parts.append(f'<div class="cta-row">{"".join(practice_ctas)}</div>')
    practice_parts.append('</section>')
    parts.append("".join(practice_parts))

    # 5) Independent creation: compact teaser list, details live on the projects page
    if projects and plan.projects_out:
        project_items = []
        for project in projects[:4]:
            info = project["info"]
            href = rel_url(out, plan.projects_out) + f"#project-{project['id']}"
            level = f' <span class="small">· {escape(project["level"])}</span>' if project["level"] else ""
            project_items.append(
                f'<li><a href="{escape(href, quote=True)}">{escape(project["title"])} →</a>{level}'
                f'<p>{escape(project["goal"])}</p></li>')
        lead = (plan.projects_conf.get("description") or "把课程里学会的结构迁移到变体任务，按检查清单独立完成一件作品。")
        parts.append(
            f'<section class="home-section" id="projects-showcase">'
            f'<div class="sec-head home-head"><div>{_home_kicker("05", "独立创作")}'
            f'<h2>{escape(home.get("projects_title") or "学完之后，独立完成一件作品")}</h2>'
            f'<p class="sec-lead">{escape(lead)}</p></div>'
            f'<a class="small" href="{escape(rel_url(out, plan.projects_out), quote=True)}">查看全部作品任务 →</a></div>'
            f'<ul class="home-teasers">{"".join(project_items)}</ul></section>')

    return render_shell(plan, out, plan.manifest["title"], "\n".join(parts),
                        main_class="wide home-page")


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

    # Learning paths are a lightweight recommendation strip at the top, not a separate page
    path_rows = load_paths_data(plan, infos)
    path_section = ""
    if path_rows:
        mini = []
        for row in path_rows:
            level = f' <span class="badge warn">{escape(row["level"])}</span>' if row["level"] else ""
            chain = []
            for cid in row["courses"]:
                href = rel_url(out, plan.course_out[cid])
                chain.append(f'<li><a href="{escape(href, quote=True)}">{escape(infos[cid]["title"])}</a></li>')
            mini.append(
                f'<article class="path-mini" id="path-{escape(row["id"], quote=True)}">'
                f'<h3>{escape(row["title"])}{level}</h3>'
                f'<p>{escape(row["summary"])}</p>'
                f'<ol class="path-chain">{"".join(chain)}</ol></article>')
        path_section = (
            f'<section class="paths-embed" id="paths" aria-labelledby="paths-title">'
            f'<h2 id="paths-title">{escape(plan.paths_conf.get("title") or "学习路线")} <small>{len(path_rows)} 条推荐</small></h2>'
            '<p class="small">按顺序推荐先修与下一步；路线只是选课参考，课程内容都在下方课程库。</p>'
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
    stats = [f'<li><b>{total}</b> 门课程</li>', f'<li><b>{shown_categories}</b> 个题材方向</li>']
    if ready_count:
        stats.append(f'<li><b>{ready_count}</b> 门可在线跟练</li>')
    actions = []
    if plan.practice_out and ready_count:
        actions.append(f'<a class="btn primary" href="{escape(rel_url(out, plan.practice_out), quote=True)}">查看可立即跟练的 {ready_count} 门课</a>')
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
    body = (f'<header class="hub-head"><p class="eyebrow">课程库 · 唯一课程总目录</p>'
            f'<h1>{escape(title)}</h1>'
            f'<p class="lede">从真实渲染成品出发选课：每张卡片写明难度、步数与学完能做到什么；课程说明、在线跟练与下载都从课程详情进入。</p>'
            f'<div class="hub-actions">{"".join(actions)}</div>'
            f'<ul class="hub-stats">{"".join(stats)}</ul></header>'
            + path_section
            + f'<p class="small hub-note">共 {total} 门课程，按题材分组。{escape(legend)} '
              f'数据来自 <code>courses/catalog.json</code> 与各课程源。</p>'
            + level_filter
            + f'<ul class="cat-nav">{"".join(nav)}</ul>'
            + ("".join(sections) or "<p>没有找到课程源。</p>"))
    return render_shell(plan, out, title, body, source="courses/catalog.json", main_class="wide courses-page",
                        description=f"{title}：唯一课程总目录，共 {total} 门正式课程，含学习路线推荐、"
                                    "题材与难度筛选，以及每门课程的难度、步数、章节与学完能做到什么。")


def _course_entries_html(plan, out, cid, info, releases, online):
    """The three ways to start a course: online viewer, offline ZIP, editable model / replay."""
    mirror = plan.mirror.get(cid)
    newest = (online[0] if online else None)
    video_url = next((url for label, url in (newest or {}).get("links", []) if "成片" in label), None)
    cards = []
    if mirror and mirror["state"] == "ready" and mirror.get("roles", {}).get("html", {}).get("status") == "ok":
        player_href = rel_url(out, f"learn/{cid}/index.html" if plan.practice_out else f"practice/{cid}/index.html")
        watch = (f' <a class="btn small" href="{escape(video_url, quote=True)}">观看课程成片</a>'
                 if video_url else "")
        cards.append(f'<div class="entry"><span class="badge ok">资产校验通过</span><h3>在线查看操作过程</h3>'
                     f'<p>浏览器直接打开 {escape(mirror["version"])} 的三维跟练页；播放器上方可切换到其他已发布课程。</p>'
                     f'<p><a class="btn small primary" href="{escape(player_href, quote=True)}">打开在线跟练 →</a>{watch}</p></div>')
    elif mirror:
        why = mirror["reason"] or "镜像资产不完整"
        link = (f'<a href="{escape(rel_url(out, f"practice/{cid}/index.html"), quote=True)}">查看降级说明</a>'
                if plan.practice_out else "")
        watch = (f' <a href="{escape(video_url, quote=True)}">观看课程成片</a>' if video_url else "")
        cards.append(f'<div class="entry"><span class="badge warn">在线镜像受限</span><h3>在线查看操作过程</h3>'
                     f'<p>{escape(why)}；页面不会用不完整的资产生成在线跟练。{link}{watch}</p></div>')
    else:
        watch = (f'<p><a href="{escape(video_url, quote=True)}">观看课程成片</a></p>' if video_url else "")
        cards.append('<div class="entry"><span class="badge">尚未发布</span><h3>在线查看操作过程</h3>'
                     f'<p>本课还没有在线发布版本；发布后这里会出现「打开在线跟练」。</p>{watch}</div>')
    zip_link = ""
    if newest:
        for label, url in newest["links"]:
            if "离线 ZIP" in label:
                zip_link = f'<a class="btn small" href="{escape(url, quote=True)}">下载离线跟练包（{escape(newest["version"])}）</a>'
                break
    if not zip_link:
        if plan.releases.get(cid):
            _, version, _folder = plan.releases[cid][0]
            ups = "../" * (out.count("/") + 1)
            entry = library.release_entry(_folder, version)
            for rel, label in entry["files"].items():
                if "离线 ZIP" in label:
                    zip_link = (f'<a class="btn small" href="{escape(ups + "releases/" + entry["folder"] + "/" + rel, quote=True)}">'
                                f'本机离线包 V{escape(version)}</a>')
                    break
        if not zip_link:
            zip_link = f'<span class="small">尚无发布包。本地构建：<code>python studio.py build {escape(cid)}</code></span>'
    cards.append(f'<div class="entry"><span class="badge">离线复现</span><h3>下载离线跟练包</h3>'
                 f'<p>解压离线 ZIP 后打开 index.html 即可离线跟练，含成片、模型与回放脚本。</p><p>{zip_link}</p></div>')

    model_links = []
    if newest:
        for label, url in newest["links"]:
            if "Blender 模型" in label or "独立重放" in label:
                model_links.append(f'<a href="{escape(url, quote=True)}">{escape(label)}</a>')
    if model_links:
        model_html = " · ".join(model_links)
    else:
        model_html = '<span class="small">发布包附带时可直接下载，见下方“发布包”列表。</span>'
    cards.append('<div class="entry"><span class="badge">可编辑</span><h3>模型与独立回放</h3>'
                 f'<p>下载可编辑的 Blender 模型或独立回放脚本，检查最终结构。</p><p>{model_html}</p></div>')
    return f'<section id="start-learning"><h2>开始学习</h2><div class="entry-grid">{"".join(cards)}</div></section>'


def resolve_selection(plan, root, cid, displays, metas):
    """Attach the shared derived payload (course_library.resolved_selection) plus page links.

    Every number shown to the learner is recomputed from the referenced course JSON
    (``course_library.selection_stats``); the selection source itself never carries
    counts, so it cannot drift from the lesson files.
    """
    resolved = library.resolved_selection(root / "courses", cid, displays, metas)
    if resolved is None:
        return None
    out = plan.course_out[cid]
    for method in resolved["methods"]:
        target = method.get("course")
        if target:
            visible = method["visible"] and target in plan.course_out and target != cid
            method["href"] = rel_url(out, plan.course_out[target]) if visible else None
    contrast = library.selection_contrast(resolved)
    if contrast is not None:
        resolved["contrast"] = contrast
    return resolved


def render_selection_callout(info):
    """Prominent link near the top of the course page, pointing at #method-selection."""
    selection = info["selection"]
    sentence = library.contrast_sentence(info.get("contrast"))
    note = f'<br><span class="small">{escape(sentence)}</span>' if sentence else ""
    return (f'<p class="method-callout"><a href="#method-selection">{escape(selection["entry"])} →</a>'
            f'{note}</p>')


def render_selection(plan, info, selection):
    rows = []
    for method in selection["methods"]:
        mid = escape(method["id"])
        cells = [f'<th scope="row" id="method-{mid}">{escape(method["name"])}'
                 f'<br><span class="small">{escape(method["verdict"])}</span>'
                 f'<br><span class="small">验收：{escape(method["check"])}</span></th>']
        target = method.get("course")
        if target:
            label = escape(method["display"])
            if method.get("href"):
                label = f'<a href="{escape(method["href"], quote=True)}">{label}</a>'
            stats = method["stats"]
            cells.append(f'<td data-label="仓库对照">{label}<br><span class="small"><code>{escape(target)}</code></span></td>')
            cells.append(f'<td data-label="实测操作量（课程源实时统计）">{stats["steps"]} 步<br>数值输入 {stats["numeric_chars"]} 字符'
                         f'<br>手动选点 {stats["vert_steps"]} 步 / {stats["vert_targets"]} 点</td>')
        else:
            cells.append('<td data-label="仓库对照">仓库内无对照课程</td>'
                         '<td data-label="实测操作量（课程源实时统计）">不列实测数字</td>')
        cells.append('<td data-label="何时选它">' + "；".join(escape(item) for item in method["when"]) + "</td>")
        cells.append('<td data-label="何时不选（失效信号）">' + "；".join(escape(item) for item in method["avoid"]) + "</td>")
        rows.append("<tr>" + "".join(cells) + "</tr>")
    decisions = "".join(f'<li>{escape(row["question"])} <strong>→ {escape(row["then"])}</strong></li>'
                        for row in selection["decisions"])
    return (f'<section id="method-selection" class="method-selection" aria-labelledby="method-selection-title">'
            f'<h2 id="method-selection-title">方法选型 <small>{escape(selection["title"])}</small>'
            f'<a class="anchor" href="#method-selection" aria-label="链接到方法选型">#</a></h2>'
            f'<p class="lede">{escape(selection["lead"])}</p>'
            f'<ol class="decisions">{decisions}</ol>'
            f'<p class="method-combine">{escape(selection["combine"])}</p>'
            f'<table><thead><tr><th>方法</th><th>仓库对照</th><th>实测操作量（课程源实时统计）</th>'
            f'<th>何时选它</th><th>何时不选（失效信号）</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>'
            f'<p class="small">口径：步数、数值输入字符（命令里的数字字符数）与手动选点'
            f'（VERT 步数 / 顶点目标数）由对应课程 JSON 实时统计；曲线建模与布料模拟在仓库内'
            f'没有对照课程，因此不列实测数字。</p></section>')


def describe_probe(probe):
    """One readable paragraph per probe, built only from the probe's own thresholds."""
    parts = [f'第 {probe["after_chapter"]} 章结束后测量 <code>{escape(probe["object"])}</code>：']
    if "components" in probe:
        parts.append(f'连通分量须为 {probe["components"]}；')
    if "seam" in probe:
        seam = probe["seam"]
        spread = ""
        if "min" in seam and "max" in seam:
            spread = f' {seam["min"]}–{seam["max"]} 个'
        elif "min" in seam:
            spread = f' ≥ {seam["min"]} 个'
        elif "max" in seam:
            spread = f' ≤ {seam["max"]} 个'
        parts.append(f'中线 |{escape(seam["axis"])}| ≤ {seam["band"]} 米带内顶点{spread}；')
    if "loops" in probe:
        rows = []
        for sig in probe["loops"]:
            span = " × ".join(str(sig["span"][a]) for a in ("X", "Y", "Z"))
            extra = ""
            if "normal" in sig:
                n = sig["normal"]
                vec = "(" + ", ".join(str(n[a]) for a in ("X", "Y", "Z") if a in n) + ")"
                extra += f'，有向法线 {vec} ± {n["tol"]}'
            if "twist" in sig:
                tw = sig["twist"]
                extra += f'，面内主轴相对 {tw["ref"]} 轴 {tw["deg"]}° ± {tw["tol"]}°'
            rows.append(f'{escape(sig["name"])} {sig["edges"]} 边环 × {sig.get("count", 1)}'
                        f'（跨度 {span} 米 ± {sig["tol"]}{extra}）')
        parts.append("边界环须为 " + "、".join(rows) + "，且不得有未认领的环；")
    if "waist" in probe:
        waist = probe["waist"]
        parts.append(f'{escape(waist["across"])} ∈ [{waist["band"][0]}, {waist["band"][1]}] 区间最窄'
                     f'{escape(waist["along"])}向截面宽 ÷ 下摆宽 = {waist["ratio"]} ± {waist["tol"]}；')
    if "thickness" in probe:
        th = probe["thickness"]
        parts.append(f'第 {th["reference_after_chapter"]} 章求值面到最终壳的最近距离 × 2，'
                     f'中位数 = {th["median"]} ± {th["tol"]} 米。')
    return "".join(parts).rstrip("；") + "。"


def render_judgment(info, judgment):
    """Render the expert-layer judgment cards (gate -> signal -> decision -> failure)."""
    probes = judgment.get("probes", {})
    cards = []
    for card in judgment["cards"]:
        cid = escape(card["id"])
        gate = "".join(f"<li>{escape(x)}</li>" for x in card["gate"])
        signal = "".join(f"<li>{escape(x)}</li>" for x in card["signal"])
        decisions = "".join(
            f'<tr><td>{escape(row["if"])}</td><td>{escape(row["then"])}</td><td>{escape(row["why"])}</td></tr>'
            for row in card["decisions"])
        alternatives = "".join(
            f'<li>{escape(row["alternative"])} — 否决：{escape(row["rejected"])}</li>'
            for row in card["alternatives"])
        failures = "".join(
            f'<tr><td><code>{escape(row["mutant"])}</code><br>{escape(row["symptom"])}</td>'
            f'<td>{escape(row["diagnose"])}</td><td>{escape(row["repair"])}</td></tr>'
            for row in card["failures"])
        probe = ""
        pid = card.get("probe")
        if pid and pid in probes:
            probe = (f'<p class="small">探头 <code>{escape(pid)}</code>：{describe_probe(probes[pid])}'
                     f'由 <code>scripts/judgment_gate.py</code> 在真实 Blender 导出上实测'
                     f'（定义见 <code>scripts/loop_probe.py</code>）。</p>')
        transfer = "".join(f"<li>{escape(x)}</li>" for x in card["transfer"])
        cards.append(
            f'<article id="judgment-{cid}">'
            f'<h3>第 {card["chapter"]} 章 · {escape(card["chapter_title"])}</h3>'
            f'<h4>动手前先判断</h4><ul>{gate}</ul>'
            f'<h4>看什么信号</h4><ul>{signal}</ul>'
            f'<table><thead><tr><th>如果</th><th>就</th><th>为什么</th></tr></thead>'
            f'<tbody>{decisions}</tbody></table>'
            f'<p class="small">被否决的替代做法：</p><ul>{alternatives}</ul>'
            f'<table><thead><tr><th>失效信号（负样本）</th><th>诊断</th><th>修复</th></tr></thead>'
            f'<tbody>{failures}</tbody></table>'
            f'{probe}'
            f'<p class="small">可迁移：</p><ul>{transfer}</ul>'
            f'</article>')
    return (f'<details class="judgment-archive" id="expert-judgment-archive">'
            f'<summary>工程验证记录 · 专家判断卡 <small>{escape(judgment["title"])}</small></summary>'
            f'<section aria-labelledby="expert-judgment">'
            f'<h2 id="expert-judgment">专家判断卡 <small>{escape(judgment["title"])}</small></h2>'
            f'<p class="lede">{escape(judgment["lead"])}</p>'
            f'{"".join(cards)}'
            f'<p class="small">口径：判断卡来源为同目录 <code>judgment.json</code>（<code>course_library.load_judgment</code> 校验，'
            f'坏文件直接报错）；每条失效信号对应的负样本变异由 <code>scripts/judgment_gate.py</code> 逐个导出并验收，'
            f'现有几何契约与通用探头（<code>scripts/loop_probe.py</code>）都拦不住的才算逃逸，'
            f'<code>tests/test_judgment_cards.py</code> 在单元门禁里对账。</p></section></details>')


def _attach_course_projects(plan, infos):
    """Map courses/projects.json tasks onto course infos so course pages can link back to them.

    Validation of malformed rows stays in render_projects (which fails loudly); here we only
    attach well-formed rows whose course exists and is visible.
    """
    conf = plan.projects_conf
    if not conf or not plan.projects_out:
        return
    data = load_declared_data(plan.root, conf["source"], "projects")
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


def render_course_page(plan, info, categories, assignments, infos=None):
    cid, out = info["id"], plan.course_out[info["id"]]
    title = info["title"]
    names = {cid_: title_ for cid_, title_, _ in categories}
    category = names.get(assignments.get(cid, ""), library.UNCATEGORIZED[1])
    steps = info["steps"]
    back = rel_url(out, plan.course_index_out)
    tier, tier_meaning = difficulty_text(info["load"])
    cover = cover_src(plan, out, cid)
    cover_html_ = (f'<img src="{escape(cover, quote=True)}" '
                   f'alt="{escape(title)} 成品渲染" loading="lazy">' if cover else "")
    header = [f'<p class="small"><a href="{escape(rel_url(out, "index.html"), quote=True)}">首页</a> / '
              f'<a href="{escape(back, quote=True)}">{escape(plan.page_titles["courses"])}</a> / {escape(category)}</p>',
              f"<h1>{escape(title)}</h1>"]
    if info["subtitle"]:
        header.append(f'<p class="lede">{escape(info["subtitle"])}</p>')
    chips = [category, f'{tier} · {tier_meaning}', f'{steps} 步', f'{len(info["chapters"])} 章',
             f'操作量 {info["load"]}']
    note = library.status_label(info)
    if note:
        chips.append(note)
    if info["number"]:
        chips.append(f'No. {info["number"]}')
    header.append('<ul class="chips">' + "".join(f"<li>{escape(c)}</li>" for c in chips) + "</ul>")
    if info.get("selection"):
        header.append(render_selection_callout(info))
    if info["summary"]:
        header.append(f"<p>{escape(info['summary'])}</p>")
    if cover:
        top = f'<div class="detail-hero"><div>{cover_html_}</div><div>{"".join(header)}</div></div>'
    else:
        top = "".join(header)
    online = plan.online.get(cid, [])
    releases = plan.releases.get(cid, [])
    parts = [top]
    if info["broken"]:
        parts.append('<p class="small">课程源无法解析，只列出占位页面。</p>')
    if info.get("selection"):
        parts.append(render_selection(plan, info, info["selection"]))

    # Learning goals derived from chapter results (real course source text)
    if info["chapters"]:
        goals = []
        for chapter in info["chapters"]:
            text = chapter["result"] or chapter["prep"] or chapter["title"]
            goals.append(f'<li><strong>{escape(chapter["title"] or "章节")}</strong>：{escape(text)}</li>')
        parts.append(f'<section id="learning-goals"><h2>学习目标</h2><div class="goals"><p>完成 {len(info["chapters"])} 个章节、'
                     f'{steps} 步操作，独立复现「{escape(title)}」。每章完成后应得到：</p>'
                     f'<ul>{"".join(goals)}</ul></div></section>')

    # Chapters come before the start links: a learner can judge what the course teaches
    # without opening the player. Chapter 1 is open; every other summary shows its real
    # chapter result/prep excerpt from the course source.
    if info["chapters"]:
        chapter_html = []
        for index, chapter in enumerate(info["chapters"], 1):
            inner = []
            if chapter["prep"]:
                inner.append(f'<p class="small">{escape(chapter["prep"])}</p>')
            rows = []
            for number, step in enumerate(chapter["steps"], 1):
                sid = f"step-{index}-{number}"
                cmd = f' <code>{escape(str(step["cmd"]))}</code>' if step["cmd"] != "" else ""
                obj = f' <span class="small">{escape(str(step["object"]))}</span>' if step["object"] else ""
                rows.append(f'<li id="{sid}">{escape(str(step["title"]))}{cmd}{obj}'
                            f'<a class="anchor" href="#{sid}" aria-label="链接到第 {index} 章第 {number} 步">#</a></li>')
            inner.append(f'<ol class="steps">{"".join(rows)}</ol>')
            if chapter["result"]:
                inner.append(f'<p class="small">结果：{escape(chapter["result"])}</p>')
            open_attr = " open" if index == 1 else ""
            chapter_name = chapter["title"] or "未命名章节"
            preview = ""
            if index > 1:
                preview_text = chapter["result"] or chapter["prep"] or ""
                if preview_text:
                    prefix = "结果：" if chapter["result"] else ""
                    preview = f'<span class="chapter-preview">{prefix}{escape(preview_text)}</span>'
            chapter_html.append(f'<details id="chapter-{index}"{open_attr}><summary>{index:02d}　{escape(chapter_name)}'
                                f' <small>{len(chapter["steps"])} 步</small>{preview}</summary>{"".join(inner)}</details>')
        parts.append(f'<section id="course-chapters"><h2>课程章节 <small>{len(info["chapters"])} 章 · {steps} 步</small></h2>'
                     f'<div class="chapters">{"".join(chapter_html)}</div></section>')

    parts.append(_course_entries_html(plan, out, cid, info, releases, online))

    # Course learning continues along its learning path (details still live on the course page)
    if infos:
        neighbors = path_neighbors(plan, infos, cid)
        if neighbors and (neighbors["prev"] or neighbors["next"]):
            steps = []
            if neighbors["prev"]:
                prev_id = neighbors["prev"]
                steps.append(f'<a href="{escape(rel_url(out, plan.course_out[prev_id]), quote=True)}">'
                             f'← 上一门：{escape(infos[prev_id]["title"])}</a>')
            if neighbors["next"]:
                next_id = neighbors["next"]
                steps.append(f'<a href="{escape(rel_url(out, plan.course_out[next_id]), quote=True)}">'
                             f'下一门：{escape(infos[next_id]["title"])} →</a>')
            parts.append(f'<p class="small path-next">学习路线《{escape(neighbors["path"]["title"])}》：'
                         + " · ".join(steps) + '</p>')

    related = info.get("projects") or []
    if related:
        project_index = rel_url(out, plan.projects_out)
        cards = []
        for project in related:
            level = f'<span class="badge warn">{escape(project["level"])}</span> ' if project["level"] else ""
            checks = "；".join(escape(item) for item in project["checklist"])
            cards.append(
                f'<article class="release" id="practice-task-{escape(project["id"], quote=True)}">'
                f'<strong><a href="{escape(project_index, quote=True)}#project-{escape(project["id"], quote=True)}">'
                f'{escape(project["title"])} →</a></strong> {level}'
                f'<div><p class="small">{escape(project["goal"])}</p>'
                f'<p class="small">检查条件：{checks}</p></div></article>')
        parts.append('<section id="practice-task"><h2>学完之后的独立实践</h2>'
                     '<p class="small">离开逐步提示，把课程里的方法迁移到自己的变体任务；'
                     '完成后按检查条件逐项自查。</p>' + "".join(cards) + '</section>')
    parts.append('<section><h2>练习检查清单</h2>'
                 '<p class="small">浏览器回放的是 Blender 生成的课程证据，不读取你本机 Blender 的操作，也不做实时评分；'
                 '下面是跟练时自查用的静态清单。</p><ul>'
                 '<li>每一章的“结果”是否与课程描述一致；</li>'
                 '<li>最终模型的比例、对称与开口方向是否正确；</li>'
                 '<li>是否删除了临时参考物体，并保存了 .blend 文件；</li>'
                 '<li>能否不看提示，独立重复关键章节的操作。</li></ul></section>')

    release_html = []
    if online:
        release_html.append('<p class="small">线上发布：产物由课程发布工作流构建并打包，托管在 GitHub Releases；'
                            '下载离线 ZIP 解压后打开 index.html 即可离线跟练。清单见 releases.index.json。</p>')
        for row in online:
            links = " ".join(f'<a href="{escape(url, quote=True)}">{escape(label)}</a>' for label, url in row["links"])
            release_html.append(f'<div class="release"><strong>{escape(row["version"])}</strong> '
                                f'<small>{escape(row["status"])}</small><div>{links}</div></div>')
    if releases:
        ups = "../" * (out.count("/") + 1)
        release_html.append('<p class="small">本机发布包：来自本机 releases/ 目录，仅在本机打开 _site 时有效；'
                            '对外分发请用离线 ZIP 或上方线上发布。</p>')
        for _, version, folder in releases:
            entry = library.release_entry(folder, version)
            links = " ".join(
                f'<a href="{escape(ups + "releases/" + entry["folder"] + "/" + rel, quote=True)}">{escape(label)}</a>'
                for rel, label in entry["files"].items())
            release_html.append(f'<div class="release"><strong>V{escape(version)}</strong> '
                                f'<small>{escape(entry["status"])}</small><div>{links}</div></div>')
    if not release_html:
        release_html.append(f'<p class="small">尚无发布包。本地构建：<code>python studio.py build {escape(cid)}</code>，'
                            f'再 <code>python studio.py pack {escape(cid)} --version V1</code>。</p>')
    parts.append('<section><h2 id="releases">发布包</h2>' + "".join(release_html) + '</section>')

    # Engineering evidence stays complete, but folds after the learning path by default.
    if info.get("judgment"):
        parts.append(render_judgment(info, info["judgment"]))

    description = info["summary"] or info["subtitle"] or None
    return render_shell(plan, out, title, "\n".join(parts), source=f"courses/{cid}/{cid}.json",
                        description=description)


# ---------------------------------------------------------------------------
# Portal pages: paths, projects, practice center, practice course page, dev hub
# ---------------------------------------------------------------------------
def load_declared_data(root, source, origin):
    path = root / normalize(source)
    if not path.is_file():
        raise ValueError(f"site.json: {origin} source not found: {source}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError) as error:
        raise ValueError(f"{origin}: unreadable {source} ({error})") from error
    if not isinstance(data, dict) or data.get("schema") != 1:
        raise ValueError(f"{origin}: {source} schema must be 1")
    return data


def _check_course_ref(infos, cid, origin):
    info = infos.get(cid)
    if info is None or info["hidden"]:
        raise ValueError(f"{origin}: unknown or hidden course {cid!r}")
    return info


def render_paths(plan, infos, categories, assignments):
    out = plan.paths_out
    conf = plan.paths_conf
    title = plan.page_titles["paths"]
    data = load_declared_data(plan.root, conf["source"], "paths")
    rows = data.get("paths")
    if not isinstance(rows, list) or not rows:
        raise ValueError("paths: paths must be a non-empty list")
    seen = set()
    blocks = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("paths: every path must be an object")
        pid = row.get("id")
        if not isinstance(pid, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", pid) or pid in seen:
            raise ValueError(f"paths: invalid or duplicate path id {pid!r}")
        seen.add(pid)
        for key in ("title", "summary"):
            if not isinstance(row.get(key), str) or not row[key].strip():
                raise ValueError(f"paths: {pid} needs a non-empty {key}")
        course_ids = row.get("courses")
        if not isinstance(course_ids, list) or not course_ids:
            raise ValueError(f"paths: {pid} needs a non-empty courses list")
        level = row.get("level") if isinstance(row.get("level"), str) else ""
        items = []
        for cid in course_ids:
            info = _check_course_ref(infos, cid, f"paths: {pid}")
            href = rel_url(out, plan.course_out[cid])
            tier, meaning = difficulty_text(info["load"])
            items.append(
                f'<li><div class="path-item"><h3><a href="{escape(href, quote=True)}">{escape(info["title"])}</a></h3>'
                f'<p class="small">{escape(info["subtitle"] or info["summary"] or "")}</p>'
                f'<ul class="chips"><li>{escape(tier)} · {escape(meaning)}</li><li>{info["steps"]} 步</li>'
                f'<li>{len(info["chapters"])} 章</li></ul></div></li>')
        level_chip = f'<span class="badge warn">{escape(level)}</span> ' if level else ""
        note = f'<p class="small">{escape(row["note"])}</p>' if isinstance(row.get("note"), str) and row["note"] else ""
        blocks.append(f'<section class="path" id="path-{escape(pid, quote=True)}">'
                      f'<h2>{escape(row["title"])}</h2><p>{level_chip}{escape(row["summary"])}</p>'
                      f'<ol class="path-list">{"".join(items)}</ol>{note}</section>')
    body = (f'<h1>{escape(title)}</h1>'
            '<p class="lede">按方向循序跟练：先建立基本操作，再逐步掌握更复杂的结构。路径只串联现有正式课程，'
            '每门课的步骤、难度与章节都从课程源自动派生。</p>'
            + "".join(blocks))
    return render_shell(plan, out, title, body, source=conf["source"], main_class="wide",
                        description=conf.get("description"))


def render_projects(plan, infos, categories, assignments):
    out = plan.projects_out
    conf = plan.projects_conf
    title = plan.page_titles["projects"]
    data = load_declared_data(plan.root, conf["source"], "projects")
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
        f'离线包与工程文件在 <a href="{escape(course_href, quote=True)}#start-learning">课程详情</a> 下载。</p>')
    return render_shell(plan, out, f"在线跟练：{title}", body, source=None,
                        description=f"{title} 在线跟练：当前版本 {mirror['version']}，"
                                    f"{info['steps']} 步 {len(info['chapters'])} 章；播放器上方可切换已发布课程。",
                        main_class="wide learn-page")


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


def _doc_group_title(plan, out):
    """Nav group label for a doc page, or None for learner-facing pages."""
    primary_targets = set()
    for group in plan.manifest.get("nav", []):
        if not group.get("primary"):
            for item in group.get("items", []):
                try:
                    target, _ = plan.nav_target(item)
                except ValueError:
                    continue
                if target == out:
                    return group.get("title") or "文档"
        else:
            for item in group.get("items", []):
                try:
                    primary_targets.add(plan.nav_target(item)[0])
                except ValueError:
                    continue
    if out in primary_targets or out == plan.home_out or out == "learn/index.html":
        return None
    return "工程档案"


def _doc_description(plan, source, entry, title, text):
    """Per-document meta description so public docs do not all share the site tagline."""
    if entry.get("description"):
        return entry["description"].strip()
    lead = markdown_lead(text, limit=116)
    if lead:
        sep = "" if lead.startswith(title) else "："
        return f"{title}{sep}{lead}"
    fallback = plan.manifest.get("description") or plan.manifest.get("tagline") or ""
    return f"{title} — {fallback}" if fallback else title


def render_dev_index(plan):
    out = plan.dev_out
    conf = plan.dev_conf
    title = plan.page_titles["dev"]
    records = []
    by_out = {}
    for source, doc_out, entry in plan.docs:
        if doc_out == "learn/index.html" or doc_out == out:
            continue
        path = plan.root / source
        desc = entry.get("nav") or ""
        if not desc and path.is_file():
            desc = markdown_lead(path.read_text(encoding="utf-8"))
        if not desc:
            desc = entry.get("title") or "仓库中的工程文档。"
        rec = {"source": source, "out": doc_out,
               "title": plan.titles.get(doc_out) or entry.get("title") or doc_out,
               "desc": desc, "entry": entry}
        records.append(rec)
        by_out[doc_out] = rec

    used = set()
    groups = []
    for group in plan.manifest.get("nav", []):
        if group.get("primary"):
            continue
        items = []
        for item in group.get("items", []):
            try:
                target, _ = plan.nav_target(item)
            except ValueError:
                continue
            if target in by_out and target not in used:
                items.append(by_out[target])
                used.add(target)
        if items:
            groups.append((f'{group.get("title") or "文档"}文档', items))
    rest = [rec for rec in records if rec["out"] not in used]
    if rest:
        groups.append(("更多工程档案", rest))

    group_blocks = []
    for idx, (group_title, items) in enumerate(groups, 1):
        kind = {"更多工程档案": "档案"}.get(group_title, group_title[:-2] if group_title.endswith("文档") else group_title)
        cards = []
        for rec in items:
            cards.append(
                f'<article class="doc-card"><p class="doc-meta"><span class="doc-kind">{escape(kind)}</span>'
                f'<code>{escape(rec["source"])}</code></p>'
                f'<h3><a href="{escape(rel_url(out, rec["out"]), quote=True)}">{escape(rec["title"])}</a></h3>'
                f'<p class="doc-desc">{escape(rec["desc"])}</p></article>')
        lead = ""
        if idx == 1:
            lead = '<p class="small">先看架构与发布边界，再看参考速查；全部页面由仓库 Markdown 自动派生。</p>'
        group_blocks.append(
            f'<section class="doc-group"><h2>{escape(group_title)} <small>{len(items)} 篇</small></h2>{lead}'
            f'<div class="doc-grid">{"".join(cards)}</div></section>')

    repo = plan.manifest.get("repository")
    actions = [f'<a class="btn primary" href="{escape(rel_url(out, "index.html"), quote=True)}">← 返回首页</a>',
               f'<a class="btn" href="{escape(rel_url(out, plan.course_index_out), quote=True)}">浏览课程库</a>']
    repo_html = ""
    if repo:
        repo_url = f"https://github.com/{repo}"
        actions.append(f'<a class="btn" href="{escape(repo_url, quote=True)}">GitHub 源码</a>')
        repo_html = (f'<p class="doc-foot">源代码与问题反馈：<a href="{escape(repo_url, quote=True)}">{escape(repo)}</a>'
                     f' · <a href="{escape(repo_url + "/issues", quote=True)}">Issues</a>'
                     f' · 所有工程文档均可在仓库中直接编辑。</p>')
        if (plan.root / "docs/INDEX.md").is_file():
            repo_html += (f'<p class="doc-foot">文档状态与职责表：'
                          f'<a href="{escape(repo_url + "/blob/master/docs/INDEX.md", quote=True)}">docs/INDEX.md</a>'
                          f'（仓库源；站点目录已统一到本页，旧入口跳转到这里）。</p>')
    stats = [f'<li><b>{len(records)}</b> 篇文档</li>', f'<li><b>{len(groups)}</b> 个分组</li>',
             '<li>仓库 Markdown 自动派生</li>']
    body = (f'<header class="hub-head"><p class="eyebrow">开发者 · 工程文档</p>'
            f'<h1>{escape(title)}</h1>'
            f'<p class="lede">{escape(conf.get("description") or "面向开发者和贡献者的工程文档：架构边界、站点派生、发布管线、命令参考与贡献指南。")}</p>'
            f'<div class="hub-actions">{"".join(actions)}</div>'
            f'<ul class="hub-stats">{"".join(stats)}</ul></header>'
            + "".join(group_blocks) + repo_html)
    return render_shell(plan, out, title, body, main_class="wide",
                        description=conf.get("description") or f"{title}：按开发者与参考分组浏览全部工程文档。")

def doc_pager(plan, index, out):
    """Previous / next links across the docs order declared in site.json."""
    cells = []
    if index > 0:
        prev_out = plan.docs[index - 1][1]
        cells.append(f'<a href="{escape(rel_url(out, prev_out), quote=True)}">← 上一篇：'
                     f'{escape(plan.titles.get(prev_out, prev_out))}</a>')
    else:
        cells.append("<span></span>")
    if index + 1 < len(plan.docs):
        next_out = plan.docs[index + 1][1]
        cells.append(f'<a href="{escape(rel_url(out, next_out), quote=True)}">下一篇：'
                     f'{escape(plan.titles.get(next_out, next_out))} →</a>')
    return f'<nav class="pager" aria-label="上一篇与下一篇">{"".join(cells)}</nav>'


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
def _is_text(value):
    return isinstance(value, str) and bool(value.strip())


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
    for key in ("featured", "directions"):
        if key in home:
            values = home[key]
            if not isinstance(values, list) or not all(isinstance(v, str) and v.strip() for v in values):
                raise ValueError(f"site.json: home.{key} must be a list of strings")
    for key in ("why", "flow", "practice_features"):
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
    if plan.paths_out:
        pages[plan.paths_out] = render_paths(plan, infos, categories, assignments)
    if plan.projects_out:
        pages[plan.projects_out] = render_projects(plan, infos, categories, assignments)
    if plan.practice_out:
        pages[plan.practice_out] = render_practice_index(plan, infos, categories, assignments)
        for cid, mirror in sorted(plan.mirror.items()):
            info = infos.get(cid)
            if info is None or info["hidden"] or cid not in plan.course_out:
                continue
            if mirror["state"] == "ready":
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
    for source in (plan.paths_conf.get("source") if plan.paths_conf else None,
                   plan.projects_conf.get("source") if plan.projects_conf else None):
        if source:
            key = normalize(source)
            inputs[key] = sha256((root / key).read_bytes()).hexdigest()
    if (root / "courses" / library.CATALOG).is_file():
        inputs[f"courses/{library.CATALOG}"] = sha256((root / "courses" / library.CATALOG).read_bytes()).hexdigest()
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
