"""Blender probe: course-agnostic structural evidence for any evaluated model.

    blender -b <model.blend> --python-exit-code 1 \
        --python scripts/course_structure_probe.py -- <out.json>

For every mesh object this records: modifier stack order, evaluated structure
(closedness/components/genus/boundary loops, mirror symmetry, bbox, inward
normal-ray thin-shell statistics) and, when SOLIDIFY is present, the open
pre-shell topology with SOLIDIFY suppressed.  The analysis itself lives in
engine.geometry_intent and contains no course-specific logic.
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from engine import geometry_intent as gi  # noqa: E402


def mesh_arrays(ob, disable_solidify=False):
    saved = []
    if disable_solidify:
        for m in ob.modifiers:
            if m.type == "SOLIDIFY":
                saved.append((m, m.show_viewport))
                m.show_viewport = False
        if saved:
            bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    mw = ob.matrix_world
    verts = [tuple(mw @ v.co) for v in me.vertices]
    faces = [list(p.vertices) for p in me.polygons]
    # Non-adjacent triangle overlap count on the evaluated mesh.
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.transform(mw)
    tree = BVHTree.FromBMesh(bm, epsilon=0.0)
    pairs = tree.overlap(tree)
    bad = set()
    for a, b in pairs:
        if a == b:
            continue
        if set(bm.faces[a].verts) & set(bm.faces[b].verts):
            continue
        bad.add((min(a, b), max(a, b)))
    self_int = len(bad)
    bm.free()
    ev.to_mesh_clear()
    for m, was in saved:
        m.show_viewport = was
    if saved:
        bpy.context.view_layer.update()
    return verts, faces, self_int


def modifier_params(m):
    """Numeric/enum parameters that determine a modifier's geometry effect."""
    if m.type == "SUBSURF":
        return {"levels": int(m.levels), "render_levels": int(m.render_levels)}
    if m.type == "SOLIDIFY":
        return {"thickness": round(float(m.thickness), 6),
                "offset": round(float(m.offset), 6),
                "use_even_offset": bool(m.use_even_offset),
                "use_rim": bool(m.use_rim)}
    if m.type == "BEVEL":
        return {"width": round(float(m.width), 6),
                "segments": int(m.segments),
                "limit_method": str(m.limit_method),
                "angle_limit_deg": round(math.degrees(float(m.angle_limit)), 3)}
    if m.type == "MIRROR":
        return {"use_mirror_merge": bool(m.use_mirror_merge),
                "merge_threshold": round(float(m.merge_threshold), 6)}
    if m.type == "SIMPLE_DEFORM":
        return {"deform_method": str(m.deform_method),
                "deform_axis": str(m.deform_axis),
                "angle_deg": round(math.degrees(float(m.angle)), 3)}
    return {}


def probe(model_path):
    bpy.ops.wm.open_mainfile(filepath=str(model_path))
    out = {"schema": 1, "model": str(model_path), "objects": {}}
    for ob in sorted((o for o in bpy.data.objects if o.type == "MESH"), key=lambda o: o.name):
        verts, faces, self_int = mesh_arrays(ob)
        struct = gi.analyze_structure(verts, faces)
        entry = {
            "modifiers": [{"name": m.name, "type": m.type, "params": modifier_params(m)}
                          for m in ob.modifiers],
            "self_intersections": self_int,
            "structure": struct,
        }
        if any(m.type == "SOLIDIFY" for m in ob.modifiers):
            pv, pf, pself = mesh_arrays(ob, disable_solidify=True)
            pre = gi.analyze_structure(pv, pf)
            entry["pre_solidify"] = {
                "topology": pre["topology"],
                "boundary_loops": pre["boundary_loops"],
                "boundary_loop_count": pre["boundary_loop_count"],
                "bbox": pre["bbox"],
                "self_intersections": pself,
            }
        out["objects"][ob.name] = entry
    return out


def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if not args:
        raise SystemExit("usage: ... -- <out.json>")
    out_path = Path(args[0])
    model = bpy.data.filepath
    evidence = probe(model)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(evidence, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("===COURSE_STRUCTURE===")
    print(json.dumps(evidence, ensure_ascii=False))
    print("===END_COURSE_STRUCTURE===")


if __name__ == "__main__":
    main()
