# -*- coding: utf-8 -*-
"""Shared parametric geometry + geometric audit helpers for the modeling-knowledge sprint.

The module intentionally builds on Blender native modifiers (Solidify / Bevel /
Boolean) and the repository's existing foot-last section primitives instead of
inventing new mesh/CSG algorithms.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import Iterable, Sequence

import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "workbench/body-gt/foot_last"))
from foot_last_lib import (  # noqa: E402
    section_segments,
    sample_outer_radii,
    perimeter,
    circular_gaussian_smooth,
    smoothstep,
)
from engine.geometry_math import triangles_intersect  # noqa: E402

MM = 0.001  # project units are metres; design tables are written in millimetres


# --------------------------------------------------------------------------- #
# scene / materials
# --------------------------------------------------------------------------- #
def ensure_collection(name: str, parent=None):
    coll = bpy.data.collections.get(name)
    if coll is None:
        coll = bpy.data.collections.new(name)
        (parent or bpy.context.scene.collection).children.link(coll)
    return coll


def move_to_collection(obj, coll):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    coll.objects.link(obj)


def make_material(name, color, metallic=0.0, roughness=0.4, coat=0.0,
                  bump_scale=None, bump_strength=0.12, bump_distance=0.0015):
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1.0)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if bsdf.inputs.get("Coat Weight") is not None:
        bsdf.inputs["Coat Weight"].default_value = coat
    if bump_scale:
        tex = nt.nodes.new("ShaderNodeTexNoise")
        tex.inputs["Scale"].default_value = bump_scale
        tex.inputs["Detail"].default_value = 3.0
        tex.inputs["Roughness"].default_value = 0.6
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = bump_strength
        bump.inputs["Distance"].default_value = bump_distance
        nt.links.new(tex.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def palette():
    return {
        "leather": make_material("MK_Leather_Oxblood", (0.115, 0.030, 0.022),
                                 metallic=0.0, roughness=0.42, coat=0.12,
                                 bump_scale=85.0, bump_strength=0.16,
                                 bump_distance=0.0007),
        "leather_dark": make_material("MK_Leather_Tail", (0.085, 0.022, 0.017),
                                      metallic=0.0, roughness=0.45, coat=0.10,
                                      bump_scale=95.0, bump_strength=0.16,
                                      bump_distance=0.0007),
        "brass": make_material("MK_Brass_Antique", (0.78, 0.54, 0.20),
                               metallic=1.0, roughness=0.25, coat=0.0,
                               bump_scale=180.0, bump_strength=0.05,
                               bump_distance=0.0002),
        "steel": make_material("MK_Steel_Brushed", (0.62, 0.65, 0.68),
                               metallic=1.0, roughness=0.22, coat=0.0,
                               bump_scale=140.0, bump_strength=0.04,
                               bump_distance=0.0002),
        "enamel": make_material("MK_Enamel_Wine", (0.29, 0.045, 0.065),
                                metallic=0.0, roughness=0.14, coat=0.8,
                                bump_scale=None),
        "thread": make_material("MK_Thread_Tan", (0.62, 0.48, 0.31),
                                metallic=0.0, roughness=0.72, coat=0.0),
    }


# --------------------------------------------------------------------------- #
# mesh helpers
# --------------------------------------------------------------------------- #
def apply_modifier(obj, mod):
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.modifier_apply(modifier=mod.name)
    obj.select_set(False)


def recalc_normals(obj):
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    me.update()


def flip_normals(obj):
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.reverse_faces(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    me.update()


def mesh_object(name, verts, faces, collection, material=None, smooth=False):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(map(float, p)) for p in verts], [], [tuple(map(int, f)) for f in faces])
    me.update(calc_edges=True)
    obj = bpy.data.objects.new(name, me)
    collection.objects.link(obj)
    if material is not None:
        me.materials.append(material)
    if smooth:
        for p in me.polygons:
            p.use_smooth = True
    return obj


def smooth_by_angle(obj, angle_deg=35.0):
    """Smooth shading with sharp edges above angle_deg (no extra modifier)."""
    me = obj.data
    for p in me.polygons:
        p.use_smooth = True
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.edges.ensure_lookup_table()
    lim = math.radians(angle_deg)
    for e in bm.edges:
        if len(e.link_faces) == 2:
            try:
                e.smooth = e.calc_face_angle() < lim
            except ValueError:
                e.smooth = True
    bm.to_mesh(me)
    bm.free()
    me.update()


def add_bevel(obj, width, segments=3, angle_deg=32.0, apply=True):
    mod = obj.modifiers.new("MK_Bevel", "BEVEL")
    mod.width = width
    mod.segments = segments
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(angle_deg)
    mod.use_clamp_overlap = True
    mod.miter_outer = "MITER_SHARP"
    if apply:
        apply_modifier(obj, mod)
    return mod


def add_solidify(obj, thickness, offset=1.0, apply=True):
    mod = obj.modifiers.new("MK_Solidify", "SOLIDIFY")
    mod.thickness = thickness
    mod.offset = offset
    mod.use_even_offset = True
    mod.use_quality_normals = True
    if apply:
        apply_modifier(obj, mod)
    return mod


def add_boolean(obj, cutter, op="DIFFERENCE", apply=True, keep_cutter=False):
    mod = obj.modifiers.new("MK_Boolean_" + op, "BOOLEAN")
    mod.operation = op
    mod.solver = "EXACT"
    mod.object = cutter
    if apply:
        apply_modifier(obj, mod)
    if not keep_cutter:
        bpy.data.objects.remove(cutter, do_unlink=True)
    return mod


# --------------------------------------------------------------------------- #
# profiles / primitives
# --------------------------------------------------------------------------- #
def star_profile(outer_r, inner_r, n=5, phase=math.pi / 2.0):
    pts = []
    for i in range(2 * n):
        a = phase + i * math.pi / n
        r = outer_r if i % 2 == 0 else inner_r
        pts.append((r * math.cos(a), r * math.sin(a)))
    return pts


def rounded_rect_profile(w, h, r, corner_n=6, cx=0.0, cy=0.0):
    """CCW rounded rectangle centred on (cx,cy); shared vertex count for outer/inner."""
    r = min(r, w / 2.0 - 1e-6, h / 2.0 - 1e-6)
    corners = [
        (cx + w / 2.0 - r, cy + h / 2.0 - r, 0.0),
        (cx - w / 2.0 + r, cy + h / 2.0 - r, math.pi / 2.0),
        (cx - w / 2.0 + r, cy - h / 2.0 + r, math.pi),
        (cx + w / 2.0 - r, cy - h / 2.0 + r, 3.0 * math.pi / 2.0),
    ]
    pts = []
    for ox, oy, a0 in corners:
        for k in range(corner_n + 1):
            a = a0 + (math.pi / 2.0) * k / corner_n
            pts.append((ox + r * math.cos(a), oy + r * math.sin(a)))
    return pts


def prism_from_profile(name, profile_xy, thickness, collection, material=None,
                       z0=0.0, recalc=True, smooth=True):
    n = len(profile_xy)
    verts = [(x, y, z0) for x, y in profile_xy] + [(x, y, z0 + thickness) for x, y in profile_xy]
    faces = []
    # bottom cap reversed, top cap forward
    faces.append(tuple(range(n - 1, -1, -1)))
    faces.append(tuple(range(n, 2 * n)))
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, j, n + j, n + i))
    obj = mesh_object(name, verts, faces, collection, material)
    if recalc:
        recalc_normals(obj)
    if smooth:
        smooth_by_angle(obj, 35.0)
    return obj


def ring_prism_from_profiles(name, outer_xy, inner_xy, thickness, collection,
                             material=None, z0=0.0, smooth=True):
    assert len(outer_xy) == len(inner_xy), "outer/inner profiles must share vertex count"
    n = len(outer_xy)
    verts = (
        [(x, y, z0) for x, y in outer_xy]
        + [(x, y, z0 + thickness) for x, y in outer_xy]
        + [(x, y, z0) for x, y in inner_xy]
        + [(x, y, z0 + thickness) for x, y in inner_xy]
    )
    ob, ot, ib, it = 0, n, 2 * n, 3 * n
    faces = []
    for i in range(n):
        j = (i + 1) % n
        faces.append((ob + i, ob + j, ot + j, ot + i))      # outer wall
        faces.append((ib + j, ib + i, it + i, it + j))      # inner wall
        faces.append((ob + j, ob + i, ib + i, ib + j))      # bottom ring
        faces.append((ot + i, ot + j, it + j, it + i))      # top ring
    obj = mesh_object(name, verts, faces, collection, material)
    recalc_normals(obj)
    if smooth:
        smooth_by_angle(obj, 35.0)
    return obj


def sweep_rect_along_yz(name, path_yz, width_x, thickness, collection, material=None,
                        cap=True, smooth=True):
    """Sweep a rectangular cross-section along a 2D polyline in the YZ plane.

    width_x runs along world/local X; thickness is normal to the path in YZ.
    A simple mitre (averaged normals at interior points) keeps the clip blades
    watertight without relying on curve bevel objects.
    """
    pts = np.asarray(path_yz, dtype=float)
    m = len(pts)
    tang = np.zeros_like(pts)
    for i in range(m):
        if i == 0:
            d = pts[1] - pts[0]
        elif i == m - 1:
            d = pts[-1] - pts[-2]
        else:
            d = pts[i + 1] - pts[i - 1]
        n = np.linalg.norm(d)
        tang[i] = d / max(n, 1e-12)
    nrm = np.c_[-tang[:, 1], tang[:, 0]]
    verts = []
    for i in range(m):
        y, z = pts[i]
        ny, nz = nrm[i]
        for sx, st in ((-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)):
            verts.append((sx * width_x, y + st * thickness * ny, z + st * thickness * nz))
    faces = []
    for i in range(m - 1):
        a = 4 * i
        b = 4 * (i + 1)
        for k in range(4):
            k2 = (k + 1) % 4
            faces.append((a + k, a + k2, b + k2, b + k))
    if cap:
        faces.append((3, 2, 1, 0))
        c = 4 * (m - 1)
        faces.append((c, c + 1, c + 2, c + 3))
    obj = mesh_object(name, verts, faces, collection, material)
    recalc_normals(obj)
    if smooth:
        smooth_by_angle(obj, 40.0)
    return obj


# --------------------------------------------------------------------------- #
# section extraction / limb fitting
# --------------------------------------------------------------------------- #
def raw_world_triangles(obj):
    """Rest-pose (raw mesh data, no Armature evaluation) world triangles."""
    me = obj.data
    me.calc_loop_triangles()
    mw = obj.matrix_world
    v = np.asarray([tuple(mw @ p.co) for p in me.vertices], dtype=float)
    t = np.asarray([tuple(f.vertices) for f in me.loop_triangles], dtype=int)
    return v, t


def plane_basis_from_axis(axis, up_hint=(0.0, 0.0, 1.0)):
    n = np.asarray(axis, dtype=float)
    n /= np.linalg.norm(n)
    hint = np.asarray(up_hint, dtype=float)
    e1 = np.cross(hint, n)
    if np.linalg.norm(e1) < 1e-6:
        e1 = np.cross((0.0, 1.0, 0.0), n)
    e1 /= np.linalg.norm(e1)
    e2 = np.cross(n, e1)
    e2 /= np.linalg.norm(e2)
    return n, e1, e2


def section_segments_plane(v_world, t_world, origin, e1, e2, axis,
                           center_uv=None, max_radius=None):
    """Intersect world triangles with the plane through origin normal to axis.

    Returns segments in the plane's (u,v) coordinates and the local vertex array.
    """
    origin = np.asarray(origin, dtype=float)
    e1 = np.asarray(e1, dtype=float)
    e2 = np.asarray(e2, dtype=float)
    axis = np.asarray(axis, dtype=float)
    rel = v_world - origin
    vl = np.c_[rel @ e1, rel @ e2, rel @ axis]
    tris = np.asarray(t_world, dtype=int)
    if max_radius is not None and center_uv is not None:
        c = np.asarray(center_uv, dtype=float)[:2]
        d = vl[:, :2] - c
        keep_v = (d[:, 0] ** 2 + d[:, 1] ** 2) <= max_radius ** 2
        tris = tris[np.all(keep_v[tris], axis=1)]
        if len(tris) == 0:
            return np.empty((0, 2, 2), dtype=float)
        # local indexing preserves triangle vertex coordinates, but section_segments
        # expects global vertex ids; use the full vertex array, filtered tris.
    seg = section_segments(vl, tris, 0.0)
    if len(seg) and max_radius is not None and center_uv is not None:
        c = np.asarray(center_uv, dtype=float)[:2]
        mid = seg.mean(axis=1)
        d = mid - c
        seg = seg[(d[:, 0] ** 2 + d[:, 1] ** 2) <= max_radius ** 2]
    return seg


def _as_rest_geometry(target):
    """A target is either a Blender object (rest mesh data) or a cached (v, t) tuple."""
    if isinstance(target, tuple) and len(target) == 2 and not isinstance(target, bpy.types.Object):
        return target
    return raw_world_triangles(target)


def collect_section_segments(targets, origin, e1, e2, axis, center_uv,
                             max_radius=0.35):
    """Union section segments across several rest-pose target objects/geometry tuples."""
    all_seg = []
    for obj in targets:
        v, t = _as_rest_geometry(obj)
        seg = section_segments_plane(v, t, origin, e1, e2, axis,
                                     center_uv, max_radius)
        if len(seg):
            all_seg.append(seg)
    if not all_seg:
        return np.empty((0, 2, 2), dtype=float)
    return np.concatenate(all_seg, axis=0)


def contour_center_at_height(targets, origin, e1, e2, axis, center_hint,
                             max_radius=0.3):
    seg = collect_section_segments(targets, origin, e1, e2, axis, center_hint, max_radius)
    if len(seg) == 0:
        raise ValueError("no section at requested height")
    pts = seg.reshape(-1, 2)
    return pts.mean(axis=0)


class SectionContour:
    """Uniform angular radial envelope sampled at multiple heights along a limb.

    `rows` are offsets along `axis` from `origin0`; `radii[k]` is the outer skin
    radius sampled at N uniform angles about `center_uv` for that height.
    """

    def __init__(self, targets, origin0, e1, e2, axis, center_uv,
                 row_heights, n_angles=180, smooth_sigma=1.4,
                 max_radius=0.35, dilation=0):
        self.origin0 = np.asarray(origin0, dtype=float)
        self.e1 = np.asarray(e1, dtype=float)
        self.e2 = np.asarray(e2, dtype=float)
        self.axis = np.asarray(axis, dtype=float)
        self.center_uv = np.asarray(center_uv, dtype=float)
        self.row_heights = np.asarray(row_heights, dtype=float)
        self.n_angles = int(n_angles)
        self.smooth_sigma = float(smooth_sigma)
        self.radii = []
        self.raw_minmax = []
        for h in self.row_heights:
            o = self.origin0 + h * self.axis
            seg = collect_section_segments(targets, o, self.e1, self.e2, self.axis,
                                           self.center_uv, max_radius)
            if len(seg) == 0:
                raise ValueError(f"no section at row height {h:.4f}")
            r = sample_outer_radii(seg, self.center_uv, self.n_angles,
                                   self.smooth_sigma, dilation)
            self.radii.append(r)
            self.raw_minmax.append((float(np.nanmin(r)), float(np.nanmax(r))))
        self.radii = np.asarray(self.radii, dtype=float)

    def radius_at(self, row_idx, theta):
        """Linearly interpolate the uniform cyclic radial signature at arbitrary angle(s)."""
        r = self.radii[row_idx]
        idx = (np.asarray(theta, dtype=float) % (2.0 * math.pi)) / (2.0 * math.pi) * self.n_angles
        i0 = np.floor(idx).astype(int) % self.n_angles
        i1 = (i0 + 1) % self.n_angles
        f = idx - np.floor(idx)
        return r[i0] * (1.0 - f) + r[i1] * f

    def radius_at_height(self, height, theta):
        """Interpolate across rows for an arbitrary axis height (metres)."""
        hs = self.row_heights
        k = int(np.clip(np.searchsorted(hs, height) - 1, 0, len(hs) - 2))
        a = float(np.clip((height - hs[k]) / (hs[k + 1] - hs[k]), 0.0, 1.0))
        return (1.0 - a) * self.radius_at(k, theta) + a * self.radius_at(k + 1, theta)

    def base_uv(self, height, thetas):
        th = np.atleast_1d(np.asarray(thetas, dtype=float))
        r = self.radius_at_height(height, th)
        return self.center_uv[None, :] + r[:, None] * np.c_[np.cos(th), np.sin(th)]

    def normal_at_height(self, height, thetas, eps=1.0e-4):
        """Unit outward contour normal (u,v) from finite-difference tangents."""
        th = np.atleast_1d(np.asarray(thetas, dtype=float))
        p_hi = self.base_uv(height, th + eps)
        p_lo = self.base_uv(height, th - eps)
        tang = p_hi - p_lo
        nrm = np.c_[tang[:, 1], -tang[:, 0]]
        length = np.linalg.norm(nrm, axis=1)
        length = np.where(length < 1e-12, 1.0, length)
        return nrm / length[:, None]

    def offset_uv(self, height, thetas, offset):
        """Point(s) on the true contour-normal offset curve C(s)+offset*n(s)."""
        th = np.atleast_1d(np.asarray(thetas, dtype=float))
        p = self.base_uv(height, th)
        n = self.normal_at_height(height, th)
        return p + float(offset) * n

    def offset_uv_scalar(self, height, theta, offset):
        return self.offset_uv(height, [float(theta)], offset)[0]

    def points_uv(self, row_idx, offset, thetas):
        """Offset contour at one sampled row height (normal offset, not radial scale)."""
        h = float(self.row_heights[row_idx])
        return self.offset_uv(h, thetas, offset)

    def local_to_world(self, uv, height):
        return (self.origin0 + height * self.axis)[None, :] + uv[:, :1] * self.e1[None, :] + uv[:, 1:2] * self.e2[None, :]


class EllipseContour:
    """Human-route approximation: an ellipse fitted to the measured bbox extents."""

    def __init__(self, center_uv, ax, ay, row_heights, n_angles=180):
        self.center_uv = np.asarray(center_uv, dtype=float)
        self.ax, self.ay = float(ax), float(ay)
        self.row_heights = np.asarray(row_heights, dtype=float)
        self.n_angles = int(n_angles)

    def radius_at(self, row_idx, theta):
        th = np.asarray(theta, dtype=float)
        c, s = np.cos(th), np.sin(th)
        return 1.0 / np.sqrt((c / self.ax) ** 2 + (s / self.ay) ** 2 + 1e-30)

    def radius_at_height(self, height, theta):
        return self.radius_at(0, theta)

    def base_uv(self, height, thetas):
        th = np.atleast_1d(np.asarray(thetas, dtype=float))
        r = self.radius_at(0, th)
        return self.center_uv[None, :] + r[:, None] * np.c_[np.cos(th), np.sin(th)]

    def normal_at_height(self, height, thetas, eps=1.0e-4):
        th = np.atleast_1d(np.asarray(thetas, dtype=float))
        p_hi = self.base_uv(height, th + eps)
        p_lo = self.base_uv(height, th - eps)
        tang = p_hi - p_lo
        nrm = np.c_[tang[:, 1], -tang[:, 0]]
        ln = np.linalg.norm(nrm, axis=1); ln = np.where(ln < 1e-12, 1.0, ln)
        return nrm / ln[:, None]

    def offset_uv(self, height, thetas, offset):
        th = np.atleast_1d(np.asarray(thetas, dtype=float))
        return self.base_uv(height, th) + float(offset) * self.normal_at_height(height, th)

    def offset_uv_scalar(self, height, theta, offset):
        return self.offset_uv(height, [float(theta)], offset)[0]

    def points_uv(self, row_idx, offset, thetas):
        return self.offset_uv(float(self.row_heights[row_idx]), thetas, offset)

    def local_to_world(self, uv, height):
        raise NotImplementedError


# --------------------------------------------------------------------------- #
# band / ring construction
# --------------------------------------------------------------------------- #
def band_inner_surface_from_contour(name, contour, collection, material, *,
                                    width, gap, row_count=7, n_theta=160,
                                    open_gap_center=None, open_gap_mm=None,
                                    extra_radius=None):
    """Build the inner-surface strip C(s)+... on a limb contour.

    The returned mesh is an open quad sheet with normals pointing radially
    outward, ready for Blender Solidify (offset=+1, thickness=t).
    """
    row_h = np.linspace(-width / 2.0, width / 2.0, row_count)
    if open_gap_center is None:
        thetas = np.linspace(0.0, 2.0 * math.pi, n_theta, endpoint=False)
    else:
        r_mid = float(np.mean(contour.radius_at(len(contour.row_heights) // 2,
                                                 np.linspace(0, 2 * math.pi, 64, endpoint=False))))
        half_ang = (open_gap_mm / 2.0) / max(r_mid, 1e-4)
        thetas = np.linspace(open_gap_center + half_ang,
                             open_gap_center + 2.0 * math.pi - half_ang,
                             n_theta)
    m = len(thetas)
    # contour.origin0 is the band mid-plane; row_heights are signed offsets.
    verts = []
    for h in row_h:
        # Interpolate the contour at the actual band row height. Using the
        # nearest stored row silently reuses radii from up to half a row pitch
        # away whenever row_count does not match len(contour.row_heights).
        uv = contour.offset_uv(h, thetas, gap)
        verts.extend(contour.origin0[None, :] + h * contour.axis[None, :]
                     + uv[:, :1] * contour.e1[None, :] + uv[:, 1:2] * contour.e2[None, :])
    faces = []
    cols = m if open_gap_center is None else m - 1
    for r in range(row_count - 1):
        for j in range(cols):
            j2 = (j + 1) % m
            a = r * m + j
            b = r * m + j2
            c = (r + 1) * m + j2
            d = (r + 1) * m + j
            faces.append((a, b, c, d))
    obj = mesh_object(name, verts, faces, collection, material)
    # Orient normals outward from the limb axis.
    me = obj.data
    me.update()
    radial = []
    for p in me.polygons:
        c = p.center
        rel = np.asarray(c) - contour.origin0
        rel_ax = float(rel @ contour.axis)
        rad_vec = np.asarray(c) - (contour.origin0 + rel_ax * contour.axis)
        radial.append(float(np.dot(np.asarray(p.normal), rad_vec)))
    if np.mean(radial) < 0:
        flip_normals(obj)
    return obj, thetas


def build_leather_band(name, contour, collection, material, *, width=0.020,
                       thickness=0.0018, gap=0.0020, bevel=0.00038,
                       row_count=7, n_theta=160, open_gap_center=None,
                       open_gap_mm=None, solidify=True):
    obj, thetas = band_inner_surface_from_contour(
        name, contour, collection, material, width=width, gap=gap,
        row_count=row_count, n_theta=n_theta,
        open_gap_center=open_gap_center, open_gap_mm=open_gap_mm)
    if solidify:
        add_solidify(obj, thickness, offset=1.0, apply=True)
    if bevel and bevel > 0:
        add_bevel(obj, bevel, segments=3, angle_deg=42.0, apply=True)
    smooth_by_angle(obj, 38.0)
    obj["mk_width_m"] = width
    obj["mk_thickness_m"] = thickness
    obj["mk_gap_m"] = gap
    return obj, thetas


def add_topstitch_rows(name, contour, collection, material, *, gap, thickness,
                       width, theta_range=(0.0, 2.0 * math.pi), n_dashes=96,
                       stitch_len=0.0022, stitch_w=0.00055, stitch_h=0.00035,
                       rows_at=(-0.0062, 0.0062), base_lift=0.00022):
    """Small raised thread dashes on the band outer face (separate closed mesh)."""
    verts = []
    faces = []
    th0, th1 = float(theta_range[0]), float(theta_range[1])
    span = abs(th1 - th0)
    n_dash = max(1, int(round(n_dashes * span / (2.0 * math.pi))))
    margin = min(0.02, 0.05 * span)
    for row_h in rows_at:
        centers = np.linspace(th0 + margin, th1 - margin, n_dash)
        for th in centers:
            uv_c = contour.offset_uv_scalar(row_h, th, gap + thickness + base_lift + stitch_h * 0.5)
            n_uv = contour.normal_at_height(row_h, th)[0]
            c = contour.origin0 + row_h * contour.axis + uv_c[0] * contour.e1 + uv_c[1] * contour.e2
            nvec = n_uv[0] * contour.e1 + n_uv[1] * contour.e2
            tvec = -n_uv[1] * contour.e1 + n_uv[0] * contour.e2
            ax = contour.axis
            base = len(verts)
            for ds in (-0.5, 0.5):
                for dw in (-0.5, 0.5):
                    for dh in (-0.5, 0.5):
                        p = (c + ds * stitch_len * tvec + dw * stitch_w * ax
                             + dh * stitch_h * nvec)
                        verts.append(tuple(p))
            # box faces
            for f in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1),
                      (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)):
                faces.append(tuple(base + k for k in f))
    obj = mesh_object(name, verts, faces, collection, material)
    recalc_normals(obj)
    smooth_by_angle(obj, 40.0)
    return obj


def cylinder_between(name, center, axis, radius, length, collection,
                     material=None, n=28, smooth=True):
    """Closed cylinder centred at `center`, extending ±length/2 along `axis`."""
    c = np.asarray(center, dtype=float)
    ax = np.asarray(axis, dtype=float)
    ax /= np.linalg.norm(ax)
    ref = np.array([0.0, 0.0, 1.0]) if abs(ax[2]) < 0.8 else np.array([1.0, 0.0, 0.0])
    e1 = np.cross(ref, ax); e1 /= np.linalg.norm(e1)
    e2 = np.cross(ax, e1); e2 /= np.linalg.norm(e2)
    verts = []
    for z in (-0.5 * length, 0.5 * length):
        for k in range(n):
            a = 2.0 * math.pi * k / n
            p = c + z * ax + radius * (math.cos(a) * e1 + math.sin(a) * e2)
            verts.append(tuple(p))
    faces = []
    for k in range(n):
        k2 = (k + 1) % n
        faces.append((k, k2, n + k2, n + k))
    faces.append(tuple(range(n - 1, -1, -1)))
    faces.append(tuple(range(n, 2 * n)))
    obj = mesh_object(name, verts, faces, collection, material)
    recalc_normals(obj)
    if smooth:
        smooth_by_angle(obj, 45.0)
    return obj


def tapered_tube_x(name, x0, x1, y, z, radii, collection, material=None,
                   n=20, sample_fracs=None, smooth=True):
    """Closed tapered rod along local X, cross-sections in the YZ plane."""
    if sample_fracs is None:
        sample_fracs = np.linspace(0.0, 1.0, len(radii))
    sample_fracs = np.asarray(sample_fracs, dtype=float)
    radii = np.asarray(radii, dtype=float)
    assert len(sample_fracs) == len(radii)
    verts = []
    for f, r in zip(sample_fracs, radii):
        x = x0 + (x1 - x0) * float(f)
        for k in range(n):
            a = 2.0 * math.pi * k / n
            verts.append((x, y + r * math.cos(a), z + r * math.sin(a)))
    faces = []
    for i in range(len(radii) - 1):
        a, b = i * n, (i + 1) * n
        for k in range(n):
            k2 = (k + 1) % n
            faces.append((a + k, a + k2, b + k2, b + k))
    faces.append(tuple(range(n - 1, -1, -1)))
    c = (len(radii) - 1) * n
    faces.append(tuple(c + k for k in range(n)))
    obj = mesh_object(name, verts, faces, collection, material)
    recalc_normals(obj)
    if smooth:
        smooth_by_angle(obj, 50.0)
    return obj


# --------------------------------------------------------------------------- #
# validation / measurement
# --------------------------------------------------------------------------- #
def evaluated_geometry(obj):
    deps = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(deps)
    me = ev.to_mesh()
    try:
        me.calc_loop_triangles()
        mw = ev.matrix_world
        v = np.asarray([tuple(mw @ p.co) for p in me.vertices], dtype=float)
        t = np.asarray([tuple(f.vertices) for f in me.loop_triangles], dtype=int)
        return v, t
    finally:
        ev.to_mesh_clear()


def raw_geometry(obj):
    me = obj.data
    me.calc_loop_triangles()
    mw = obj.matrix_world
    v = np.asarray([tuple(mw @ p.co) for p in me.vertices], dtype=float)
    t = np.asarray([tuple(f.vertices) for f in me.loop_triangles], dtype=int)
    return v, t


def bvh_from(v, t):
    return BVHTree.FromPolygons([Vector(p) for p in v], np.asarray(t).tolist(), all_triangles=True)


def topology_metrics(obj):
    v, t = evaluated_geometry(obj)
    if len(t) == 0:
        return {"vertices": len(v), "triangles": 0}
    edges = {}
    parent = list(range(len(v)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for tri in t:
        union(int(tri[0]), int(tri[1]))
        union(int(tri[1]), int(tri[2]))
        for a, b in ((int(tri[0]), int(tri[1])), (int(tri[1]), int(tri[2])), (int(tri[2]), int(tri[0]))):
            key = (a, b) if a < b else (b, a)
            edges[key] = edges.get(key, 0) + 1
    comps = len({find(i) for i in range(len(v))})
    boundary = sum(1 for c in edges.values() if c == 1)
    nonmanifold = sum(1 for c in edges.values() if c > 2)
    V, E, F = len(v), len(edges), len(t)
    chi = V - E + F
    # signed volume requires consistent outward triangle winding
    a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
    vol = float(np.sum(np.einsum("ij,ij->i", a, np.cross(b, c))) / 6.0)
    genus_total = (2.0 * comps - chi) / 2.0 if boundary == 0 and nonmanifold == 0 else None
    return {
        "vertices": int(V),
        "edges": int(E),
        "triangles": int(F),
        "components": int(comps),
        "boundary_edges": int(boundary),
        "nonmanifold_edges": int(nonmanifold),
        "closed_manifold": bool(boundary == 0 and nonmanifold == 0),
        "euler_characteristic": int(chi),
        "genus_total": None if genus_total is None else float(genus_total),
        "signed_volume_m3": vol,
        "volume_cm3": vol * 1e6,
    }


def ray_triangle_hits(v, t, origin, direction, max_dist=1.0):
    o = np.asarray(origin, dtype=float)
    d = np.asarray(direction, dtype=float)
    d = d / np.linalg.norm(d)
    a = v[t[:, 0]]
    e1 = v[t[:, 1]] - a
    e2 = v[t[:, 2]] - a
    p = np.cross(d, e2)
    det = np.einsum("ij,ij->i", e1, p)
    ok = np.abs(det) > 1e-12
    inv = np.zeros_like(det)
    inv[ok] = 1.0 / det[ok]
    s = o - a
    u = np.einsum("ij,ij->i", s, p) * inv
    q = np.cross(s, e1)
    vv = (q @ d) * inv
    dist = np.einsum("ij,ij->i", e2, q) * inv
    hit = ok & (u >= -1e-9) & (vv >= -1e-9) & (u + vv <= 1.0 + 1e-9) & (dist > 1e-7) & (dist <= max_dist)
    return sorted(float(x) for x in dist[hit])


def ray_through_hole_count(obj, origin, direction, max_dist=0.5):
    v, t = evaluated_geometry(obj)
    return len(ray_triangle_hits(v, t, origin, direction, max_dist))


def surface_min_distance(obj_a, obj_b, *, raw_b=False):
    va, _ = evaluated_geometry(obj_a)
    vb, tb = raw_geometry(obj_b) if raw_b else evaluated_geometry(obj_b)
    tree = bvh_from(vb, tb)
    ds = []
    for p in va:
        loc, nrm, idx, dist = tree.find_nearest(Vector(p))
        if dist is not None:
            ds.append(float(dist))
    ds = np.asarray(ds)
    return {
        "min_mm": float(ds.min() * 1000.0) if len(ds) else None,
        "mean_mm": float(ds.mean() * 1000.0) if len(ds) else None,
        "p05_mm": float(np.percentile(ds, 5) * 1000.0) if len(ds) else None,
        "p95_mm": float(np.percentile(ds, 95) * 1000.0) if len(ds) else None,
        "max_mm": float(ds.max() * 1000.0) if len(ds) else None,
        "sampled_points": int(len(ds)),
    }


def exact_intersections(obj_a, obj_b, limit=20):
    va, ta = evaluated_geometry(obj_a)
    vb, tb = evaluated_geometry(obj_b)
    ba, bb = bvh_from(va, ta), bvh_from(vb, tb)
    pairs = ba.overlap(bb)
    hits = []
    for i, j in pairs:
        if triangles_intersect(va[ta[i]], vb[tb[j]]):
            hits.append((int(i), int(j)))
            if len(hits) >= limit:
                break
    return {"pairs_exact": len(hits), "pairs_bvh_overlap": len(pairs),
            "examples": hits[:5], "truncated": len(hits) >= limit}


def self_intersections(obj, limit=10):
    v, t = evaluated_geometry(obj)
    b = bvh_from(v, t)
    pairs = b.overlap(b)
    hits = []
    for i, j in pairs:
        if i >= j:
            continue
        ti, tj = t[i], t[j]
        if len(set(map(int, ti)) & set(map(int, tj))):
            continue
        if triangles_intersect(v[ti], v[tj]):
            hits.append((int(i), int(j)))
            if len(hits) >= limit:
                break
    return {"pairs_exact": len(hits), "truncated": len(hits) >= limit}


def bbox_world(obj):
    v, _ = evaluated_geometry(obj)
    if len(v) == 0:
        return {"min": [0, 0, 0], "max": [0, 0, 0], "size_mm": [0, 0, 0]}
    mn, mx = v.min(0), v.max(0)
    return {"min": [float(x) for x in mn], "max": [float(x) for x in mx],
            "size_mm": [float(x * 1000.0) for x in (mx - mn)]}


def object_metrics(obj, check_self=False):
    m = topology_metrics(obj)
    m["bbox_world"] = bbox_world(obj)
    if check_self:
        m["self_intersections"] = self_intersections(obj)
    return m


def sample_profile_perimeter(contour, row_idx, offset, n=720):
    th = np.linspace(0.0, 2.0 * math.pi, n, endpoint=False)
    uv = contour.points_uv(row_idx, offset, th)
    return perimeter(uv), uv


def ring_face_profile(contour, row_idx, offset, n=720):
    th = np.linspace(0.0, 2.0 * math.pi, n, endpoint=False)
    uv = contour.points_uv(row_idx, offset, th)
    pts = uv - contour.center_uv[None, :]
    return pts


# --------------------------------------------------------------------------- #
# rigid pose-follow checks (armature)
# --------------------------------------------------------------------------- #
def bind_rigid(obj, rig, weights):
    """Bind every vertex with a fixed normalised weight dict (rigid component)."""
    names = {b.name for b in rig.data.bones}
    w = {k: float(v) for k, v in weights.items() if v > 1e-8}
    assert w and set(w) <= names, (set(w) - names)
    total = sum(w.values())
    for i in range(len(obj.data.vertices)):
        for k, val in w.items():
            g = obj.vertex_groups.get(k) or obj.vertex_groups.new(name=k)
            g.add([i], val / total, "REPLACE")
    mod = obj.modifiers.new("MK_Armature", "ARMATURE")
    mod.object = rig
    mod.use_vertex_groups = True
    mod.use_deform_preserve_volume = False
    return mod


def transfer_weights(obj, source, rig, max_groups=4):
    """Interpolate skin weights from the nearest source triangle (rest pose)."""
    v, t = raw_world_triangles(source)
    tree = bvh_from(v, t)
    sw = [{source.vertex_groups[g.group].name: g.weight for g in vv.groups if g.weight > 1e-6}
          for vv in source.data.vertices]
    names = {b.name for b in rig.data.bones}
    for vert in obj.data.vertices:
        p = np.asarray(obj.matrix_world @ vert.co)
        loc, nrm, idx, dist = tree.find_nearest(Vector(p))
        if idx is None:
            raise ValueError("nearest triangle not found for weight transfer")
        ids = t[idx]
        a, b, c = v[ids]
        A = np.stack([b - a, c - a], axis=1)
        bc = np.linalg.lstsq(A, np.asarray(loc) - a, rcond=None)[0]
        bary = np.clip(np.array([1.0 - bc.sum(), *bc]), 0.0, 1.0)
        bary /= max(bary.sum(), 1e-12)
        merged = {}
        for ii, ww in zip(ids, bary):
            for k, val in sw[ii].items():
                merged[k] = merged.get(k, 0.0) + float(ww) * val
        merged = {k: val for k, val in merged.items() if k in names and val > 1e-5}
        ranked = sorted(merged, key=merged.get, reverse=True)[:max_groups]
        total = sum(merged[k] for k in ranked)
        for k in ranked:
            g = obj.vertex_groups.get(k) or obj.vertex_groups.new(name=k)
            g.add([vert.index], merged[k] / total, "REPLACE")
    mod = obj.modifiers.new("MK_Armature", "ARMATURE")
    mod.object = rig
    mod.use_vertex_groups = True
    mod.use_deform_preserve_volume = False
    return mod


def dominant_weights_at(source, point, rig, max_groups=4):
    v, t = raw_world_triangles(source)
    tree = bvh_from(v, t)
    sw = [{source.vertex_groups[g.group].name: g.weight for g in vv.groups if g.weight > 1e-6}
          for vv in source.data.vertices]
    loc, nrm, idx, dist = tree.find_nearest(Vector(point))
    ids = t[idx]
    a, b, c = v[ids]
    A = np.stack([b - a, c - a], axis=1)
    bc = np.linalg.lstsq(A, np.asarray(loc) - a, rcond=None)[0]
    bary = np.clip(np.array([1.0 - bc.sum(), *bc]), 0.0, 1.0)
    bary /= max(bary.sum(), 1e-12)
    merged = {}
    for ii, ww in zip(ids, bary):
        for k, val in sw[ii].items():
            merged[k] = merged.get(k, 0.0) + float(ww) * val
    ranked = sorted(merged, key=merged.get, reverse=True)[:max_groups]
    total = sum(merged[k] for k in ranked)
    return {k: merged[k] / total for k in ranked}
