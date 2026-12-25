"""Probe: can one radial proportional move produce the pleats n29 gets from vertexPatch?

The engine's PG is hand-written - a KDTree over the selected vertices, a smoothstep
weight, then a fixed-axis displacement (co[k] += delta*w). Swapping that axis for the
radial direction from the section centre is what this probe simulates offline: build
the lofted tube with keystrokes, select every other rim vertex, push it outward with a
smooth falloff, and render. If the silhouette reads as cloth pleats, one new engine
command is enough and nothing has to change in Arachne's Rust side.

    blender -b -P radial_fold_probe.py -- \
        --out /tmp/radial-fold --pleats 20 --depth 0.020 --falloff 0.5

Writes <out>/model.blend and <out>/probe.json (vertex/face counts and per-ring radii).
"""

import bpy
import bmesh
import json
import math
import os
import sys
from mathutils import Vector

# n29's own section table, converted from millimetres: [x, z, y, rx, rz]
SECTIONS = [
    [0.0, 0.0, 0.000, 0.250, 0.177],
    [0.0, 0.0, 0.0345, 0.2407, 0.1664],
    [0.0, 0.0, 0.069, 0.2314, 0.1558],
    [0.0, 0.0, 0.1035, 0.2221, 0.1452],
    [0.0, 0.0, 0.138, 0.2128, 0.1346],
    [0.0, 0.0, 0.1725, 0.2035, 0.1240],
    [0.0, 0.0, 0.207, 0.1942, 0.1134],
    [0.0, 0.0, 0.2415, 0.1849, 0.1028],
    [0.0, 0.0, 0.276, 0.1756, 0.0922],
    [0.0, 0.0, 0.3105, 0.1663, 0.0816],
    [0.0, 0.0, 0.345, 0.158, 0.080],
]
SEGMENTS = 64


def args():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = {"out": "/tmp/radial-fold", "pleats": 20, "depth": 0.020, "falloff": 0.5,
           "scale": 5.0, "valley": 0.0, "thickness": 0.0}
    i = 0
    while i < len(argv) - 1:
        out[argv[i].lstrip("-")] = argv[i + 1]
        i += 2
    out["pleats"] = int(out["pleats"])
    out["depth"] = float(out["depth"])
    out["falloff"] = float(out["falloff"])
    out["scale"] = float(out["scale"])
    out["valley"] = float(out["valley"])
    out["thickness"] = float(out["thickness"])
    return out


def smoothstep(x):
    x = min(max(x, 0.0), 1.0)
    return 1 - 3 * x * x + 2 * x * x * x


def build_tube(segments=SEGMENTS):
    """Keystroke-equivalent of the loft: a ring, then eight extrusions, each scaled."""
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=False, segments=segments, radius=1.0)
    ring = list(bm.verts)
    rings = [ring]
    for sect in SECTIONS[1:]:
        prev = rings[-1]
        nxt = [bm.verts.new(v.co + Vector((0, 0, SECTIONS[1][2]))) for v in prev]
        for a, b in zip(prev, nxt):
            bm.edges.new((a, b))
        rings.append(nxt)
    for ring, sect in zip(rings, SECTIONS):
        rx, rz, y = sect[3], sect[4], sect[2]
        for v in ring:
            ang = math.atan2(v.co.y, v.co.x)
            v.co = Vector((math.cos(ang) * rx, math.sin(ang) * rz, y))
    for lower, upper in zip(rings, rings[1:]):
        for i in range(segments):
            j = (i + 1) % segments
            bm.faces.new((lower[i], lower[j], upper[j], upper[i]))
    bm.verts.ensure_lookup_table()
    me = bpy.data.meshes.new("probe")
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("probe", me)
    bpy.context.collection.objects.link(ob)
    for p in me.polygons:
        p.use_smooth = False
    return ob


def radial_move_once(bm, pleats, depth, falloff, segments=SEGMENTS, half_shift=None):
    """One keystroke: select every (segments/pleats)th vertex of each ring, push
    it outward along its own radius with a smoothstep falloff.

    This mirrors engine/mesh_ops.py PG line for line - KDTree, smoothstep weight,
    per-vertex displacement - with the fixed axis replaced by the radial direction.
    """
    step = max(segments // pleats, 2)
    idx = sorted({round(k * segments / pleats) % segments for k in range(pleats)})
    if half_shift:
        idx = sorted({(i + half_shift) % segments for i in idx})
    bm.verts.ensure_lookup_table()
    rings_n = len(bm.verts) // segments
    # bmesh indices run across all rings, so pick per ring - otherwise every ring
    # gets a different set of peaks and the pleats stagger.
    sel = [bm.verts[r * segments + i] for r in range(rings_n) for i in idx]
    center = Vector((0, 0, 0))
    moved = {}
    for v in bm.verts:
        best = min((v.co - p.co).length for p in sel)
        w = smoothstep(1 - best / falloff) if falloff > 1e-9 else (1.0 if v in sel else 0.0)
        if w <= 0:
            continue
        rad = Vector((v.co.x - center.x, v.co.y - center.y, 0))
        if rad.length < 1e-9:
            continue
        co = v.co.copy()
        co += rad.normalized() * depth * w
        moved[v] = co
    for v, co in moved.items():
        v.co = co


def radial_fold(ob, pleats, depth, falloff, segments=SEGMENTS, valley=0.0):
    """The core question: can radial proportional moves produce the pleats that
    n29 gets from one vertexPatch?"""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    radial_move_once(bm, pleats, depth, falloff, segments)
    if valley:
        # second keystroke: same move on the valleys, pulling in
        radial_move_once(bm, pleats, -valley, falloff, segments,
                         half_shift=max(round(segments / pleats / 2), 1))
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()


def report(ob, path):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.verts.ensure_lookup_table()
    ys = sorted({round(v.co.z, 6) for v in bm.verts})
    rings = []
    for y in ys:
        rs = [math.hypot(v.co.x, v.co.y) for v in bm.verts if abs(v.co.z - y) < 1e-6]
        if rs:
            rings.append({"y": y, "n": len(rs), "rmin": round(min(rs), 5), "rmax": round(max(rs), 5)})
    data = {"verts": len(bm.verts), "faces": len(bm.faces),
            "quads": sum(1 for f in bm.faces if len(f.verts) == 4), "rings": rings}
    bm.free()
    with open(path, "w") as f:
        json.dump(data, f, indent=2)
    return data


def main():
    o = args()
    os.makedirs(o["out"], exist_ok=True)
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    ob = build_tube()
    before = report(ob, os.path.join(o["out"], "before.json"))
    radial_fold(ob, o["pleats"], o["depth"], o["falloff"], valley=o["valley"])
    if o["thickness"]:
        mod = ob.modifiers.new("Solidify", 'SOLIDIFY')
        mod.thickness = o["thickness"]
        mod.offset = -1.0
        bpy.context.view_layer.objects.active = ob
        bpy.ops.object.modifier_apply(modifier=mod.name)
    after = report(ob, os.path.join(o["out"], "probe.json"))
    # form_shots.py places a 72 mm camera at 1.25x the bounding span, which needs a
    # body-scale subject; the skirt itself is 345 mm, so scale it up for review only.
    ob.scale = (o["scale"],) * 3
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(o["out"], "model.blend"))
    print("BEFORE", json.dumps({k: before[k] for k in ("verts", "faces", "quads")}))
    print("AFTER ", json.dumps({k: after[k] for k in ("verts", "faces", "quads")}))
    for r in after["rings"]:
        print("ring y=%.4f n=%d r=%.4f..%.4f spread=%.1f mm"
              % (r["y"], r["n"], r["rmin"], r["rmax"], (r["rmax"] - r["rmin"]) * 1000))


if __name__ == "__main__":
    main()