"""Camera-oriented, Z-up axes for the teaching movie viewport.

No geometry is invented here: the renderer's camera basis supplies the
orthographic projection of the positive world axes, independent of zoom/pan.
The only displacement is the *label* when endpoints overlap, with a connector
back to the actual projected endpoint. End-on axes use a dot/cross to indicate
towards/away from the camera instead of an arbitrary screen direction.
"""
from dataclasses import dataclass
from math import cos, hypot, pi, sin


@dataclass(frozen=True)
class AxisGlyph:
    axis: str
    endpoint: tuple[float, float]
    label: tuple[float, float]
    depth: float
    end_on: bool


def axis_glyphs(right, up, eye, *, length=44.0):
    """Relative pixel coordinates from the camera basis used by the renderer."""
    projected = [(float(right[k]) * length, -float(up[k]) * length, float(eye[k]))
                 for k in range(3)]
    # Long axes get first claim to their own endpoint. A nearly end-on axis may
    # move only its label, never change its direction; ties are deterministic.
    order = sorted(range(3), key=lambda k: (-hypot(*projected[k][:2]), k))
    occupied = []
    result = {}
    for k in order:
        x, y, depth = projected[k]
        end_on = hypot(x, y) < 5.0
        candidates = [(x, y)] if not end_on else []
        # Small deterministic radial offsets from the endpoint keep labels
        # inside the same compact corner area and clear remaining glyphs.
        for radius in (20, 29, 38):
            for angle in range(8):
                t = angle * pi / 4
                candidates.append((x + radius * cos(t), y + radius * sin(t)))
        def clear(p):
            return (max(abs(p[0]), abs(p[1])) <= 54 and
                    (not end_on or hypot(*p) >= 15) and
                    all(hypot(p[0] - q[0], p[1] - q[1]) >= 21 for q in occupied))
        label = next(p for p in candidates if clear(p))
        occupied.append(label)
        result[k] = AxisGlyph('XYZ'[k], (x, y), label, depth, end_on)
    return tuple(result[k] for k in range(3))


def draw_axis_gizmo(draw, right, up, eye, font, *, center=(883, 129),
                    colors=('#f56178', '#96d661', '#5daaff')):
    """Draw on the existing 960×810 stage; do not touch the model or hero cover."""
    def at(p):
        return (center[0] + p[0], center[1] + p[1])

    glyphs = axis_glyphs(right, up, eye)
    # Back-facing axis first; draw endpoints/labels independently so small
    # projected axes cannot hide labels or turn into misleading directions.
    for g in sorted(glyphs, key=lambda item: item.depth):
        color = colors['XYZ'.index(g.axis)]
        x, y = at(g.endpoint)
        if not g.end_on:
            draw.line((center, (x, y)), fill='#18202a', width=5)
            draw.line((center, (x, y)), fill=color, width=3)
        if g.label != g.endpoint:
            draw.line(((x, y), at(g.label)), fill=color, width=1)

    # Draw the end-on marker above crossing axes and label connectors, so a
    # negative camera-axis component is not lost behind another axis.
    for g in glyphs:
        if g.end_on:
            color = colors['XYZ'.index(g.axis)]
            x, y = at(g.endpoint)
            draw.ellipse((x-5, y-5, x+5, y+5), fill='#18202a', outline=color, width=2)
            if g.depth > 0:
                draw.ellipse((x-1.5, y-1.5, x+1.5, y+1.5), fill=color)
            else:
                draw.line((x-2, y-2, x+2, y+2), fill=color, width=1)
                draw.line((x+2, y-2, x-2, y+2), fill=color, width=1)

    for g in glyphs:
        color = colors['XYZ'.index(g.axis)]
        x, y = at(g.label)
        draw.ellipse((x-9, y-9, x+9, y+9), fill=color, outline='#18202a', width=1)
        draw.text((x, y), g.axis, font=font, fill='#18202a', anchor='mm')
