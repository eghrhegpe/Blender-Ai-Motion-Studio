"""Pick a Chinese typeface on Windows, macOS and Linux.

Resolution order: ``MOTION_STUDIO_FONT_BOLD`` / ``MOTION_STUDIO_FONT`` (explicit file, face index from
``MOTION_STUDIO_FONT_INDEX``, default 0) -> platform default files (Microsoft YaHei on Windows,
Noto Sans CJK SC on Linux, PingFang/Hiragino on macOS). Collections (.ttc) pick the Simplified
Chinese face automatically unless an index is given.
"""
from functools import lru_cache
from pathlib import Path
import os
import re
import sys

from PIL import ImageFont
import perf

_ENV = {True: "MOTION_STUDIO_FONT_BOLD", False: "MOTION_STUDIO_FONT"}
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