"""Skirt V85 adaptation experiment. Open a fresh baseline .blend for each mode."""
from math import isfinite
from pathlib import Path
import sys

import bpy
from mathutils import Matrix, Vector

# Blender may start with a working directory outside the checkout.
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from engine.geometry_structure import boundary_loops

X_FACTOR = 1.15
Y_FACTOR = 1.07
LENGTH_DELTA = 0.04
NEAR_EPS = 1e-6


def _points(obj):
    return [obj.matrix_world @ vertex.co for vertex in obj.data.vertices]


def _mean_z(points, loop):
    return sum(points[i].z for i in loop["vertex_list"]) / loop["vertices"]


def _rings(obj, points):
    mesh = obj.data
    loops = boundary_loops(len(points), [tuple(p.vertices) for p in mesh.polygons])
    if len(loops) != 2 or any(not ring["closed"] or ring["vertices"] != 32 for ring in loops):
        raise ValueError(f"{obj.name}: expected exactly two closed 32-edge control rings")
    lower, upper = sorted(loops, key=lambda loop: _mean_z(points, loop))
    if _mean_z(points, upper) - _mean_z(points, lower) <= NEAR_EPS:
        raise ValueError(f"{obj.name}: the two rings have ambiguous height")
    return lower, upper


def _pair_seam(body, top, band, base):
    # Freeze a geometry-and-connectivity bijection before editing coordinates.
    mapping = {}
    for i in top["vertex_list"]:
        coincident = [j for j in base["vertex_list"] if (body[i] - band[j]).length <= NEAR_EPS]
        if len(coincident) != 1:
            raise ValueError("Control interfaces are not uniquely coincident in the baseline")
        mapping[i] = coincident[0]
    if len(set(mapping.values())) != len(mapping):
        raise ValueError("Control interface pairing is not one-to-one")
    mapped = {tuple(sorted((mapping[i], mapping[j]))) for i, j in top["edge_list"]}
    if mapped != {tuple(sorted(edge)) for edge in base["edge_list"]}:
        raise ValueError("Paired interface vertices do not preserve ring connectivity")
    return mapping


def _span_xy(points, loop):
    ids = loop["vertex_list"]
    return [max(points[i][d] for i in ids) - min(points[i][d] for i in ids) for d in (0, 1)]


def _perimeter(points, loop):
    return sum((points[i] - points[j]).length for i, j in loop["edge_list"])


def _measure(body, band, hem, top, base, band_top, mapping):
    return {
        "waist_span_xy_m": _span_xy(body, top),
        "waist_perimeter_m": _perimeter(body, top),
        "band_base_span_xy_m": _span_xy(band, base),
        "band_base_perimeter_m": _perimeter(band, base),
        "waist_height_m": _mean_z(band, band_top) - _mean_z(band, base),
        "body_length_m": _mean_z(body, top) - _mean_z(body, hem),
        "seam_max_gap_m": max((body[i] - band[j]).length for i, j in mapping.items()),
        "hem_span_xy_m": _span_xy(body, hem),
        "hem_relief_m": max(body[i].z for i in hem["vertex_list"]) -
                        min(body[i].z for i in hem["vertex_list"]),
    }


def _smooth(value):
    v = max(0.0, min(1.0, value))
    return v * v * (3.0 - 2.0 * v)


def _fit_points(points, center, length, is_band=False):
    result = []
    for p in points:
        depth = (center.z - p.z) / length
        # Keep the hem width and its existing small Z variation.
        swell = 1.0 if is_band else 1.0 - _smooth(depth / 0.6)
        extend = 0.0 if is_band else _smooth((depth - 0.2) / 0.6)
        result.append(Vector((
            p.x + (p.x - center.x) * (X_FACTOR - 1.0) * swell,
            p.y + (p.y - center.y) * (Y_FACTOR - 1.0) * swell,
            p.z - LENGTH_DELTA * extend,
        )))
    return result


def _write_world_points(obj, points):
    inverse = obj.matrix_world.inverted()
    for v, p in zip(obj.data.vertices, points):
        v.co = inverse @ p
    obj.data.update()


def apply_fit(mode):
    """Edit the open Blender scene in memory; return paired control-cage measurements."""
    if mode not in {"fit", "leak", "scale"}:
        raise ValueError(f"Unsupported skirt experiment mode: {mode!r}")
    main = bpy.context.scene.objects.get("Skirt_Main")
    waistband = bpy.context.scene.objects.get("Skirt_Waistband")
    objects = main, waistband
    if any(obj is None or obj.type != "MESH" or obj.mode != "OBJECT" for obj in objects):
        raise ValueError("Open a fresh exported skirt .blend in Object Mode")
    if any(obj.data.users != 1 or obj.data.shape_keys for obj in objects):
        raise ValueError("Experiment requires independent controls without shape keys")

    body, band = map(_points, objects)
    if not all(isfinite(x) for p in body + band for x in p):
        raise ValueError("Control coordinates must be finite")
    hem, top = _rings(main, body)
    base, band_top = _rings(waistband, band)
    mapping = _pair_seam(body, top, band, base)
    before = _measure(body, band, hem, top, base, band_top, mapping)
    center = sum((body[i] for i in top["vertex_list"]), Vector((0, 0, 0))) / top["vertices"]
    length = before["body_length_m"]
    matrix_before = [tuple(tuple(row) for row in obj.matrix_world) for obj in objects]
    if mode == "scale":
        # Real object-scale negative control, targeting the same body-cage size.
        z_factor = 1.0 + LENGTH_DELTA / length
        scale = Matrix.Diagonal((X_FACTOR, Y_FACTOR, z_factor, 1.0))
        transform = Matrix.Translation(center) @ scale @ Matrix.Translation(-center)
        for obj in objects:
            obj.matrix_world = transform @ obj.matrix_world
    else:
        body_fit = _fit_points(body, center, length)
        if mode == "fit":
            band_fit = _fit_points(band, center, length, is_band=True)
            for i, j in mapping.items():
                # Give separate cages exactly the same world-space seam target.
                band_fit[j] = body_fit[i]
            _write_world_points(waistband, band_fit)
        _write_world_points(main, body_fit)
    bpy.context.view_layer.update()
    after = _measure(_points(main), _points(waistband), hem, top, base, band_top, mapping)
    return {
        "mode": mode,
        "target": {"x_factor": X_FACTOR, "y_factor": Y_FACTOR, "length_delta_m": LENGTH_DELTA},
        "matched_vertices": len(mapping),
        "matched_edges": top["edges"],
        "before": before,
        "after": after,
        "object_transforms_unchanged": matrix_before == [
            tuple(tuple(row) for row in obj.matrix_world) for obj in objects
        ],
    }
