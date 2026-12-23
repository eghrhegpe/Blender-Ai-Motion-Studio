# -*- coding: utf-8 -*-
"""Native Blender Curve sweep + spatial-frame audit helpers (L5-L6).

Geometry is NOT generated as hand-written vertices: each asset is an editable
Blender Curve (Bezier control points, per-point radius = Alt+S, per-point tilt
= Ctrl+T), swept either by Blender's native Curve Bevel Object or by a
Geometry Nodes Curve-to-Mesh modifier.  Audit code only samples the evaluated
result (welding Blender's curve seam duplicates in an analysis copy).
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix, kdtree

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "workbench/modeling-knowledge"))
import mk_lib as mk  # noqa: E402

MM = 0.001


# --------------------------------------------------------------------------- #
# materials
# --------------------------------------------------------------------------- #
def make_materials():
    mats = {
        "ribbon": mk.make_material("MK_Satin_Crimson", (0.42, 0.018, 0.035), roughness=0.30,
                                   coat=0.25, bump_scale=90.0, bump_strength=0.05),
        "ribbon_gold": mk.make_material("MK_RibbonEdge_Gold", (0.72, 0.48, 0.14), metallic=0.85,
                                        roughness=0.28),
        "hair": mk.make_material("MK_HairLavenderInk", (0.032, 0.038, 0.075), roughness=0.24,
                                 coat=0.35, bump_scale=55.0, bump_strength=0.08),
        "horn": mk.make_material("MK_Ornament_Ivory", (0.74, 0.67, 0.52), roughness=0.36,
                                 coat=0.2, bump_scale=70.0, bump_strength=0.06),
        "scarf": mk.make_material("MK_Scarf_DeepTeal", (0.025, 0.19, 0.22), roughness=0.55,
                                  coat=0.05, bump_scale=120.0, bump_strength=0.08),
    }
    # satin sheen on the ribbon material for readable highlights
    m = mats["ribbon"]
    bs = m.node_tree.nodes.get("Principled BSDF")
    if bs is not None:
        for key, val in (("Sheen Weight", 0.5), ("Anisotropic", 0.45)):
            if key in bs.inputs:
                bs.inputs[key].default_value = val
    return mats


# --------------------------------------------------------------------------- #
# profiles in the curve bevel plane (local XY; X = width, Y = thickness)
# --------------------------------------------------------------------------- #
def profile_points(kind, width, thickness, n=24):
    pts = []
    for k in range(n):
        t = 2.0 * math.pi * k / n
        c, s = math.cos(t), math.sin(t)
        if kind == "ribbon":
            # soft superellipse rectangle: crisp satin edges with rounded corners
            p = 0.42
            x = 0.5 * width * math.copysign(abs(c) ** p, c)
            y = 0.5 * thickness * math.copysign(abs(s) ** p, s)
        elif kind in ("leaf", "horn"):
            # asymmetric anime lock section: convex ridge (+Y), flatter back (-Y)
            ridge = 0.42 if kind == "leaf" else 0.55
            x = 0.5 * width * c
            y = 0.5 * thickness * s * (1.0 + ridge * c)
        else:
            raise ValueError(kind)
        pts.append((x, y))
    return pts


def make_profile_object(name, coll, kind, width, thickness, *, cyclic=True, n=24,
                        location=(6.0, 0.0, 0.0)):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "2D"
    cu.resolution_u = 1
    sp = cu.splines.new("POLY")
    pts = profile_points(kind, width, thickness, n=n)
    sp.points.add(len(pts) - 1)
    for i, (x, y) in enumerate(pts):
        sp.points[i].co = (x, y, 0.0, 1.0)
    sp.use_cyclic_u = cyclic
    ob = bpy.data.objects.new(name, cu)
    coll.objects.link(ob)
    ob.location = location
    ob.hide_render = True
    return ob


# --------------------------------------------------------------------------- #
# editable Bezier centerline (Catmull-Rom tangents -> cubic Bezier handles)
# --------------------------------------------------------------------------- #
def centerline_handles(points, tension=1.0):
    P = [np.asarray(p, dtype=float) for p in points]
    n = len(P)
    if n < 2:
        raise ValueError("need >=2 control points")
    out = []
    for i, p in enumerate(P):
        if i == 0:
            m = (P[1] - P[0]) * tension
        elif i == n - 1:
            m = (P[-1] - P[-2]) * tension
        else:
            m = 0.5 * (P[i + 1] - P[i - 1]) * tension
        hl = p - m / 3.0
        hr = p + m / 3.0
        out.append((p, hl, hr))
    return out


def bezier_sample(handles, n_per_seg=32):
    """Sample the exact cubic Bezier centerline; returns dense P, normalized arc, T."""
    P = []
    for i in range(len(handles) - 1):
        p0, _, hr = handles[i]
        p3, hl, _ = handles[i + 1]
        p1, p2 = hr, hl
        ts = np.linspace(0.0, 1.0, n_per_seg, endpoint=(i == len(handles) - 2))
        for t in ts:
            u = 1.0 - t
            P.append(u**3 * p0 + 3 * u * u * t * p1 + 3 * u * t * t * p2 + t**3 * p3)
    P = np.asarray(P)
    seg = np.linalg.norm(np.diff(P, axis=0), axis=1)
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    L = float(cum[-1])
    s = cum / max(L, 1e-12)
    T = np.gradient(P, axis=0)
    T /= np.maximum(np.linalg.norm(T, axis=1, keepdims=True), 1e-12)
    return P, s, T, cum


def spatial_metrics(handles, n_per_seg=32):
    """Curvature, inflection, and Parallel-Transport vs Frenet frame stability."""
    P, s, T, cum = bezier_sample(handles, n_per_seg)
    ds = np.diff(cum)
    dT = np.diff(T, axis=0)
    kappa = np.linalg.norm(dT, axis=1) / np.maximum(ds, 1e-9)
    # signed curvature in the horizontal (XY) plane for S-shape evidence
    cross_z = T[:-1, 0] * T[1:, 1] - T[:-1, 1] * T[1:, 0]
    signed = cross_z / np.maximum(ds, 1e-9)
    sgn = np.sign(signed)
    nz = sgn[np.abs(signed) > 2.0]
    flips = int(np.sum(nz[1:] * nz[:-1] < 0)) if len(nz) > 1 else 0

    # Parallel-transport (rotation-minimizing) normal N_pt
    N = np.zeros_like(T)
    up = np.array([0.0, 1.0, 0.0])
    n0 = up - np.dot(up, T[0]) * T[0]
    if np.linalg.norm(n0) < 1e-5:
        n0 = np.array([0.0, 0.0, 1.0]) - T[0, 2] * T[0]
    N[0] = n0 / np.linalg.norm(n0)
    for k in range(1, len(T)):
        v = np.cross(T[k - 1], T[k])
        c = float(np.dot(T[k - 1], T[k]))
        if np.linalg.norm(v) < 1e-9:
            N[k] = N[k - 1]
        else:
            axis = v / np.linalg.norm(v)
            ang = math.atan2(np.linalg.norm(v), c)
            N[k] = (math.cos(ang) * N[k - 1] + math.sin(ang) * np.cross(axis, N[k - 1])
                    + (1 - math.cos(ang)) * np.dot(axis, N[k - 1]) * axis)
        N[k] -= np.dot(N[k], T[k]) * T[k]
        N[k] /= np.linalg.norm(N[k])

    # Frenet normal from curvature vector; flips sign at inflections
    dTds = np.gradient(T, axis=0) / np.maximum(np.gradient(cum)[:, None], 1e-12)
    kf = np.linalg.norm(dTds, axis=1)
    Nf = np.zeros_like(T)
    valid = kf > 4.0
    Nf[valid] = dTds[valid] / kf[valid, None]
    flips_f = 0
    frenet_steps = []
    pt_steps = []
    prev = None
    angle_offset = None
    rel_twist = []
    for k in range(len(T)):
        pt_steps.append(math.degrees(math.acos(max(-1.0, min(1.0, float(np.dot(N[k], N[max(0, k - 1)])))))))
        if not valid[k]:
            continue
        if prev is not None:
            ang_f = math.degrees(math.acos(max(-1.0, min(1.0, float(np.dot(Nf[k], Nf[prev]))))))
            frenet_steps.append(ang_f)
            if np.dot(Nf[k], Nf[prev]) < 0:
                flips_f += 1
        # relative twist between PT frame and Frenet frame around tangent
        ang = math.atan2(float(np.dot(np.cross(N[k], Nf[k]), T[k])), float(np.dot(N[k], Nf[k])))
        if angle_offset is None:
            angle_offset = ang
        rel_twist.append(abs(math.degrees(math.atan2(math.sin(ang - angle_offset), math.cos(ang - angle_offset)))))
        prev = k
    return {
        "arc_length_mm": float(cum[-1] * 1000.0),
        "max_curvature_1_per_m": float(kappa.max()),
        "min_curvature_radius_mm": float(1000.0 / max(kappa.max(), 1e-9)),
        "inflection_count_xy": flips,
        "max_tangent_step_deg": float(math.degrees(np.max(np.arccos(np.clip(np.sum(T[:-1] * T[1:], axis=1), -1, 1))))) if len(T) > 1 else 0.0,
        "pt_frame_max_step_deg": float(max(pt_steps)),
        "frenet_frame_max_step_deg": float(max(frenet_steps)) if frenet_steps else 0.0,
        "frenet_normal_flips": int(flips_f),
        "pt_vs_frenet_relative_twist_max_deg": float(max(rel_twist)) if rel_twist else 0.0,
    }

# --------------------------------------------------------------------------- #
# Geometry Nodes: native Curve to Mesh using Object Info profile
# --------------------------------------------------------------------------- #
def get_curve_to_mesh_nodegroup(profile_obj, material):
    name = "MK_CurveToMesh_Profile"
    ng = bpy.data.node_groups.get(name)
    if ng is None:
        ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
        ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
        ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
        ngi = ng.nodes.new("NodeGroupInput")
        ngo = ng.nodes.new("NodeGroupOutput")
        info = ng.nodes.new("GeometryNodeObjectInfo")
        info.transform_space = "ORIGINAL"
        mesh = ng.nodes.new("GeometryNodeCurveToMesh")
        mesh.inputs["Fill Caps"].default_value = True
        # Blender 5.2 Curve to Mesh scales the profile by its Scale socket;
        # feed it the editable Curve point attribute "radius" (Alt+S values).
        attr = ng.nodes.new("GeometryNodeInputNamedAttribute")
        attr.data_type = "FLOAT"
        attr.inputs["Name"].default_value = "radius"
        setmat = ng.nodes.new("GeometryNodeSetMaterial")
        setmat.inputs["Material"].default_value = material
        ng.links.new(ngi.outputs["Geometry"], mesh.inputs["Curve"])
        ng.links.new(info.outputs["Geometry"], mesh.inputs["Profile Curve"])
        ng.links.new(attr.outputs["Attribute"], mesh.inputs["Scale"])
        ng.links.new(mesh.outputs["Mesh"], setmat.inputs["Geometry"])
        ng.links.new(setmat.outputs["Geometry"], ngo.inputs["Geometry"])
        ng["mk_profile_object"] = profile_obj.name
    else:
        info = next(n for n in ng.nodes if n.bl_idname == "GeometryNodeObjectInfo")
        info.inputs["Object"].default_value = profile_obj
        setmat = next(n for n in ng.nodes if n.bl_idname == "GeometryNodeSetMaterial")
        setmat.inputs["Material"].default_value = material
    return ng


# --------------------------------------------------------------------------- #
# main builder
# --------------------------------------------------------------------------- #
def build_curve_sweep(name, coll, mat, *, points, width_mm, thickness_mm, profile="ribbon",
                      radius_keys=None, tilt_deg_keys=None, resolution_u=12, route="curve",
                      profile_cyclic=True, profiles_coll=None, cyclic=False,
                      profile_object=None):
    """Create an editable Curve asset with non-destructive sweep.

    points: control points in local coordinates (metres).
    width_mm/thickness_mm: profile section dimensions at radius 1.0.
    radius_keys / tilt_deg_keys: per-control-point Alt+S radius / Ctrl+T tilt (degrees).
    route: 'curve' (native Bevel Object + Fill Caps) or 'gn' (Geometry Nodes Curve to Mesh).
    """
    n = len(points)
    radius_keys = list(radius_keys or [1.0] * n)
    tilt_deg_keys = list(tilt_deg_keys or [0.0] * n)
    if len(radius_keys) != n or len(tilt_deg_keys) != n:
        raise ValueError("radius/tilt keys must match control points")
    if profiles_coll is None:
        profiles_coll = bpy.data.collections.get("MK_Curve_Profiles")
        if profiles_coll is None:
            profiles_coll = bpy.data.collections.new("MK_Curve_Profiles")
            bpy.context.scene.collection.children.link(profiles_coll)
            profiles_coll.hide_render = True
    if profile_object is not None:
        prof = profile_object
    else:
        prof = make_profile_object(f"{name}_Profile", profiles_coll, profile, width_mm * MM,
                                   thickness_mm * MM, cyclic=profile_cyclic)

    cu = bpy.data.curves.new(f"{name}_Curve", "CURVE")
    cu.dimensions = "3D"
    cu.resolution_u = resolution_u
    cu.render_resolution_u = resolution_u
    cu.twist_mode = "MINIMUM"  # Blender's native rotation-minimizing frame
    cu.bevel_depth = 0.0
    cu.use_path = False
    if route == "curve":
        cu.bevel_mode = "OBJECT"
        cu.bevel_object = prof
        cu.use_fill_caps = True
    else:
        cu.bevel_mode = "ROUND"
        cu.bevel_depth = 0.0
        cu.use_fill_caps = False

    sp = cu.splines.new("BEZIER")
    sp.bezier_points.add(n - 1)
    hs = centerline_handles(points)
    for i, (p, hl, hr) in enumerate(hs):
        bp = sp.bezier_points[i]
        bp.co = tuple(float(x) for x in p)
        bp.handle_left_type = "FREE"
        bp.handle_right_type = "FREE"
        bp.handle_left = tuple(float(x) for x in hl)
        bp.handle_right = tuple(float(x) for x in hr)
        bp.radius = float(radius_keys[i])
        bp.tilt = math.radians(float(tilt_deg_keys[i]))
    sp.use_smooth = True
    if cyclic:
        sp.use_cyclic_u = True
    cu.materials.append(mat)

    ob = bpy.data.objects.new(name, cu)
    coll.objects.link(ob)
    ob["mk_asset_class"] = "curve_sweep"
    ob["mk_curve_spec"] = json.dumps({
        "points": [[float(x) for x in p] for p in points],
        "width_mm": width_mm, "thickness_mm": thickness_mm, "profile": profile,
        "radius_keys": [float(r) for r in radius_keys],
        "tilt_deg_keys": [float(t) for t in tilt_deg_keys],
        "resolution_u": resolution_u, "route": route,
        "profile_object": prof.name, "profile_cyclic": profile_cyclic,
        "cyclic_centerline": cyclic,
    })
    if route == "gn":
        ng = get_curve_to_mesh_nodegroup(prof, mat)
        # bind this asset's own profile object into a per-object node group copy
        ng2 = ng.copy()
        ng2.name = f"{name}_CurveToMesh"
        info = next(nd for nd in ng2.nodes if nd.bl_idname == "GeometryNodeObjectInfo")
        info.inputs["Object"].default_value = prof
        setmat = next(nd for nd in ng2.nodes if nd.bl_idname == "GeometryNodeSetMaterial")
        setmat.inputs["Material"].default_value = mat
        mod = ob.modifiers.new("MK_CurveToMesh", "NODES")
        mod.node_group = ng2
    bpy.context.view_layer.update()
    return ob


# --------------------------------------------------------------------------- #
# evaluated geometry audit (welding curve seam copies in analysis only)
# --------------------------------------------------------------------------- #
def welded_eval_mesh(obj):
    """Return world-space welded bmesh copy + stats of the evaluated curve mesh."""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(dg)
    me = ev.to_mesh()
    try:
        bm = bmesh.new()
        bm.from_mesh(me)
        bm.transform(ev.matrix_world)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.verts.ensure_lookup_table(); bm.edges.ensure_lookup_table(); bm.faces.ensure_lookup_table()
        V = len(bm.verts); E = len(bm.edges); F = len(bm.faces)
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table()
        tris = np.asarray([[v.index for v in f.verts] for f in bm.faces], dtype=int)
        boundary = sum(1 for e in bm.edges if len(e.link_faces) == 1)
        nonman = sum(1 for e in bm.edges if len(e.link_faces) > 2)
        comps = 0
        seen = set()
        for v in bm.verts:
            if v.index in seen:
                continue
            comps += 1
            stack = [v]
            seen.add(v.index)
            while stack:
                cur = stack.pop()
                for e in cur.link_edges:
                    o = e.other_vert(cur)
                    if o.index not in seen:
                        seen.add(o.index); stack.append(o)
        vol = bm.calc_volume(signed=False)
        chi = V - E + F
        genus = (2.0 * comps - chi) / 2.0 if boundary == 0 and nonman == 0 else None
        coords = np.asarray([[v.co.x, v.co.y, v.co.z] for v in bm.verts], dtype=float)
        return {
            "vertices": V, "edges": E, "faces": F, "components": comps,
            "boundary_edges": boundary, "nonmanifold_edges": nonman,
            "closed_manifold": bool(boundary == 0 and nonman == 0),
            "euler_characteristic": int(chi), "genus_total": genus,
            "volume_cm3": float(vol * 1e6), "coords": coords, "triangles": tris,
        }
    finally:
        try:
            bm.free()
        except Exception:
            pass
        ev.to_mesh_clear()


def mesh_self_intersections(mesh, limit=10):
    """Triangle-triangle self intersection on the welded evaluated mesh."""
    v = mesh["coords"]; t = mesh["triangles"]
    if len(t) == 0:
        return {"pairs_exact": 0, "truncated": False}
    b = mk.bvh_from(v, t)
    pairs = b.overlap(b)
    hits = []
    for i, j in pairs:
        if i >= j:
            continue
        ti, tj = t[i], t[j]
        if len(set(map(int, ti)) & set(map(int, tj))):
            continue
        if mk.triangles_intersect(v[ti], v[tj]):
            hits.append((int(i), int(j)))
            if len(hits) >= limit:
                break
    return {"pairs_exact": len(hits), "truncated": len(hits) >= limit}


def curve_structure(obj):
    cu = obj.data
    sp = cu.splines[0]
    bps = sp.bezier_points
    return {
        "object_type": obj.type,
        "data_type": cu.bl_rna.identifier,
        "spline_type": sp.type,
        "control_points": len(bps),
        "resolution_u": int(cu.resolution_u),
        "twist_mode": cu.twist_mode,
        "bevel_mode": getattr(cu, "bevel_mode", None),
        "bevel_object": getattr(cu, "bevel_object", None).name if getattr(cu, "bevel_object", None) else None,
        "use_fill_caps": bool(getattr(cu, "use_fill_caps", False)),
        "modifiers": [{"name": m.name, "type": m.type,
                       "node_group": m.node_group.name if getattr(m, "node_group", None) else None}
                      for m in obj.modifiers],
        "cyclic_centerline": bool(sp.use_cyclic_u),
        "editable_curve": True,
        "all_edits_non_destructive": True,
        "materials": [m.name for m in cu.materials if m],
        "radius_keys": [round(float(bp.radius), 4) for bp in bps],
        "tilt_deg_keys": [round(math.degrees(float(bp.tilt)), 2) for bp in bps],
        "handles": [[[round(float(x), 5) for x in bp.co],
                     [round(float(x), 5) for x in bp.handle_left],
                     [round(float(x), 5) for x in bp.handle_right]] for bp in bps],
    }


def slice_extents(coords, centerline_P, centerline_s, target_s, half=0.008):
    """Approximate cross-section width/thickness from evaluated vertices near arc position."""
    # nearest centerline sample for each vertex
    kd = kdtree.KDTree(len(centerline_P))
    for i, p in enumerate(centerline_P):
        kd.insert(Vector(p), i)
    kd.balance()
    idxs, ss = [], []
    for p in coords:
        _, i, _ = kd.find(Vector(p))
        ss.append(centerline_s[i]); idxs.append(i)
    ss = np.asarray(ss)
    sel = np.where(np.abs(ss - target_s) <= half)[0]
    if len(sel) < 8:
        # widen if needed
        sel = np.argsort(np.abs(ss - target_s))[:max(8, len(coords)//20)]
    pts = coords[sel]
    c = pts.mean(0)
    X = pts - c
    cov = X.T @ X / max(len(X), 1)
    w, vecs = np.linalg.eigh(cov)
    proj = X @ vecs
    spans = proj.max(0) - proj.min(0)
    # smallest two PCA axes (normal plane approximately); largest extent = width
    return {
        "s": float(target_s),
        "span_max_mm": float(spans.max() * 1000.0),
        "span_min_mm": float(spans.min() * 1000.0),
        "n_vertices": int(len(sel)),
    }


def audit_asset(obj, spec, *, x_trim_ratio=0.0, trim_pairs=None):
    st = curve_structure(obj)
    hs = [tuple(np.asarray(x) for x in h) for h in (spec.get("handles") or [])]
    if not hs and spec.get("points"):
        # rebuild handles from spec points
        hs = centerline_handles(spec.get("points", []))
    sm = spatial_metrics(hs) if hs else {}
    mesh = welded_eval_mesh(obj)
    wn = {k: v for k, v in mesh.items() if k not in ("coords", "triangles")}
    coords = mesh["coords"]
    self_x = mesh_self_intersections(mesh)
    # slice extents at 10%, 50%, 90% of arc (world space; handles may be local == world for standalone)
    if hs:
        P, s, T, cum = bezier_sample(hs)
        # transform centerline by object matrix_world (asset standalone location is identity)
        mw = np.array(obj.matrix_world)
        Pw = (P @ mw[:3, :3].T) + mw[:3, 3]
        if len(coords):
            ext = {k: slice_extents(coords, Pw, s, v) for k, v in
                   (("root", 0.10), ("mid", 0.50), ("tip", 0.90))}
        else:
            ext = {}
    else:
        ext = {}
    # twist continuity from keys
    tilts = st["tilt_deg_keys"]
    steps = [abs(((tilts[i + 1] - tilts[i] + 180.0) % 360.0) - 180.0) for i in range(len(tilts) - 1)]
    width = spec.get("width_mm", 0); thick = spec.get("thickness_mm", 0)
    radii = st["radius_keys"] or [1.0]
    out = {
        "curve_structure": st,
        "spatial": sm,
        "mesh": wn,
        "mesh_self_intersections": self_x,
        "slice_extents": ext,
        "radial_taper": {
            "root_radius_scale": float(radii[0]),
            "max_radius_scale": float(max(radii)),
            "tip_radius_scale": float(radii[-1]),
            "tip_over_mid": float(radii[-1] / max(radii[len(radii)//2], 1e-9)),
            "tip_over_max": float(radii[-1] / max(max(radii), 1e-9)),
        },
        "twist": {
            "start_deg": float(tilts[0]), "end_deg": float(tilts[-1]),
            "total_twist_deg": float(tilts[-1] - tilts[0]),
            "max_key_step_deg": float(max(steps)) if steps else 0.0,
        },
        "profile_design": {"width_mm": width, "thickness_mm": thick,
                           "profile": spec.get("profile")},
        "non_destructive": {
            "curve_editable": True,
            "sweep_route": spec.get("route", "curve"),
            "modifiers": st["modifiers"],
            "profile_object": st["bevel_object"],
            "data_applied": False,
        },
    }
    return out


def scene_bbox(objs):
    pts = []
    for ob in objs:
        if ob.type not in ("MESH", "CURVE"):
            continue
        ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
        me = ev.to_mesh()
        try:
            for v in me.vertices:
                p = ev.matrix_world @ v.co
                pts.append((p.x, p.y, p.z))
        finally:
            ev.to_mesh_clear()
    arr = np.asarray(pts)
    return arr.min(0), arr.max(0)
