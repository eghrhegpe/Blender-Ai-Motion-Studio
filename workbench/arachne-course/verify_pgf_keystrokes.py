"""Does the keystroke sequence a course shows actually reproduce PGF's geometry?

A lesson step displays keys, not code: 'O → Alt+S → 0.02 → Enter'. If that
sequence lands on a different shape than engine/mesh_ops.py's PGF, the tutorial
teaches something the course itself does not do, and nothing in the pipeline
catches it - scene.py only checks that hints match keys in count.

This runs both paths on the same tube and the same selection:

  A  engine PGF:  KDTree over the picked verts, w = 1-3x^2+2x^3, co += normal*delta*w
  B  real keys:   proportional editing on, falloff SMOOTH, size = radius,
                  bpy.ops.transform.shrink_fatten(value=delta)

and reports per-vertex weight (displacement / distance) for both, plus the worst
positional gap.

Run: blender -b -P workbench/arachne-course/verify_pgf_keystrokes.py
"""

import json
import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from engine import mesh_ops  # noqa: E402

SEGMENTS = 64
RINGS = 11
RADIUS = 0.25
HEIGHT = 0.345
DEPTH = 0.020
FALLOFF = 0.060


def build_tube():
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)
    bm = bmesh.new()
    rings = []
    for r in range(RINGS):
        z = HEIGHT * r / (RINGS - 1)
        rings.append([bm.verts.new((math.cos(2 * math.pi * i / SEGMENTS) * RADIUS,
                                    math.sin(2 * math.pi * i / SEGMENTS) * RADIUS, z))
                      for i in range(SEGMENTS)])
    for lo, up in zip(rings, rings[1:]):
        for i in range(SEGMENTS):
            j = (i + 1) % SEGMENTS
            bm.faces.new((lo[i], lo[j], up[j], up[i]))
    me = bpy.data.meshes.new("tube")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("tube", me)
    bpy.context.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)
    return ob


def pick(ob):
    """Same structural selection the course uses: every 2nd open chain."""
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='EDGE')
    bpy.ops.mesh.select_all(action='DESELECT')
    bm = bmesh.from_edit_mesh(ob.data)
    chosen = mesh_ops.structural_edges(bm, "open-chains", 2)
    for e in bm.edges:
        e.select_set(e in chosen)
    bmesh.update_edit_mesh(ob.data)
    bpy.ops.mesh.select_mode(type='VERT')
    return sorted(v.index for v in ob.data.vertices if False) or None


def coords(ob):
    bpy.ops.object.mode_set(mode='OBJECT')
    vals = [Vector(v.co) for v in ob.data.vertices]
    bpy.ops.object.mode_set(mode='EDIT')
    return vals


def main():
    ob = build_tube()
    pick(ob)
    before = coords(ob)
    picked_idx = set()
    bm = bmesh.from_edit_mesh(ob.data)
    bmesh.ops.dissolve_degenerate  # keep bmesh referenced before reading selection
    for v in bm.verts:
        if v.select:
            picked_idx.add(v.index)

    # ---- A: engine PGF
    prev = {"v": [list(v) for v in before], "sel": [[], [], []], "e": [], "f": [], "mode": "VERT", "target": None}
    rec = mesh_ops.edit(ob, {"op": "PGF", "args": [str(DEPTH), str(FALLOFF)]}, prev)
    after_engine = [Vector(v) for v in rec["v"]]

    # ---- B: real keystrokes on a fresh copy of the same state
    bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.object.delete(use_global=False)
    ob2 = build_tube()
    pick(ob2)
    ts = bpy.context.tool_settings
    ts.use_proportional_edit = True
    ts.proportional_edit_falloff = 'SMOOTH'
    ts.proportional_size = FALLOFF
    bpy.ops.transform.shrink_fatten(value=DEPTH)
    after_keys = coords(ob2)

    # ---- compare
    rows = []
    for i, (a, b) in enumerate(zip(after_engine, after_keys)):
        w_engine = (a - before[i]).length / DEPTH
        w_keys = (b - before[i]).length / DEPTH
        rows.append((i, w_engine, w_keys, (a - b).length))

    def bucket(lo, hi):
        sel = [r for r in rows if lo <= r[1] < hi]
        if not sel:
            return None
        return {"n": len(sel),
                "w_engine": round(sum(r[1] for r in sel) / len(sel), 4),
                "w_keys": round(sum(r[2] for r in sel) / len(sel), 4)}

    moved = [r for r in rows if r[1] > 1e-9 or r[2] > 1e-9]
    out = {
        "picked_verts": len(picked_idx),
        "moved_engine": sum(1 for r in rows if r[1] > 1e-9),
        "moved_keys": sum(1 for r in rows if r[2] > 1e-9),
        "weight_at_peak": bucket(0.999, 1.001),
        "weight_0.5_0.75": bucket(0.5, 0.75),
        "weight_0.1_0.4": bucket(0.1, 0.4),
        "weight_0.001_0.1": bucket(0.001, 0.1),
        "worst_gap_mm": round(max(r[3] for r in rows) * 1000, 3),
        "mean_gap_mm": round(sum(r[3] for r in rows) / len(rows) * 1000, 3),
        "moved_verts": len(moved),
    }
    print("KEYS " + json.dumps(out, indent=2, ensure_ascii=False))
    bpy.ops.object.mode_set(mode='OBJECT')


if __name__ == "__main__":
    main()