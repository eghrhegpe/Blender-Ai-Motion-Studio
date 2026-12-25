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
    out = {"out": "/tmp/radial-fold", "pleats": 20, "depth": 0.020, "falloff": 0.012,
           "scale": 5.0, "valley": 0.0, "thickness": 0.0,
           "waist": 0.0, "gradient": 0.0, "hem": 0.0, "round_first": 1}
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
    out["waist"] = float(out["waist"])
    out["gradient"] = float(out["gradient"])
    out["hem"] = float(out["hem"])
    out["round_first"] = int(out["round_first"])
    return out


def smoothstep(x):
    x = min(max(x, 0.0), 1.0)
    return 1 - 3 * x * x + 2 * x * x * x


def build_tube(segments=SEGMENTS, circular=False):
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
        if circular:
            rz = rx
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


def radial_move_once(bm, pleats, depth, falloff, segments=SEGMENTS, half_shift=None,
                     waist=0.0, gradient=0.0, top=None, height=None):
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
        # engine PG uses w = 1 - 3x^2 + 2x^3 with x = dist/r, i.e. it already
        # decays with distance - passing 1-x would invert the falloff.
        w = smoothstep(best / falloff) if falloff > 1e-9 else (1.0 if v in sel else 0.0)
        if w <= 0:
            continue
        rad = Vector((v.co.x - center.x, v.co.y - center.y, 0))
        if rad.length < 1e-9:
            continue
        co = v.co.copy()
        # A real pleated skirt has almost no fold at the waistband and the deepest
        # fold at the hem, so the displacement is scaled by height, not constant.
        k = 1.0
        if top is not None and height:
            # The section table puts the hem at z=0 and the waist at z=345, so the
            # waistband is a band measured DOWN from the top, not up from the bottom.
            band = top - waist
            if waist and v.co.z > band:
                k = 0.0
            elif gradient:
                t = (band - v.co.z) / max(height - waist, 1e-6)
                k = max(min(t, 1.0), 0.0) ** gradient
        co += rad.normalized() * depth * w * k
        moved[v] = co
    for v, co in moved.items():
        v.co = co


def squash_to_ellipse(ob):
    """Scale each ring's Y by the section table's rz/rx ratio.

    The pleats have to be cut on a round tube: on an ellipse the same vertical
    column has a different polar angle at the hem than at the waist, so the
    angular sort in the engine's selector cannot line the columns up (measured
    4.1..24.4 deg spread versus a flat 11.25 on the circle).
    """
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.verts.ensure_lookup_table()
    ratios = [(sect[2], sect[4] / sect[3]) for sect in SECTIONS]
    for v in bm.verts:
        z = min(max(v.co.z, ratios[0][0]), ratios[-1][0])
        r = min(ratios, key=lambda item: abs(item[0] - z))[1]
        v.co.y *= r
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()


def hem_wave(bm, amount, pleats, segments=SEGMENTS):
    """Break the perfect hem ellipse: peaks sit slightly higher than valleys, and the
    offset fades out over the lower third. One more keystroke-sized edit, and the one
    thing a constant-depth fold cannot produce on its own."""
    bm.verts.ensure_lookup_table()
    zs = [v.co.z for v in bm.verts]
    low, span = min(zs), (max(zs) - min(zs)) or 1.0
    for v in bm.verts:
        t = (v.co.z - low) / span
        if t > 0.35:
            continue
        th = math.atan2(v.co.y, v.co.x)
        w = (1 - t / 0.35) ** 2
        v.co.z += amount * math.cos(pleats * th) * w


def radial_fold(ob, pleats, depth, falloff, segments=SEGMENTS, valley=0.0,
                waist=0.0, gradient=0.0, hem=0.0):
    """The core question: can radial proportional moves produce the pleats that
    n29 gets from one vertexPatch?"""
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    zs = [v.co.z for v in bm.verts]
    top, height = max(zs), max(zs) - min(zs)
    kw = dict(waist=waist, gradient=gradient, top=top, height=height)
    radial_move_once(bm, pleats, depth, falloff, segments, **kw)
    if valley:
        # second keystroke: same move on the valleys, pulling in
        radial_move_once(bm, pleats, -valley, falloff, segments,
                         half_shift=max(round(segments / pleats / 2), 1), **kw)
    if hem:
        hem_wave(bm, hem, pleats, segments)
    bm.to_mesh(ob.data)
    bm.free()
    ob.data.update()


def report(ob, path):
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    bm.verts.ensure_lookup_table()
    verts = list(bm.verts)
    rings = []
    for r in range(len(verts) // SEGMENTS):
        chunk = verts[r * SEGMENTS:(r + 1) * SEGMENTS]
        rs = [math.hypot(v.co.x, v.co.y) for v in chunk]
        zs = [v.co.z for v in chunk]
        rings.append({"y": round(sum(zs) / len(zs), 5), "n": len(chunk),
                      "rmin": round(min(rs), 5), "rmax": round(max(rs), 5),
                      "zspan": round(max(zs) - min(zs), 5)})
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
    ob = build_tube(circular=bool(o["round_first"]))
    before = report(ob, os.path.join(o["out"], "before.json"))
    radial_fold(ob, o["pleats"], o["depth"], o["falloff"], valley=o["valley"],
                waist=o["waist"], gradient=o["gradient"], hem=o["hem"])
    if o["round_first"]:
        squash_to_ellipse(ob)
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
        print("ring y=%.4f n=%d r=%.4f..%.4f pleat=%.1f mm zspan=%.1f mm"
              % (r["y"], r["n"], r["rmin"], r["rmax"],
                 (r["rmax"] - r["rmin"]) * 1000, r["zspan"] * 1000))


if __name__ == "__main__":
    main()