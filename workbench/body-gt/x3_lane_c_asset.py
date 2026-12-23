"""X3 lane C: extract the CC0 artist-made shoes (material slot F00_002_01_Shoes_01_CLOTH, AvatarSample_E via lochara raw GLB)
as an independent reference asset: stats, right-shoe blend, and reference numbers for lane A/B comparison."""
import bpy, bmesh, json, sys
from pathlib import Path
import numpy as np

OUT = Path(__file__).resolve().parent / "out" / "e6" / "x3" / "C"
SRC = OUT / "vrm_e.blend"

bpy.ops.wm.open_mainfile(filepath=str(SRC))
body = bpy.data.objects["Body"]
me = body.data
slot = [i for i, m in enumerate(me.materials) if m and "Shoes" in m.name][0]
faces = [p.index for p in me.polygons if p.material_index == slot]
print("[C] shoes slot", slot, me.materials[slot].name, "faces", len(faces), flush=True)
# copy Body object -> prune to shoe faces via bmesh
sh = body.copy(); sh.data = body.data.copy(); sh.name = "C_shoes"; bpy.context.collection.objects.link(sh)
bm = bmesh.new(); bm.from_mesh(sh.data); bm.faces.ensure_lookup_table()
bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index != slot], context="FACES")
bm.to_mesh(sh.data); bm.free(); sh.data.update()
# split into connected components (per shoe)
bm = bmesh.new(); bm.from_mesh(sh.data); bm.verts.ensure_lookup_table()
seen = set(); comps = []
for v in bm.verts:
    if v.index in seen: continue
    st = [v]; seen.add(v.index); comp = []
    while st:
        c = st.pop(); comp.append(c.index)
        for e in c.link_edges:
            o = e.other_vert(c)
            if o.index not in seen: seen.add(o.index); st.append(o)
    comps.append(comp)
comps.sort(key=len, reverse=True)
print("[C] components:", [len(c) for c in comps][:8], flush=True)
bm.free()
V = np.array([tuple(sh.matrix_world @ v.co) for v in sh.data.vertices])
stats = {"source": "AvatarSample_E (VRoid, CC0) via lochara r2-vroid-cc0.raw.glb", "material_slot": me.materials[slot].name,
         "components_verts": [len(c) for c in comps][:6], "total_verts": int(len(V)), "total_faces": len(sh.data.polygons)}
tris = sum(len(p.vertices) - 2 for p in sh.data.polygons); quads = sum(1 for p in sh.data.polygons if len(p.vertices) == 4)
ngons = sum(1 for p in sh.data.polygons if len(p.vertices) > 4)
stats.update({"tris": tris, "quads": quads, "ngons": ngons, "quad_ratio": round(quads / max(1, len(sh.data.polygons)), 3)})
# topology via bmesh
bm = bmesh.new(); bm.from_mesh(sh.data)
bnd = sum(1 for e in bm.edges if len(e.link_faces) == 1); nm = sum(1 for e in bm.edges if len(e.link_faces) > 2)
stats.update({"edges": len(bm.edges), "boundary_edges": bnd, "nonmanifold_edges": nm, "uv_layers": [u.name for u in sh.data.uv_layers]})
bm.free()
groups = [g.name for g in sh.vertex_groups]
wcount = {}
for v in sh.data.vertices:
    gs = [sh.vertex_groups[g.group].name for g in v.groups if g.weight > 1e-4]
    wcount[len(gs)] = wcount.get(len(gs), 0) + 1
stats.update({"vertex_groups": len(groups), "influences_hist": dict(sorted(wcount.items())),
              "bone_examples": sorted(set(sum(([sh.vertex_groups[g.group].name for g in v.groups if g.weight > 1e-4] for v in sh.data.vertices[:400]), [])))[:14]})
# per-shoe bbox (largest 2 comps)
info = []
for ci, comp in enumerate(comps[:2]):
    P = V[comp]; info.append({"comp": ci, "verts": len(comp), "bbox_min": P.min(0).round(4).tolist(), "bbox_max": P.max(0).round(4).tolist(),
                              "size_mm": ((P.max(0) - P.min(0)) * 1000).round(1).tolist()})
stats["shoe_components"] = info
# keep ALL shoe components (per shoe: boot body + sole + strap), split L/R by component centroid x sign
bm = bmesh.new(); bm.from_mesh(sh.data); bm.verts.ensure_lookup_table()
comp_x = {ci: float(np.mean([V[i][0] for i in c])) for ci, c in enumerate(comps)}
left = [ci for ci, x in comp_x.items() if x < 0]; right = [ci for ci, x in comp_x.items() if x >= 0]
stats["components_per_side"] = {"left": [len(comps[c]) for c in left], "right": [len(comps[c]) for c in right]}
stats["side_bbox_mm"] = {}
for nm, cs in (("left", left), ("right", right)):
    P = np.array([V[i] for c in cs for i in comps[c]]); stats["side_bbox_mm"][nm] = {"size": ((P.max(0) - P.min(0)) * 1000).round(1).tolist(), "z": [round(float(P[:, 2].min()), 4), round(float(P[:, 2].max()), 4)]}
bm.free()
bpy.data.objects.remove(body, do_unlink=True)
# delete other objects
for o in list(bpy.context.scene.objects):
    if o is not sh: bpy.data.objects.remove(o, do_unlink=True)
sh.name = "C_shoes"
(OUT / "c_asset_stats.json").write_text(json.dumps(stats, indent=2) + "\n")
bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "c_shoes.blend"))
print("[C] stats:", json.dumps(stats)[:1400], flush=True)
