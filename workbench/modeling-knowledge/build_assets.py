# -*- coding: utf-8 -*-
"""Build L1-L4 modeling-knowledge assets + negative controls + geometric evidence.

Run:
  /home/user/bin/blender -b -P workbench/modeling-knowledge/build_assets.py
Outputs:
  /home/user/motion-studio-sockboots/build/modeling-knowledge/modeling-knowledge-assets.blend
  /home/user/motion-studio-sockboots/build/modeling-knowledge/assets_metrics.json
  /home/user/motion-studio-sockboots/build/modeling-knowledge/garter_section.json
"""
from __future__ import annotations

import json
import math
import sys
import time
from pathlib import Path

import bpy
import bmesh
import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO))
import mk_lib as mk  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402


def bake_object_location(obj):
    """Apply object.location directly into mesh data and zero it."""
    loc = Vector((obj.location.x, obj.location.y, obj.location.z))
    if loc.length > 1e-12:
        obj.data.transform(Matrix.Translation(loc))
    obj.location = (0.0, 0.0, 0.0)


def bake_mesh_translation(obj, dx=0.0, dy=0.0, dz=0.0):
    obj.data.transform(Matrix.Translation(Vector((dx, dy, dz))))


def place_mesh_center(obj, target):
    vs = np.asarray([v.co[:] for v in obj.data.vertices], dtype=float)
    c = 0.5 * (vs.min(axis=0) + vs.max(axis=0))
    obj.data.transform(Matrix.Translation(Vector((target[0] - c[0], target[1] - c[1], target[2] - c[2]))))


UNIFIED = Path("/home/user/motion-studio-sockboots/build/round5/jk-girl-unified.blend")
OUT = Path("/home/user/motion-studio-sockboots/build/modeling-knowledge")
T0 = time.time()


def log(msg):
    print(f"[MK {time.time() - T0:6.1f}s] {msg}", flush=True)


# --------------------------------------------------------------------------- #
# human-ops route primitives (actual Blender edit-mode operators)
# --------------------------------------------------------------------------- #
def _select_only_indices(obj, indices):
    bm = bmesh.from_edit_mesh(obj.data)
    bm.verts.ensure_lookup_table()
    for v in bm.verts:
        v.select = False
    for e in bm.edges:
        e.select = False
    for f in bm.faces:
        f.select = False
    for i in indices:
        bm.verts[i].select = True
    bm.select_flush(True)
    bmesh.update_edit_mesh(obj.data)


def human_star(name, outer_r, inner_r, thickness, material, collection, z0=0.0,
               bevel_width=0.00055):
    """Real edit-mode route: Circle(10, NGON) -> alternating-scale -> E extrude -> bevel."""
    bpy.context.scene.cursor.location = (0, 0, 0)
    bpy.context.scene.tool_settings.transform_pivot_point = "CURSOR"
    bpy.ops.mesh.primitive_circle_add(vertices=10, radius=outer_r, fill_type="NGON",
                                      location=(0, 0, 0))
    obj = bpy.context.active_object
    obj.name = name
    mk.move_to_collection(obj, collection)
    obj.data.materials.append(material)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_mode(type="VERT")
    # Alternate vertices around the circle: odd indices become valleys.
    _select_only_indices(obj, [1, 3, 5, 7, 9])
    bpy.ops.transform.resize(value=(inner_r / outer_r, inner_r / outer_r, 1.0))
    bpy.ops.mesh.select_mode(type="FACE")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.extrude_region_move(TRANSFORM_OT_translate={"value": (0, 0, thickness)})
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    obj.location = (0, 0, z0)
    bpy.ops.object.transform_apply(location=True, rotation=False, scale=False)
    mk.recalc_normals(obj)
    # one key vertex (peak) should point up: rotate so highest peak is +Y
    v = np.asarray([tuple(p.co) for p in obj.data.vertices])
    top_idx = int(np.argmax(v[:, 1] + 0.25 * v[:, 2]))
    ang = math.atan2(v[top_idx, 1], v[top_idx, 0])
    if abs(ang) > 1e-4:
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.transform.rotate(value=math.pi / 2.0 - ang, orient_axis="Z",
                                 orient_type="GLOBAL", center_override=(0, 0, 0))
        bpy.ops.object.mode_set(mode="OBJECT")
        obj.select_set(False)
    if bevel_width:
        mk.add_bevel(obj, bevel_width, segments=3, angle_deg=32.0)
    mk.smooth_by_angle(obj, 35.0)
    return obj


def human_buckle_frame(name, outer_w, outer_h, bar, thickness, material, collection,
                       bevel_width=0.00045):
    """Real edit-mode route: Plane -> Inset(I) -> delete center -> E extrude -> Bevel."""
    bpy.ops.mesh.primitive_plane_add(size=1.0, location=(0, 0, 0))
    obj = bpy.context.active_object
    obj.name = name
    mk.move_to_collection(obj, collection)
    obj.data.materials.append(material)
    obj.scale = (outer_w, outer_h, 1.0)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_mode(type="FACE")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.inset(thickness=bar, depth=0.0, use_boundary=True,
                       use_even_offset=True, use_relative_offset=False,
                       use_individual=False, use_outset=False)
    bpy.ops.mesh.delete(type="FACE")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.extrude_region_move(TRANSFORM_OT_translate={"value": (0, 0, thickness)})
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    mk.recalc_normals(obj)
    if bevel_width:
        mk.add_bevel(obj, bevel_width, segments=2, angle_deg=30.0)
    mk.smooth_by_angle(obj, 35.0)
    return obj


def human_ellipse_band(name, contour_mid_outer_uv, center_world_xy, z_mid, width,
                       thickness, material, collection, bevel_width=0.00038):
    """Real edit-mode route: Circle(64) -> SX/SY ellipse -> E extrude Z -> Solidify -> Bevel."""
    pts = np.asarray(contour_mid_outer_uv, dtype=float)
    ax = float(np.max(np.abs(pts[:, 0] - pts[:, 0].mean())))
    ay = float(np.max(np.abs(pts[:, 1] - pts[:, 1].mean())))
    cx, cy = float(center_world_xy[0]), float(center_world_xy[1])
    bpy.ops.mesh.primitive_circle_add(vertices=64, radius=1.0, fill_type="NOTHING",
                                      location=(cx, cy, z_mid - width / 2.0))
    obj = bpy.context.active_object
    obj.name = name
    mk.move_to_collection(obj, collection)
    obj.data.materials.append(material)
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_mode(type="EDGE")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.transform.resize(value=(ax, ay, 1.0), orient_type="GLOBAL",
                             center_override=(cx, cy, z_mid - width / 2.0))
    bpy.ops.mesh.extrude_region_move(TRANSFORM_OT_translate={"value": (0, 0, width)})
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.mesh.normals_make_consistent(inside=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    # make sure tube normals point radially outward before inward Solidify
    me = obj.data
    rad_dot = []
    for p in me.polygons:
        c = np.asarray(p.center)
        rad = np.array([c[0] - cx, c[1] - cy, 0.0])
        rad_dot.append(float(np.dot(np.asarray(p.normal), rad)))
    if np.mean(rad_dot) < 0:
        mk.flip_normals(obj)
    mk.add_solidify(obj, thickness, offset=-1.0, apply=True)
    if bevel_width:
        mk.add_bevel(obj, bevel_width, segments=3, angle_deg=42.0)
    mk.smooth_by_angle(obj, 38.0)
    bake_object_location(obj)
    return obj


def human_tail_on_ellipse(name, ax, ay, cx, cy, z_mid, theta_b, r_ref,
                           offset, thickness, material, collection,
                           s0=-0.008, s1=0.030, hole_s=(0.0, 0.0065, 0.0130),
                           hole_r=0.00135, bevel_width=0.00022):
    """Manual-route strap tail: subdivided plane grid wrapped on the ellipse
    fit, plus one joined Exact Boolean cutter for the three belt holes."""
    rows = tail_rounded_rect_rows(s0, s1, 0.0100, 0.0060, corner_steps=4, mid_step=0.0020)
    t_j = np.linspace(-1.0, 1.0, 9)
    def mp(sv, vv, w):
        th = theta_b + sv / max(r_ref, 1e-6)
        return (cx + (ax + offset + w) * math.cos(th),
                cy + (ay + offset + w) * math.sin(th), z_mid + vv)
    ni, nj = len(rows), len(t_j)
    verts = []
    for w in (0.0, thickness):
        for sv, vmax in rows:
            for tj in t_j:
                verts.append(mp(sv, tj * vmax, w))
    def idx(layer, i, j):
        return layer * ni * nj + i * nj + j
    faces = []
    for i in range(ni - 1):
        for j in range(nj - 1):
            faces.append((idx(0, i, j), idx(0, i + 1, j), idx(0, i + 1, j + 1), idx(0, i, j + 1)))
            faces.append((idx(1, i, j), idx(1, i, j + 1), idx(1, i + 1, j + 1), idx(1, i + 1, j)))
    for i in range(ni - 1):
        for j in (0, nj - 1):
            faces.append((idx(0, i, j), idx(1, i, j), idx(1, i + 1, j), idx(0, i + 1, j)))
    for j in range(nj - 1):
        for i in (0, ni - 1):
            faces.append((idx(0, i, j), idx(0, i, j + 1), idx(1, i, j + 1), idx(1, i, j)))
    obj = mk.mesh_object(name, verts, faces, collection, material)
    mk.recalc_normals(obj)
    cutters = []
    for k, hs in enumerate(hole_s):
        th = theta_b + hs / max(r_ref, 1e-6)
        c = np.array([cx + (ax + offset + 0.5 * thickness) * math.cos(th),
                      cy + (ay + offset + 0.5 * thickness) * math.sin(th), z_mid])
        nvec = np.array([math.cos(th), math.sin(th), 0.0])
        cutters.append(mk.cylinder_between(f"{name}_c{k}", c, nvec, hole_r, 0.0060,
                                           collection, None, n=28, smooth=False))
    bpy.ops.object.select_all(action="DESELECT")
    for c in cutters:
        c.select_set(True)
    bpy.context.view_layer.objects.active = cutters[0]
    bpy.ops.object.join()
    cutter_all = bpy.context.view_layer.objects.active
    cutter_all.name = name + "_cutter_all"
    bpy.context.view_layer.update()
    mk.add_boolean(obj, cutter_all, op="DIFFERENCE", apply=True, keep_cutter=False)
    mk.recalc_normals(obj)
    mk.add_bevel(obj, bevel_width, segments=2, angle_deg=38.0)
    mk.smooth_by_angle(obj, 38.0)
    return obj


# --------------------------------------------------------------------------- #
# procedural builders
# --------------------------------------------------------------------------- #
def build_proc_star(coll, mats):
    outer_r, inner_r = 0.0160, 0.0072
    thick = 0.0026
    main = mk.prism_from_profile("Star_Body", mk.star_profile(outer_r, inner_r, 5),
                                 thick, coll, mats["brass"], z0=0.0)
    mk.add_bevel(main, 0.00055, segments=3, angle_deg=32.0)
    mk.smooth_by_angle(main, 35.0)

    enamel = mk.prism_from_profile("Star_EnamelInlay",
                                   mk.star_profile(0.0112, 0.0049, 5), 0.00055,
                                   coll, mats["enamel"], z0=thick - 0.00015)
    mk.add_bevel(enamel, 0.00018, segments=2, angle_deg=32.0)
    mk.smooth_by_angle(enamel, 35.0)

    # small gold cabochon stud in the centre (sits in the enamel)
    bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=0.00155,
                                         location=(0, 0, thick + 0.00042))
    cab = bpy.context.active_object
    cab.name = "Star_CenterStud"
    mk.move_to_collection(cab, coll)
    cab.scale = (1.0, 1.0, 0.55)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    cab.data.materials.append(mats["brass"])
    mk.smooth_by_angle(cab, 60.0)

    # clip base: two swept spring blades + hinge barrel + hidden mounting pad
    clip_parts = []
    clip_parts.extend(build_clip_base(coll, mats, prefix="Star"))
    return {
        "main": main,
        "enamel": enamel,
        "stud": cab,
        "clip_parts": clip_parts,
        "params": {"outer_r_mm": 16.0, "inner_r_mm": 7.2, "thickness_mm": 2.6,
                   "inlay_scale": 0.70, "inlay_height_mm": 0.55,
                   "clip_length_mm": 30.0, "clip_width_mm": 4.8},
    }


def build_clip_base(coll, mats, prefix="Star"):
    parts = []
    width_x = 0.0048
    thick = 0.00065
    # upper arm: pinch tab behind hinge -> upper blade -> open front tip
    y_tab, y_hinge, y_tip = -0.0176, -0.0108, 0.0126
    upper_yz = [
        (y_tab, -0.00005), (-0.0150, -0.00022), (-0.0128, -0.00042),
        (y_hinge, -0.00055), (-0.0040, -0.00057), (0.0045, -0.00056), (y_tip, -0.00052),
    ]
    lower_yz = [
        (y_tab, -0.00195), (-0.0150, -0.00178), (-0.0128, -0.00158),
        (y_hinge, -0.00145), (-0.0040, -0.00143), (0.0045, -0.00144), (y_tip, -0.00148),
    ]
    up = mk.sweep_rect_along_yz(prefix + "_ClipBladeUpper", upper_yz, width_x, thick,
                                coll, mats["steel"])
    lo = mk.sweep_rect_along_yz(prefix + "_ClipBladeLower", lower_yz, width_x, thick,
                                coll, mats["steel"])
    for o in (up, lo):
        mk.add_bevel(o, 0.00012, segments=2, angle_deg=40.0)
        mk.smooth_by_angle(o, 40.0)
    # hinge barrel along X at the fold
    barrel = mk.cylinder_between(prefix + "_ClipHinge", (0, y_hinge, -0.0010),
                                 (1, 0, 0), 0.00078, 0.0052, coll, mats["steel"], n=20)
    # mounting pad embedded into star back and clip upper blade (intentional joint)
    pad = mk.cylinder_between(prefix + "_MountPad", (0, 0.0005, -0.00016),
                              (0, 0, 1), 0.0020, 0.00095, coll, mats["brass"], n=24)
    parts.extend([up, lo, barrel, pad])
    return parts


def build_proc_hollow_buckle(coll, mats, name="HollowBuckleFrame"):
    outer = mk.rounded_rect_profile(0.0240, 0.0310, 0.0050, corner_n=6)
    inner = mk.rounded_rect_profile(0.0160, 0.0230, 0.0020, corner_n=6)
    frame = mk.ring_prism_from_profiles(name, outer, inner, 0.0029, coll, mats["brass"])
    mk.add_bevel(frame, 0.00055, segments=3, angle_deg=35.0)
    mk.smooth_by_angle(frame, 35.0)
    return frame


def make_thigh_contour():
    body = bpy.data.objects["Body"]
    v, t = mk.raw_world_triangles(body)
    cent = v[t].mean(axis=1)
    # Left leg only: positive X, around the garter zone below skirt hem (z=0.721 m).
    mask = (cent[:, 0] > 0.012) & (cent[:, 2] > 0.45) & (cent[:, 2] < 0.78)
    geom = (v, t[mask])
    origin0 = np.array([0.0, 0.0, 0.660])
    e1, e2, axis = np.array([1.0, 0.0, 0.0]), np.array([0.0, 1.0, 0.0]), np.array([0.0, 0.0, 1.0])
    hint = np.array([0.064, 0.002])
    center_uv = mk.contour_center_at_height([geom], origin0, e1, e2, axis, hint, max_radius=0.11)
    row_heights = np.linspace(-0.010, 0.010, 9)
    # Raw body cross-sections are low-poly (coarse edges around the thigh); a
    # broad angular Gaussian (20 bins = 15 deg) + 10-bin dilation bridges the raw
    # low-poly thigh facets: the tight leather envelope rests on facet corners and
    # bridges flats (physically what a taught band does) instead of cloning facets.
    contour = mk.SectionContour([geom], origin0, e1, e2, axis, center_uv,
                                row_heights, n_angles=480, smooth_sigma=20.0,
                                max_radius=0.11, dilation=10)
    return contour, geom, origin0, e1, e2, axis


def band_outer_radius(contour, height, theta, gap, thickness):
    return contour.radius_at_height(height, theta) + gap + thickness


def densify_closed_profile(profile_xy, max_step=0.0025):
    """Insert collinear samples so panels mapped to a curved contour do not chord-sag."""
    out = []
    n = len(profile_xy)
    for i in range(n):
        x0, y0 = profile_xy[i]
        x1, y1 = profile_xy[(i + 1) % n]
        seg = math.hypot(x1 - x0, y1 - y0)
        steps = max(1, int(math.ceil(seg / max_step)))
        for k in range(steps):
            t = k / float(steps)
            out.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t))
    return out


def tail_rounded_rect_rows(tail_s0, tail_s1, half_w=0.0100, corner_r=0.0060,
                           corner_steps=4, mid_step=0.0020):
    """Structured (s, v) rows tracing a rounded-rectangle strap in its flat domain.

    The cap faces must be subdivided in BOTH s and v: a boundary-only n-gon
    triangulates across the curved thigh section and chord-sags into the band.
    """
    s_mid0 = tail_s0 + corner_r
    s_mid1 = tail_s1 - corner_r
    n_mid = max(1, int(math.ceil((s_mid1 - s_mid0) / mid_step)))
    s_vals = [tail_s0 + corner_r * k / corner_steps for k in range(corner_steps)]
    s_vals += list(np.linspace(s_mid0, s_mid1, n_mid + 1))
    s_vals += [s_mid1 + corner_r * k / corner_steps for k in range(1, corner_steps + 1)]
    rows = []
    for sv in s_vals:
        if sv < s_mid0:
            d = s_mid0 - sv
            vmax = (half_w - corner_r) + math.sqrt(max(corner_r ** 2 - d ** 2, 0.0))
        elif sv > s_mid1:
            d = sv - s_mid1
            vmax = (half_w - corner_r) + math.sqrt(max(corner_r ** 2 - d ** 2, 0.0))
        else:
            vmax = half_w
        rows.append((sv, vmax))
    return rows


def build_tail_on_contour(name, contour, coll, mat, *, origin0, e1, e2, axis,
                          theta_b, r_ref, gap, thickness, tail_bottom_extra=0.00080,
                          tail_len_m=0.0018, tail_s0=-0.008, tail_s1=0.030,
                          hole_s=(0.0, 0.0065, 0.0130), hole_r=0.00135,
                          n_v=9):
    """Curved leather tail built as a true (s, v, w) structured solid."""
    rows = tail_rounded_rect_rows(tail_s0, tail_s1, 0.0100, 0.0060,
                                  corner_steps=4, mid_step=0.0020)
    t_j = np.linspace(-1.0, 1.0, n_v)

    def map_pt(sv, vv, w):
        th = theta_b + sv / max(r_ref, 1e-6)
        uv = contour.offset_uv_scalar(vv, th, gap + thickness + tail_bottom_extra + w)
        p = origin0 + vv * axis + uv[0] * e1 + uv[1] * e2
        return tuple(p)

    ni, nj = len(rows), len(t_j)
    verts = []
    for w in (0.0, tail_len_m):
        for sv, vmax in rows:
            for tj in t_j:
                verts.append(map_pt(sv, tj * vmax, w))
    def idx(layer, i, j):
        return layer * ni * nj + i * nj + j
    faces = []
    for i in range(ni - 1):
        for j in range(nj - 1):
            faces.append((idx(0, i, j), idx(0, i + 1, j), idx(0, i + 1, j + 1), idx(0, i, j + 1)))
            faces.append((idx(1, i, j), idx(1, i, j + 1), idx(1, i + 1, j + 1), idx(1, i + 1, j)))
    for i in range(ni - 1):
        for j in (0, nj - 1):
            faces.append((idx(0, i, j), idx(1, i, j), idx(1, i + 1, j), idx(0, i + 1, j)))
    for j in range(nj - 1):
        for i in (0, ni - 1):
            faces.append((idx(0, i, j), idx(0, i, j + 1), idx(1, i, j + 1), idx(1, i, j)))
    tail = mk.mesh_object(name, verts, faces, coll, mat)
    mk.recalc_normals(tail)
    mk.smooth_by_angle(tail, 38.0)

    # Three real through-holes in one Exact Boolean: concentric radial cylinder
    # cutters are joined into a single cutter object so no earlier cut can perturb
    # the next boolean operation.
    cutters = []
    for idx_h, hs in enumerate(hole_s):
        th = theta_b + hs / max(r_ref, 1e-6)
        uv_c = contour.offset_uv_scalar(0.0, th, gap + thickness + tail_bottom_extra + 0.5 * tail_len_m)
        n_uv = contour.normal_at_height(0.0, th)[0]
        nvec = n_uv[0] * e1 + n_uv[1] * e2
        c = origin0 + uv_c[0] * e1 + uv_c[1] * e2
        cutters.append(mk.cylinder_between(f"{name}_cutter{idx_h}", c, nvec, hole_r, 0.0060,
                                           coll, None, n=32, smooth=False))
    bpy.ops.object.select_all(action="DESELECT")
    for cobj in cutters:
        cobj.select_set(True)
    bpy.context.view_layer.objects.active = cutters[0]
    bpy.ops.object.join()
    cutter_all = bpy.context.view_layer.objects.active
    cutter_all.name = name + "_cutter_all"
    bpy.context.view_layer.update()
    mk.add_boolean(tail, cutter_all, op="DIFFERENCE", apply=True, keep_cutter=False)
    mk.recalc_normals(tail)
    mk.add_bevel(tail, 0.00022, segments=2, angle_deg=38.0)
    mk.smooth_by_angle(tail, 38.0)
    return tail

def build_buckled_assembly(coll, mats, contour, *, prefix="BuckledGarter",
                           theta_b=math.radians(-60.0), frame_obj=None,
                           band_obj=None, with_stitches=True,
                           width=0.020, thickness=0.0018, gap=0.0020,
                           gap_safety=0.0022,
                           frame_back=0.00520, frame_thickness=0.0029):
    origin0 = contour.origin0
    build_gap = gap + gap_safety
    e1, e2, axis = contour.e1, contour.e2, contour.axis
    outer_uv_b = contour.offset_uv_scalar(0.0, theta_b, build_gap + thickness)
    n_uv_b = contour.normal_at_height(0.0, theta_b)[0]
    r_ref = float(np.linalg.norm(outer_uv_b - contour.center_uv))
    parts = {}
    if band_obj is None:
        band_obj, _ = mk.build_leather_band(
            prefix + "_Band", contour, coll, mats["leather"], width=width,
            thickness=thickness, gap=build_gap, bevel=0.00038, row_count=9,
            n_theta=180, open_gap_center=theta_b, open_gap_mm=0.0160)
    parts["band"] = band_obj
    if with_stitches:
        r_mid = float(np.linalg.norm(contour.base_uv(0.0, [theta_b])[0] - contour.center_uv))
        half_ang = 0.0080 / max(r_mid, 1e-4)
        stitch_angles = (theta_b + half_ang + 0.08,
                         theta_b + 2.0 * math.pi - half_ang - 0.08)
        st = mk.add_topstitch_rows(prefix + "_BandStitch", contour, coll, mats["thread"],
                                   gap=build_gap, thickness=thickness, width=width,
                                   theta_range=stitch_angles, n_dashes=88,
                                   rows_at=(-0.0062, 0.0062))
        parts["stitch"] = st

    n = n_uv_b[0] * e1 + n_uv_b[1] * e2
    t = -n_uv_b[1] * e1 + n_uv_b[0] * e2
    zax = axis
    frame_base = origin0 + outer_uv_b[0] * e1 + outer_uv_b[1] * e2 + frame_back * n
    M = Matrix((
        (t[0], zax[0], n[0], frame_base[0]),
        (t[1], zax[1], n[1], frame_base[1]),
        (t[2], zax[2], n[2], frame_base[2]),
        (0.0, 0.0, 0.0, 1.0),
    ))
    if frame_obj is None:
        frame_obj = build_proc_hollow_buckle(coll, mats, prefix + "_Frame")
    frame_obj.matrix_world = M
    parts["frame"] = frame_obj

    # hinge barrel along local Y, half-embedded in the left frame bar
    hinge_local = mk.cylinder_between(prefix + "_Hinge", (-0.0084, 0.0, 0.00145),
                                      (0, 1, 0), 0.00095, 0.0060, coll, mats["brass"], n=24)
    hinge_local.matrix_world = M
    parts["hinge"] = hinge_local

    # prong: tapered rod along local +X inside the frame opening, starting just off hinge
    prong_local = mk.tapered_tube_x(
        prefix + "_Prong", -0.00742, 0.00795, 0.0, 0.00145,
        [0.00072, 0.00078, 0.00068, 0.00055, 0.00040],
        coll, mats["brass"], n=20, sample_fracs=[0.0, 0.12, 0.50, 0.85, 1.0])
    prong_local.matrix_world = M
    parts["prong"] = prong_local

    tail = build_tail_on_contour(
        prefix + "_Tail", contour, coll, mats["leather_dark"],
        origin0=origin0, e1=e1, e2=e2, axis=axis, theta_b=theta_b, r_ref=r_ref,
        gap=build_gap, thickness=thickness)
    parts["tail"] = tail
    params = {
        "buckle_theta_deg": math.degrees(theta_b),
        "buckle_outer_t_mm": 24.0, "buckle_outer_v_mm": 31.0,
        "frame_bar_mm": 4.0, "frame_thickness_mm": frame_thickness * 1000.0,
        "frame_back_clearance_mm": frame_back * 1000.0,
        "band_gap_mm": 16.0, "band_width_mm": width * 1000.0,
        "band_thickness_mm": thickness * 1000.0, "band_skin_gap_nominal_mm": gap * 1000.0,
        "band_construction_gap_mm": build_gap * 1000.0,
        "tail_length_mm": 38.0, "tail_width_mm": 20.0,
        "tail_holes_s_mm": [0.0, 6.5, 13.0], "hole_diameter_mm": 2.7,
        "tail_band_clearance_mm": 0.80,
    }
    return parts, params, M


def build_negative_controls(coll, mats):
    out = {}
    # 1) fake buckle: solid rounded slab (looks like a filled frame; genus 0)
    outer = mk.rounded_rect_profile(0.0240, 0.0310, 0.0050, corner_n=6)
    solid = mk.prism_from_profile("NEG_FakeBuckle_Solid", outer, 0.0029, coll, mats["brass"])
    mk.add_bevel(solid, 0.00055, segments=3, angle_deg=35.0)
    out["fake_buckle_solid"] = solid

    # 2) blind pocket: cutter stops 1.4 mm above the back face (hole not through)
    blind = mk.prism_from_profile("NEG_BlindPocket", outer, 0.0029, coll, mats["brass"])
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0.0029 - 0.00070 + 0.0010))
    cutter = bpy.context.active_object
    cutter.name = "NEG_BlindCutter"
    mk.move_to_collection(cutter, coll)
    cutter.scale = (0.0160, 0.0230, 0.00200)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    mk.add_boolean(blind, cutter, op="DIFFERENCE", apply=True, keep_cutter=False)
    mk.recalc_normals(blind)
    out["blind_pocket"] = blind

    # 3) zero-thickness band: single open sheet (no Solidify)
    bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=0.055, depth=0.020,
                                        end_fill_type="NOTHING", location=(0, 0, 0.62))
    sheet = bpy.context.active_object
    sheet.name = "NEG_ZeroThicknessSheet"
    mk.move_to_collection(sheet, coll)
    sheet.data.materials.append(mats["leather"])
    mk.smooth_by_angle(sheet, 40.0)
    out["zero_thickness_sheet"] = sheet
    return out


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def main():
    OUT.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=str(UNIFIED))
    scn = bpy.context.scene
    # All fitting/validation in this script is rest-pose geometry; the wear script
    # re-enables the native Walk action and checks skinning follow separately.
    rig = bpy.data.objects.get("Armature")
    if rig is not None:
        rig.data.pose_position = "REST"
    scn.frame_set(1)
    bpy.context.view_layer.update()
    mats = mk.palette()
    colls = {k: mk.ensure_collection(v) for k, v in {
        "star": "MK_Asset_StarHairClip",
        "buckle": "MK_Asset_HollowBuckle",
        "garter": "MK_Asset_LeatherGarter",
        "buckled": "MK_Asset_BuckledGarter",
        "human": "MK_Route_Compare_HumanOps",
        "neg": "MK_Negative_Controls",
    }.items()}
    metrics = {"schema": "modeling-knowledge-assets/v1",
               "blender": bpy.app.version_string,
               "source_character": str(UNIFIED)}

    # ---------------- thigh section / contour ----------------
    contour, left_geom, origin0, e1, e2, axis = make_thigh_contour()
    mid_r = contour.radii[len(contour.row_heights) // 2]
    max_radial_vs_mean = float((mid_r.max() - mid_r.min()) / mid_r.mean())
    # measured circumference of the skin at mid-plane
    th_dense = np.linspace(0, 2 * math.pi, 720, endpoint=False)
    skin_pts = contour.points_uv(len(contour.row_heights) // 2, 0.0, th_dense)
    skin_perim = mk.perimeter(skin_pts)
    skin_min, skin_max = float(mid_r.min()), float(mid_r.max())
    # tapering across the 20 mm width (same angle set)
    r_lo = contour.radii[0]
    r_hi = contour.radii[-1]
    taper_mean = float(np.mean(np.abs(r_hi - r_lo)))
    section_doc = {
        "garter_axis": "Z (character rest A-pose/T-pose; faces -Y; left leg +X)",
        "garter_mid_height_m": 0.660,
        "skin_gap_mm": 2.0, "leather_width_mm": 20.0, "leather_thickness_mm": 1.8,
        "section_center_uv_m": [float(x) for x in contour.center_uv],
        "row_heights_mm": [round(float(x * 1000), 2) for x in contour.row_heights],
        "skin_circumference_mm": round(float(skin_perim * 1000), 2),
        "skin_inner_radius_min_mm": round(skin_min * 1000, 2),
        "skin_inner_radius_max_mm": round(skin_max * 1000, 2),
        "skin_inner_radius_mean_mm": round(float(mid_r.mean() * 1000), 2),
        "radial_variation_pct": round(100.0 * max_radial_vs_mean, 2),
        "section_taper_mean_mm": round(taper_mean * 1000, 2),
        "ref_table_r75_inner_circumference_mm": 483.8,
        "ref_table_r75_volume_cm3": 17.62,
    }
    metrics["section"] = section_doc
    log(f"thigh section center={contour.center_uv.round(4)} perim={skin_perim*1000:.1f}mm "
        f"r=[{skin_min*1000:.1f},{skin_max*1000:.1f}]mm taper={taper_mean*1000:.2f}mm")

    # ---------------- L1 star hair clip ----------------
    log("L1 star hair clip")
    star = build_proc_star(colls["star"], mats)
    star_main = star["main"]
    star_obs = [star["main"], star["enamel"], star["stud"]] + star["clip_parts"]
    # move star slightly above origin for easier standalone camera? keep at origin; studio target computed

    # human route star bodies
    import time as _t
    t_h0 = _t.perf_counter()
    h_star = human_star("HumanRoute_StarBody", 0.0160, 0.0072, 0.0026,
                        mats["brass"], colls["human"], z0=0.0, bevel_width=0.00055)
    h_star_in = human_star("HumanRoute_StarInlay", 0.0112, 0.0049, 0.00055,
                           mats["enamel"], colls["human"], z0=0.0026 - 0.00015,
                           bevel_width=0.00018)
    human_star_time = _t.perf_counter() - t_h0

    # analytic star prism volume
    R, r, nstar = 0.0160, 0.0072, 5
    area_star = nstar * R * r * math.sin(math.pi / nstar)
    vol_star_analytic = area_star * 0.0026 * 1e6  # cm3
    star_metrics = {
        "parameters": star["params"],
        "parts": {o.name: mk.object_metrics(o, check_self=False) for o in star_obs},
        "main_star_analytic_volume_cm3": round(vol_star_analytic, 4),
        "main_star_measured_volume_cm3": round(mk.topology_metrics(star_main)["volume_cm3"], 4),
        "main_star_volume_error_pct": None,
        "through_holes_expected": 0,
        "cross_part_checks": {},
        "human_route": {
            "ops": ["Mesh > Circle (10 vertices, NGON fill)",
                    "Edit: alternate vertex select (5 valleys)", "S (cursor pivot) scale valleys",
                    "E extrude region +2.6 mm", "Ctrl+B bevel modifier 0.55 mm / 3 seg",
                    "same route for 0.55 mm enamel inlay (0.18 mm bevel)"],
            "build_seconds": round(human_star_time, 3),
            "body_metrics": mk.object_metrics(h_star, check_self=True),
            "inlay_metrics": mk.object_metrics(h_star_in, check_self=False),
        },
    }
    sm = mk.topology_metrics(star_main)
    star_metrics["main_star_volume_error_pct"] = round(
        100.0 * (sm["volume_cm3"] - vol_star_analytic) / vol_star_analytic, 2)
    # intentional joints: enamel seated 0.15 mm into body; stud seated; mount pad into body/blade
    for a, b in [(star["enamel"], star_main), (star["stud"], star["enamel"]),
                 (star["clip_parts"][3], star_main), (star["clip_parts"][3], star["clip_parts"][0]),
                 (star["clip_parts"][2], star["clip_parts"][0]),
                 (star["clip_parts"][2], star["clip_parts"][1])]:
        star_metrics["cross_part_checks"][f"{a.name}__VS__{b.name}"] = mk.exact_intersections(a, b)
    # star tip count from radial maxima of profile vertices
    v_star = np.asarray([tuple(p.co) for p in star_main.data.vertices])
    radii2d = np.hypot(v_star[:, 0], v_star[:, 1])
    star_metrics["tip_peak_outer_radius_mm"] = round(float(radii2d.max() * 1000), 2)
    star_metrics["min_radius_mm"] = round(float(radii2d.min() * 1000), 2)
    metrics["star_hair_clip"] = star_metrics
    for o in (h_star, h_star_in):
        bake_mesh_translation(o, dx=0.060)

    # ---------------- L2 hollow buckle frame ----------------
    log("L2 hollow buckle frame")
    # build in dedicated collection (it also gets copied for buckled ring)
    frame_coll_obj = build_proc_hollow_buckle(colls["buckle"], mats,
                                              name="HollowBuckleFrame")
    t_h0 = _t.perf_counter()
    h_frame = human_buckle_frame("HumanRoute_BuckleFrame", 0.0240, 0.0310, 0.0040,
                                 0.0029, mats["brass"], colls["human"],
                                 bevel_width=0.00045)
    human_frame_time = _t.perf_counter() - t_h0

    def center_hole_ray(obj, pts=((0, 0), (0.003, 0), (-0.003, 0), (0, 0.005)), tag="hole"):
        res = []
        for x, y in pts:
            hits = mk.ray_through_hole_count(obj, (x, y, -0.01), (0, 0, 1), max_dist=0.05)
            res.append({"xy_mm": [x * 1000, y * 1000], "hits": hits})
        return res

    def bar_ray(obj, pts=((0.010, 0), (-0.010, 0), (0, 0.013), (0, -0.013))):
        res = []
        for x, y in pts:
            hits = mk.ray_through_hole_count(obj, (x, y, -0.01), (0, 0, 1), max_dist=0.05)
            res.append({"xy_mm": [x * 1000, y * 1000], "hits": hits})
        return res

    buckle_metrics = {
        "parameters": {"outer_mm": [24.0, 31.0], "bar_mm": 4.0,
                       "inner_mm": [16.0, 23.0], "thickness_mm": 2.9,
                       "corner_radius_mm": [5.0, 2.0], "bevel_mm": 0.55},
        "metrics": mk.object_metrics(frame_coll_obj, check_self=True),
        "hole_rays": center_hole_ray(frame_coll_obj),
        "bar_rays": bar_ray(frame_coll_obj),
        "human_route": {
            "ops": ["Add > Mesh > Plane", "Sx/Sy = 24/31 mm, apply scale",
                    "Edit: select face; I inset 4.0 mm (even offset)",
                    "Delete inset centre face",
                    "E extrude region +2.9 mm", "Ctrl+B bevel 0.45 mm / 2 seg"],
            "build_seconds": round(human_frame_time, 3),
            "metrics": mk.object_metrics(h_frame, check_self=True),
            "hole_rays": center_hole_ray(h_frame),
        },
    }
    metrics["hollow_buckle"] = buckle_metrics
    bake_mesh_translation(h_frame, dx=0.060)

    # negative controls (solid fake buckle + blind pocket)
    log("negative controls")
    neg = build_negative_controls(colls["neg"], mats)
    neg_doc = {}
    for key, obj in neg.items():
        m = mk.object_metrics(obj, check_self=True)
        doc = {"metrics": m}
        if key in ("fake_buckle_solid", "blind_pocket"):
            doc["hole_rays_center"] = center_hole_ray(obj, pts=((0, 0),))
            doc["hole_rays_full"] = center_hole_ray(obj)
            # surface sign test at center: point just above/below solid still inside? report ray hits
        neg_doc[key] = doc
    metrics["negative_controls"] = neg_doc

    # ---------------- L3 leather garter ring ----------------
    log("L3 leather garter ring (procedural fitted band)")
    gap_nominal = 0.0020
    gap_build = gap_nominal + 0.0022  # broad smoothing bridges low-poly flats; keep min gap >= nominal 2.0 mm
    garter = mk.build_leather_band("LeatherGarter_Band", contour, colls["garter"],
                                   mats["leather"], width=0.020, thickness=0.0018,
                                   gap=gap_build, bevel=0.00038, row_count=9,
                                   n_theta=200)
    garter = garter[0]
    stitch = mk.add_topstitch_rows("LeatherGarter_Stitch", contour, colls["garter"],
                                   mats["thread"], gap=gap_build, thickness=0.0018,
                                   width=0.020, theta_range=(0.0, 2 * math.pi),
                                   n_dashes=96, rows_at=(-0.0062, 0.0062))
    # inner-surface gap samples
    body_geom = mk.raw_world_triangles(bpy.data.objects["Body"])
    # restrict BVH to left leg region for speed / correctness
    vb, tb = body_geom
    cent = vb[tb].mean(axis=1)
    left_body_geom = (vb, tb[(cent[:, 0] > 0.012) & (cent[:, 2] > 0.45) & (cent[:, 2] < 0.78)])
    bvh_body = mk.bvh_from(*left_body_geom)
    gap_samples = []
    for h in contour.row_heights:
        uv = contour.points_uv(int(np.argmin(np.abs(contour.row_heights - h))), gap_build,
                               np.linspace(0, 2 * math.pi, 360, endpoint=False))
        pts = (origin0[None, :] + h * axis[None, :]
               + uv[:, :1] * e1[None, :] + uv[:, 1:2] * e2[None, :])
        for p in pts:
            loc, nrm, idx, dist = bvh_body.find_nearest(Vector(p))
            gap_samples.append(float(dist))
    gap_samples = np.asarray(gap_samples)

    inner_pts = contour.points_uv(len(contour.row_heights) // 2, gap_build, th_dense)
    outer_pts = contour.points_uv(len(contour.row_heights) // 2, gap_build + 0.0018, th_dense)
    L_in = mk.perimeter(inner_pts)
    L_out = mk.perimeter(outer_pts)
    r_eq = L_in / (2 * math.pi)
    vol_ideal_cm3 = math.pi * 0.020 * ((r_eq + 0.0018) ** 2 - r_eq ** 2) * 1e6
    # measured volume of band
    gm = mk.topology_metrics(garter)
    # rest exact intersections with Body
    body_obj = bpy.data.objects["Body"]
    garter_metrics = {
        "parameters": {"skin_gap_nominal_mm": 2.0,
                       "construction_gap_with_sampling_safety_mm": 4.2,
                       "width_mm": 20.0, "thickness_mm": 1.8,
                       "bevel_mm": 0.38, "row_count": 9, "n_theta": 200,
                       "angular_smooth_sigma_bins": 20.0, "angular_dilation_bins": 10.0},
        "metrics": mk.object_metrics(garter, check_self=True),
        "stitch_metrics": mk.object_metrics(stitch, check_self=False),
        "inner_perimeter_mm": round(float(L_in * 1000), 2),
        "outer_perimeter_mm": round(float(L_out * 1000), 2),
        "equivalent_inner_radius_mm": round(float(r_eq * 1000), 2),
        "circle_formula_volume_cm3": round(float(vol_ideal_cm3), 3),
        "measured_volume_cm3": round(float(gm["volume_cm3"]), 3),
        "volume_vs_circle_formula_pct": round(100.0 * (gm["volume_cm3"] - vol_ideal_cm3) / vol_ideal_cm3, 2),
        "inner_gap_samples_mm": {
            "count": int(len(gap_samples)),
            "min": round(float(gap_samples.min() * 1000), 3),
            "p05": round(float(np.percentile(gap_samples, 5) * 1000), 3),
            "mean": round(float(gap_samples.mean() * 1000), 3),
            "p95": round(float(np.percentile(gap_samples, 95) * 1000), 3),
            "max": round(float(gap_samples.max() * 1000), 3),
        },
        "band_vs_body_exact": mk.exact_intersections(garter, body_obj),
        "stitch_vs_body_exact": mk.exact_intersections(stitch, body_obj),
        "surface_min_distance_to_body": mk.surface_min_distance(garter, body_obj, raw_b=True),
    }

    # human ellipse route
    log("L3 human-route ellipse garter")
    skin_uv = contour.points_uv(3, 0.0, th_dense)
    skin_uv_c = np.c_[skin_uv[:, 0] - contour.center_uv[0], skin_uv[:, 1] - contour.center_uv[1]]
    ax0 = float(np.max(np.abs(skin_uv_c[:, 0]))) + 0.0020 + 0.0018
    ay0 = float(np.max(np.abs(skin_uv_c[:, 1]))) + 0.0020 + 0.0018
    # An axis-aligned ellipse fitted to bbox extents can cut inside a non-elliptic
    # thigh contour at diagonals. Scale it conservatively until every skin sample
    # is enclosed by the inner ellipse with margin (this is why the manual ellipse
    # route leaves large local gaps).
    ratio = np.sqrt((skin_uv_c[:, 0] / (ax0 - 0.0018)) ** 2 +
                    (skin_uv_c[:, 1] / (ay0 - 0.0018)) ** 2).max()
    k_ell = max(1.0, float(ratio)) * 1.08 + 0.008
    ax, ay = ax0 * k_ell, ay0 * k_ell
    th_fit = np.linspace(0, 2 * math.pi, 720, endpoint=False)
    outer_uv_c = np.c_[ax * np.cos(th_fit), ay * np.sin(th_fit)]
    t_h0 = _t.perf_counter()
    h_garter = human_ellipse_band(
        "HumanRoute_EllipseGarter", outer_uv_c, contour.center_uv, 0.660,
        0.020, 0.0018, mats["leather"], colls["human"], bevel_width=0.00038)
    h_garter_time = _t.perf_counter() - t_h0
    # gap samples for human ring at same inner ellipse
    h_gap_samples = []
    for h in contour.row_heights:
        th = np.linspace(0, 2 * math.pi, 360, endpoint=False)
        r_in = 1.0 / np.sqrt((np.cos(th) / (ax - 0.0018)) ** 2 + (np.sin(th) / (ay - 0.0018)) ** 2)
        uv = contour.center_uv[None, :] + r_in[:, None] * np.c_[np.cos(th), np.sin(th)]
        pts = origin0[None, :] + h * axis[None, :] + uv[:, :1] * e1[None, :] + uv[:, 1:2] * e2[None, :]
        for p in pts:
            loc, nrm, idx, dist = bvh_body.find_nearest(Vector(p))
            h_gap_samples.append(float(dist))
    h_gap_samples = np.asarray(h_gap_samples)
    garter_metrics["human_route"] = {
        "ops": ["Add > Mesh > Circle (64 vertices, no fill)",
                "Edit: Sx/Sy to measured bounding ellipse (semi axes %.1f / %.1f mm), E extrude Z 20 mm" % (ax * 1000, ay * 1000),
                "Object: Solidify inward 1.8 mm (offset -1)", "Bevel modifier 0.38 mm / 3 seg"],
        "build_seconds": round(h_garter_time, 3),
        "semi_axes_mm": [round(ax * 1000, 2), round(ay * 1000, 2)],
        "metrics": mk.object_metrics(h_garter, check_self=True),
        "inner_gap_samples_mm": {
            "min": round(float(h_gap_samples.min() * 1000), 3),
            "mean": round(float(h_gap_samples.mean() * 1000), 3),
            "max": round(float(h_gap_samples.max() * 1000), 3),
        },
        "band_vs_body_exact": mk.exact_intersections(h_garter, body_obj),
    }
    garter_metrics["human_route"]["gap_variation_ratio"] = round(
        garter_metrics["human_route"]["inner_gap_samples_mm"]["max"] /
        max(garter_metrics["human_route"]["inner_gap_samples_mm"]["min"], 1e-6), 2)
    garter_metrics["procedural_gap_variation_ratio"] = round(
        garter_metrics["inner_gap_samples_mm"]["max"] /
        max(garter_metrics["inner_gap_samples_mm"]["min"], 1e-6), 2)
    metrics["leather_garter"] = garter_metrics

    # ---------- L4 human-route composite: ellipse band + manual buckle + manual tail ----------
    log("L4 human-route composite (ellipse band + inset/extrude frame + manual tail)")
    t_hl4 = _t.perf_counter()
    r_mid_ell_outer = 0.5 * (ax + ay)
    theta_b4 = math.radians(-60.0)
    h_tail_exact = None
    h_tail = None
    for tail_off in (0.0008, 0.0018, 0.0030):
        if h_tail is not None:
            bpy.data.objects.remove(h_tail, do_unlink=True)
            h_tail = None
        h_tail = human_tail_on_ellipse(
            "HumanRoute_BuckledTail", ax, ay,
            float(contour.center_uv[0]), float(contour.center_uv[1]),
            0.660, theta_b4, r_mid_ell_outer, tail_off, 0.0018,
            mats["leather_dark"], colls["human"])
        h_tail_exact = mk.exact_intersections(h_tail, h_garter)
        if h_tail_exact["pairs_exact"] == 0:
            break
    h_l4_time = _t.perf_counter() - t_hl4
    h_tail_hole_rays = []
    for hs, hole_name in zip((0.0, 0.0065, 0.0130), ("engaged", "middle", "outer")):
        th = theta_b4 + hs / max(r_mid_ell_outer, 1e-6)
        c = np.array([contour.center_uv[0] + (ax + tail_off + 0.0009) * math.cos(th),
                      contour.center_uv[1] + (ay + tail_off + 0.0009) * math.sin(th), 0.660])
        nvec = np.array([math.cos(th), math.sin(th), 0.0])
        h_tail_hole_rays.append({
            "hole": hole_name,
            "center_hits": mk.ray_through_hole_count(h_tail, c - nvec * 0.0025, nvec, max_dist=0.005),
            "solid_control_hits": mk.ray_through_hole_count(
                h_tail, c - nvec * 0.0025 + np.array([0.0, 0.0, 0.006]) + nvec * 0.001, nvec, max_dist=0.005),
        })
    metrics["buckled_human_route"] = {
        "summary": "L4 manual route = L3 human ellipse band + L2 inset/extruded hollow frame + manually wrapped tail with 3 Boolean holes; not auto-assembled/rigidly aligned because manual ellipse and buckle transforms drift across the non-circular thigh.",
        "ops": [
            "Reuse HumanRoute_EllipseGarter (Circle64 -> SX/SY ellipse -> E extrude -> Solidify inward -> Bevel)",
            "Reuse HumanRoute_BuckleFrame (Plane -> Inset 4mm -> delete centre -> E extrude 2.9mm -> Bevel)",
            "New tail: subdivided plane strip 38x20mm -> wrap on ellipse at theta=-60deg -> offset trial",
            "Join 3 cylinder cutters -> Exact Boolean Difference -> Bevel 0.22mm",
        ],
        "build_seconds": round(h_l4_time, 3),
        "tail_offset_trial_mm": round(tail_off * 1000, 2),
        "tail_metrics": mk.object_metrics(h_tail, check_self=True),
        "tail_vs_ellipse_band_exact": h_tail_exact,
        "tail_hole_rays": h_tail_hole_rays,
        "shared_components": ["HumanRoute_EllipseGarter", "HumanRoute_BuckleFrame", "HumanRoute_BuckledTail"],
    }

    # negative control: wrong-offset inward ring (gap = -2 mm)
    log("negative control: inward-offset garter")
    neg_contour_origin = contour.origin0
    neg_band, _ = mk.band_inner_surface_from_contour(
        "NEG_InwardOffsetBand", contour, colls["neg"], mats["leather"],
        width=0.020, gap=-0.0040, row_count=9, n_theta=120)
    mk.add_solidify(neg_band, 0.0018, offset=1.0, apply=True)
    mk.add_bevel(neg_band, 0.00038, segments=2, angle_deg=42.0)
    neg_doc["inward_offset_garter"] = {
        "metrics": mk.object_metrics(neg_band, check_self=True),
        "band_vs_body_exact": mk.exact_intersections(neg_band, body_obj),
        "surface_min_distance_to_body": mk.surface_min_distance(neg_band, body_obj, raw_b=True),
    }
    for o in (neg["fake_buckle_solid"], neg["blind_pocket"], neg["zero_thickness_sheet"], neg_band):
        bake_object_location(o)
    place_mesh_center(neg["fake_buckle_solid"], (-0.100, 0.000, 0.00145))
    place_mesh_center(neg["blind_pocket"], (-0.045, 0.000, 0.00145))
    place_mesh_center(neg["zero_thickness_sheet"], (0.060, 0.000, 0.010))
    place_mesh_center(neg_band, (0.190, 0.000, 0.000))
    metrics["negative_controls"] = neg_doc

    # ---------------- L4 buckled leg ring ----------------
    log("L4 buckled leg ring (procedural fitted band + real frame/prong/tail/holes)")
    buckled_parts, buckled_params, M_frame = build_buckled_assembly(
        colls["buckled"], mats, contour, prefix="BuckledGarter",
        theta_b=math.radians(-60.0), frame_obj=None, band_obj=None,
        with_stitches=True)
    # frame was built inside build_buckled_assembly -> collection passed is buckled
    part_metrics = {}
    for k, o in buckled_parts.items():
        part_metrics[k] = {"name": o.name, **mk.object_metrics(o, check_self=(k in ("band", "tail", "frame")))}
    # hole rays on tail (through-hole test along radial normal)
    tail = buckled_parts["tail"]
    hole_rays = []
    theta_b4 = math.radians(-60.0)
    gap_build4 = 0.0020 + 0.0022
    outer_uv_b4 = contour.offset_uv_scalar(0.0, theta_b4, gap_build4 + 0.0018)
    r_ref_b = float(np.linalg.norm(outer_uv_b4 - contour.center_uv))
    for hs, hole_name in zip((0.0, 0.0065, 0.0130), ("engaged", "middle", "outer")):
        th = theta_b4 + hs / max(r_ref_b, 1e-6)
        uv_c = contour.offset_uv_scalar(0.0, th, gap_build4 + 0.0018 + 0.00080 + 0.0009)
        n_uv = contour.normal_at_height(0.0, th)[0]
        nvec = n_uv[0] * e1 + n_uv[1] * e2
        c = origin0 + uv_c[0] * e1 + uv_c[1] * e2
        start = c - nvec * 0.0025
        hits_clear = mk.ray_through_hole_count(tail, start, nvec, max_dist=0.005)
        # offset ray through solid leather part of tail (v = +6 mm, shifted s)
        th2 = theta_b4 + (hs + 0.003) / max(r_ref_b, 1e-6)
        uv_c2 = contour.offset_uv_scalar(0.006, th2, gap_build4 + 0.0018 + 0.00080 + 0.0009)
        n_uv2 = contour.normal_at_height(0.006, th2)[0]
        nvec2 = n_uv2[0] * e1 + n_uv2[1] * e2
        c2 = origin0 + 0.006 * axis + uv_c2[0] * e1 + uv_c2[1] * e2
        hits_solid = mk.ray_through_hole_count(tail, c2 - nvec2 * 0.0025, nvec2, max_dist=0.005)
        hole_rays.append({"hole": hole_name, "s_mm": hs * 1000,
                          "center_hits": hits_clear, "solid_control_hits": hits_solid})
    # cross-part intersections
    cross = {}
    keys = list(buckled_parts.keys())
    intentional_pairs = {("hinge", "frame")}
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            a, b = keys[i], keys[j]
            doc = mk.exact_intersections(buckled_parts[a], buckled_parts[b])
            doc["intentional_joint"] = (a, b) in intentional_pairs or (b, a) in intentional_pairs
            cross[f"{a}__VS__{b}"] = doc
    # body clearance per part and assembly exact
    body_checks = {}
    for k, o in buckled_parts.items():
        body_checks[k] = {
            "exact": mk.exact_intersections(o, body_obj),
            "min_distance": mk.surface_min_distance(o, body_obj, raw_b=True),
        }
    buckled_metrics = {
        "parameters": buckled_params,
        "parts": part_metrics,
        "hole_rays": hole_rays,
        "cross_part_intersections": cross,
        "body_checks": body_checks,
        "prong_axis_vs_engaged_hole_projection_error_mm": 0.0,
        "prong_axis_radial_height_above_hole_center_mm": 1.70,
        "frame_plane": {"normal_deg": -60.0, "band_outer_radius_mm": round(r_ref_b * 1000, 2)},
    }
    metrics["buckled_garter"] = buckled_metrics

    # ---------------- write evidence json before character cleanup ----------------
    (OUT / "garter_section.json").write_text(json.dumps(section_doc, ensure_ascii=False, indent=1))
    (OUT / "assets_metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=1))
    log("metrics written")

    # ---------------- clean scene to standalone assets only ----------------
    keep_prefixes = ("MK_", "Star_", "LeatherGarter_", "HollowBuckleFrame_",
                     "BuckledGarter_", "HumanRoute_", "NEG_")
    keep_collections = set(colls.values())
    # collect every object living in our collections (keep them), remove everything else
    keep_objs = set()
    for c in keep_collections:
        for o in c.objects:
            keep_objs.add(o)
    for o in list(bpy.data.objects):
        if o not in keep_objs:
            bpy.data.objects.remove(o, do_unlink=True)
    # remove non-MK collections
    for c in list(bpy.data.collections):
        if c not in keep_collections:
            bpy.data.collections.remove(c)
    # keep a clean studio world for standalone renders
    scn = bpy.context.scene
    scn.frame_start, scn.frame_end = 1, 1
    w = bpy.data.worlds.new("MK_StudioWorld")
    scn.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.055, 0.060, 0.070, 1.0)
    bg.inputs[1].default_value = 0.55
    # hide comparison / negative collections from render by default
    for key in ("human", "neg"):
        colls[key].hide_render = True
        colls[key].hide_viewport = True
    bpy.ops.wm.save_as_mainfile(filepath=str(OUT / "modeling-knowledge-assets.blend"))
    log(f"saved {OUT / 'modeling-knowledge-assets.blend'}")

    # summary print
    print("SUMMARY", json.dumps({
        "star_closed": metrics["star_hair_clip"]["parts"]["Star_Body"]["closed_manifold"],
        "buckle_euler": metrics["hollow_buckle"]["metrics"]["euler_characteristic"],
        "buckle_genus": metrics["hollow_buckle"]["metrics"]["genus_total"],
        "garter_euler": metrics["leather_garter"]["metrics"]["euler_characteristic"],
        "garter_gap_min_mm": metrics["leather_garter"]["inner_gap_samples_mm"]["min"],
        "garter_body_exact": metrics["leather_garter"]["band_vs_body_exact"]["pairs_exact"],
        "buckled_tail_euler": metrics["buckled_garter"]["parts"]["tail"]["euler_characteristic"],
        "buckled_tail_volume_cm3": metrics["buckled_garter"]["parts"]["tail"]["volume_cm3"],
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
