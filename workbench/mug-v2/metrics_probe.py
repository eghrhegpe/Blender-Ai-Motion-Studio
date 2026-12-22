import bpy, sys, os, numpy as np
sys.path.insert(0, os.path.abspath("engine"))
from form_quality import slice_roundness, max_dihedral

bpy.ops.wm.open_mainfile(filepath=sys.argv[-1])
ob = next(o for o in bpy.context.scene.objects if o.type == "MESH")
dg = bpy.context.evaluated_depsgraph_get()
ev = ob.evaluated_get(dg)
me = ev.to_mesh()
M = ob.matrix_world
V = np.array([list(M @ v.co) for v in me.vertices])
tris = []
me.calc_loop_triangles()
for lt in me.loop_triangles:
    tris.append(tuple(lt.vertices))
T = np.array(tris, int)
print("mesh", len(V), len(T), "bbox", np.round(V.min(0), 3), np.round(V.max(0), 3), flush=True)
for z in (0.2, 0.4, 0.6, 0.9, 1.0, 1.2, 1.5, 1.8, 1.94):
    try:
        r = slice_roundness(V, T, "Z", z)
        print("roundness z=%.2f -> %.5f (r=%.4f pts=%d loops=%d)" % (z, r["roundness"], r["radius"], r["points"], r["loops"]), flush=True)
    except Exception as e:
        print("roundness z=%.2f error %s" % (z, e), flush=True)
boxes = {
    "all": None,
    "body+handle (z<1.85)": [-2, -2, 0, 2.2, 2, 1.85],
    "handle x>1.05": [1.05, -0.4, 0.2, 1.9, 0.4, 1.75],
    "roots x0.9-1.35": [0.9, -0.45, 0.25, 1.35, 0.45, 1.75],
    "body only x<0.9": [-1.2, -1.2, 0, 0.9, 1.2, 1.95],
}
for name, box in boxes.items():
    try:
        ang, cnt = max_dihedral(V, T, box)
        print("dihedral %-22s max %.2f over %d edges" % (name, ang, cnt), flush=True)
    except Exception as e:
        print("dihedral %-22s error %s" % (name, e), flush=True)
