"""Shared voxel/mesh fixtures for the zero-rule geometry study scripts.

One source of truth so round scripts and tests never duplicate or import each
other's CLI modules.  These are structural research fixtures only; they are
never imported by zero_rule_shadow.py or engine/zero_rule_l2.py.
"""
import math


def bcell(x0, x1, y0, y1, z0, z1):
    return {(i, j, k) for i in range(x0, x1) for j in range(y0, y1)
            for k in range(z0, z1)}


try:  # imported as scripts.zero_rule_geometry_fixtures
    from scripts.zero_rule_internal_structure_probe import (
        bracket_cells, decorated_table_cells, lamp_cells, table_cells)
except ImportError:  # scripts/ on sys.path
    from zero_rule_internal_structure_probe import (
        bracket_cells, decorated_table_cells, lamp_cells, table_cells)


def deco_wedge_cells():
    """Table plus a gusset-like low-fill wedge above the top."""
    wedge = set()
    for i in range(6, 12):
        top = 16 - (i - 6) // 2
        for j in range(9, 11):
            for k in range(12, top + 1):
                wedge.add((i, j, k))
    return table_cells() | wedge


def tilted_support_cells():
    """Plate on two stepped, tilted support legs (6 column fragments)."""
    plate = bcell(0, 20, 0, 20, 10, 12)
    legs = set()
    for z in range(0, 10):
        cx = 1 + z // 3
        for ly in (1, 17):
            for i in range(cx, cx + 2):
                for j in range(ly, ly + 2):
                    legs.add((i, j, z))
    return plate | legs


def curved_arc_cells():
    """Curved voxel strip: curved bearing candidate that stays unresolved."""
    arc = set()
    for i in range(0, 30):
        zc = 2 + round(((i - 15) ** 2) / 40)
        for j in range(9, 11):
            for k in (zc, zc + 1):
                arc.add((i, j, k))
    return arc


def segmented_beam_cells():
    """Table with a beam sampled as two collinear fragments across one gap."""
    cells = (bcell(0, 24, 0, 24, 18, 20) | bcell(2, 5, 10, 14, 0, 18)
             | bcell(19, 22, 10, 14, 0, 18))
    for i in range(5, 19):
        if i == 11:
            continue
        cells |= bcell(i, i + 1, 11, 13, 12, 13)
    return cells


def adjacent_decoration_cells():
    """Table with two adjacent auxiliary attachments that must stay separate."""
    extra = {(i, j, k) for i in range(12, 16) for j in range(9, 12)
             for k in range(12, 18)}
    return deco_wedge_cells() | extra


def smooth_arc_sheet(n=20, radius=1.0, width=0.9, thick=0.05, max_theta=60.0):
    """Smooth curved ribbon mesh with an upward-facing outer face."""
    verts, tris = [], []
    for i in range(n + 1):
        th = math.radians(-max_theta + 2.0 * max_theta * i / n)
        for rr in (radius + thick / 2.0, radius - thick / 2.0):
            for y in (-width / 2.0, width / 2.0):
                verts.append([rr * math.sin(th), y, rr * math.cos(th)])

    def vid(i, ro, yo):
        return i * 4 + ro * 2 + yo

    for i in range(n):
        for yo in (0, 1):
            tris += [(vid(i, 0, yo), vid(i + 1, 0, yo), vid(i + 1, 1, yo)),
                     (vid(i, 0, yo), vid(i + 1, 1, yo), vid(i, 1, yo))]
            tris += [(vid(i, 1, yo), vid(i + 1, 1, yo), vid(i + 1, 0, yo)),
                     (vid(i, 1, yo), vid(i + 1, 0, yo), vid(i, 0, yo))]
        for ro in (0, 1):
            t1 = (vid(i, ro, 0), vid(i + 1, ro, 0), vid(i + 1, ro, 1))
            t2 = (vid(i, ro, 0), vid(i + 1, ro, 1), vid(i, ro, 1))
            tris += [t1, t2] if ro == 0 else [(t1[0], t1[2], t1[1]),
                                              (t2[0], t2[2], t2[1])]
    for i in (0, n):
        a, b, c, d = vid(i, 0, 0), vid(i, 0, 1), vid(i, 1, 1), vid(i, 1, 0)
        tris += [(a, b, c), (a, c, d)]
    return [{"name": "arc_sheet", "vertices": verts, "triangles": tris}]


# Auto-discoverable registry used by round scripts and tests.
FIXTURE_CELL_BUILDERS = {
    "welded_table": table_cells,
    "deco_wedge": deco_wedge_cells,
    "tilted_support": tilted_support_cells,
    "curved_arc": curved_arc_cells,
    "segmented_beam": segmented_beam_cells,
    "adjacent_decoration": adjacent_decoration_cells,
    "bracket_rib": bracket_cells,
    "lamp": lamp_cells,
}
FIXTURE_MESH_BUILDERS = {"smooth_arc_sheet": smooth_arc_sheet}


def list_fixtures():
    return sorted(list(FIXTURE_CELL_BUILDERS) + list(FIXTURE_MESH_BUILDERS))


def build_fixture(name):
    """Return parts for a named fixture (voxel cells wrapped by caller's voxel_mesh)."""
    if name in FIXTURE_CELL_BUILDERS:
        return {"kind": "cells", "name": name, "cells": FIXTURE_CELL_BUILDERS[name]()}
    if name in FIXTURE_MESH_BUILDERS:
        return {"kind": "parts", "name": name, "parts": FIXTURE_MESH_BUILDERS[name]()}
    raise KeyError(name)
