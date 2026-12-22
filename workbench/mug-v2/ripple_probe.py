import bpy, bmesh, math, numpy as np

bpy.ops.wm.read_factory_settings(use_empty=True)

def ripple(label, make):
    ob = make()
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    pts = np.array([list(v.co) for v in me.vertices])
    r = np.hypot(pts[:, 0], pts[:, 1])
    outer = pts[r > 0.3]
    zmin = outer[:, 2].min()
    band = outer[outer[:, 2] < zmin + 0.10]
    ang = np.arctan2(band[:, 1], band[:, 0])
    rad = np.hypot(band[:, 0], band[:, 1])
    bins = np.floor((ang + math.pi) / (2 * math.pi) * 32).astype(int) % 32
    means = np.array([rad[bins == k].mean() if (bins == k).any() else np.nan for k in range(32)])
    # measure z along outer bottom ring too
    zb = np.array([band[:, 2][bins == k].min() if (bins == k).any() else np.nan for k in range(32)])
    print(label, "outer zmin", round(float(zmin), 4), "band n", len(band),
          "r mean", round(float(np.nanmean(means)), 4),
          "r p2p", round(float(np.nanmax(means) - np.nanmin(means)), 5),
          "r std", round(float(np.nanstd(means)), 5),
          "z p2p", round(float(np.nanmax(zb) - np.nanmin(zb)), 5), flush=True)
    ev.to_mesh_clear()

def cyl(verts=32, bottom_scale=None, bevel=None):
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts)
    ob = bpy.context.object
    if bottom_scale or bevel:
        bm = bmesh.new(); bm.from_mesh(ob.data)
        if bottom_scale:
            for v in bm.verts:
                if v.co.z < 0:
                    v.co.x *= bottom_scale; v.co.y *= bottom_scale
        if bevel:
            for v in bm.verts:
                if v.co.z < -0.9:
                    pass
        bm.to_mesh(ob.data); bm.free()
    if bevel:
        # select bottom boundary edges via bmesh and bevel directly
        bm = bmesh.new(); bm.from_mesh(ob.data)
        edges = [e for e in bm.edges if all(v.co.z < 0 for v in e.verts) and abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-6]
        bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=2, affect='EDGES', profile=0.5)
        bm.to_mesh(ob.data); bm.free()
    m = ob.modifiers.new("s", "SUBSURF"); m.levels = 2; m.render_levels = 2
    return ob

ripple("cyl32 sub2", lambda: cyl(32))
ripple("cyl16 sub2", lambda: cyl(16))
ripple("cyl32 bottom-scaled sub2", lambda: cyl(32, bottom_scale=0.86))
ripple("cyl32 bottom-scaled+bevel0.05 sub2", lambda: cyl(32, bottom_scale=0.86, bevel=0.05))
ripple("cyl32 bottom-scaled+bevel0.12 sub2", lambda: cyl(32, bottom_scale=0.86, bevel=0.12))
