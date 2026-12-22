"""Operator card inside the viewport for keyboard-driven steps.

The right panel lists keys, but keys like G / X / O / Enter barely move the mesh
when pressed. This card appears with the first key, pulses on every cue, echoes
the typed value and turns green on Enter, so every beat has visible feedback.
Layout coordinates and fitted font sizes come from render_plan.op_hud_layout();
this module only owns the Pillow drawing and pulse animation.
"""
from PIL import ImageDraw
from film import font
import render_plan

INK = (17, 22, 29, 238)
AMBER = (255, 180, 96)
GREEN = (127, 227, 166)
PLAN = render_plan.master_shell_plan()


def _measure(text, size, bold=True):
    return font(size, bold).getlength(text)


def label_of(cue):
    return render_plan.label_of(cue)


def draw(im, i, f, cue, step):
    layout = render_plan.op_hud_layout(step, cue, _measure, plan=PLAN)
    if layout is None:
        return
    confirm = layout.confirm
    accent = GREEN if confirm else AMBER

    age = max(0, f - cue.frame)
    fresh = max(0.0, 1 - age / 7)
    dy = round(3 * max(0.0, 1 - age / 6))
    x, y, w, h = layout.rect
    grow = round(3 * fresh)

    d = ImageDraw.Draw(im, 'RGBA')
    if fresh:
        d.rounded_rectangle((x - grow, y - grow, x + w + grow, y + h + grow), 15 + grow,
                            outline=(*accent, round(160 * fresh)), width=2)
    d.rounded_rectangle((x, y, x + w, y + h), 14, fill=INK,
                        outline=(*accent, round(80 + 130 * fresh)), width=2)

    bx, by, bw, bh = layout.key_rect
    d.rounded_rectangle((bx, by - dy + 4, bx + bw, by + bh - dy + 4), 10,
                        fill=(8, 11, 15, 150))
    d.rounded_rectangle((bx, by - dy, bx + bw, by + bh - dy), 10, fill=accent)
    d.text((bx + bw / 2, by + bh / 2 - dy), layout.key_label,
           font=font(layout.key_font_size, True),
           fill=(10, 26, 18) if confirm else (23, 16, 8), anchor='mm')

    d.text(layout.title_pos, layout.title, font=font(layout.title_font_size, True),
           fill=(240, 243, 247), anchor='lm')
    d.text(layout.status_pos, layout.status, font=font(layout.status_font_size, False),
           fill=(214, 240, 222) if confirm else (159, 170, 185), anchor='lm')
