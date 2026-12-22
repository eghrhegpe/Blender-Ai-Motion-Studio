"""Pick a Chinese typeface on Windows, macOS and Linux.

Resolution order: ``MOTION_STUDIO_FONT_BOLD`` / ``MOTION_STUDIO_FONT`` (explicit file, face index from
``MOTION_STUDIO_FONT_INDEX``, default 0) -> platform default files (Microsoft YaHei on Windows,
Noto Sans CJK SC on Linux, PingFang/Hiragino on macOS). Collections (.ttc) pick the Simplified
Chinese face automatically unless an index is given.
"""
from functools import lru_cache
from pathlib import Path
import hashlib
import json
import os
import re
import sys

import perf

_ENV = {True: "MOTION_STUDIO_FONT_BOLD", False: "MOTION_STUDIO_FONT"}


def _pillow():
    """Import Pillow only when raster font work is actually requested (Pages build imports theme)."""
    from PIL import Image, ImageDraw, ImageFont
    return Image, ImageDraw, ImageFont


_PIL_ATTRS = {"Image": 0, "ImageDraw": 1, "ImageFont": 2}


def __getattr__(name):
    """Keep legacy ``typeface.ImageFont`` style access working without a top-level Pillow import."""
    if name in _PIL_ATTRS:
        return _pillow()[_PIL_ATTRS[name]]
    raise AttributeError(name)
_WINDOWS_FONTS = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"

_LINUX_CANDIDATES = {
    True: ["/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
           "/usr/share/fonts/opentype/noto/NotoSansCJKsc-Bold.otf",
           "/usr/share/fonts/opentype/noto/NotoSansCJK-Medium.ttc",
           "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
           "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
           "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc"],
    False: ["/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansCJKsc-Regular.otf",
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
            "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc"],
}
_MAC_CANDIDATES = {
    True: ["/System/Library/Fonts/Hiragino Sans GB.ttc",
           "/System/Library/Fonts/STHeiti Medium.ttc",
           "/System/Library/Fonts/PingFang.ttc"],
    False: ["/System/Library/Fonts/PingFang.ttc",
            "/System/Library/Fonts/Hiragino Sans GB.ttc",
            "/System/Library/Fonts/STHeiti Light.ttc"],
}


FONT_ROLES = ("cjk_regular", "cjk_bold", "mono")
CJK_SAMPLE = "从空场景开始蝴蝶结目标边"
_FONT_SPEC_KEYS = frozenset({"path", "sha256", "index", "fallback"})


class FontSpecError(ValueError):
    """Invalid, missing or unreadable font role in a theme."""


def candidates(bold):
    """Font files to try for the requested weight, in preference order."""
    if os.name == "nt":
        suffix = "bd" if bold else ""
        return [str(_WINDOWS_FONTS / f"msyh{suffix}.ttc"), str(_WINDOWS_FONTS / "msyh.ttc")]
    if sys.platform == "darwin":
        return list(_MAC_CANDIDATES[bool(bold)])
    return list(_LINUX_CANDIDATES[bool(bold)])


@lru_cache(maxsize=None)
def _auto_index(path):
    """Index of the Simplified Chinese proportional face inside a collection, else 0."""
    if Path(path).suffix.lower() not in (".ttc", ".otc"):
        return 0
    _Image, _ImageDraw, ImageFont = _pillow()
    for index in range(16):
        try:
            family, _style = ImageFont.truetype(path, 12, index=index).getname()
        except OSError:
            break
        if re.search(r"\bSC\b", family) and "Mono" not in family:
            return index
    return 0


@lru_cache(maxsize=None)
def font(size, bold=True):
    perf.inc('font.load')
    _Image, _ImageDraw, ImageFont = _pillow()
    index_env = os.environ.get("MOTION_STUDIO_FONT_INDEX")
    explicit = os.environ.get(_ENV[bool(bold)])
    if explicit:
        index = int(index_env) if index_env not in (None, "") else 0
        return ImageFont.truetype(explicit, size, index=index)
    path = next((candidate for candidate in candidates(bool(bold)) if Path(candidate).is_file()), None)
    if path is None:
        raise FileNotFoundError(
            "No Chinese font found for this platform. Set MOTION_STUDIO_FONT "
            "(and MOTION_STUDIO_FONT_BOLD) to a .ttf/.otf/.ttc file; use "
            "MOTION_STUDIO_FONT_INDEX to pick a face inside a collection.")
    index = int(index_env) if index_env not in (None, "") else _auto_index(path)
    return ImageFont.truetype(path, size, index=index)

def _file_sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _glyph_bitmap(face, char):
    Image, ImageDraw, _ImageFont = _pillow()
    image = Image.new("L", (64, 64), 0)
    ImageDraw.Draw(image).text((8, 4), char, font=face, fill=255)
    return image.tobytes()


@lru_cache(maxsize=64)
def _missing_cjk(path, index):
    """Return the first sample character without a distinct glyph, else None."""
    _Image, _ImageDraw, ImageFont = _pillow()
    face = ImageFont.truetype(path, 28, index=index)
    sentinel = _glyph_bitmap(face, "\U000F0000")
    for char in CJK_SAMPLE:
        if _glyph_bitmap(face, char) == sentinel:
            return char
    return None


def check_font_spec(spec, base_dir=None):
    """Validate a theme font role (builtin name or explicit file spec) and return a normalized spec."""
    if isinstance(spec, str):
        if spec not in FONT_ROLES:
            raise FontSpecError(f"Unknown font role {spec!r}; choose one of {', '.join(FONT_ROLES)}")
        return spec
    if not isinstance(spec, dict):
        raise FontSpecError("Font role must be a builtin role name or an object with path/index/sha256/fallback")
    unknown = set(spec) - _FONT_SPEC_KEYS
    if unknown:
        raise FontSpecError("Unknown font spec field(s): " + ", ".join(sorted(unknown)))
    raw_path = spec.get("path")
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise FontSpecError("Custom font role requires a non-empty path")
    path = Path(raw_path).expanduser()
    if not path.is_absolute() and base_dir is not None:
        path = Path(base_dir) / path
    path = path.resolve()
    if not path.is_file():
        raise FontSpecError(f"Font file does not exist: {path}")
    digest = spec.get("sha256")
    if digest is not None:
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", digest):
            raise FontSpecError("Font sha256 must be a 64-character hex string")
        actual = _file_sha256(path)
        if actual.lower() != digest.lower():
            raise FontSpecError(f"Font sha256 mismatch for {path}: expected {digest.lower()}, got {actual}")
    index = spec.get("index", 0)
    if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index <= 31:
        raise FontSpecError("Font index must be an integer between 0 and 31")
    fallback = spec.get("fallback", "error")
    if fallback not in ("error", "platform"):
        raise FontSpecError("Font fallback must be 'error' or 'platform'")
    _Image, _ImageDraw, ImageFont = _pillow()
    try:
        ImageFont.truetype(str(path), 16, index=index)
    except OSError as exc:
        raise FontSpecError(f"Cannot open font {path} at index {index}: {exc}") from exc
    normalized = {"path": str(path), "index": index, "fallback": fallback}
    if digest is not None:
        normalized["sha256"] = digest.lower()
    return normalized


@lru_cache(maxsize=128)
def _resolved_font(spec_json, size, bold):
    spec = json.loads(spec_json)
    if isinstance(spec, str):
        return font(size, spec == "cjk_bold")
    path, index = spec["path"], spec["index"]
    missing = _missing_cjk(path, index)
    _Image, _ImageDraw, ImageFont = _pillow()
    if missing is not None:
        if spec.get("fallback") == "platform":
            return font(size, bold)
        raise FontSpecError(
            f"Theme font {Path(path).name} has no glyph for {missing!r}; "
            "choose a CJK font or set fallback='platform'")
    return ImageFont.truetype(path, size, index=index)


def resolve_font(spec, size, bold=False):
    """Resolve a validated theme font role at the requested pixel size."""
    return _resolved_font(json.dumps(spec, sort_keys=True, ensure_ascii=False), int(size), bool(bold))
