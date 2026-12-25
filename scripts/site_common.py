"""Shared low-level rendering helpers for the static site build.

Page modules (site_home/site_course/site_docs) import these primitives; site_build.py
re-exports the same names so existing imports and tests keep working.
"""
from html import escape
from hashlib import sha256
import json
import posixpath
import re
from urllib.parse import quote

import course_library as library  # noqa: E402  (scripts/ is on sys.path via site_build)
from site_styles import FAVICON_FILE, SITE_CSS
from attribution_display import render_attribution_summary


MARKER = "<!-- Motion Studio site_build.py -->"


from site_markdown import (  # noqa: E402  (single Markdown implementation)
    FENCE, HEADING, HR, LIST_ITEM, markdown_lead, plain,
)


def rel_url(from_out, to_out):
    here = posixpath.dirname(from_out) or "."
    return posixpath.relpath(to_out, here)


def normalize(path):
    return posixpath.normpath(str(path).replace("\\", "/"))


COVER_EXTS = (".webp", ".jpg", ".jpeg", ".png")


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
        links.append(f'<a href="{escape(rel_url(out, courses), quote=True)}">全部课程</a>')
    if plan.presentation_out and out != plan.presentation_out:
        links.append(f'<a href="{escape(rel_url(out, plan.presentation_out), quote=True)}">{escape(plan.page_titles.get("presentation") or "界面预览")}</a>')
    repo = plan.manifest.get("repository")
    if repo:
        links.append(f'<a href="https://github.com/{escape(repo, quote=True)}">GitHub 源码</a>')
    extra = f'<p class="foot-links">{"".join(links)}</p>' if links else ""
    return (f'<footer><div>本页由 <code>site_build.py</code> 从仓库源自动派生，请勿手改。{note}</div>'
            f'{extra}</footer>')


def render_shell(plan, out, title, body, source=None, description=None, noindex=False, main_class="wide", head_extra="", bare=False):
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
    head.append(f'<link rel="icon" type="image/svg+xml" href="{root_rel}{FAVICON_FILE}">')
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
    extra = f"\n{head_extra}" if head_extra else ""
    main_attr = f' class="{escape(main_class, quote=True)}"' if main_class else ""
    chrome = "" if bare else (
        f'<header class="top"><a class="brand" href="{root_rel}index.html">{escape(site_title)}</a>'
        f'{nav_html(plan, out)}</header>\n')
    footer = "" if bare else (_footer_html(plan, out, note) + "\n")
    return f"""<!doctype html>
{MARKER}
<html lang="{escape(lang, quote=True)}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(doc_title)}</title>
{head_html}
<link rel="stylesheet" href="{root_rel}{SITE_CSS}">{extra}
</head>
<body>
{chrome}<main{main_attr}>
{body}
</main>
{footer}</body>
</html>
"""


LEVEL_KEYS = {"入门": "beginner", "进阶": "intermediate", "挑战": "advanced"}


def difficulty_text(load):
    """Learner-facing meaning of the engineering load tiers."""
    tier = library.difficulty(load)
    if tier == "入门":
        return "入门", "认识建模工具"
    if tier == "进阶":
        return "进阶", "能够控制模型形状"
    return "挑战", "能够处理复杂结构"


def title_frame_repo_cover(plan, cid, rel):
    """Verify a frame-provenance override against the exact registered video."""
    path = plan.root / rel
    sidecar = path.with_suffix(path.suffix + ".json")
    if not sidecar.is_file():
        return False
    try:
        row = json.loads(sidecar.read_text(encoding="utf-8"))
        if (row["schema"] != "bams-film-frame-cover-v1" or row["course"] != cid
                or (row["width"], row["height"]) != (1200, 675)
                or type(row["frame"]) is not int or row["frame"] < 0
                or row["coverSha256"] != sha256(path.read_bytes()).hexdigest()
                or not re.fullmatch(r"[0-9a-f]{64}", row["pixelSha256"])):
            return False
        online = (getattr(plan, "online", None) or {}).get(cid, [])
        if online:
            release = online[0]["entry"]
            return (row["release"] == online[0]["version"]
                    and row["sourceVideoSha256"] == release["assets"]["lesson.mp4"]["sha256"])
        for artifact in (getattr(plan, "artifacts_index", None) or {}).get("artifacts", []):
            if artifact["course"] == cid and artifact.get("cover_provenance") == row:
                return True
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False
    return False


def cover_repo_path(plan, cid):
    for ext in COVER_EXTS:
        rel = f"docs/media/covers/{cid}{ext}"
        path = plan.root / rel
        if path.is_file():
            if path.with_suffix(path.suffix + ".json").is_file() and not title_frame_repo_cover(plan, cid, rel):
                continue  # an obsolete claimed exact frame must not override a new release
            return rel
    return None


def title_frame_cover(plan, cid):
    if cid in (getattr(plan, "concept_covers", None) or {}):
        return True
    rel = cover_repo_path(plan, cid)
    return bool(rel and title_frame_repo_cover(plan, cid, rel))


def register_asset(plan, out, rel):
    """Copy a repo image into the output and return its relative URL."""
    if not (plan.root / rel).is_file():
        raise ValueError(f"site.json: referenced image not found: {rel}")
    plan.assets[rel] = True
    return rel_url(out, rel)


def cover_mirror_path(plan, cid):
    """Use the verified Release/Pages poster (already in output) when no repo cover exists."""
    procedural = (getattr(plan, "procedural_covers", None) or {}).get(cid)
    if procedural:
        return procedural
    mirror = (getattr(plan, "mirror", None) or {}).get(cid) or {}
    if mirror.get("state") != "ready":
        return None
    poster = (mirror.get("roles") or {}).get("poster") or {}
    if poster.get("status") != "ok" or not poster.get("name"):
        return None
    return f"practice/{cid}/{poster['name']}"


def cover_src(plan, out, cid):
    exact = (getattr(plan, "concept_covers", None) or {}).get(cid)
    if exact:
        return rel_url(out, exact)
    cover = cover_repo_path(plan, cid)
    if cover and title_frame_repo_cover(plan, cid, cover):
        return register_asset(plan, out, cover)
    # A successfully published new cover is the current visual result. An
    # unbound repository thumbnail may be historical; keep it only as fallback.
    mirror_cover = cover_mirror_path(plan, cid)
    if mirror_cover:
        return rel_url(out, mirror_cover)
    if cover:
        return register_asset(plan, out, cover)
    return None


def cover_html(plan, out, cid, title, category_title, href, eager=False):
    src = cover_src(plan, out, cid)
    if src:
        loading = "" if eager else ' loading="lazy"'
        klass = "card-cover title-frame-cover" if title_frame_cover(plan, cid) else "card-cover"
        return (f'<a class="{klass}" href="{escape(href, quote=True)}" tabindex="-1" aria-hidden="true">'
                f'<img src="{escape(src, quote=True)}" alt=""{loading}></a>')
    # The title already sits in the card's <h3> right below the plate; repeating it here made a
    # cover-less card read its own name twice, a 40-character title wrapping to three lines.
    return (f'<a class="card-cover fallback" href="{escape(href, quote=True)}" tabindex="-1" aria-hidden="true">'
            f'<span>{escape(category_title)}</span></a>')


ENGINE_CHIP = {
    "arachne": "Arachne",
    "blender": "Blender 脚本",
    None: "程序化",
}


def course_card(plan, out, info, categories, assignments, category_title=None, compact=False, outcome=False, eager=False):
    cid = info["id"]
    href = rel_url(out, plan.course_out[cid])
    names = {cid_: title_ for cid_, title_, _ in categories}
    category = category_title or names.get(assignments.get(cid, ""), library.UNCATEGORIZED[1])
    procedural = info.get("kind") == "procedural"
    note = library.status_label(info)
    if procedural:
        # Build events are not manual steps; no DSL practice-load difficulty.
        level_key = "procedural"
        # 引擎单独占一个标签并排在最前：Arachne 课和 Blender 脚本课在卡上必须一眼能分开。
        chips = [ENGINE_CHIP.get(info.get("engine"), ENGINE_CHIP[None]), f'{info["steps"]:,} 次构建']
        if info.get("procedural_ready"):
            chips.extend(("源码同步", "视频教程"))
        else:
            chips.append("成片未核验")
        outcome = False
    else:
        tier, _meaning = difficulty_text(info["load"])
        level_key = LEVEL_KEYS.get(tier, "beginner")
        chips = [tier, f'{info["steps"]} 步', f'{len(info["chapters"])} 章']
        if note:
            chips.append(note)
        releases = plan.releases.get(cid, [])
        if releases:
            chips.append(f'本地 {len(releases)} 个版本')
        online = plan.online.get(cid, [])
        mirror = plan.mirror.get(cid)
        if mirror and mirror["state"] == "ready":
            # "有跟练页" already implies a published online version; one status chip is enough.
            chips.append("有跟练页")
        elif online:
            chips.append(f'线上 {len(online)} 个版本')
    lede = info["subtitle"] or info["summary"]
    # 卡片正文永远带标题。标题帧封面（成片首帧，字已经烧在图上）以前会把 h3 藏成 sr-only，
    # 于是同一排里有的卡正文第一行是标题、有的是"创建"，而且缩略图尺寸下封面上的字只有 10px 左右，
    # 卡片实际上读不到课名。封面是装饰图，课名交给正文，名册才能一眼扫。
    titles = f'<h3><a href="{escape(href, quote=True)}">{escape(info["title"])}</a></h3>' 
    entry = ""
    selection = info.get("selection")
    if selection:
        # Keep card entries to a single action link; the measured comparison lives in
        # the #method-selection table on the course page, not in card/callout intros.
        entry = (f'<p class="method-entry"><a href="{escape(href, quote=True)}#method-selection">'
                 f'{escape(selection["entry"])} →</a></p>')
    # The tier sentence ("能够控制模型形状") is a function of the load tier, so a catalog row of
    # same-tier cards repeats it verbatim and the tier chip already says the same thing. Spend
    # the line on what this course actually produces instead; keep the tier sentence only for
    # courses that have no closing line yet.
    closing = (info.get("closing") or "").strip()
    if not outcome:
        outcome_html = ""
    elif closing:
        outcome_html = (f'<p class="card-outcome" title="{escape(closing, quote=True)}">'
                        f'<span>成品</span>{escape(closing)}</p>')
    else:
        # "学完能" + "能够…" would read "学完能能够…"; when the outcome already starts with 能, use "学完" + "能够…".
        outcome_prefix = "学完" if _meaning.startswith("能") else "学完能"
        outcome_html = f'<p class="card-outcome"><span>{outcome_prefix}</span>{escape(_meaning)}</p>'
    card_meta = f'代码建模 · {escape(category)}' if procedural else f'操作量 {info["load"]} · {escape(category)}'
    if procedural and note:
        card_meta += f' · {escape(note)}'
    lede_html = f'<p class="card-lede">{escape(lede)}</p>' if lede else ""
    credit = render_attribution_summary(getattr(plan, "attributions", {}).get(cid))
    body = (f'<div class="card-body">{titles}{credit}{lede_html}{outcome_html}'
            f'<ul class="chips">{"".join(f"<li>{escape(chip)}</li>" for chip in chips)}</ul>{entry}'
            f'<div class="card-foot"><p class="card-meta">{card_meta}</p>'
            f'<p class="card-actions"><a href="{escape(href, quote=True)}">查看课程 →</a></p></div></div>')
    return (f'<article class="course-card" data-level="{level_key}">{cover_html(plan, out, cid, info["title"], category, href, eager=eager)}{body}'
            f'</article>')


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


def path_neighbors(plan, infos, cid):
    """The path row containing cid plus its previous/next course ids, if any."""
    for row in load_paths_data(plan, infos):
        if cid in row["courses"]:
            index = row["courses"].index(cid)
            prev_id = row["courses"][index - 1] if index > 0 else None
            next_id = row["courses"][index + 1] if index + 1 < len(row["courses"]) else None
            return {"path": row, "prev": prev_id, "next": next_id}
    return None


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


def _is_text(value):
    return isinstance(value, str) and bool(value.strip())
