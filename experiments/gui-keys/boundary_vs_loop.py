import bpy, bmesh, json

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.mesh.primitive_cylinder_add(vertices=16, radius=1.0, depth=2.0)
ob = bpy.context.view_layer.objects.active
me = ob.data
bm = bmesh.new(); bm.from_mesh(me)
caps = [f for f in bm.faces if abs(f.normal.z) > 0.9]
bmesh.ops.delete(bm, geom=caps, context="FACES_ONLY")
bm.to_mesh(me); bm.free()


def boundary_loops(mesh):
    bm = bmesh.new(); bm.from_mesh(mesh)
    edges = [e for e in bm.edges if len(e.link_faces) == 1]
    seen = set(); loops = []
    for e in edges:
        if e.index in seen:
            continue
        stack = [e]; comp = []
        seen.add(e.index)
        while stack:
            cur = stack.pop(); comp.append(cur)
            for v in cur.verts:
                for nb in v.link_edges:
                    if nb.index in seen or len(nb.link_faces) != 1:
                        continue
                    seen.add(nb.index); stack.append(nb)
        zs = [v.co.z for e2 in comp for v in e2.verts]
        loops.append({"edges": len(comp), "zmin": round(min(zs), 4), "zmax": round(max(zs), 4),
                      "zmean": round(sum(zs) / len(zs), 4)})
    bm.free()
    return loops


loops = boundary_loops(me)
top = max(loops, key=lambda l: l["zmean"])

bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.mesh.region_to_loop()
bm = bmesh.new(); bm.from_mesh(bpy.context.edit_object.data)
sel = [e for e in bm.edges if e.select]
sel_zs = sorted({round(v.co.z, 3) for e in sel for v in e.verts})
n_sel = len(sel)
bm.free()
bpy.ops.object.mode_set(mode="OBJECT")

json.dump({"boundary_loops": loops, "top_by_zmean": top,
           "region_to_loop_edges": n_sel, "region_to_loop_z": sel_zs},
          open("/tmp/gui_probe/boundary.json", "w"), ensure_ascii=False, indent=1)
print("BOUNDARY", loops, n_sel, sel_zs)
