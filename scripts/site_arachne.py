"""Independent portfolio of Arachne work, not a Blender course or release manifest."""
from hashlib import sha256
from html import escape
import json
import re
from pathlib import Path

from site_common import register_asset, rel_url, render_shell
import arachne_full_player
import arachne_scene_presentation
from attribution_display import render_attribution_summary, render_attribution_details

CATALOG = "docs/media/arachne/catalog.json"
ASSET_ROOT = "docs/media/arachne"
REQUIRED = frozenset(("poster.png", "landscape.mp4", "portrait.mp4", "player.html",
                      "player.css", "player.js", "lesson-steps.js", "scene.arcd",
                      "tutorial.zip", "source.zip"))
OPTIONAL = frozenset(("gui-practice.zip", "cover.webp"))


def scene_cover(item):
    """Card image: the composed 1200x675 cover when registered, else the 4:3 viewport poster.

    poster.png is a 960x720 export with no typography; in a 16:9 slot it read as a different
    product next to the Blender covers. cover.webp is composed with the same tool and the same
    type scale, so a scene card and a Blender card share one grammar until the scene films get
    their own 16:9 title cards.
    """
    return "cover.webp" if "cover.webp" in (item.get("files") or {}) else "poster.png"


def scene_cover_url(plan, out, item):
    """The preferred actual full player's frame zero is the single visible cover.

    Legacy archives without a registered frame retain their historical card.
    A staged production cover already belongs to the generated file map,
    never register it as an independent repository asset.
    """
    preferred = arachne_full_player.preferred_entry(getattr(plan, "gallery_full", {}).get(item["id"], []))
    if preferred is not None and preferred.get("cover") is not None:
        return rel_url(out, preferred["coverOut"])
    return register_asset(plan, out, f"{ASSET_ROOT}/{item['id']}/{scene_cover(item)}")


def read_gallery(root, conf):
    """Fail closed on missing, escaping, or altered media. The filenames are fixed roles."""
    if not conf:
        return []
    if conf.get("source") != CATALOG:
        raise ValueError(f"site.json: gallery.source must be {CATALOG}")
    root = Path(root).resolve()
    base = root / ASSET_ROOT
    if not base.is_dir() or not base.resolve().is_relative_to(root):
        raise ValueError("gallery: invalid asset root")
    catalog = root / CATALOG
    if catalog.is_symlink():
        raise ValueError("gallery: linked catalog not allowed")
    doc = json.loads(catalog.read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or doc.get("schema") != 1 or not isinstance(doc.get("works"), list):
        raise ValueError("gallery: invalid catalog schema")
    seen = set()
    for item in doc["works"]:
        if not isinstance(item, dict):
            raise ValueError("gallery: invalid work")
        wid = item.get("id")
        if not isinstance(wid, str) or not re.fullmatch(r"n[0-9]{2,3}", wid) or wid in seen:
            raise ValueError(f"gallery: invalid or duplicate id {wid}")
        seen.add(wid)
        for key in ("title", "subtitle", "description", "geometry"):
            if not isinstance(item.get(key), str) or not item[key].strip():
                raise ValueError(f"gallery: {wid} missing {key}")
        if any(type(item.get(k)) is not int or item[k] <= 0 for k in ("chapters", "parts")):
            raise ValueError(f"gallery: {wid} invalid part/chapter count")
        if type(item.get("duration")) not in (int, float) or not 0 < item["duration"] < 300:
            raise ValueError(f"gallery: {wid} invalid duration")
        roles = item.get("files")
        if not isinstance(roles, dict) or not REQUIRED <= roles.keys() or roles.keys() - REQUIRED - OPTIONAL:
            raise ValueError(f"gallery: {wid} missing/unknown asset role")
        for name, record in roles.items():
            rel = f"{ASSET_ROOT}/{wid}/{name}"
            p = root / rel
            if p.is_symlink() or not p.is_file() or not p.resolve().is_relative_to(base.resolve()):
                raise ValueError(f"gallery: missing/escaping asset {rel}")
            content = p.read_bytes()
            if (not isinstance(record, dict) or type(record.get("size")) is not int
                    or record["size"] != len(content) or record.get("sha256") != sha256(content).hexdigest()):
                raise ValueError(f"gallery: asset mismatch {rel}")
        # Exact archived player is the only scripted gallery page. All media are local.
        html = (base / wid / "player.html").read_text(encoding="utf-8")
        if (re.findall(r'<script\s+src="([^"]+)"', html) != ["lesson-steps.js", "player.js"]
                or html.count("<script") != 2 or 'href="tutorial.zip"' not in html
                or 'src="portrait.mp4"' not in html or 'href="../../../../arachne/index.html"' not in html
                or re.search(r'<(?:script|iframe|video|img|source)\b[^>]*\bsrc\s*=\s*["\'](?:https?:|//)', html, re.I)):
            raise ValueError(f"gallery: invalid offline player {wid}")
    return doc["works"]


def ordered_works(works):
    """Scenes keep the id order the catalog declares (n19, n20, n21 …).

    The catalog is append-only, so reversing it (newest first) also silently flipped the
    course-catalog group and the gallery page away from the declared order. Sort by id so
    both surfaces read the same way and a new work lands where it is written in the catalog.
    """
    return sorted(works, key=lambda item: item["id"])


def detail_output(wid):
    """One page per work; the course-library card lands here instead of a shared gallery."""
    return f"arachne/{wid}/index.html"


def _full_films(plan, out, item):
    """Verified full films only. The archived chapter clip is never advertised as a full film."""
    e = escape
    rows = getattr(plan, "gallery_full", {}).get(item["id"], [])
    parts = []
    for entry in rows:
        r = entry["row"]
        orientation = "横屏" if r["format"] == "landscape" else "竖屏"
        minutes, seconds = divmod(int(r["durationSeconds"]), 60)
        duration = f"{minutes}:{seconds:02d}"
        download = e(entry["download"], quote=True)
        release = e(r["url"], quote=True)
        poster = (f' poster="{e(rel_url(out, entry["coverOut"]), quote=True)}"'
                  if entry.get("cover") is not None else "")
        player = (f'<video class="arachne-full-video" controls preload="none" playsinline aria-label="{e(item["title"])}完整逐件{orientation}" src="{e(rel_url(out, entry["out"]), quote=True)}"{poster}></video>'
                  if entry["mirror"] else '<p class="note">尚未准备网站视频镜像，请直接下载 MP4 使用本地播放器。</p>')
        material_annex = r["totalSteps"] == item["parts"] + 1
        state_label = (f'{item["parts"]} 件 + 1 材质派生态' if material_annex else f'{r["totalSteps"]} 步')
        annex_note = '末态是独立材质派生与原生导入，不是新增部件或已验证 GUI 操作。' if material_annex else ""
        parts.append(f'<details class="arachne-downloads"><summary>完整逐件 · {orientation} · {duration} · {state_label}</summary>{player}<p class="note">真实原生几何按部件顺序派生的完整影像；不是真实历史 GUI 录屏。不使用旧短片章轴。{annex_note}</p><div class="cta-row"><a class="btn small" href="{download}">下载完整 MP4</a><a class="btn small" href="{release}">查看发布与证据</a></div></details>')
    rendered = "".join(parts) if parts else '<p class="note">完整逐件成片：尚无已核验的当前版本公开发布。</p>'
    return rendered, arachne_full_player.ready_entries(rows)


def _downloads(plan, out, item):
    """Every archive role of this work, registered and linked from its own detail page."""
    e = escape

    def a(name):
        return e(register_asset(plan, out, f"{ASSET_ROOT}/{item['id']}/{name}"), quote=True)

    for name in item["files"]:
        a(name)
    proof = (f'<a class="btn small" href="{a("gui-practice.zip")}" download>拱肋 GUI 小课</a>'
             if "gui-practice.zip" in item["files"] else "")
    return (f'<div class="cta-row"><a class="btn small" href="{a("scene.arcd")}" download>原生 ARCD</a>'
            f'<a class="btn small" href="{a("landscape.mp4")}">横屏视频</a>'
            f'<a class="btn small" href="{a("portrait.mp4")}">竖屏视频</a>'
            f'<a class="btn small" href="{a("tutorial.zip")}" download>跟练 ZIP</a>'
            f'<a class="btn small" href="{a("player.html")}">历史窄窗版</a>'
            f'<a class="btn small" href="{a("source.zip")}" download>源码与证据</a>{proof}</div>')


def render_detail(plan, out, item):
    """One scene's own page: site chrome, the existing Studio player, and that work's evidence.

    The player is the derived ``view.html`` embedded through its header-less variant; this
    page never reimplements it. Downloads, films and the verification range stay per work, so
    a shared template cannot flatten three different claims into one sentence.
    """
    wid = item["id"]
    e = escape
    online = e(rel_url(out, arachne_scene_presentation.online_output(wid)), quote=True)
    embed = e(rel_url(out, arachne_scene_presentation.embed_output(wid)), quote=True)
    full_entry, ready = _full_films(plan, out, item)
    attribution = getattr(plan, "attributions", {}).get(wid)
    crumb = (f'<p class="small"><a href="{e(rel_url(out, plan.course_index_out), quote=True)}#'
             f'{SCENE_GROUP_ID}">← 全部课程 · {SCENE_GROUP_TITLE}</a> · '
             f'<a href="{e(rel_url(out, plan.gallery_out), quote=True)}">作品索引</a></p>'
             ) if plan.course_index_out else ""
    film_cta = ""
    archived_player = (f'<div class="scene-frame"><iframe src="{embed}" title="{e(item["title"])} · 在线跟练播放器" loading="lazy" allow="fullscreen"></iframe></div>'
                       f'<p class="small">在线跟练复用这件作品既有的阶段回放页（<a href="{online}">单独打开</a>）；本页只提供站点外壳、实证范围与工程资料。</p>')
    stage = archived_player
    archive_fold = ""
    if ready:
        primary = e(rel_url(out, arachne_full_player.player_output(wid)), quote=True)
        preferred = arachne_full_player.preferred_entry(ready)
        observation = preferred.get("observation")
        observe_link = (f'<a class="btn small" href="{primary}#layout-observation">布局观摩摘要 · {observation["plan"]["durationSeconds"]:g} 秒</a>'
                        if observation is not None else "")
        film_cta = (f'<div class="cta-row"><a class="btn primary" href="{primary}">完整逐件回放 →</a>'
                    f'<a class="btn small" href="{online}">阶段导览</a>{observe_link}</div>')
    else:
        preferred = arachne_full_player.preferred_entry(getattr(plan, "gallery_full", {}).get(wid, []))
        if preferred is not None and preferred.get("cover") is not None:
            if preferred.get("mirror") is not None:
                primary = e(rel_url(out, preferred["out"]), quote=True)
                label = "完整成片（逐件索引暂不可用）"
            else:
                primary = e(preferred["download"], quote=True)
                label = "下载完整 MP4（网站镜像暂不可用）"
            film_cta = (f'<div class="cta-row"><a class="btn primary" href="{primary}">{label} →</a>'
                        f'<a class="btn small" href="{online}">历史阶段导览</a></div>')
    if preferred is not None and preferred.get("cover") is not None:
        # Same verified frame zero as the directory even if the full player is
        # temporarily unavailable. The link names the capability actually present.
        cover_url = e(rel_url(out, preferred["coverOut"]), quote=True)
        stage = (f'<div class="scene-frame"><a class="card-cover scene-cover" href="{primary}">'
                 f'<img src="{cover_url}" alt="{e(item["title"])} · 完整成片首帧" loading="eager"></a></div>')
        archive_fold = f'<details class="arachne-downloads"><summary>历史阶段导览与跟练</summary>{archived_player}</details>'
    body = f'''<section class="arachne-intro scene-detail">{crumb}
<p class="eyebrow">{e(wid.upper())} · {e(item["subtitle"])}</p>
<h1>{e(item["title"])}</h1><p class="lede">{e(item["description"])}</p>
<p class="arachne-meta">{item["parts"]} 件 · 阶段导览 {item["chapters"]} 章 / {item["duration"]:g} 秒 · 横竖屏</p>
{render_attribution_summary(attribution)}
{stage}
{film_cta}
<p class="arachne-evidence">几何与实证范围：{e(item["geometry"])}</p>{full_entry}{archive_fold}
<details class="arachne-downloads" open><summary>工程、成片与离线资料</summary>{_downloads(plan, out, item)}</details>
{render_attribution_details(attribution)}
<p class="note">作品和媒体为此项目的创作实验交付，不自动适用源码 MIT 许可。Arachne 原生工具与上游项目见 <a href="https://github.com/AvroraCL/arachne">AvroraCL/arachne</a>。公开归档仅脱敏本地绝对路径，不修改模型、输入参数与原视频数据。</p>
</section>'''
    return render_shell(plan, out, f'{item["title"]} · {SCENE_GROUP_TITLE}', body, source=CATALOG,
                        description=f'{item["title"]}：{item["description"]} 在线跟练、成片、原生工程与实证范围。')


def render_gallery(plan):
    """Legacy gallery address: an index of the same works, kept so old links keep working.

    Detail material (player, films, downloads, evidence) lives on each work's own page, so this
    page only points there instead of rendering a second copy of the same content.
    """
    out = plan.gallery_out
    e = escape
    cards = []
    for item in ordered_works(plan.gallery_works):
        wid = item["id"]
        cover = e(scene_cover_url(plan, out, item), quote=True)
        detail = e(rel_url(out, detail_output(wid)), quote=True)
        cards.append(f'''<article class="arachne-card" id="{wid}">
  <img src="{cover}" alt="{e(item["title"])}原生场景成品" loading="lazy" width="1200" height="675">
  <div class="arachne-copy"><p class="eyebrow">{e(wid.upper())} · {e(item["subtitle"])}</p>
  <h2><a href="{detail}">{e(item["title"])}</a></h2><p>{e(item["description"])}</p>
  {render_attribution_summary(getattr(plan,"attributions",{}).get(wid))}
  <p class="arachne-meta">{item["parts"]} 件 · 阶段导览 {item["chapters"]} 章 / {item["duration"]:g} 秒</p>
  <div class="cta-row"><a class="btn primary" href="{detail}">进入作品详情 →</a></div></div></article>''')
    title = plan.gallery_conf.get("title") or "原生场景"
    crumb = (f'<p class="small"><a href="{e(rel_url(out, plan.course_index_out), quote=True)}">← 全部课程</a>'
             ' · 原生场景题材</p>') if plan.course_index_out else ""
    body = f'''<section class="arachne-intro">{crumb}<p class="eyebrow">ARACHNE · 原生创作实验</p>
<h1>{e(title)}</h1><p class="lede">从空场景出发，完整创作一个可编辑的三维空间。</p>
<p class="arachne-meta">{len(cards)} 件完整场景 · 横竖屏 · 原生工程与创作配方</p>
<p>原生场景是「全部课程」里的一个题材：和 Blender 课程一样按章节跟练、看参数、下工程，区别只是几何由 Arachne 生成，所以不计入 Blender 课程数。视频是实际阶段检查点导览，不是连续原生键鼠录屏；完整复现使用对应离线教程。</p>
<p class="small">本页保留为旧作品入口的索引。每件作品的在线跟练、成片、下载与实证范围在各自详情页，这里不再重复一份。</p></section>
<div class="arachne-gallery">{"".join(cards)}</div>
<p class="note">作品和媒体为此项目的创作实验交付，不自动适用源码 MIT 许可。Arachne 原生工具与上游项目见 <a href="https://github.com/AvroraCL/arachne">AvroraCL/arachne</a>。公开归档仅脱敏本地绝对路径，不修改模型、输入参数与原视频数据。</p>'''
    return render_shell(plan, out, title, body, source=CATALOG,
                        description="Arachne 完整室内场景索引：每件作品的跟练、成片与原生工程。")


SCENE_GROUP_ID = "cat-scenes"
SCENE_GROUP_TITLE = "原生场景"


def scene_group(plan, out):
    """Render the native-scene subject group for the course catalog.

    Scenes are tutorials with chapters and a portable player, so they belong in the course
    catalog next to the Blender subjects instead of a separate top-level nav entry. Each card
    opens that work's own detail page (player, films, native ARCD, evidence), the way a
    Blender subject card opens its course page. Cards reuse the course-card grammar so a scene
    reads like its sibling subjects: a cover image, title, one-line lede, chips and one action.
    """
    works = ordered_works(plan.gallery_works)
    if not works or not plan.gallery_out:
        return ""
    e = escape
    cards = []
    for item in works:
        wid = item["id"]
        poster = e(scene_cover_url(plan, out, item), quote=True)
        detail = e(rel_url(out, detail_output(wid)), quote=True)
        full_rows = getattr(plan, "gallery_full", {}).get(wid, [])
        ready = arachne_full_player.ready_entries(full_rows)
        # The archived chapter clip is not the full film. Only advertise the
        # full capability actually staged and verified for this build.
        if ready:
            preferred = arachne_full_player.preferred_entry(ready)
            chapters = f'{len(preferred["navigation"]["chapters"])} 章'
            capability = "完整逐件回放"
        else:
            chapters = f'导览 {item["chapters"]} 章'
            if any(row.get("mirror") is not None for row in full_rows):
                capability = "完整逐件视频"
            elif full_rows:
                capability = "完整视频可下载"
            else:
                capability = "章节演示"
        chips = [f'{item["parts"]} 件', chapters, capability]
        cards.append(
            f'<article class="course-card scene-card" data-level="native">'
            f'<a class="card-cover scene-cover" href="{detail}" tabindex="-1" aria-hidden="true">'
            f'<img src="{poster}" alt="" loading="lazy"></a>'
            f'<div class="card-body"><h3><a href="{detail}">{e(item["title"])}</a></h3>'
            f'<p class="card-lede">{e(item["subtitle"])}：{e(item["description"])}</p>'
            f'{render_attribution_summary(getattr(plan,"attributions",{}).get(wid))}'
            f'<ul class="chips">{"".join(f"<li>{e(chip)}</li>" for chip in chips)}</ul>'
            f'<div class="card-foot"><p class="card-meta">原生场景 · Arachne 生成几何</p>'
            f'<p class="card-actions"><a href="{detail}">查看场景 →</a></p></div></div></article>')
    intro = ('几何由 Arachne 原生生成、不经过 Blender 的场景教程：同样按章节跟练、看参数、取工程，'
             '所以和上面三个题材并列，但不计入 Blender 课程数。')
    return (f'<section class="group" id="{SCENE_GROUP_ID}">'
            f'<h2>{SCENE_GROUP_TITLE} <small>{len(cards)} 件</small></h2>'
            f'<p class="small">{e(intro)}</p>'
            f'<div class="course-grid">{"".join(cards)}</div></section>')
