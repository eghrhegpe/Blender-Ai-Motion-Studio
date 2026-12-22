import bpy, json, sys
from pathlib import Path
argv = sys.argv[sys.argv.index("--") + 1:]
blend, out = Path(argv[0]), Path(argv[1])
bpy.ops.wm.open_mainfile(filepath=str(blend))
dg = bpy.context.evaluated_depsgraph_get()
rows = []
for ob in bpy.data.objects:
    if ob.type != "MESH" or "椅腿" not in ob.name:
        continue
    ev = ob.evaluated_get(dg)
    m = ev.to_mesh()
    pts = [tuple(round(c, 6) for c in (ev.matrix_world @ v.co)) for v in m.vertices]
    lo = [min(p[i] for p in pts) for i in range(3)]
    hi = [max(p[i] for p in pts) for i in range(3)]
    mirror = {(round(-p[0], 6), p[1], p[2]) for p in pts}
    rows.append(dict(name=ob.name, verts=len(m.vertices), loc=list(ob.location),
                     lo=lo, hi=hi,
                     size=[round(hi[i] - lo[i], 6) for i in range(3)],
                     center=[round((lo[i] + hi[i]) / 2, 6) for i in range(3)],
                     x_symmetric=(set(pts) == mirror)))
    ev.to_mesh_clear()
out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
print("leg rows:", len(rows))
