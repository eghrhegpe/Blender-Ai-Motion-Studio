"""Presentation System V1: declarative visual themes shared by video, shares and the viewer.

Theme files are data only (``engine/themes/*.json``): palette, font roles, typography scale and
shape tokens.  Layout stays in the adapters until RenderPlan lands in V2; V1 proves that all three
presentation surfaces can consume one theme without changing the default studio output.
"""
from functools import lru_cache
from pathlib import Path
import json
import os
import re

import typeface

THEMES_DIR = Path(__file__).with_name("themes")
PRESETS = ("studio", "classroom", "minimal")
DEFAULT_THEME = "studio"
ENV_VAR = "MOTION_STUDIO_THEME"
SCHEMA = 1

COLOR_KEYS = (
    "background", "panel", "surface", "primary", "secondary", "text", "accent",
    "rule", "button", "cap_done", "cap_next", "cap_press", "cap_idle",
    "cap_underline", "on_accent", "highlight", "highlight_text",
)
FONT_KEYS = ("body", "bold", "mono")
TYPOGRAPHY_KEYS = ("scale", "title", "body", "caption")
SHAPE_KEYS = ("radius", "key_radius")
TOP_KEYS = frozenset({"schema", "id", "label", "description", "base", "colors", "fonts", "typography", "shape"})
_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
_ID = re.compile(r"^[a-z0-9][a-z0-9_-]*$")


class ThemeError(ValueError):
    """Invalid theme document or unsupported override."""


def _check_section(name, value, allowed):
    if not isinstance(value, dict):
        raise ThemeError(f"Theme field {name!r} must be an object")
    unknown = set(value) - set(allowed)
    if unknown:
        raise ThemeError(f"Unknown theme field(s) in {name}: " + ", ".join(sorted(unknown)))


def _validate_colors(colors):
    _check_section("colors", colors, COLOR_KEYS)
    missing = set(COLOR_KEYS) - set(colors)
    if missing:
        raise ThemeError("Theme colors missing: " + ", ".join(sorted(missing)))
    normalized = {}
    for key in COLOR_KEYS:
        value = colors[key]
        if not isinstance(value, str) or not _HEX.fullmatch(value):
            raise ThemeError(f"Theme color {key!r} must be a #rrggbb hex string")
        normalized[key] = value.lower()
    return normalized


def _validate_fonts(fonts, base_dir=None):
    _check_section("fonts", fonts, FONT_KEYS)
    missing = set(FONT_KEYS) - set(fonts)
    if missing:
        raise ThemeError("Theme fonts missing: " + ", ".join(sorted(missing)))
    try:
        return {key: typeface.check_font_spec(fonts[key], base_dir) for key in FONT_KEYS}
    except typeface.FontSpecError as exc:
        raise ThemeError(str(exc)) from exc


def _validate_number(value, name, low, high, integer=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ThemeError(f"Theme {name} must be a number")
    if integer and not isinstance(value, int):
        raise ThemeError(f"Theme {name} must be an integer")
    if not low <= value <= high:
        raise ThemeError(f"Theme {name} must be between {low} and {high}")
    return value


def _validate_typography(typography):
    _check_section("typography", typography, TYPOGRAPHY_KEYS)
    missing = set(TYPOGRAPHY_KEYS) - set(typography)
    if missing:
        raise ThemeError("Theme typography missing: " + ", ".join(sorted(missing)))
    return {
        "scale": round(float(_validate_number(typography["scale"], "typography.scale", 0.75, 1.5)), 4),
        "title": _validate_number(typography["title"], "typography.title", 8, 160, integer=True),
        "body": _validate_number(typography["body"], "typography.body", 8, 160, integer=True),
        "caption": _validate_number(typography["caption"], "typography.caption", 8, 160, integer=True),
    }


def _validate_shape(shape):
    _check_section("shape", shape, SHAPE_KEYS)
    missing = set(SHAPE_KEYS) - set(shape)
    if missing:
        raise ThemeError("Theme shape missing: " + ", ".join(sorted(missing)))
    return {key: _validate_number(shape[key], f"shape.{key}", 0, 64, integer=True) for key in SHAPE_KEYS}


def _builtin_raw(name):
    path = THEMES_DIR / f"{name}.json"
    if name not in PRESETS or not path.is_file():
        raise ThemeError(f"Unknown theme preset {name!r}; choose one of {', '.join(PRESETS)}")
    return path, json.loads(path.read_text(encoding="utf8"))


def validate(doc, base_dir=None):
    """Validate a full or partial theme document and return the normalized theme dict."""
    if not isinstance(doc, dict):
        raise ThemeError("Theme must be a JSON object")
    unknown = set(doc) - TOP_KEYS
    if unknown:
        raise ThemeError("Unknown theme field(s): " + ", ".join(sorted(unknown)))
    schema = doc.get("schema")
    if isinstance(schema, bool) or schema != SCHEMA:
        raise ThemeError(f"Theme schema must be {SCHEMA}")
    theme_id = doc.get("id")
    if not isinstance(theme_id, str) or not _ID.fullmatch(theme_id):
        raise ThemeError("Theme id must match [a-z0-9][a-z0-9_-]*")
    raw = doc
    if "base" in doc or theme_id not in PRESETS:
        base_name = doc.get("base", DEFAULT_THEME)
        if not isinstance(base_name, str) or base_name not in PRESETS:
            raise ThemeError(f"Theme base {base_name!r} must be one of {', '.join(PRESETS)}")
        _, base = _builtin_raw(base_name)
        merged = {key: dict(base[key]) for key in ("colors", "fonts", "typography", "shape")}
        for section in merged:
            if section in doc:
                if not isinstance(doc[section], dict):
                    raise ThemeError(f"Theme field {section!r} must be an object")
                merged[section].update(doc[section])
        fields = {"schema": schema, "id": theme_id,
                  "label": doc.get("label", base_name),
                  "description": doc.get("description", ""),
                  "base": base_name}
        if not isinstance(fields["label"], str) or not fields["label"].strip():
            raise ThemeError("Theme label must be a non-empty string")
        if not isinstance(fields["description"], str):
            raise ThemeError("Theme description must be a string")
        fields["colors"] = merged["colors"]
        fields["fonts"] = merged["fonts"]
        fields["typography"] = merged["typography"]
        fields["shape"] = merged["shape"]
        raw = fields
    else:
        label = doc.get("label", theme_id)
        description = doc.get("description", "")
        if not isinstance(label, str) or not label.strip():
            raise ThemeError("Theme label must be a non-empty string")
        if not isinstance(description, str):
            raise ThemeError("Theme description must be a string")
        raw = {**doc, "label": label, "description": description}
    theme = {
        "schema": SCHEMA,
        "id": theme_id,
        "label": raw["label"],
        "description": raw["description"],
        "colors": _validate_colors(raw.get("colors")),
        "fonts": _validate_fonts(raw.get("fonts"), base_dir),
        "typography": _validate_typography(raw.get("typography")),
        "shape": _validate_shape(raw.get("shape")),
    }
    if raw.get("base"):
        theme["base"] = raw["base"]
    return theme


@lru_cache(maxsize=32)
def _load_file(path_text):
    path = Path(path_text).resolve()
    try:
        doc = json.loads(path.read_text(encoding="utf8"))
    except OSError as exc:
        raise ThemeError(f"Cannot read theme file {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ThemeError(f"Invalid JSON in theme file {path}: {exc}") from exc
    return validate(doc, base_dir=path.parent)


def load(spec):
    """Load a preset name, a theme JSON path, or a normalized/exported theme dict."""
    if isinstance(spec, dict):
        return validate(spec)
    if not isinstance(spec, str) or not spec.strip():
        raise ThemeError("Theme must be a preset name, JSON path or object")
    spec = spec.strip()
    if spec in PRESETS:
        return _load_file(str((THEMES_DIR / f"{spec}.json").resolve()))
    path = Path(spec).expanduser()
    if not path.is_file():
        raise ThemeError(f"Unknown theme {spec!r}: not a preset {', '.join(PRESETS)} or JSON file")
    return _load_file(str(path))


def active(spec=None, course=None, env=None):
    """Resolve precedence: CLI/explicit spec -> MOTION_STUDIO_THEME -> course field -> studio."""
    env = os.environ if env is None else env
    chosen = spec or env.get(ENV_VAR) or course or DEFAULT_THEME
    return load(chosen)


def from_meta(value, default=DEFAULT_THEME):
    """Resolve the theme recorded in lesson.meta.json; old builds without it use the default."""
    if value is None:
        return load(default)
    return load(value)


def canonical_spec(spec):
    """Absolute path for custom theme files, preset name otherwise; validates while normalizing."""
    if not spec:
        return DEFAULT_THEME
    if spec in PRESETS:
        return spec
    path = Path(spec).expanduser().resolve()
    load(str(path))
    return str(path)


def font(theme_doc, size, bold=True):
    """Render a pixel size through a theme font role and typography scale."""
    scaled = max(8, int(round(size * theme_doc["typography"]["scale"])))
    role = theme_doc["fonts"]["bold" if bold else "body"]
    return typeface.resolve_font(role, scaled, bold=bold)


def css_vars(theme_doc):
    """CSS custom properties derived from the same tokens (for engine/viewer.css)."""
    c = theme_doc["colors"]
    return {
        "--bg": c["background"], "--panel": c["panel"], "--surface": c["surface"],
        "--primary": c["primary"], "--secondary": c["secondary"], "--text": c["text"],
        "--accent": c["accent"], "--rule": c["rule"], "--button": c["button"],
        "--cap-done": c["cap_done"], "--cap-next": c["cap_next"], "--cap-press": c["cap_press"],
        "--cap-idle": c["cap_idle"], "--cap-underline": c["cap_underline"],
        "--on-accent": c["on_accent"], "--highlight": c["highlight"],
        "--highlight-text": c["highlight_text"],
        "--font-body": '"Microsoft YaHei","PingFang SC","Noto Sans CJK SC",sans-serif',
        "--font-mono": 'ui-monospace,"SFMono-Regular",Consolas,monospace',
        "--radius": f"{theme_doc['shape']['radius']}px",
        "--key-radius": f"{theme_doc['shape']['key_radius']}px",
    }


def css_text(theme_doc):
    return ":root{" + ";".join(f"{name}:{value}" for name, value in css_vars(theme_doc).items()) + "}"


def fingerprint(theme_doc):
    """Stable digest of normalized tokens for build receipts and tests."""
    import hashlib
    payload = json.dumps(theme_doc, sort_keys=True, ensure_ascii=False).encode("utf8")
    return hashlib.sha256(payload).hexdigest()
