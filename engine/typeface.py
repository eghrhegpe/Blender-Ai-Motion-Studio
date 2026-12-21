"""Use Windows defaults unless a build explicitly selects alternate font files."""
import os
from functools import lru_cache
from PIL import ImageFont


@lru_cache
def font(size, bold=True):
    name = os.environ.get("MOTION_STUDIO_FONT_BOLD" if bold else "MOTION_STUDIO_FONT")
    if name:
        return ImageFont.truetype(name, size, index=int(os.environ.get("MOTION_STUDIO_FONT_INDEX", "0")))
    default = "C:/Windows/Fonts/msyh" + ("bd" if bold else "") + ".ttc"
    return ImageFont.truetype(default, size)
