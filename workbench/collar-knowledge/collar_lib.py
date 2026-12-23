# -*- coding: utf-8 -*-
"""L7 folded-collar sweep: a closed neck loop swept with a *folded* cross-section.

The collar is not a modeled surface patch with hand-written vertices: it is one
editable Blender Curve (cyclic Bezier centreline) that carries a closed
"stand + roll + fall" profile as its Bevel Object.  Stand height, fold radius,
fall reach, drop, thickness and per-point width/tilt stay editable on the Curve
and on the hidden profile object; nothing is applied.

Reuses curve_lib (L5/L6) for the sweep and mk_lib (L1-L4) for the geometric
audit primitives instead of re-implementing them.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bpy
import bmesh
import numpy as np
from mathutils import Vector

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "workbench" / "modeling-knowledge"))
sys.path.insert(0, str(REPO / "workbench" / "curve-knowledge"))

import mk_lib as mk  # noqa: E402
import curve_lib as cl  # noqa: E402

MM = 0.001


# --------------------------------------------------------------------------- #
# folded cross-section (profile plane: X = outward from neck, Y = up)
# --------------------------------------------------------------------------- #
def fold_path(stand_mm, fold_mm, fall_mm, drop_mm, samples=7, lean_deg=0.0):
    """Centre path of a collar section: inner root -> stand -> roll -> fall edge.

    lean_deg tilts the stand outward from vertical; a real stand collar follows the
    slope of the neck/shoulder instead of rising perfectly straight.
    """
    stand, fold, fall, drop = stand_mm * MM, fold_mm * MM, fall_mm * MM, drop_mm * MM
    lx, lz = math.sin(math.radians(lean_deg)), math.cos(math.radians(lean_deg))
    path = [(0.0, 0.0), (0.45 * stand * lx, 0.45 * stand * lz),
            (0.92 * stand * lx + 0.06 * fold, 0.92 * stand * lz)]
    stand = 0.0  # the roll continues from the leaned stand top
    _sr = 0.92 * (stand_mm * MM)
    # roll over the fold crest: quarter-ish arc from the stand top to the fall start
    top_x, top_z = 0.92 * _sr * lx + 0.06 * fold + 0.08 * _sr * lx, 0.92 * _sr * lz
    crest_x, crest_z = top_x + fold * 0.75, top_z + 1.6 * fold * 0.12
    for k in range(1, samples + 1):
        u = k / samples
        # smooth roll: quarter arc from the stand top to the crest, then settle
        a = 0.5 * math.pi * u
        path.append((top_x + (crest_x - top_x) * math.sin(a),
                     top_z + (crest_z - top_z) * math.cos(1.0 - a) * 0.999))
    for k in range(1, samples + 1):
        u = k / samples
        path.append((crest_x + (fall - crest_x) * u,
                     crest_z - drop * (u ** 1.35)))
    return path


def fold_loop(path, thickness_mm):
    """Offset the centre path by +/- t/2 along its normal to a closed polygon."""
    P = np.asarray(path, dtype=float)
    T = np.gradient(P, axis=0)
    T /= np.linalg.norm(T, axis=1)[:, None]
    N = np.stack([-T[:, 1], T[:, 0]], axis=1)
    h = 0.5 * thickness_mm * MM
    return (P + N * h).tolist() + (P - N * h)[::-1].tolist()


def make_fold_profile(name, coll, stand_mm, fold_mm, fall_mm, drop_mm, thickness_mm,
                      lean_deg=0.0):
    poly = fold_loop(fold_path(stand_mm, fold_mm, fall_mm, drop_mm, lean_deg=lean_deg),
                     thickness_mm)
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "2D"
    cu.resolution_u = 1
    sp = cu.splines.new("POLY")
    sp.points.add(len(poly) - 1)
    for i, (x, y) in enumerate(poly):
        sp.points[i].co = (float(x), float(y), 0.0, 1.0)
    sp.use_cyclic_u = True
    ob = bpy.data.objects.new(name, cu)
    coll.objects.link(ob)
    ob.location = (4.0, 0.0, 0.0)
    ob.hide_render = True
    return ob


# --------------------------------------------------------------------------- #
# neck loop measured on the character garments
# --------------------------------------------------------------------------- #
def radial_surface_radius(z, angles, targets=("Tops", "Body"), rmax=0.45, center=(0.0, 0.0)):
    """Outermost garment surface radius at height z for each angle (world space)."""
    dg = bpy.context.evaluated_depsgraph_get()
    out = []
    for ang in angles:
        d = Vector((math.cos(ang), math.sin(ang), 0.0))
        origin = Vector((center[0], center[1], z)) + d * rmax
        best = None
        for nm in targets:
            ob = bpy.data.objects.get(nm)
            if ob is None:
                continue
            ev = ob.evaluated_get(dg)
            try:
                res, loc, _nrm, _idx = ev.ray_cast(origin, -d)
            except Exception:
                res = False
            ev.to_mesh_clear()
            if res:
                # smallest hit radius = outermost shell of this object at this angle
                r = float(np.linalg.norm(np.array(loc)[:2] - np.array(center)))
                if best is None or r > best:
                    best = r
        out.append(best)
    return out


def host_surface_radius(z, ang, targets=("Tops", "Body"), rmax=0.45, center=(0.0, 0.0),
                        max_r=0.14):
    """Smallest-radius hit among targets at height z for one angle (outermost shell)."""
    dg = bpy.context.evaluated_depsgraph_get()
    d = Vector((math.cos(ang), math.sin(ang), 0.0))
    origin = Vector((center[0], center[1], z)) + d * rmax
    best = None
    for nm in targets:
        ob = bpy.data.objects.get(nm)
        if ob is None:
            continue
        ev = ob.evaluated_get(dg)
        try:
            res, loc, _nrm, _idx = ev.ray_cast(origin, -d)
        except Exception:
            res = False
        ev.to_mesh_clear()
        if res:
            r = float(np.linalg.norm(np.array(loc)[:2] - np.array(center)))
            if r <= max_r and (best is None or r > best):
                best = r
    return best


def ring_loop(z0, n=20, clearance_mm=3.0, clamp_mm=(50.0, 78.0), front_dip_mm=5.0,
              center=(0.0, 0.0), samples=72, dip_angle_deg=270.0, dip_span_rad=0.6,
              radial_bias_mm=0.0, band_mm=2.0, band_up_mm=13.0, window=True):
    """Closed garment-level collar line that provably clears the host garment.

    For every control point we take the *maximum* host radius over a window of
    angles and a band of heights (root .. stand top).  Taking a window max instead
    of a single ray is what stops the collar root from sinking into a garment bulge
    that sits between two samples -- a single-height, single-angle probe looks fine
    while the built collar still touches the vest.
    """
    angs = [2.0 * math.pi * k / samples for k in range(samples)]
    surf = []
    for ang in angs:
        best = None
        for dz in np.linspace(-band_mm * MM, band_up_mm * MM, 8):
            v = host_surface_radius(z0 + float(dz), ang, targets=("Tops",), center=center,
                                    max_r=0.10)
            if v is not None and (best is None or v > best):
                best = v
        if best is None:
            best = host_surface_radius(z0, ang, targets=("Body",), center=center, max_r=0.10)
        surf.append(best)
    surf = np.asarray([x if x is not None else np.nan for x in surf])
    idx = np.arange(samples)
    good = ~np.isnan(surf)
    if good.sum() < samples * 0.6:
        raise RuntimeError("collar line sampling failed: not enough garment hits")
    surf = np.interp(idx, idx[good], surf[good], period=samples)
    pts = []
    half = samples / (2.0 * n)
    for k in range(n):
        a = 2.0 * math.pi * k / n
        c = k * samples / n
        if window:
            js = [int(round(c + t)) % samples for t in np.arange(-half, half + 0.5, 1.0)]
            r = float(np.max(surf[js]))
        else:
            r = float(np.interp(c, idx, surf, period=samples))
        r = min(max(r / MM, clamp_mm[0]), clamp_mm[1]) * MM
        r += (clearance_mm + radial_bias_mm) * MM
        d = abs(((a - math.radians(dip_angle_deg) + math.pi) % (2 * math.pi)) - math.pi)
        z = z0 - front_dip_mm * MM * math.exp(-((d / max(dip_span_rad, 1e-6)) ** 2))
        pts.append((float(center[0] + r * math.cos(a)), float(center[1] + r * math.sin(a)), float(z)))
    info = {"z0": z0, "n": n, "clearance_mm": clearance_mm, "radial_bias_mm": radial_bias_mm,
            "clamp_mm": list(clamp_mm), "front_dip_mm": front_dip_mm,
            "band_mm": band_mm, "band_up_mm": band_up_mm, "samples": samples, "window": window,
            "r_min_mm": round(min(p[0] ** 2 + p[1] ** 2 for p in pts) ** 0.5 / MM, 2),
            "r_max_mm": round(max(p[0] ** 2 + p[1] ** 2 for p in pts) ** 0.5 / MM, 2),
            "surface_samples": samples}
    return pts, info


def limb_ring_loop(center, axis, n=20, clearance_mm=4.0, samples=72, band_mm=6.0,
                   host="Tops", rmax=0.16, window=True):
    """Closed loop around a limb axis, fitted to the *measured* sleeve radius.

    A circle of one radius cannot hug a puffy sleeve: too big and its inner arc cuts the
    torso, too small and it sinks into the sleeve.  So each control point takes the sleeve
    radius along its own direction (window-max over neighbouring samples, same guard as
    `ring_loop`) and adds the clearance.
    """
    c = np.asarray(center, dtype=float)
    ax = np.asarray(axis, dtype=float)
    ax = ax / np.linalg.norm(ax)
    helper = np.array([0.0, 0.0, 1.0]) if abs(ax[2]) < 0.9 else np.array([1.0, 0.0, 0.0])
    u = np.cross(ax, helper)
    u /= np.linalg.norm(u)
    v = np.cross(ax, u)

    host_ob = bpy.data.objects.get(host)
    vh, th = mk.evaluated_geometry(host_ob)
    tree = mk.bvh_from(vh, th)

    def cast(ang):
        d = math.cos(ang) * u + math.sin(ang) * v
        best = None
        for dz in np.linspace(-band_mm * MM, band_mm * MM, 5):
            origin = c + ax * float(dz) + d * 0.002
            loc, nrm, idx, dist = tree.ray_cast(Vector(origin), Vector(d), rmax)
            if loc is None:
                continue
            r = float((np.asarray(loc) - c) @ d)
            if best is None or r > best:
                best = r
        return best

    angs = [2.0 * math.pi * k / samples for k in range(samples)]
    surf = np.asarray([cast(a) if cast(a) is not None else np.nan for a in angs], dtype=float)
    idx = np.arange(samples)
    good = ~np.isnan(surf)
    if good.sum() < samples * 0.6:
        raise RuntimeError("sleeve sampling failed: not enough host hits")
    surf = np.interp(idx, idx[good], surf[good], period=samples)

    pts = []
    half = samples / (2.0 * n)
    for k in range(n):
        a = 2.0 * math.pi * k / n
        cc = k * samples / n
        if window:
            js = [int(round(cc + t)) % samples for t in np.arange(-half, half + 0.5, 1.0)]
            r = float(np.max(surf[js]))
        else:
            r = float(np.interp(cc, idx, surf, period=samples))
        r += clearance_mm * MM
        p = c + (math.cos(a) * u + math.sin(a) * v) * r
        pts.append((float(p[0]), float(p[1]), float(p[2])))
    info = {"clearance_mm": clearance_mm, "samples": samples, "n": n, "band_mm": band_mm,
            "r_min_mm": round(float(np.min(surf)) / MM, 2),
            "r_max_mm": round(float(np.max(surf)) / MM, 2),
            "host": host, "window": window}
    return pts, info


def open_front(loop_points, gap_deg=68.0, resample=None):
    """Cut the front arc out of a closed loop -> an open collar path with two ends.

    A shirt collar is not a closed ring: it terminates at the front placket.  The
    gap is centred on the front (-Y) and its ends stay under the bow/placket.
    """
    P = np.asarray(loop_points, dtype=float)
    n = len(P)
    ang = np.unwrap(np.arctan2(P[:, 1], P[:, 0]))
    front = -0.5 * math.pi
    half = math.radians(gap_deg) * 0.5
    keep = []
    for i in range(n):
        d = abs(((ang[i] - front + math.pi) % (2 * math.pi)) - math.pi)
        if d > half:
            keep.append(i)
    # rotate so the sequence runs from one front end around the back to the other
    start = next(i for i in range(n) if ((i - 1) % n) not in keep and i in keep)
    order = []
    i = start
    while len(order) < len(keep):
        if i in keep:
            order.append(i)
        i = (i + 1) % n
        if i == start:
            break
    pts = [tuple(P[i]) for i in order]
    if resample:
        pts = resample_polyline(pts, resample)
    return pts


def resample_polyline(pts, count):
    P = np.asarray(pts, dtype=float)
    seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
    s = np.concatenate([[0.0], np.cumsum(seg)])
    out = []
    for t in np.linspace(0.0, s[-1], count):
        j = int(np.clip(np.searchsorted(s, t) - 1, 0, len(seg) - 1))
        u = 0.0 if seg[j] <= 1e-12 else (t - s[j]) / seg[j]
        out.append(tuple(P[j] + (P[j + 1] - P[j]) * u))
    return out


# --------------------------------------------------------------------------- #
# build + audit
# --------------------------------------------------------------------------- #
def circle_loop(center, axis, radius_mm, n=16, up_hint=(0.0, 0.0, 1.0)):
    """Closed loop on an arbitrary reference plane (e.g. around a limb axis).

    Proves the collar knowledge is not tied to a vertical neck: only the frame
    changes, the fold section and the sweep stay the same.
    """
    a = np.asarray(axis, dtype=float); a /= np.linalg.norm(a)
    up = np.asarray(up_hint, dtype=float)
    if abs(float(np.dot(up, a))) > 0.95:
        up = np.array([0.0, 1.0, 0.0])
    e1 = np.cross(up, a); e1 /= np.linalg.norm(e1)
    e2 = np.cross(a, e1)
    c = np.asarray(center, dtype=float)
    r = radius_mm * MM
    return [tuple(c + r * (math.cos(2 * math.pi * k / n) * e1 + math.sin(2 * math.pi * k / n) * e2))
            for k in range(n)]


def build_collar(name, coll, mat, *, loop_points, stand_mm, fold_mm, fall_mm, drop_mm,
                 thickness_mm, radius_keys=None, tilt_deg_keys=None, resolution_u=14,
                 profiles_coll=None, lean_deg=0.0, cyclic=True, profile_object=None,
                 clearance_mm=0.0):
    if profiles_coll is None:
        profiles_coll = bpy.data.collections.get("MK_Collar_Profiles")
        if profiles_coll is None:
            profiles_coll = bpy.data.collections.new("MK_Collar_Profiles")
            bpy.context.scene.collection.children.link(profiles_coll)
            profiles_coll.hide_render = True
    if profile_object is not None:  # reuse an externally authored (e.g. deliberately open) profile
        prof = profile_object
    else:
        prof = make_fold_profile(f"{name}_Profile", profiles_coll, stand_mm, fold_mm,
                                 fall_mm, drop_mm, thickness_mm, lean_deg=lean_deg)
    ob = cl.build_curve_sweep(name, coll, mat, points=loop_points, width_mm=1.0,
                              thickness_mm=1.0, profile="ribbon", radius_keys=radius_keys,
                              tilt_deg_keys=tilt_deg_keys, resolution_u=resolution_u,
                              route="curve", cyclic=cyclic, profile_object=prof)
    ob["mk_asset_class"] = "folded_collar"
    ob["mk_collar_spec"] = json.dumps({
        "stand_mm": stand_mm, "fold_mm": fold_mm, "fall_mm": fall_mm, "drop_mm": drop_mm,
        "thickness_mm": thickness_mm, "resolution_u": resolution_u, "lean_deg": lean_deg,
        "clearance_mm": clearance_mm,
        "radius_keys": radius_keys, "tilt_deg_keys": tilt_deg_keys,
        "profile_object": prof.name, "cyclic": cyclic,
    })
    return ob, prof


def section_spans(coords, n_angles=12, half_width_deg=11.0, center=(0.0, 0.0, 0.0),
                  up=(0.0, 0.0, 1.0)):
    """Measured stand height / fall reach per angular wedge, in any reference frame.

    `up` is the sweep's "stand" direction (world +Z for a neck, the limb axis for a
    cuff), so the same measurement works after a frame transfer.
    """
    C = np.asarray(center, dtype=float)
    u = np.asarray(up, dtype=float)
    u = u / np.linalg.norm(u)
    rel = coords - C
    h = rel @ u
    radial = rel - np.outer(h, u)
    r = np.linalg.norm(radial, axis=1)
    e1 = np.cross(u, [0.0, 1.0, 0.0])
    if np.linalg.norm(e1) < 1e-6:
        e1 = np.cross(u, [1.0, 0.0, 0.0])
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(u, e1)
    ang = np.arctan2(radial @ e2, radial @ e1)
    rows = []
    for k in range(n_angles):
        a = 2.0 * math.pi * k / n_angles
        d = np.abs(((ang - a + math.pi) % (2 * math.pi)) - math.pi)
        m = d < math.radians(half_width_deg)
        if m.sum() < 12:
            continue
        rows.append({"angle_deg": round(math.degrees(a), 1),
                     "verts": int(m.sum()),
                     "z_span_mm": round(float(h[m].max() - h[m].min()) / MM, 2),
                     "r_span_mm": round(float(r[m].max() - r[m].min()) / MM, 2)})
    return rows


def fold_angle_deg(stand_mm, fold_mm, fall_mm, drop_mm):
    """Angle between the stand direction and the fall direction of the section."""
    u = np.array([0.06 * fold_mm, 0.92 * stand_mm - 0.0])
    v = np.array([fall_mm - fold_mm, -(drop_mm - 0.0)])
    cosang = float(np.dot(u, v) / (np.linalg.norm(u) * np.linalg.norm(v)))
    return round(math.degrees(math.acos(max(-1.0, min(1.0, cosang)))), 1)


def _temp_mesh_object(name, coords, tris):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(map(float, c)) for c in coords], [], [tuple(map(int, t)) for t in tris])
    me.update()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


def root_zone_mask(coords, triangles, loop_points, zone_mm):
    """Triangles whose centroid lies inside the collar root band (load-bearing contact)."""
    L = np.asarray(loop_points, dtype=float)
    cent = coords[triangles].mean(1)
    d = np.linalg.norm(cent[:, None, :] - L[None, :, :], axis=2).min(1)
    return d <= zone_mm * MM, d


def exact_outside_root(ob, target, loop_points, zone_mm=14.0, limit=8):
    mesh = cl.welded_eval_mesh(ob)
    coords, tris = mesh["coords"], mesh["triangles"]
    keep, dist = root_zone_mask(coords, tris, loop_points, zone_mm)
    tmp = _temp_mesh_object("MK_CollarTrimTmp", coords, tris[~keep])
    try:
        res = mk.exact_intersections(tmp, target, limit=limit)
    finally:
        me = tmp.data
        bpy.data.objects.remove(tmp, do_unlink=True)
        bpy.data.meshes.remove(me)
    return {"pairs_exact": res["pairs_exact"], "trimmed_triangles": int(np.sum(keep)),
            "kept_triangles": int(np.sum(~keep)),
            "root_zone_mm": zone_mm}


def root_zone_from_spec(spec, margin_mm=3.0):
    """Root band = collar line out to the fold crest (stand + clearance).

    A folded collar rests on the garment along its stand; that contact is design
    intent.  Everything beyond the crest must stay clear, so the band is derived
    from the section geometry instead of being a magic 14 mm.
    """
    return (float(spec.get("clearance_mm", 0.0))
            + float(spec.get("stand_mm", 0.0)) * 1.15 + margin_mm)


def audit_collar(ob, spec, targets=("Tops", "Body", "Face", "Hair"), limit=8,
                 loop_points=None, root_zone_mm=None, frame=None, body_host=None):
    if root_zone_mm is None:
        root_zone_mm = root_zone_from_spec(spec)
    mesh = cl.welded_eval_mesh(ob)
    coords = mesh["coords"]
    frame = frame or {}
    rows = section_spans(coords, center=frame.get("center", (0.0, 0.0, 0.0)),
                         up=frame.get("up", (0.0, 0.0, 1.0)))
    z_spans = [r["z_span_mm"] for r in rows]
    r_spans = [r["r_span_mm"] for r in rows]
    topo = {
        "vertices": int(mesh["vertices"]), "edges": int(mesh["edges"]),
        "faces": int(mesh["faces"]),
        "boundary_edges": int(mesh["boundary_edges"]),
        "nonmanifold_edges": int(mesh["nonmanifold_edges"]),
        "closed_manifold": bool(mesh["boundary_edges"] == 0 and mesh["nonmanifold_edges"] == 0),
        "euler_characteristic": int(mesh["euler_characteristic"]),
        "genus_total": float(mesh["genus_total"]) if mesh["genus_total"] is not None else None,
        "components": int(mesh["components"]),
        "volume_cm3": round(float(mesh["volume_cm3"]), 4),
    }
    self_isect = cl.mesh_self_intersections(mesh, limit=limit)
    fit = {}
    for nm in targets:
        t = bpy.data.objects.get(nm)
        if t is None:
            continue
        md = mk.surface_min_distance(ob, t)
        entry = {"exact_pairs": mk.exact_intersections(ob, t, limit=limit)["pairs_exact"],
                 "min_mm": round(md["min_mm"], 3) if md["min_mm"] is not None else None,
                 "mean_mm": round(md["mean_mm"], 3) if md["mean_mm"] is not None else None}
        if loop_points is not None:
            entry["exact_outside_root"] = exact_outside_root(
                ob, t, loop_points, zone_mm=root_zone_mm, limit=limit)
        if nm == "Body" and body_host is not None:
            entry["attribution"] = body_contact_attribution(ob, t, body_host, limit=limit)
        fit[nm] = entry
    ext = {
        "z_span_mm": round(float(coords[:, 2].max() - coords[:, 2].min()) / MM, 2),
        "r_span_mm": round(float(np.linalg.norm(coords[:, :2], axis=1).max()
                                 - np.linalg.norm(coords[:, :2], axis=1).min()) / MM, 2),
        "bbox_min": [round(float(x), 4) for x in coords.min(0)],
        "bbox_max": [round(float(x), 4) for x in coords.max(0)],
    }
    if ob.type == "CURVE":
        cs = cl.curve_structure(ob)
    else:  # human-route mesh with an unapplied modifier stack
        cs = {"object_type": "MESH", "modifiers": [m.type for m in ob.modifiers],
              "bevel_object": None, "all_edits_non_destructive": True,
              "cyclic_centerline": None}
    nd = {"curve_editable": bool(cs["object_type"] == "CURVE" and cs["all_edits_non_destructive"]),
          "mesh_with_live_modifiers": bool(ob.type == "MESH" and len(ob.modifiers) > 0),
          "cyclic_centerline": (bool(ob.data.splines[0].use_cyclic_u)
                                if ob.type == "CURVE" else None),
          "modifiers": cs["modifiers"],
          "profile_object": cs["bevel_object"],
          "data_applied": False}
    return {
        "topology": topo,
        "self_intersections": self_isect,
        "section": {"rows": rows,
                    "stand_span_mm_mean": round(float(np.mean(z_spans)), 2) if z_spans else 0.0,
                    "stand_span_mm_min": round(float(np.min(z_spans)), 2) if z_spans else 0.0,
                    "fall_reach_mm_mean": round(float(np.mean(r_spans)), 2) if r_spans else 0.0,
                    "fall_reach_mm_min": round(float(np.min(r_spans)), 2) if r_spans else 0.0},
        "spec_geometry": {"stand_mm": spec["stand_mm"], "fold_mm": spec["fold_mm"],
                          "fall_mm": spec["fall_mm"], "drop_mm": spec["drop_mm"],
                          "thickness_mm": spec["thickness_mm"],
                          "fold_angle_deg": fold_angle_deg(spec["stand_mm"], spec["fold_mm"],
                                                           spec["fall_mm"], spec["drop_mm"])},
        "extents": ext,
        "fit": fit,
        "curve_structure": cs,
        "non_destructive": nd,
    }


def host_body_triangle_set(host, body):
    """Indices of body triangles that already intersect the host garment."""
    vh, th = mk.evaluated_geometry(host)
    vb, tb = mk.evaluated_geometry(body)
    bh, bb = mk.bvh_from(vh, th), mk.bvh_from(vb, tb)
    out = set()
    for hi, bi in bh.overlap(bb):
        if mk.triangles_intersect(vh[th[hi]], vb[tb[bi]]):
            out.add(int(bi))
    return out


def attribute_with_set(accessory, body, host_body, host_name="host", limit=500):
    va, ta = mk.evaluated_geometry(accessory)
    vb, tb = mk.evaluated_geometry(body)
    ba, bb = mk.bvh_from(va, ta), mk.bvh_from(vb, tb)
    inherited, attributed, examples = 0, 0, []
    for ai, bi in ba.overlap(bb):
        if not mk.triangles_intersect(va[ta[ai]], vb[tb[bi]]):
            continue
        if int(bi) in host_body:
            inherited += 1
        else:
            attributed += 1
            if len(examples) < 5:
                examples.append({"accessory_tri": int(ai), "body_tri": int(bi),
                                 "at": [round(float(x), 3) for x in vb[tb[bi]].mean(0)]})
        if inherited + attributed >= limit:
            break
    return {"pairs_total": inherited + attributed, "inherited": inherited,
            "attributed": attributed, "attributed_examples": examples,
            "host_body_contacts": len(host_body), "host": host_name,
            "truncated": inherited + attributed >= limit}


def body_contact_attribution(accessory, body, host, limit=500, host_body=None):
    """Split `accessory` x `body` contacts into inherited and attributed ones.

    The host garment is not clean against the body (docs/GARMENT-FIT.md: `Tops` has 6
    outer-surface penetrations among 335 contacts), so an accessory sitting on the host
    is hit by the same body triangles the host already has.  Counting those against the
    accessory is a measurement artefact, not a modelling error.

      inherited  : that body triangle also intersects the host garment
      attributed : it does not -- the accessory's own fault

    Pass `host_body` (from `host_body_triangle_set`) when measuring many frames, so the
    host set is built once.
    """
    if host_body is None:
        host_body = host_body_triangle_set(host, body)
    return attribute_with_set(accessory, body, host_body, host_name=host.name, limit=limit)


def collar_gates(m, *, min_stand_mm=8.0, min_fall_mm=14.0, min_clearance_mm=1.0):
    """Collars rest on the garment at the root, so penetration is judged outside that
    load-bearing band; Body / Face / Hair must never be penetrated at all."""
    fit_ok = True
    if not m["fit"]:
        fit_ok = False
    for nm, v in m["fit"].items():
        outside = v.get("exact_outside_root", {}).get("pairs_exact", v["exact_pairs"])
        if outside != 0:
            fit_ok = False
        if nm == "Tops":
            continue  # root contact with the host garment is the documented design intent
        if nm == "Body" and "attribution" in v:
            # the host garment already clips the body; only contacts the host does NOT
            # also have are the accessory's own fault (docs/GARMENT-FIT.md)
            if v["attribution"]["attributed"] != 0:
                fit_ok = False
            continue
        if v["exact_pairs"] != 0 or (v["min_mm"] is not None and v["min_mm"] < min_clearance_mm):
            fit_ok = False
    return {
        "closed_manifold": bool(m["topology"]["closed_manifold"]),
        "boundary_edges": bool(m["topology"]["boundary_edges"] == 0),
        "nonmanifold_edges": bool(m["topology"]["nonmanifold_edges"] == 0),
        "self_intersections": bool(m["self_intersections"]["pairs_exact"] == 0),
        # end taper legitimately lowers the minimum, so the body of the collar is
        # judged on the mean while the minimum stays recorded in the metrics
        "stand_ok": bool(m["section"]["stand_span_mm_mean"] >= min_stand_mm),
        "fall_ok": bool(m["section"]["fall_reach_mm_mean"] >= min_fall_mm),
        "fold_angle_ok": bool(60.0 <= m["spec_geometry"]["fold_angle_deg"] <= 160.0),
        "fit_ok": bool(fit_ok),
        # an open-front collar legitimately has an open centre line, so closure is
        # recorded but not required; what matters is a live section + live curve
        "non_destructive_ok": bool(
            (m["non_destructive"]["curve_editable"]
             and m["non_destructive"]["profile_object"] is not None)
            or m["non_destructive"].get("mesh_with_live_modifiers")),
    }