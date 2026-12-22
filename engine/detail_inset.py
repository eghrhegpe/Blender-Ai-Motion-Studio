"""Production-side validation and drawing kernel for Semantic Detail Inset (opt-in preview).

This module is deliberately small and has no dependency on shadow tools: it validates an
already-planned ``add_inset`` record against the real square ResolvedPlan HUD regions and the
baked operator-card rect (via ``render_plan.op_hud_layout``) before any encoder starts, and draws the panel/label using the same Pillow operations as the
round-5/6 shadow experiments.  It does not plan inlays, read topology, or modify the
default production render/share entry points.

Only ``add_inset`` is admitted.  Replacement of a baked film callout is intentionally
rejected until the old callout can be suppressed at draw time in ``film.py``/``overlay.py``.
"""
import math
import types

from PIL import Image, ImageDraw

import render_plan

SURFACE = "square"
SQUARE_WIDTH = render_plan.SHARE_SQUARE_WIDTH
SQUARE_HEIGHT = render_plan.SHARE_SQUARE_HEIGHT
STAGE_WIDTH = render_plan.SHARE_SQUARE_WIDTH
STAGE_HEIGHT = render_plan.SHARE_SQUARE_STAGE_HEIGHT
MASTER_W, MASTER_H = 960, 810
SQUARE_KX = STAGE_WIDTH / 960.0
SQUARE_KY = STAGE_HEIGHT / 782.0
MAX_RATIO_TOLERANCE = 0.08
HUD_PAD = 2.0


class DetailInsetError(ValueError):
    """Invalid or not-yet-promoted detail-inset plan (fail before spawning ffmpeg)."""


def _number(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise DetailInsetError("%s must be a number" % name)
    if not math.isfinite(float(value)):
        raise DetailInsetError("%s must be finite" % name)
    return float(value)


def _rects_intersect(a, b, pad=0.0):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return (ax < bx + bw + pad and ax + aw > bx - pad
            and ay < by + bh + pad and ay + ah > by - pad)


def crop_window(crop):
    """Integer source-pixel crop window ``(x, y, side)`` shared by drawing and decoding."""
    return (int(round(float(crop[0]))), int(round(float(crop[1]))),
            int(round(float(crop[2]))))


def apply_inset(img, source_img, crop, placement, display_magnification, style, copy=True):
    """Paste a source-pixel crop into a share frame and draw the shared border/label.

    ``crop`` is ``(x, y, side)`` in ``source_img`` pixels.  ``placement`` is the square canvas
    rectangle ``{"x", "y", "size"}``.  ``style`` supplies ``font`` and the theme colours
    ``ink`` / ``paper`` / ``aqua`` so this kernel stays usable by both shadow and production.
    """
    out = img.copy() if copy else img
    x0 = int(round(float(crop[0])))
    y0 = int(round(float(crop[1])))
    side = int(round(float(crop[2])))
    size = int(round(float(placement["size"])))
    detail = source_img.crop((x0, y0, x0 + side, y0 + side)).resize((size, size), Image.LANCZOS)
    px, py = int(round(float(placement["x"]))), int(round(float(placement["y"])))
    out.paste(detail, (px, py))
    draw = ImageDraw.Draw(out)
    draw.rectangle((px, py, px + size - 1, py + size - 1), outline=style["aqua"], width=3)
    label = "局部放大 ×%.1f" % float(display_magnification)
    label_size = max(12, int(round(size * 0.075)))
    font = style["font"](label_size, True)
    tw = draw.textlength(label, font=font)
    pad = max(4, int(round(size * 0.035)))
    lx, ly = px + 4, py + 4
    draw.rounded_rectangle((lx, ly, lx + tw + 2 * pad, ly + label_size + 2 * pad),
                           radius=max(4, label_size // 3), fill=style["ink"])
    draw.text((lx + pad, ly + pad + label_size / 2), label, font=font,
              fill=style["paper"], anchor="lm")
    return out


def stage_from_master(master_img, surface=SURFACE):
    """Build the 1080x880 square stage from a 960x810 master frame (same as shadow preview)."""
    if surface != SURFACE:
        raise DetailInsetError("only the square surface is admitted by the opt-in preview")
    crop = master_img.crop((0, 14, 960, 796))
    return crop.resize((STAGE_WIDTH, STAGE_HEIGHT), Image.LANCZOS)


def op_hud_zone_master(step_meta, measure):
    """Actual baked operator-card rect in master pixels when it is drawn, else ()."""
    keys = (step_meta.get("keys") or "").split(" → ")
    if not keys or not keys[0]:
        return ()
    layout_step = {
        "keys": step_meta.get("keys") or "",
        "hints": step_meta.get("hints") or [],
        "title": step_meta.get("title") or "",
    }
    cue = types.SimpleNamespace(row=len(keys) - 1, text=keys[-1])
    layout = render_plan.op_hud_layout(
        layout_step, cue, measure, plan=render_plan.master_shell_plan())
    if layout is None:
        return ()
    return (tuple(float(v) for v in layout.rect),)


def validate_add_inset_plan(meta, plan, total, measure, pixel_size):
    """Validate an add_inset square plan against real square layouts; return normalized plan.

    Raises ``DetailInsetError`` before any encoder is spawned when the action is not
    ``add_inset``, the step is unknown, the rectangle/crop is out of bounds, the
    magnification label disagrees with the geometry, shadow flags report a collision, or
    the panel intersects a HUD region in any frame of the target step.
    """
    if not isinstance(plan, dict):
        raise DetailInsetError("detail-inset plan must be a JSON object")
    action = plan.get("action")
    if action != "add_inset":
        if action in ("replace_builtin_detail", "replacement_1ring", "ring_context"):
            raise DetailInsetError(
                "%s is not promoted: replacement_1ring waits for old callout drawing control"
                % action)
        raise DetailInsetError("unsupported detail-inset action: %r" % (action,))
    if plan.get("surface", SURFACE) != SURFACE:
        raise DetailInsetError("only the square surface is admitted by the opt-in preview")
    if (plan.get("hard_collision") or plan.get("out_of_stage") or plan.get("roi_collision")
            or plan.get("roi_hit") or plan.get("hud_collisions") or plan.get("hud_hits")):
        raise DetailInsetError("shadow plan already reports a collision/ROI/out-of-stage hit")
    try:
        step_no = int(plan.get("step"))
    except (TypeError, ValueError):
        raise DetailInsetError("plan.step must be an integer")
    steps = meta.get("steps") or []
    if not (1 <= step_no <= len(steps)):
        raise DetailInsetError("plan.step %s is outside 1..%d" % (step_no, len(steps)))
    step = steps[step_no - 1]
    if plan.get("title") is not None and plan["title"] != step.get("title"):
        raise DetailInsetError("plan.title does not match meta step %d" % step_no)

    placement = plan.get("placement")
    if not isinstance(placement, dict):
        raise DetailInsetError("plan.placement is required")
    px = _number(placement.get("x"), "placement.x")
    py = _number(placement.get("y"), "placement.y")
    size = _number(placement.get("size"), "placement.size")
    if size < 48:
        raise DetailInsetError("placement.size must be >= 48, got %s" % size)
    if px < 0 or py < 0 or px + size > STAGE_WIDTH + 1e-6 or py + size > STAGE_HEIGHT + 1e-6:
        raise DetailInsetError("placement rectangle leaves the square stage")
    if size > min(STAGE_WIDTH, STAGE_HEIGHT) - 8:
        raise DetailInsetError("placement.size is too large for the square stage")

    crop = plan.get("crop_master")
    if not isinstance(crop, (list, tuple)) or len(crop) != 3:
        raise DetailInsetError("plan.crop_master must be [x, y, side]")
    cx = _number(crop[0], "crop_master.x")
    cy = _number(crop[1], "crop_master.y")
    side = _number(crop[2], "crop_master.side")
    if side <= 0:
        raise DetailInsetError("crop_master.side must be positive")
    if cx < 0 or cy < 0 or cx + side > MASTER_W + 1e-6 or cy + side > MASTER_H + 1e-6:
        raise DetailInsetError("crop_master leaves the 960x810 master frame")
    rx, ry, rside = crop_window(crop)
    if rside <= 0 or rx < 0 or ry < 0 or rx + rside > MASTER_W or ry + rside > MASTER_H:
        raise DetailInsetError("rounded crop_master window leaves the 960x810 master frame")

    magn = _number(plan.get("display_magnification"), "display_magnification")
    expected_magn = size / (side * SQUARE_KX)
    if magn <= 1.0 or abs(magn - expected_magn) > MAX_RATIO_TOLERANCE:
        raise DetailInsetError(
            "display_magnification %.3f disagrees with geometry (panel %.1f / (crop %.2f × %.3f) = %.3f)"
            % (magn, size, side, SQUARE_KX, expected_magn))

    rect = (px, py, size, size)
    # Baked operator card lives inside the master video pixels; map its real layout rect
    # (from op_hud_layout(), when visible) into square-stage coordinates and reject overlap.
    crop_x, crop_y, _cw, _ch = render_plan.SHARE_SQUARE_CROP
    for zone in op_hud_zone_master(step, measure):
        zx, zy, zw, zh = zone
        stage_rect = ((zx - crop_x) * SQUARE_KX, (zy - crop_y) * SQUARE_KY,
                      zw * SQUARE_KX, zh * SQUARE_KY)
        if _rects_intersect(rect, stage_rect, pad=HUD_PAD):
            raise DetailInsetError("inset collides with baked op_hud zone at step %d" % step_no)
    for local in range(int(step["length"])):
        layout = render_plan.square_layout(
            step, local, total, meta, measure=measure, pixel_size=pixel_size)
        for region in layout.plan.regions:
            if region.name == "stage":
                continue
            if _rects_intersect(rect, region.rect, pad=HUD_PAD):
                raise DetailInsetError(
                    "inset collides with square layout region %r at local frame %d"
                    % (region.name, local))
    return {
        "action": action, "surface": SURFACE, "step": step_no,
        "title": step.get("title"),
        "placement": {"x": px, "y": py, "size": int(round(size))},
        "crop_master": [cx, cy, side],
        "display_magnification": float(magn),
    }