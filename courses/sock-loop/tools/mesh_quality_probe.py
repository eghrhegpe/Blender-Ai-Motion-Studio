# -*- coding: utf-8 -*-
"""Read-only mesh quality probe for any preview/native model.blend.

Usage:
  blender -b <model.blend> --python <this> -- <out.json>
Reports, for every MESH object:
  base mesh:   verts / faces / tris / quads / ngons, non-manifold edges, boundary edges,
               degenerate faces (area < 1e-10), loose verts, euler characteristic
  evaluated:   modifier stack applied (depsgraph): tris, bbox, min z, BVH self-intersection pairs
"""
import bpy, bmesh, json, sys
from pathlib import Path
from mathutils.bvhtree import BVHTree

out_path = Path(sys.argv[sys.argv.index("--") + 1])
deps = bpy.context.evaluated_depsgraph_get()
report = {}
for ob in sorted(bpy.data.objects, key=lambda o: o.name):
    if ob.type != 'MESH':
        continue
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.verts.ensure_lookup_table()
    base = dict(
        verts=len(bm.verts), faces=len(bm.faces),
        tris=sum(1 for f in bm.faces if len(f.verts) == 3),
        quads=sum(1 for f in bm.faces if len(f.verts) == 4),
        ngons=sum(1 for f in bm.faces if len(f.verts) > 4),
        nonmanifold_edges=sum(1 for e in bm.edges if not e.is_manifold and not e.is_boundary),
        boundary_edges=sum(1 for e in bm.edges if e.is_boundary),
        degenerate_faces=sum(1 for f in bm.faces if f.calc_area() < 1e-10),
        loose_verts=sum(1 for v in bm.verts if not v.link_edges),
        euler=len(bm.verts) - len(bm.edges) + len(bm.faces),
    )
    bm.free()

    me = bpy.data.meshes.new_from_object(ob.evaluated_get(deps))
    bm2 = bmesh.new()
    bm2.from_mesh(me)
    bm2.normal_update()
    tree = BVHTree.FromBMesh(bm2)
    pairs = tree.overlap(tree)
    # overlap() is symmetric and includes each pair twice plus self face pairs; keep i<j
    seen = set()
    for a, b in pairs:
        if a != b:
            seen.add((min(a, b), max(a, b)))
    cos = [ob.matrix_world @ v.co for v in bm2.verts]
    ev = dict(
        tris=sum(len(f.verts) - 2 for f in bm2.faces),
        self_intersection_pairs=len(seen),
        bbox_min=[round(min(c[i] for c in cos), 4) for i in range(3)],
        bbox_max=[round(max(c[i] for c in cos), 4) for i in range(3)],
        volume_m3=round(bm2.calc_volume(signed=False), 8),
    )
    bm2.free()
    bpy.data.meshes.remove(me)
    report[ob.name] = dict(
        base=base, evaluated=ev,
        modifiers=[m.type for m in ob.modifiers],
        materials=[s.name if s else None for s in ob.material_slots],
    )

out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("QUALITY_OK", out_path, json.dumps({k: {"base_v": v["base"]["verts"], "eval_tris": v["evaluated"]["tris"],
                                             "nm": v["base"]["nonmanifold_edges"],
                                             "selfint": v["evaluated"]["self_intersection_pairs"]}
                                         for k, v in report.items()}, ensure_ascii=False))