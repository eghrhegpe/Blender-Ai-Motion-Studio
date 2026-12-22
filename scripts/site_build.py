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
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
import course_library as library  # noqa: E402  (lives beside this script)
import releases_index  # noqa: E402  (validates releases.index.json)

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
                    return f"<{tag}{style}>{self.inline(text)}</{tag}>"

                thead = "".join(cell_html("th", c, k) for k, c in enumerate(head))
                rows = "".join("<tr>" + "".join(cell_html("td", c, k) for k, c in enumerate(row)) + "</tr>"
                               for row in body)
                out.append(f"<table><thead><tr>{thead}</tr></thead><tbody>{rows}</tbody></table>")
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


def load_online_releases(root, rel):
    """Read releases.index.json (site.json: releases_index) -> {course: [view, ...]} newest first.

    A declared but missing file means "no release published yet"; a broken file raises ValueError
    so CI fails loudly instead of silently dropping download links.
    """
    if not rel:
        return {}
    clean = normalize(rel.strip())
    if clean.startswith("../") or clean.startswith("/"):
        raise ValueError(f"site.json: releases_index escapes the repository: {rel}")
    path = root / clean
    if not path.is_file():
        return {}
    index = releases_index.load_index(path)
    grouped = {}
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
        })
    for rows in grouped.values():
        rows.sort(key=lambda row: releases_index.version_key(row["version"]), reverse=True)
    return grouped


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
# Online releases come from the committed manifest; load_online_releases guarantees every
        # referenced course has a source JSON, so no extra course page is needed here.
        self.online = load_online_releases(self.root, manifest.get("releases_index"))
        self.hidden = set()       # catalog entries hidden from the learner-facing index
        self.assets = {}          # repo path -> True (copied to the same relative path)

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


# ---------------------------------------------------------------------------
# HTML shell
# ---------------------------------------------------------------------------
STYLE = """
:root{color-scheme:dark;--bg:#10171e;--panel:#0d1319;--surface:#141f27;--surface2:#121c23;--code:#1b2a33;--pre:#0d151b;--th:#16222b;--line:#24343e;--line2:#2a3a44;--fg:#e9f2f4;--soft:#c3d2d8;--muted:#8fa3ad;--faint:#7f949f;--link:#8ce4db;--lead:#37515b;background:var(--bg);color:var(--fg);font:16px/1.65 system-ui,-apple-system,"Segoe UI","Noto Sans CJK SC","PingFang SC","Microsoft YaHei",sans-serif}
@media (prefers-color-scheme:light){:root{color-scheme:light;--bg:#f6f8fa;--panel:#eaeff3;--surface:#ffffff;--surface2:#fbfdfe;--code:#eceff2;--pre:#f1f4f6;--th:#eaeff3;--line:#d5dde3;--line2:#cfd8df;--fg:#16232b;--soft:#33444e;--muted:#5b6b75;--faint:#66757f;--link:#0b6e66;--lead:#9db3bd}}
*{box-sizing:border-box}body{margin:0}
a{color:var(--link);text-decoration:none}a:hover{text-decoration:underline}a:focus-visible{outline:2px solid currentColor;outline-offset:2px}
header.top{display:flex;flex-wrap:wrap;align-items:baseline;gap:.6rem 1.8rem;padding:1rem clamp(1rem,4vw,2.5rem);border-bottom:1px solid var(--line);background:var(--panel)}
.brand{font-weight:700;letter-spacing:.08em;color:var(--fg);font-size:.92rem}
header.top nav{display:flex;flex-wrap:wrap;gap:.5rem 1.5rem}
header.top nav div{display:flex;flex-wrap:wrap;gap:.35rem .85rem;align-items:baseline}
header.top nav span{color:var(--faint);font-size:.76rem;letter-spacing:.08em}
header.top nav a{font-size:.9rem}header.top nav a[aria-current]{color:var(--fg);font-weight:600}
main{max-width:58rem;margin:0 auto;padding:1.6rem clamp(1rem,4vw,2.5rem) 3rem}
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
.chips{display:flex;flex-wrap:wrap;gap:.4rem;margin:.6rem 0 1rem;padding:0;list-style:none}
.chips li{border:1px solid var(--line2);background:var(--th);border-radius:999px;padding:.12rem .7rem;font-size:.82rem;color:var(--soft)}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(16.5rem,1fr));gap:.9rem;margin:1rem 0}
.card{border:1px solid var(--line2);background:var(--surface);border-radius:.8rem;padding:1rem;display:flex;flex-direction:column;gap:.35rem}
.card h3{margin:0;font-size:1.08rem}.card p{margin:0;color:var(--muted);font-size:.9rem}
.group>h2{margin-top:2rem}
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
@media print{:root{color-scheme:light;--bg:#ffffff;--panel:#ffffff;--surface:#ffffff;--surface2:#ffffff;--code:#f2f2f2;--pre:#f7f7f7;--th:#f2f2f2;--line:#bbbbbb;--line2:#bbbbbb;--fg:#000000;--soft:#222222;--muted:#444444;--faint:#444444;--link:#000000;--lead:#999999}
header.top,footer,.pager,.toc,a.anchor{display:none!important}
main{max-width:none;padding:0}a{text-decoration:underline}
details{border:0;padding:0;margin:.5rem 0;break-inside:avoid}
h2,h3{break-after:avoid}pre{white-space:pre-wrap}}
""".strip()


def nav_html(plan, out):
    groups = []
    for group in plan.manifest.get("nav", []):
        links = []
        for item in group.get("items", []):
            target, label = plan.nav_target(item)
            href = rel_url(out, target)
            current = ' aria-current="page"' if target == out else ""
            links.append(f'<a href="{escape(href, quote=True)}"{current}>{escape(label)}</a>')
        groups.append(f'<div><span>{escape(group["title"])}</span>{"".join(links)}</div>')
    return f'<nav aria-label="站点导航">{"".join(groups)}</nav>' if groups else ""


def _nav_target(self, item):
    if item == self.course_slug or item == f"{self.course_slug}.index":
        courses_conf = self.manifest.get("courses") or {}
        return self.course_index_out, courses_conf.get("title") or "课程目录"
    for source, out, entry in self.docs:
        doc_slug = out[:-len(".html")]
        if item == doc_slug:
            return out, entry.get("nav") or self.titles.get(out, doc_slug)
    raise ValueError(f"site.json: nav item {item!r} does not match a page")


Plan.nav_target = _nav_target


def render_shell(plan, out, title, body, source=None, description=None, noindex=False):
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
    note = f" 源文件：<code>{escape(source)}</code>" if source else ""
    repo = manifest.get("repository")
    if source and repo:
        path = escape(quote(source, safe="/"), quote=True)
        owner = escape(repo, quote=True)
        note += (f' · <a href="https://github.com/{owner}/blob/master/{path}">查看源码</a>'
                 f' · <a href="https://github.com/{owner}/edit/master/{path}">在 GitHub 编辑</a>')
    head_html = "\n".join(head)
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
<main>
{body}
</main>
<footer>本页由 <code>site_build.py</code> 从仓库源自动派生，请勿手改。{note}</footer>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# Derived pages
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


def render_courses_index(plan, infos, categories, assignments):
    out = plan.course_index_out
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
    sections = []
    for cid, title, description in [*categories, uncategorized]:
        items = grouped.get(cid)
        if not items:
            continue
        items = sorted(items, key=lambda item: (item["steps"] == 0, item["rank"], item["load"], item["id"]))
        cards = []
        for info in items:
            href = rel_url(out, plan.course_out[info["id"]])
            steps, load = info["steps"], info["load"]
            chips = [f'{steps} 步', f'操作量 {load}', f'{library.difficulty(load)}', f'{len(info["chapters"])} 章']
            note = library.status_label(info)
            if note:
                chips.append(note)
            releases = plan.releases.get(info["id"], [])
            if releases:
                chips.append(f'本地 {len(releases)} 个版本')
            online = plan.online.get(info["id"], [])
            if online:
                chips.append(f'线上 {len(online)} 个版本')
            lede = info["subtitle"] or info["summary"] or info["id"]
            entry = ""
            selection = info.get("selection")
            if selection:
                sentence = library.contrast_sentence(info.get("contrast"))
                entry = (f'<p class="method-entry"><a href="{escape(href, quote=True)}#method-selection">'
                         f'{escape(selection["entry"])} →</a>'
                         + (f'<br><span class="small">{escape(sentence)}</span>' if sentence else "") + "</p>")
            cards.append(f'<article class="card"><h3><a href="{escape(href, quote=True)}">{escape(info["title"])}</a></h3>'
                         f'<p>{escape(lede)}</p><ul class="chips">'
                         f'{"".join(f"<li>{escape(chip)}</li>" for chip in chips)}</ul>{entry}</article>')
        intro = f'<p class="small">{escape(description)}</p>' if description else ""
        sections.append(f'<section class="group"><h2>{escape(title)} <small>{len(items)} 门</small></h2>{intro}'
                        f'<div class="cards">{"".join(cards)}</div></section>')
    body = (f'<h1>课程目录</h1><p class="small">共 {total} 门课程，按题材分组、组内按操作量从少到多（操作量 = 步数 + 数值输入字符数）。'
            f'数据来自 <code>courses/catalog.json</code> 与各课程源。</p>' + ("".join(sections) or "<p>没有找到课程源。</p>"))
    return render_shell(plan, out, "课程目录", body, source="courses/catalog.json")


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


def render_judgment(info, judgment):
    """Render the expert-layer judgment cards (gate -> signal -> decision -> failure)."""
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
        if card.get("probe"):
            loop = card["probe"]["boundary_loop"]
            probe = (f'<p class="small">探头：第 {card["probe"]["after_chapter"]} 章结束后，'
                     f'<code>{escape(card["probe"]["object"])}</code> 的边界环须有 {loop["edges"]} 条边、'
                     f'{escape(loop["span_axis"])} 向跨度 {loop["span"]} ± {loop["tol"]} 米'
                     f'（由 <code>scripts/judgment_gate.py</code> 在真实 Blender 导出上实测）。</p>')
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
    return (f'<section aria-labelledby="expert-judgment">'
            f'<h2 id="expert-judgment">专家判断卡 <small>{escape(judgment["title"])}</small></h2>'
            f'<p class="lede">{escape(judgment["lead"])}</p>'
            f'{"".join(cards)}'
            f'<p class="small">口径：判断卡来源为同目录 <code>judgment.json</code>（<code>course_library.load_judgment</code> 校验，'
            f'坏文件直接报错）；每条失效信号对应的负样本变异由 <code>scripts/judgment_gate.py</code> 逐个导出并验收，'
            f'现有几何契约拦不住的由边界环探头拦截，<code>tests/test_judgment_cards.py</code> 在单元门禁里对账。</p></section>')


def render_course_page(plan, info, categories, assignments):
    cid, out = info["id"], plan.course_out[info["id"]]
    title = info["title"]
    names = {cid_: title_ for cid_, title_, _ in categories}
    category = names.get(assignments.get(cid, ""), library.UNCATEGORIZED[1])
    steps = info["steps"]
    back = rel_url(out, plan.course_index_out)
    parts = [f'<p class="small"><a href="{escape(rel_url(out, "index.html"), quote=True)}">首页</a> / '
             f'<a href="{escape(back, quote=True)}">课程目录</a> / {escape(category)}</p>',
             f"<h1>{escape(title)}</h1>"]
    if info["subtitle"]:
        parts.append(f'<p class="lede">{escape(info["subtitle"])}</p>')
    chips = [category, f'{steps} 步', f'操作量 {info["load"]}', f'{len(info["chapters"])} 章', library.difficulty(info["load"])]
    note = library.status_label(info)
    if note:
        chips.append(note)
    if info["number"]:
        chips.append(f'No. {info["number"]}')
    parts.append('<ul class="chips">' + "".join(f"<li>{escape(c)}</li>" for c in chips) + "</ul>")
    if info.get("selection"):
        parts.append(render_selection_callout(info))
    if info["summary"]:
        parts.append(f"<p>{escape(info['summary'])}</p>")
    if info["broken"]:
        parts.append('<p class="small">课程源无法解析，只列出占位页面。</p>')
    if info.get("selection"):
        parts.append(render_selection(plan, info, info["selection"]))
    if info.get("judgment"):
        parts.append(render_judgment(info, info["judgment"]))

    if info["chapters"]:
        chapter_html, toc_rows = [], []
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
            toc_rows.append(f'<li><a href="#chapter-{index}">{index:02d} {escape(chapter_name)}</a> '
                            f'<small>{len(chapter["steps"])} 步</small></li>')
            chapter_html.append(f'<details id="chapter-{index}"{open_attr}><summary>{index:02d}　{escape(chapter_name)}'
                                f' <small>{len(chapter["steps"])} 步</small></summary>{"".join(inner)}</details>')
        parts.append(f'<nav class="toc" aria-label="章节导航"><strong>章节导航</strong><ol>{"".join(toc_rows)}</ol></nav>')
        parts.append(f'<h2>章节 <small>{len(info["chapters"])} 章 · {steps} 步</small></h2>' + "".join(chapter_html))

    online = plan.online.get(cid, [])
    releases = plan.releases.get(cid, [])
    release_html = []
    if online:
        release_html.append('<p class="small">线上发布：产物由自托管 runner 构建并打包，托管在 GitHub Releases；'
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
    parts.append("<h2>发布包</h2>" + "".join(release_html))
    description = info["summary"] or info["subtitle"] or None
    return render_shell(plan, out, title, "\n".join(parts), source=f"courses/{cid}/{cid}.json",
                        description=description)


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


def render_404(plan):
    base = plan.base_url
    home = f"{base}/" if base else "index.html"
    courses = f"{base}/{plan.course_index_out}" if base else plan.course_index_out
    second = plan.docs[1] if len(plan.docs) > 1 else plan.docs[0]
    docs_out = second[1]
    docs_title = plan.titles.get(docs_out) or "文档"
    docs_href = f"{base}/{docs_out}" if base else docs_out
    body = ('<h1>404 · 页面不存在</h1>'
            '<p>你打开的地址没有对应页面，可能是链接过期或路径拼写有误。</p>'
            f'<ul><li><a href="{escape(home, quote=True)}">返回首页</a></li>'
            f'<li><a href="{escape(courses, quote=True)}">浏览课程目录</a></li>'
            f'<li><a href="{escape(docs_href, quote=True)}">阅读文档：{escape(docs_title)}</a></li></ul>')
    return render_shell(plan, "404.html", "页面不存在", body, noindex=True)


def render_sitemap(base_url, outs):
    rows = "\n".join(f"  <url><loc>{escape(f'{base_url}/{rel}')}</loc></url>" for rel in outs)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + rows + "\n</urlset>\n")


def render_robots(base_url):
    return f"User-agent: *\nAllow: /\nSitemap: {base_url}/sitemap.xml\n"


# ---------------------------------------------------------------------------
# Build, receipt, check, write
# ---------------------------------------------------------------------------
def load_manifest(root):
    path = Path(root) / "site.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema") != 1:
        raise ValueError("site.json: schema must be 1")
    if not isinstance(data.get("title"), str) or not data["title"].strip():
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
    if "releases_index" in data and (not isinstance(data["releases_index"], str)
                                     or not data["releases_index"].strip()):
        raise ValueError("site.json: releases_index must be a non-empty string")
    if "description" in data and (not isinstance(data["description"], str) or not data["description"].strip()):
        raise ValueError("site.json: description must be a non-empty string")
    if "base_url" in data and (not isinstance(data["base_url"], str)
                               or not re.fullmatch(r"https?://[^\s/]+(?:/[^\s]*)?", data["base_url"].strip())):
        raise ValueError("site.json: base_url must start with http:// or https://")
    if "repository" in data and (not isinstance(data["repository"], str)
                                 or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", data["repository"])):
        raise ValueError("site.json: repository must look like owner/name")
    return data


def build(root=ROOT, releases_dir=None, use_releases=True):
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
    plan = Plan(root, manifest, releases_dir)

    categories, assignments, displays, metas = category_info(root)
    infos = {cid: course_info(root, cid, displays.get(cid), metas.get(cid)) for cid in plan.course_ids}
    plan.hidden = {cid for cid, info in infos.items() if info["hidden"]}
    for source, out, entry in plan.docs:
        plan.titles[out] = plan.doc_title(source, out, entry)

    files, pages = {}, {}

    # 1) Docs pages (also registers referenced assets)
    for index, (source, out, entry) in enumerate(plan.docs):
        path = root / source
        if not path.is_file():
            raise ValueError(f"site.json: doc source not found: {source}")
        md = Markdown(plan.resolver(source, out))
        body = md.render(path.read_text(encoding="utf-8")) + doc_pager(plan, index, out)
        title = plan.titles[out]
        pages[out] = render_shell(plan, out, title, body, source=source)

    # 2) Course pages + index (after docs so titles are known for nav)
    plan.titles[plan.course_index_out] = (manifest.get("courses") or {}).get("title") or "课程目录"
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
        pages[plan.course_out[cid]] = render_course_page(plan, infos[cid], categories, assignments)
    pages[plan.course_index_out] = render_courses_index(plan, infos, categories, assignments)
    pages["404.html"] = render_404(plan)

    for out, html in pages.items():
        if out in plan.assets:
            raise ValueError(f"output path collision: {out}")
        files[out] = html.encode("utf-8")
    for repo_path in sorted(plan.assets):
        path = root / repo_path
        if not path.is_file():
            raise ValueError(f"linked asset is not a file: {repo_path}")
        files[repo_path] = path.read_bytes()
    if plan.base_url:
        html_pages = sorted(rel for rel in files if rel.endswith(".html") and rel != "404.html")
        files["sitemap.xml"] = render_sitemap(plan.base_url, html_pages).encode("utf-8")
        files["robots.txt"] = render_robots(plan.base_url).encode("utf-8")

    # 3) Content-addressed receipt (no timestamps, so builds are reproducible)
    inputs = {"site.json": sha256((root / "site.json").read_bytes()).hexdigest()}
    for source, _, _ in plan.docs:
        inputs[source] = sha256((root / source).read_bytes()).hexdigest()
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
    online_path = manifest.get("releases_index")
    if online_path and (root / normalize(online_path.strip())).is_file():
        key = normalize(online_path.strip())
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
    parser.add_argument("--check", action="store_true", help="rebuild in memory and compare with the existing output")
    args = parser.parse_args(argv)
    root = args.root.resolve()
    manifest = load_manifest(root)
    out = (args.out or root / manifest.get("output", OUTPUT)).resolve()
    try:
        files = build(root, releases_dir=args.releases, use_releases=not args.no_releases)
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