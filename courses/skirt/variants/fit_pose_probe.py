"""Read-only evaluated skirt clearance experiment; synthetic proxy, not binding QA."""
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from engine.geometry_math import triangles_intersect

N = 32
EPS = 1e-6
# Fixed across original and adapted skirt; course coords: waist z=0, hem z<0.
HIP = ((.171, .1539, -.13), (.160, .144, .065))
LEG = ((.054, .054 * .078 / .069, -.28), (.069, .078, 0.0))
POSES = {"standing": (0, 0), "stride": (50, -14)}


def _frustum(profile, offset=(0., 0., 0.), x_deg=0):
    rings = [(rx * math.cos(i * math.tau / N), ry * math.sin(i * math.tau / N), z)
             for rx, ry, z in profile for i in range(N)]
    angle = math.radians(x_deg)
    c, s = math.cos(angle), math.sin(angle)
    v = np.array([(x+offset[0], c*y-s*z+offset[1], s*y+c*z+offset[2])
                  for x, y, z in rings])
    faces = []
    for i in range(N):
        j = (i+1) % N
        faces += [(i, j, N+j), (i, N+j, N+i)]
    faces += [(0, i+1, i) for i in range(1, N-1)]
    faces += [(N, N+i, N+i+1) for i in range(1, N-1)]
    # Construct support planes from the same triangulated hull measured by BVH.
    tri = v[faces]
    normals = np.cross(tri[:, 1]-tri[:, 0], tri[:, 2]-tri[:, 0])
    normals /= np.linalg.norm(normals, axis=1)[:, None]
    d = np.einsum("ij,ij->i", normals, tri[:, 0])
    if np.max(v @ normals.T - d) > EPS:
        raise ValueError("proxy hull is not consistently outward/convex")
    coords = [tuple(p) for p in v]
    tree = BVHTree.FromPolygons(coords, faces, all_triangles=True)
    return tree, [tuple(coords[i] for i in f) for f in faces], normals, d


def _surface(v, f):
    if not len(v) or not len(f):
        raise ValueError("empty skirt surface")
    p = [tuple(float(x) for x in q) for q in v]
    return (np.asarray(p), [tuple(p[i] for i in t) for t in f],
            BVHTree.FromPolygons(p, f, all_triangles=True))


def _measure(surf, hulls):
    v, ts, bvh = surf
    hits, inside, parts = set(), set(), {}
    for name, (other, ht, normals, d) in hulls.items():
        vi = set(np.flatnonzero(np.max(v @ normals.T - d, axis=1) < -EPS).tolist())
        # Independent triangle predicate verifies overlap witnesses.
        ti = {i for i, j in bvh.overlap(other) if triangles_intersect(ts[i], ht[j])}
        hits.update(ti)
        inside.update(vi)
        parts[name] = {"inside_vertices": len(vi), "intersecting_triangles": len(ti)}
    return {"penetrating": bool(hits or inside),
            "surface_contact_or_intersection": bool(hits),
            "inside_vertices": len(inside), "intersecting_triangles": len(hits),
            "inside_proxy_parts": parts, "evaluated_vertices": len(v)}


def _controls(hip):
    probes = {
        "separated": (((.30,0,0),(.31,0,0),(.30,.01,0)), (False, False)),
        "crossing_all_vertices_outside": (((-.4,-.3,0),(.4,-.3,0),(0,.4,0)), (True, False)),
        "fully_inside_without_surface_crossing": (((0,0,0),(.01,0,0),(0,.01,0)), (False, True)),
    }
    rows = {}
    for name, (v, expected) in probes.items():
        obs = _measure(_surface(v, [(0,1,2)]), {"hip": hip})
        if (obs["surface_contact_or_intersection"], bool(obs["inside_vertices"])) != expected:
            raise AssertionError(f"proxy detector control failed: {name}: {obs}")
        rows[name] = obs
    return rows


def _evaluated_surfaces():
    dg = bpy.context.evaluated_depsgraph_get()
    surfaces = {}
    for name in ("Skirt_Main", "Skirt_Waistband"):
        obj = bpy.context.scene.objects[name].evaluated_get(dg)
        mesh = obj.to_mesh()
        try:
            mesh.calc_loop_triangles()
            v = [obj.matrix_world @ p.co for p in mesh.vertices]
            f = [tuple(t.vertices) for t in mesh.loop_triangles]
            surfaces[name] = _surface(v, f)
        finally:
            obj.to_mesh_clear()
    return surfaces


def _pose(surfaces, hip, left, right):
    hulls = {"hip": hip,
             "left_thigh": _frustum(LEG, (-.083, 0, -.10), left),
             "right_thigh": _frustum(LEG, (.083, 0, -.10), right)}
    return {obj: _measure(surf, hulls) for obj, surf in surfaces.items()}


def measure_current_pose(left, right):
    """Check the current evaluated garment against the same posed proxy."""
    return _pose(_evaluated_surfaces(), _frustum(HIP), left, right)


def probe():
    """Does not add proxy objects, mutate skirt objects, save files, or call simulation."""
    hip = _frustum(HIP)
    controls = _controls(hip)
    surfaces = _evaluated_surfaces()
    rows = {name: _pose(surfaces, hip, left, right) for name, (left, right) in POSES.items()}
    return {"blender": bpy.app.version_string, "proxy": "fixed synthetic convex hip and two thighs",
            "contact_policy": "surface touch/crossing or strict inside vertex; no thickness depth claim",
            "limits": "static evaluated garment; no skin weights, cloth, or user character",
            "fixture": {"hip_profile_m": HIP, "leg_profile_m": LEG,
                        "hip_joint_x_m": [-.083, .083], "hip_joint_z_m": -.10,
                        "thigh_x_angle_deg": POSES},
            "controls": controls, "poses": rows}
