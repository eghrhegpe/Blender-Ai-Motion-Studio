"""Derive the public scene player from checked archive inputs, never rewriting the archive.

The source player owns frame/commit lookup and media switching.  This layer only
arranges that player and exposes its existing chapter data in the shared Studio
presentation.  It does not reinterpret geometry or invent keyboard evidence.
"""
from html import escape
from pathlib import Path
import re
from urllib.parse import quote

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


def gallery_anchor(item):
    return quote(item["id"], safe="")


def short_page(original, item):
    # It remains in the same directory so the archival runtime's relative
    # video switches and data references keep their original resolved URLs.
    def once(old, new):
        nonlocal original
        if original.count(old) != 1:
            raise ValueError(f"scene online presentation: unexpected archive markup {item['id']}: {old[:40]}")
        original = original.replace(old, new, 1)

    title = escape(item["title"])
    gallery = f'../../../../arachne/index.html#{gallery_anchor(item)}'
    once('/player.html">', '/view.html">')
    original, n = re.subn(r'<meta name="description" content="[^"]*">',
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
         f'<header class="studio-header"><a href="{gallery}">← 返回作品画廊</a>'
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
         f'<a href="{gallery}">返回作品画廊 · {title}</a>')
    once('<script src="player.js"></script>',
         '<script src="player.js"></script>\n<script src="../../../../arachne/scene-player.js"></script>')
    return original
