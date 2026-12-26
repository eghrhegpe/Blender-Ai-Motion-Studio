"""Canonical Presentation System contract shared by the viewer, site preview and tests.

Pure standard library so the static-site builder can import it without Pillow or a GPU stack.
Theme files remain the only source of visual values; this module owns the field names, CSS
variable mapping, high-contrast fallback palette and viewer-preference registry.  Renderers
generate their markup/CSS/config from these declarations instead of keeping private copies.
"""
from html import escape

SCHEMA = 1
THEME_IDS = ("studio", "classroom", "minimal")
DEFAULT_THEME = "studio"
THEME_ROLES = {"studio": "默认", "classroom": "教室", "minimal": "极简"}

COLOR_KEYS = (
    "background", "panel", "surface", "primary", "secondary", "text", "accent",
    "rule", "button", "cap_done", "cap_next", "cap_press", "cap_idle",
    "cap_underline", "on_accent", "highlight", "highlight_text",
)
FONT_KEYS = ("body", "bold", "mono")
TYPOGRAPHY_KEYS = ("scale", "title", "body", "caption")
SHAPE_KEYS = ("radius", "key_radius")

# Theme colour key -> CSS custom-property suffix.  The viewer uses ``--<suffix>``;
# the script-free site preview scopes the same names as ``--p-<suffix>``.
COLOR_CSS_SUFFIX = {
    "background": "bg",
    "panel": "panel",
    "surface": "surface",
    "primary": "primary",
    "secondary": "secondary",
    "text": "text",
    "accent": "accent",
    "rule": "rule",
    "button": "button",
    "cap_done": "cap-done",
    "cap_next": "cap-next",
    "cap_press": "cap-press",
    "cap_idle": "cap-idle",
    "cap_underline": "cap-underline",
    "on_accent": "on-accent",
    "highlight": "highlight",
    "highlight_text": "highlight-text",
}

# Viewer-only high-contrast override; deliberately independent of the exported theme.
HIGH_CONTRAST_COLORS = {
    "background": "#05090b",
    "panel": "#05090b",
    "surface": "#0b1317",
    "primary": "#7dffe6",
    "secondary": "#e6f2f4",
    "text": "#ffffff",
    "accent": "#ffd166",
    "rule": "#d5e6e9",
    "button": "#12303a",
    "cap_done": "#16303a",
    "cap_next": "#0b1317",
    "cap_press": "#7a4a12",
    "cap_idle": "#16303a",
    "cap_underline": "#ffd166",
    "on_accent": "#05090b",
    "highlight": "#124246",
    "highlight_text": "#ffffff",
}

PREF_STORAGE_KEY = "motion-studio:player:v1"
UI_SIZES = (
    {"id": "small", "label": "小", "px": "13px"},
    {"id": "standard", "label": "标准", "px": "15px"},
    {"id": "large", "label": "大", "px": "18px"},
)
DEFAULT_UI_SIZE = "standard"
# (preference key, DOM id, label, default) — IDs stay stable across viewer and preview.
PREF_TOGGLES = (
    {"key": "hints", "id": "optHints", "label": "显示操作提示", "default": True},
    {"key": "keyHud", "id": "optKeyHud", "label": "显示按键 HUD", "default": True},
    {"key": "contrast", "id": "optContrast", "label": "高对比模式", "default": False},
    {"key": "loop", "id": "optLoop", "label": "单步循环", "default": False},
)
RATES = (
    {"value": 0.5, "label": "0.5 ×"},
    {"value": 0.75, "label": "0.75 ×"},
    {"value": 1, "label": "1 ×"},
    {"value": 1.25, "label": "1.25 ×"},
)
DEFAULT_RATE = 1
# Playback rhythm. Continuous is the default; manual pause modes are opt-in only.
PACE_MODES = ("连续播放", "每步暂停", "逐键暂停")
DEFAULT_PACE = 0
# Wide-screen layout: keep both panes or focus one. Narrow screens always stack both.
VIEW_LAYOUTS = (
    {"id": "both", "label": "双栏对照"},
    {"id": "demo", "label": "只看操作演示"},
    {"id": "model", "label": "只看 3D 预览"},
)
DEFAULT_VIEW_LAYOUT = "both"
# Learning modes share one viewer/geometry engine; practice keeps the 3D stage live.
STUDY_MODES = (
    {"id": "watch", "label": "观看"},
    {"id": "practice", "label": "实践"},
)


def color_css_vars(colors, prefix="--"):
    """Return ordered theme colour custom properties for a validated colour dict."""
    return {f"{prefix}{COLOR_CSS_SUFFIX[key]}": colors[key] for key in COLOR_KEYS}


def high_contrast_css_vars(prefix="--"):
    return {f"{prefix}{COLOR_CSS_SUFFIX[key]}": HIGH_CONTRAST_COLORS[key] for key in COLOR_KEYS}


def preferences_config():
    """JSON-serialisable runtime contract embedded into the real viewer page."""
    defaults = {"uiSize": DEFAULT_UI_SIZE}
    for toggle in PREF_TOGGLES:
        defaults[toggle["key"]] = toggle["default"]
    defaults["rate"] = DEFAULT_RATE
    defaults["pace"] = DEFAULT_PACE
    defaults["viewLayout"] = DEFAULT_VIEW_LAYOUT
    return {
        "storageKey": PREF_STORAGE_KEY,
        "uiSizes": [item["id"] for item in UI_SIZES],
        "rates": [item["value"] for item in RATES],
        "paces": list(range(len(PACE_MODES))),
        "viewLayouts": [item["id"] for item in VIEW_LAYOUTS],
        "defaults": defaults,
    }


def preferences_css():
    """Viewer CSS for UI size and high contrast, derived from the same registry."""
    lines = [f'html[data-ui-size="{item["id"]}"]{{font-size:{item["px"]}}}' for item in UI_SIZES]
    decls = ";".join(f"{name}:{value}" for name, value in high_contrast_css_vars().items())
    lines.append(f'html[data-contrast="high"]{{{decls}}}')
    return "\n".join(lines)


def rate_label(value):
    return next((item["label"] for item in RATES if item["value"] == value), f"{value:g} ×")


def pace_options_html():
    """Playback rhythm options; the first (continuous) option is the HTML default."""
    out = []
    for index, label in enumerate(PACE_MODES):
        selected = " selected" if index == DEFAULT_PACE else ""
        out.append(f'<option value="{index}"{selected}>{escape(label)}</option>')
    return "".join(out)


def moves_dialog_html(steps, chapters, *, dynamic=False):
    """Viewer ``出招表`` dialog rendered from the existing control-table-derived step fields.

    ``steps`` are compiled lesson steps (``chapter``, ``title``, ``keys``, ``hints``);
    ``chapters`` are the course chapter rows.  No course JSON or new metadata is required.
    With ``dynamic=True`` the chapter groups and step rows are left empty so a split viewer
    can hydrate them from ``lesson.data.js`` instead of storing the same step text twice.
    """
    if dynamic:
        titles, sections = [], []
        kicker = "按键速查"
    else:
        titles = [item.get("title") if isinstance(item, dict) else str(item) for item in chapters]
        grouped = [[] for _ in titles]
        for index, step in enumerate(steps):
            chapter = step.get("chapter")
            if isinstance(chapter, bool) or not isinstance(chapter, int) or not 0 <= chapter < len(grouped):
                raise ValueError("step chapter is outside the course chapter list")
            grouped[chapter].append((index, step))
        sections = []
        for chapter, (title, members) in enumerate(zip(titles, grouped)):
            rows = []
            for index, step in members:
                tokens = [token.strip().replace("Enter", "回车") for token in str(step.get("keys", "")).split("→") if token.strip()]
                hints = [str(hint).strip() for hint in (step.get("hints") or [])]
                ops = []
                for position, token in enumerate(tokens):
                    hint = hints[position] if position < len(hints) else ""
                    label = f"<em>{escape(hint)}</em>" if hint else ""
                    ops.append(f'<span class="move-op"><kbd>{escape(token)}</kbd>{label}</span>')
                keys_html = "<i>→</i>".join(ops)
                if step.get("evidenceLevel")=="recorded-programmatic":
                    keys_html=escape("程序化操作 · "+step["recordedCommand"]+"（手动路线未验证）")
                step_title = str(step.get("title", ""))
                rows.append(
                    f'<li class="move-item"><button type="button" class="move-row" data-step="{index}">'
                    f'<span class="move-no">{index + 1:02d}</span>'
                    f'<span class="move-copy"><strong>{escape(step_title)}</strong>'
                    f'<span class="move-keys">{keys_html}</span></span></button>'
                    f'<button type="button" class="move-practice" data-practice="{index}" '
                    f'aria-label="跟练第 {index + 1} 步：{escape(step_title, quote=True)}">练</button></li>'
                )
            opened = " open" if chapter == 0 else ""
            sections.append(
                f'<details class="moves-chapter" data-chapter="{chapter}"{opened}>'
                f'<summary><span class="moves-chapter-name">第{chapter + 1}章　{escape(str(title or ""))}</span>'
                f'<small>{len(members)} 步</small></summary>'
                f'<ol class="moves-list">{"".join(rows)}</ol></details>'
            )
        kicker = f"按键速查 · {len(titles)} 章 · {len(steps)} 步"
    return (
        '<dialog id="movesDialog" class="moves-dialog" aria-labelledby="movesTitle">'
        '<div class="moves-head"><div>'
        f'<span class="moves-kicker" id="movesKicker">{escape(kicker)}</span>'
        '<h2 id="movesTitle">出招表</h2></div>'
        '<button type="button" id="movesClose" aria-label="关闭出招表">关闭</button></div>'
        '<div class="moves-scroll">'
        '<p class="moves-note">点招式跳到对应步骤，不会暂停或开始播放；点「实践」进入实践工作台，'
        '在键盘上还原这一招并观察 3D 几何变化。</p>'
        + "".join(sections) +
        '</div></dialog>'
    )


def study_mode_buttons_html():
    out = []
    for item in STUDY_MODES:
        pressed = "true" if item["id"] == "watch" else "false"
        out.append(f'<button type="button" data-study-mode="{escape(item["id"], quote=True)}" '
                   f'aria-pressed="{pressed}">{escape(item["label"])}</button>')
    return "".join(out)


def practice_workbench_html():
    """Integrated practice workbench; populated from STEP_META + timeline geometry at runtime."""
    return (
        '<section id="practiceWorkbench" class="workbench" aria-label="实践工作台" hidden>'
        '<div class="wb-head"><div class="wb-top">'
        '<span id="wbChapter" class="wb-kicker">当前任务</span>'
        '<span id="wbMeta" class="wb-meta"></span></div>'
        '<h2 id="wbTitle" class="wb-title"></h2>'
        '<p id="wbNarration" class="wb-narration"></p></div>'
        '<div class="wb-block">'
        '<div class="wb-block-head"><span class="wb-label">跟着操作</span>'
        '<span id="practiceActionCount" class="wb-count"></span></div>'
        '<ol id="practiceRail" class="practice-rail" aria-label="按键进度"></ol>'
        '<p id="practicePrompt" class="practice-prompt"></p>'
        '<p id="practiceFeedback" class="practice-feedback" role="status" aria-live="polite"></p>'
        '<div class="practice-actions">'
        '<button type="button" id="practicePrev">上一步</button>'
        '<button type="button" id="practiceHint">提示</button>'
        '<button type="button" id="practiceReset">重来</button>'
        '<button type="button" id="practiceManual" hidden>完成这一项</button>'
        '<button type="button" id="practiceWatch">看演示</button>'
        '<button type="button" id="practiceNext" class="primary" hidden>下一步 →</button>'
        '</div></div>'
        '<div class="wb-block wb-outcome">'
        '<span class="wb-label">完成后应该看到</span>'
        '<p id="wbResult" class="wb-result"></p>'
        '<ul id="wbDelta" class="delta-list" aria-label="本步几何变化"></ul>'
        '<div class="wb-compare">'
        '<label><input type="checkbox" id="wbGhostToggle" checked> 显示操作前轮廓</label>'
        '<span class="wb-compare-hint">浅色线框保留操作前几何，便于对照新增或移动的部分</span>'
        '</div></div>'
        '<div class="wb-block wb-lab" id="wbLab" hidden>'
        '<div class="wb-block-head"><span class="wb-label">参数实验 · 当前动作</span>'
        '<span id="wbLabValue" class="wb-count">标准值 100%</span></div>'
        '<input type="range" id="wbLabRange" min="0.5" max="1.5" step="0.05" value="1" aria-label="动作参数倍数">'
        '<div class="wb-compare"><button type="button" id="wbLabReset">恢复标准值</button>'
        '<span class="wb-compare-hint" id="wbLabNote">拖动滑杆，在 Blender 前后快照之间插值观察这个动作的参数变化；100% 是课程标准值，不会写回课程。</span></div>'
        '</div>'
        '<div class="wb-block wb-material" id="wbMaterialBlock" hidden>'
        '<div class="wb-block-head"><span class="wb-label">材质实验室</span>'
        '<span id="wbMaterialState" class="wb-count">可调</span></div>'
        '<div id="wbMaterialBody" class="lab-body"></div></div>'
        '<div class="wb-block wb-contract" id="wbContractBlock">'
        '<div class="wb-block-head"><span class="wb-label">本章验收</span>'
        '<span id="wbContractState" class="wb-count">章末快照待对照</span></div>'
        '<div class="wb-compare"><button type="button" id="wbVerifyChapter">对照章末造型</button>'
        '<span class="wb-compare-hint" id="wbContractNote">完成本章最后一步后对照章末课程快照；试调仅作实验，无法代替 Blender 验收。</span></div>'
        '<ul id="wbContractList" class="delta-list contract-list" aria-label="验收结果"></ul>'
        '</div>'
        '</section>'
    )


def rate_options_html():
    out = []
    for item in RATES:
        value = f'{item["value"]:g}'
        selected = " selected" if item["value"] == DEFAULT_RATE else ""
        out.append(f'<option value="{escape(value, quote=True)}"{selected}>{escape(item["label"])}</option>')
    return "".join(out)


def size_buttons_html():
    out = []
    for item in UI_SIZES:
        pressed = "true" if item["id"] == DEFAULT_UI_SIZE else "false"
        out.append(f'<button type="button" data-ui-size="{escape(item["id"], quote=True)}" '
                   f'aria-pressed="{pressed}">{escape(item["label"])}</button>')
    return "".join(out)


def view_layout_buttons_html():
    out = []
    for item in VIEW_LAYOUTS:
        pressed = "true" if item["id"] == DEFAULT_VIEW_LAYOUT else "false"
        out.append(f'<button type="button" data-view-layout="{escape(item["id"], quote=True)}" '
                   f'aria-pressed="{pressed}">{escape(item["label"])}</button>')
    return "".join(out)


def toggle_inputs_html():
    lines = []
    for toggle in PREF_TOGGLES:
        checked = " checked" if toggle["default"] else ""
        lines.append(f' <label><input type="checkbox" id="{escape(toggle["id"], quote=True)}"{checked}> '
                     f'{escape(toggle["label"])}</label>')
    return "\n".join(lines)