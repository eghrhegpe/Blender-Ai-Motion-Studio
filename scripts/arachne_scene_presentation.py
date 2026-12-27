"""Derive the public scene player from checked archive inputs, never rewriting the archive.

The source player owns frame/commit lookup and media switching.  This layer only
arranges that player and exposes its existing chapter data in the shared Studio
presentation.  It does not reinterpret geometry or invent keyboard evidence.
"""
from html import escape
from pathlib import Path
import re

import presentation
import theme as theme_engine
from site_presentation import _load_presentation_themes

HERE = Path(__file__).resolve().parent
THEME_OUT = "arachne/scene-theme.css"
SHORT_CSS_OUT = "arachne/scene-player.css"
SHORT_JS_OUT = "arachne/scene-player.js"


def shared_assets(root):
    theme = _load_presentation_themes(root)[presentation.DEFAULT_THEME]
    css = theme_engine.css_text(theme) + "\n"
    return {
        THEME_OUT: css.encode(),
        SHORT_CSS_OUT: (HERE / "arachne_scene_player.css").read_bytes(),
        SHORT_JS_OUT: (HERE / "arachne_scene_player.js").read_bytes(),
    }


def online_output(wid):
    return f"docs/media/arachne/{wid}/view.html"


def embed_output(wid):
    """Header-less copy of the same derived player, for the detail page's iframe."""
    return f"docs/media/arachne/{wid}/embed.html"


def detail_return(wid):
    """The player links back to its own work page, not to the shared gallery index."""
    return f"../../../../arachne/{wid}/index.html"


def embed_page(derived, title):
    """Drop the player's own page header; the detail page already owns the title.

    Same markup, same scripts, same relative media URLs: only the header block goes, so the
    embedded player does not repeat the work title or offer a back link that would navigate
    inside the frame. Title and description change as well: the viewport is a separate public
    URL, and two public pages must not present themselves with the same metadata.
    """
    reduced, n = re.subn(r'<header class="studio-header">.*?</header>', "", derived, count=1, flags=re.S)
    if n != 1:
        raise ValueError("scene online presentation: missing studio header for embed")
    reduced, n = re.subn(r'<meta name="description" content="[^"]*">',
                         f'<meta name="description" content="{title} · 作品详情页内嵌的阶段回放视口。">',
                         reduced, count=1)
    if n != 1:
        raise ValueError("scene online presentation: missing description for embed")
    reduced, n = re.subn(r'<title>[^<]*</title>', f'<title>{title} · 内嵌播放器</title>', reduced, count=1)
    if n != 1:
        raise ValueError("scene online presentation: missing title for embed")
    return reduced


def short_page(original, item):
    # It remains in the same directory so the archival runtime's relative
    # video switches and data references keep their original resolved URLs.
    def once(old, new):
        nonlocal original
        if original.count(old) != 1:
            raise ValueError(f"scene online presentation: unexpected archive markup {item['id']}: {old[:40]}")
        original = original.replace(old, new, 1)

    title = escape(item["title"])
    back = detail_return(item["id"])
    once('/player.html">', '/view.html">')
    # The player viewport is reachable on its own URL, but the learning entry is the detail
    # page; keeping the viewport out of the index avoids two pages competing for one work.
    original, n = re.subn(r'<meta name="description" content="[^"]*">',
                          '<meta name="robots" content="noindex">\n'
                          f'<meta name="description" content="{title} · Studio 统一主题的原生阶段回放、章节与参数。">',
                          original, count=1)
    if n != 1:
        raise ValueError("scene online presentation: missing description")
    original, n = re.subn(r'<title>[^<]*</title>', f'<title>{title} · 场景教学回放</title>', original, count=1)
    if n != 1:
        raise ValueError("scene online presentation: missing title")
    once('<link rel="stylesheet" href="player.css">',
         '<link rel="stylesheet" href="../../../../arachne/scene-theme.css">\n'
         '<link rel="stylesheet" href="../../../../arachne/scene-player.css">')
    once(f'<h1 class="player-title">{title} · 阶段跟练</h1>',
         f'<header class="studio-header"><a href="{back}">← 返回作品详情</a>'
         f'<span class="studio-brand">MOTION STUDIO / ARACHNE</span><h1>{title}</h1>'
         '<span class="studio-chip">阶段回放</span></header>'
         '<div class="scene-workspace">')
    once('<div class="stage"><video', '<section class="scene-card-panel"><div class="scene-panel-head">操作演示</div><div class="stage"><video')
    once('</video></div>', '</video></div></section>')
    once('<details class="details" id="detailPanel">',
         '<section class="scene-card-panel scene-semantic" aria-label="当前操作"><div class="scene-panel-head">当前操作与参数</div>'
         '<p id="stageName" class="stage-name" aria-live="polite"></p><details class="details" id="detailPanel" open>')
    once('</details>\n<nav aria-label="教程播放控制">\n<span id="stageName" hidden></span>',
         '</details></section></div>\n<nav aria-label="教程播放控制">\n'
         '<div class="row"><label for="sceneChapter">章节</label><select id="sceneChapter" disabled></select></div>')
    once('<a href="tutorial.zip" download style="color:#9bf1dd">下载完整离线跟练包</a>',
         '<a href="tutorial.zip" download>下载完整离线跟练包</a>　<a href="player.html">历史窄窗版</a>')
    once('<a href="../../../../arachne/index.html" style="color:#9bf1dd">返回作品专区</a>',
         f'<a href="{back}">返回作品详情 · {title}</a>')
    once('<script src="player.js"></script>',
         '<script src="player.js"></script>\n<script src="../../../../arachne/scene-player.js"></script>')
    return original
