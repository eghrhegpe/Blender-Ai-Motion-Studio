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
    {"key": "keyHud", "id": "optKeyHud", "label": "显示快捷键列表", "default": True},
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
    return {
        "storageKey": PREF_STORAGE_KEY,
        "uiSizes": [item["id"] for item in UI_SIZES],
        "rates": [item["value"] for item in RATES],
        "paces": list(range(len(PACE_MODES))),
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


def toggle_inputs_html():
    lines = []
    for toggle in PREF_TOGGLES:
        checked = " checked" if toggle["default"] else ""
        lines.append(f' <label><input type="checkbox" id="{escape(toggle["id"], quote=True)}"{checked}> '
                     f'{escape(toggle["label"])}</label>')
    return "\n".join(lines)