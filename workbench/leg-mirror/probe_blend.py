import bpy, json, sys
from pathlib import Path
argv = sys.argv[sys.argv.index("--") + 1:]
blend, out = Path(argv[0]), Path(argv[1])
bpy.ops.wm.open_mainfile(filepath=str(blend))
dg = bpy.context.evaluated_depsgraph_get()
rows = []
for ob in bpy.data.objects:
    if ob.type != "MESH":
        continue
    ev = ob.evaluated_get(dg)
    m = ev.to_mesh()
    pts = [list(ev.matrix_world @ v.co) for v in m.vertices]
    lo = [min(p[i] for p in pts) for i in range(3)]
    hi = [max(p[i] for p in pts) for i in range(3)]
    rows.append(dict(name=ob.name, verts=len(m.vertices),
                     loc=[round(x, 6) for x in ob.location],
                     scale=[round(x, 6) for x in ob.scale],
                     rot=[round(x, 6) for x in ob.rotation_euler],
                     mods=[md.type for md in ob.modifiers],
                     lo=[round(x, 6) for x in lo], hi=[round(x, 6) for x in hi],
                     size=[round(hi[i] - lo[i], 6) for i in range(3)]))
    ev.to_mesh_clear()
out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
print("probe rows:", len(rows))
