"""Operator card inside the viewport for keyboard-driven steps.

The right panel lists keys, but keys like G / X / O / Enter barely move the mesh
when pressed. This card appears with the first key, pulses on every cue, echoes
the typed value and turns green on Enter, so every beat has visible feedback.
"""
from PIL import ImageDraw
from typeface import font

INK = (17, 22, 29, 238)
AMBER = (255, 180, 96)
GREEN = (127, 227, 166)

def _fit(text, size, limit, bold=True):
    while size > 11 and font(size, bold).getlength(text) > limit:
        size -= 1
    return font(size, bold)

def label_of(cue):
    return '回车' if cue.text == 'Enter' else cue.text

def draw(im, i, f, cue, step):
    keys = step['keys'].split(' → ')
    if keys[-1] != 'Enter' or cue is None:
        return
    hints = step['hints']
    row = max(0, min(cue.row, len(keys) - 1))
    confirm = cue.text == 'Enter'
    accent = GREEN if confirm else AMBER

    if confirm:
        status = hints[-1] if hints else '确认'
    elif row == 0:
        status = hints[-2] if len(hints) > 1 else ''
    else:
        status = hints[row] if row < len(hints) else ''
    title = hints[0] if hints else step['title']
    key = label_of(cue)

    age = max(0, f - cue.frame)
    fresh = max(0.0, 1 - age / 7)
    dy = round(3 * max(0.0, 1 - age / 6))
    x, y, w, h = 22, 64, 268, 88
    grow = round(3 * fresh)

    d = ImageDraw.Draw(im, 'RGBA')
    if fresh:
        d.rounded_rectangle((x - grow, y - grow, x + w + grow, y + h + grow), 15 + grow,
                            outline=(*accent, round(160 * fresh)), width=2)
    d.rounded_rectangle((x, y, x + w, y + h), 14, fill=INK,
                        outline=(*accent, round(80 + 130 * fresh)), width=2)

    bx, by, bw, bh = x + 13, y + 15, 76, 58
    d.rounded_rectangle((bx, by - dy + 4, bx + bw, by + bh - dy + 4), 10,
                        fill=(8, 11, 15, 150))
    d.rounded_rectangle((bx, by - dy, bx + bw, by + bh - dy), 10, fill=accent)
    kb = _fit(key, 30 if len(key) == 1 else 25 if len(key) <= 2 else 21, bw - 16)
    d.text((bx + bw / 2, by + bh / 2 - dy), key, font=kb,
           fill=(10, 26, 18) if confirm else (23, 16, 8), anchor='mm')

    tx = bx + bw + 12
    limit = x + w - tx - 10
    d.text((tx, y + 27), title, font=_fit(title, 17, limit), fill=(240, 243, 247), anchor='lm')
    d.text((tx, y + 57), status, font=_fit(status, 15, limit, False),
           fill=(214, 240, 222) if confirm else (159, 170, 185), anchor='lm')