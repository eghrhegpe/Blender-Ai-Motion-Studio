"""Shared viewer shell and player boot used by offline releases and split online players.

The shell owns the player UI/CSS/JS and consumes a versioned lesson payload
(``schema`` + geometry + step metadata).  Offline builds may inline the payload;
split viewers load the same shell with an external ``lesson.data.js``.
"""
from html import escape
from pathlib import Path
import json

import geometry_pool
import presentation
import render_plan
import theme

SCHEMA = 1
_ENGINE = Path(__file__).parent


def _read(name):
    return (_ENGINE / name).read_text(encoding="utf8")


def shared_css(theme_doc=None):
    """Complete viewer stylesheet for external serving; order matches the offline page."""
    theme_doc = theme_doc if theme_doc is not None else theme.from_meta(None)
    return "\n".join((
        theme.css_text(theme_doc),
        render_plan.web_layout_css(),
        _read("viewer.css"),
        presentation.preferences_css(),
    )) + "\n"


def shell_css_blocks(theme_doc):
    """Inline style blocks used by the standalone offline viewer."""
    return (
        "<style>" + theme.css_text(theme_doc) + "</style>"
        "<style id=\"layout-plan\">" + render_plan.web_layout_css() + "</style>"
        "<style>" + _read("viewer.css") + "</style>"
        "<style>" + presentation.preferences_css() + "</style>"
    )


def _chapter_title(chapters, index):
    item = chapters[index]
    return item.get("title", "") if isinstance(item, dict) else str(item)


def viewer_error_html():
    """Incompatible-data fallback panel; static on offline pages and injected by split players."""
    return (
        '<div id="viewerError" class="viewer-error" role="alert" hidden>'
        '<div class="viewer-error-card"><h2>播放器与课程数据不兼容</h2>'
        '<p class="viewer-error-detail"></p>'
        '<p>请刷新页面，或下载离线课程包后打开 <code>index.html</code>。</p></div></div>'
    )


def viewer_chrome_html(*, title="", start_hint="", rows="", moves_html=""):
    """Viewer header/main chrome shared by offline pages and the split-viewer JS template."""
    return (
        '<header><b>MOTION STUDIO　 /　 BLENDER</b><h1 id="lessonTitle">' + escape(title) +
        '</h1><div class="study-modes" role="group" aria-label="学习模式">' +
        presentation.study_mode_buttons_html() + '</div>'
        '<button id="settingsToggle" class="settings-toggle" aria-expanded="false" aria-controls="playerSettings">播放设置</button>'
        '<select id="jump" aria-label="跳转步骤"></select><span id="progress"></span>'
        '<span id="stepStatus" class="sr-only" role="status" aria-live="polite" aria-atomic="true"></span>\n'
        '<div id="playerSettings" class="settings" role="dialog" aria-label="播放器设置" hidden>\n'
        ' <div class="settings-head"><strong>播放设置</strong><button type="button" id="settingsClose" aria-label="关闭设置">关闭</button></div>\n'
        ' <div class="settings-grid">\n'
        '  <fieldset class="settings-size"><legend>显示字号</legend><div class="seg" role="radiogroup" aria-label="显示字号">' +
        presentation.size_buttons_html() + '</div></fieldset>\n'
        '  <fieldset class="settings-layout"><legend>宽屏布局</legend><div class="seg" role="radiogroup" aria-label="宽屏布局">' +
        presentation.view_layout_buttons_html() + '</div></fieldset>\n'
        '  <label class="settings-field"><span>播放节奏</span><select id="pace" aria-label="播放节奏">' + presentation.pace_options_html() + '</select></label>\n'
        '  <label class="settings-field"><span>播放速度</span><select id="rate" aria-label="速度">' + presentation.rate_options_html() + '</select></label>\n'
        '  <div class="settings-checks">' + presentation.toggle_inputs_html() + '</div>\n'
        ' </div>\n'
        ' <p class="settings-note">设置只保存在本机浏览器，不会修改已发布的课程视频。</p>\n'
        '</div></header>\n'
        '<main><div class="pair">\n'
        '<section><div class="bar"><strong>操作演示</strong><span id="clock"></span></div>\n'
        '<div class="demo"><video id="v" controls playsinline preload="metadata" poster="cover.jpg" src="lesson.mp4"></video></div></section>\n'
        '<section><div class="bar"><strong id="stateLabel">成品预览</strong>\n'
        '<details id="viewMenu" class="view-menu"><summary>视图</summary>'
        '<div class="view-menu-panel" role="group" aria-label="三维视图选项">'
        '<button id="focusMode" aria-pressed="true">自动聚焦</button>'
        '<button id="before">操作前</button><button id="after">操作后</button>'
        '<button id="isolate" aria-pressed="false">单独看</button><button id="wire" aria-pressed="false">线框</button>'
        '<button id="home">复位</button></div></details></div>\n'
        '<div class="stage"><canvas id="model" role="application" tabindex="0" aria-label="三维模型视口" aria-describedby="object help keyboardHelp viewState stepStatus"></canvas>\n'
        '<span id="object"></span><span id="help" role="status">拖动或方向键旋转 · 滚轮或 ± 缩放 · Shift+方向键平移 · 0 复位</span>\n'
        '<svg id="viewAxes" class="view-axes" viewBox="-28 -28 56 56" aria-hidden="true">'
        '<line id="axisXLine" x1="0" y1="0" x2="0" y2="0"></line><line id="axisYLine" x1="0" y1="0" x2="0" y2="0"></line><line id="axisZLine" x1="0" y1="0" x2="0" y2="0"></line>'
        '<circle cx="0" cy="0" r="1.6"></circle>'
        '<text id="axisXLabel" x="0" y="0">X</text><text id="axisYLabel" x="0" y="0">Y</text><text id="axisZLabel" x="0" y="0">Z</text></svg>\n'
        '<span id="keyboardHelp" class="sr-only">键盘操作：方向键旋转，Shift 加方向键平移，加号或等号放大，减号缩小，0 或 Home 复位。</span>\n'
        '<span id="viewState" class="sr-only"></span><span id="viewStatus" class="sr-only" role="status" aria-live="polite" aria-atomic="true"></span></div>\n'
        '<section id="keyHud" class="key-hud" aria-label="当前步骤按键提示">'
        '<div class="key-hud-head"><div class="key-hud-top"><span id="keyHudChapter" class="key-hud-chapter"></span><span id="keyHudMeta" class="key-hud-meta"></span></div>'
        '<strong id="keyHudTitle" class="key-hud-title"></strong></div>'
        '<ol id="keyHudRows" class="key-hud-rows"></ol></section>\n'
        '</section>'
        + presentation.practice_workbench_html() + '</div>\n'
        '<input type="range" id="scrub" min="0" step=".001" value="0" aria-label="共享时间轴">\n'
        '<div class="controls"><div class="step-actions" role="group" aria-label="步骤控制">'
        '<button id="prev">上一步</button><button id="replay">重播本步</button><button id="nextstep">下一步</button></div>'
        '<button id="movesToggle" type="button" aria-haspopup="dialog" aria-controls="movesDialog">出招表</button></div>\n'
        '</div>\n'
        '<nav id="phaseRail" class="phase-rail" aria-label="建模阶段" hidden></nav>\n'
        + moves_html + '\n'
        '<aside>' + rows + '</aside>\n'
        '<footer>空格播放或暂停　·　<span id="startHint">' + escape(start_hint) +
        '</span>　·　左右方向键逐帧查看，黄色提示目标边，橙色为当前选区　·　视频为操作模拟，片尾材质仅供预览</footer></main>\n'
    )


def viewer_document(*, title, chapters, steps, at, lengths, start_hint, layout_id,
                    layout_fp, head="", body_scripts="", error_panel=False, hydrate=False):
    """Assemble the shared viewer markup around a course-specific payload/scripts.

    With ``hydrate=True`` the document is an empty shell: header/main chrome and step
    navigation are rendered at boot from the shared player bundle plus
    ``window.MOTION_LESSON_DATA``.  Offline/standalone pages keep static markup.
    """
    if hydrate:
        chrome = '<header></header><main></main>\n'
    else:
        rows = []
        for i, step in enumerate(steps):
            if i == 0 or step["chapter"] != steps[i - 1]["chapter"]:
                chapter = step["chapter"]
                rows.append(f"<h2>0{chapter + 1}　{escape(_chapter_title(chapters, chapter))}</h2>")
            title_text = escape(step["title"])
            evidence_attr=""
            if "evidenceLevel" in step:
                evidence_attr=f' data-evidence-level="{escape(step["evidenceLevel"],quote=True)}"'
                if step.get("recordedCommand"):
                    evidence_attr+=f' data-recorded-command="{escape(step["recordedCommand"],quote=True)}"'
            rows.append(
                f'<button data-at="{at[i]}" data-d="{lengths[i]}" '
                f'data-keys="{escape(str(step["keys"]).replace("Enter", "回车"), quote=True)}" '
                f'title="{escape(step["title"], quote=True)}"{evidence_attr}>'
                f'<span class="sr-only">{title_text}</span></button>'
            )
        chrome = viewer_chrome_html(
            title=title, start_hint=start_hint, rows="".join(rows),
            moves_html=presentation.moves_dialog_html(steps, chapters))
    error = ""
    if error_panel:
        error = viewer_error_html()
    return (
        '<!doctype html><html lang="zh-CN" data-layout-plan="' + layout_id +
        '" data-layout-fingerprint="' + layout_fp + '"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>' +
        escape(title) + ' · Blender 跟练</title>\n' + head + '\n' +
        chrome + error + '\n' + body_scripts + '</html>'
    )

def player_runtime_js(*, setup_js, stops_js, total_js, steps_js="[]", chapters_js="[]",
                      expect_js="({schema:1,supportedTypes:[],chapters:[]})", materials_js="[]"):
    """The single player boot/runtime source shared by monolithic and split viewers."""
    return (
        "let exercise=null\n" + setup_js + "\n" +
        _read("camera.js") + "\n" + _read("assist.js") + "\n" + _read("viewer.js") + "\n"
        "const list=[...document.querySelectorAll('aside button')],a=document.querySelector('aside'),v=document.querySelector('video')\n"
        "const STEP_META=" + steps_js + "\n"
        "const LESSON_MATERIALS=" + materials_js + "\n"
        "const CHAPTERS=" + chapters_js + "\n"
        "const EXPECT_CONTRACT=" + expect_js + "\n"
        "const stops=" + stops_js + "\n"
        "const pace=document.querySelector('#pace')\n"
        "let i=-1,locked=-1,cursor=0\n"
        "function resetCue(){cursor=stops.findIndex(x=>x>v.currentTime+.04);if(cursor<0)cursor=stops.length}\n"
        "v.addEventListener('seeked',resetCue)\n"
        "function courseShortcut(e){\n"
        " return !e.defaultPrevented&&!e.altKey&&!e.ctrlKey&&!e.metaKey&&!e.shiftKey&&\n"
        "  !document.querySelector('#exam[open]')&&\n"
        "  !e.target?.closest?.('button,input,select,textarea,a[href],video,audio,summary,[contenteditable]:not([contenteditable=\"false\"])')\n"
        "}\n"
        "document.addEventListener('keydown',e=>{\n"
        " if(e.code==='Space'&&courseShortcut(e)){e.preventDefault();if(!e.repeat)v.paused?v.play():v.pause()}\n"
        "})\n"
        "function playVideo(){v.play().catch(e=>{if(e.name!=='AbortError')throw e})}\n"
        "function go(j){locked=-1;v.currentTime=+list[j].dataset.at+.001;playVideo()}\n"
        "list.forEach((el,j)=>el.onclick=()=>go(j))\n"
        "replay.onclick=()=>go(Math.max(0,i))\n"
        "nextstep.onclick=()=>i+1<list.length?go(i+1):v.play()\n"
        "rate.onchange=()=>v.playbackRate=+rate.value\n"
        "const $=id=>document.getElementById(id)\n"
        "$('prev').onclick=()=>go(Math.max(0,i-1))\n"
        "const jumpMenu=$('jump')\n"
        "jumpMenu.add(new Option('步骤目录',-1))\n"
        "list.forEach((b,k)=>jumpMenu.add(new Option(String(k+1).padStart(2,'0')+'　'+b.firstChild.textContent,k)))\n"
        "jumpMenu.onchange=()=>{const j=+jumpMenu.value;jumpMenu.value=-1;if(j<0){v.pause();v.currentTime=0}else go(j)}\n"
        "a.onwheel=e=>{if(Math.abs(e.deltaY)>Math.abs(e.deltaX)){e.preventDefault();a.scrollLeft+=e.deltaY}}\n"
        "const slider=$('scrub')\n"
        "slider.max=" + total_js + "\n"
        "slider.oninput=()=>{v.pause();v.currentTime=+slider.value}\n"
        + _read("moves.js") + "\n" + _read("keyhud.js") + "\n" + _read("practice.js") + "\n"
        "const PRESENTATION_SPEC=" +
        json.dumps(presentation.preferences_config(), ensure_ascii=False, separators=(",", ":")) + "\n"
        + _read("playback.js") + "\n" + _read("matlab.js") + "\n" + _read("lab.js")
    )


def split_player_js():
    """Player bundle that boots from ``window.MOTION_LESSON_DATA`` with a schema guard."""
    chrome = viewer_chrome_html(moves_html=presentation.moves_dialog_html([], [], dynamic=True))
    chrome_js = json.dumps(chrome, ensure_ascii=False).replace("</", "<\\/")
    error_js = json.dumps(viewer_error_html(), ensure_ascii=False).replace("</", "<\\/")
    setup = ("const VIEWER_ERROR=" + error_js + ";\n" +
             r'''const data=window.MOTION_LESSON_DATA
function viewerFail(message){
 let box=document.getElementById('viewerError')
 if(!box){document.body.insertAdjacentHTML('beforeend',VIEWER_ERROR);box=document.getElementById('viewerError')}
 const slot=box.querySelector('.viewer-error-detail')
 if(slot)slot.textContent=message
 box.hidden=false
 for(const el of document.querySelectorAll('header,main'))el.hidden=true
}
function chunkManifestProblem(d){
 const cs=d.chunks
 if(d.schema!==2){if(cs!==undefined&&!Array.isArray(cs))return '课程分块清单无效。';return ''}
 if(!Array.isArray(cs)||!cs.length)return '课程分块清单缺失。'
 let next=0
 for(let k=0;k<cs.length;k++){
  const c=cs[k]
  if(!c||c.index!==k||!Array.isArray(c.steps)||c.steps.length!==2||c.steps[0]!==next||c.steps[1]<=c.steps[0]||c.steps[1]>d.steps.length)
   return '课程分块清单与步骤不一致。'
  if(!c.embedded&&(typeof c.file!=='string'||!c.file))return '课程分块文件缺失。'
  if(c.embedded&&k>=1)return '课程分块嵌入规则无效。'
  next=c.steps[1]
 }
 if(next!==d.steps.length)return '课程分块未覆盖全部步骤。'
 if(!d.chunk_policy||d.chunk_policy.kind!=='r7-progressive'||!d.chunk_policy.id)return '课程分块策略版本不兼容。'
 return ''
}
function lessonProblem(d){
 if(!d||typeof d!=='object'||(d.schema!==1&&d.schema!==2))return '课程数据版本与当前播放器不兼容（需要 schema=1 或 2）。'
 if(typeof d.title!=='string'||!d.title.trim())return '课程数据缺少标题。'
 if(!Array.isArray(d.chapters)||!d.chapters.length)return '课程数据缺少章节。'
 if(!Array.isArray(d.steps)||!d.steps.length)return '课程数据缺少步骤。'
 if(!Array.isArray(d.stops))return '课程数据缺少操作时间点。'
 if(!Number.isFinite(d.total)||d.total<=0)return '课程数据缺少总时长。'
 if(!Array.isArray(d.geometry)||(d.geometry.length!==3&&d.geometry.length!==4))return '课程数据缺少几何快照。'
 if(d.geometry.length===4&&(!d.geometry[0]||typeof d.geometry[0]!=='object'||Array.isArray(d.geometry[0])||!Array.isArray(d.geometry[1])||!Array.isArray(d.geometry[3])))return '课程数据几何池格式无效。'
 const timeline=d.geometry[2]
 if(!timeline||!Number.isFinite(timeline.fps)||!Array.isArray(timeline.steps)||timeline.steps.length!==d.steps.length)
  return '课程步骤数或时间轴与当前播放器不兼容。'
 return ''
}
const problem=lessonProblem(data)||chunkManifestProblem(data)
if(problem){viewerFail(problem);return}
let geometry
try{geometry=data.geometry.length===4?restoreGeometry(data.geometry):data.geometry}
catch(error){viewerFail('课程数据几何池无效。');return}
if(data.preview){try{
 const [pp,pf]=restoreGeometry(data.preview)
 for(const [name,row] of Object.entries(pp||{}))if(!(name in geometry[0]))geometry[0][name]=row
 const last=Array.isArray(data.steps)?data.steps.length-1:-1
 if(last>=0&&Array.isArray(pf)&&pf.length)geometry[1][last]=pf[0]
}catch(error){}}''' + geometry_pool.HYDRATE_JS +
             "\nconst VIEWER_CHROME=" + chrome_js + ";\n" + _read("hydrate.js"))
    return "(function(){\n" + player_runtime_js(
        setup_js=setup, stops_js="data.stops", total_js="data.total", steps_js="data.steps",
        chapters_js="(data.chapters||[])", expect_js="(data.contract||{schema:1,supportedTypes:[],chapters:[]})",
        materials_js="(data.materials||[])") + "\n})();\n"


def lesson_data_js(data):
    """Serialize a lesson payload as an external JS file safe for inline HTML contexts."""
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return "window.MOTION_LESSON_DATA=" + payload.replace("<", "\\u003c") + ";\n"
