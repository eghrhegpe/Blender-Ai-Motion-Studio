"""Cross-object assembly contracts measured on evaluated world-space meshes.

Relations only assert minimum *surface* distance between two explicitly named
objects:

* ``contact``   -- distance <= tol
* ``gap``       -- min <= distance <= max
* ``clearance`` -- distance >= min (min must be positive)

These are surface measurements, not volume-overlap, load-bearing or motion
clearance proofs: one closed solid fully nested inside another can have a
positive surface distance.  No witness point is returned because a coplanar
overlap witness may not lie in the actual contact region.  ``TriangleBVH`` is
queried without an ``upper_bound`` because its strict ``<`` pruning cannot
certify the equality boundary of a tolerance.
"""
import math

from geometry_math import TriangleBVH

RELATION_TYPES = ("contact", "gap", "clearance")
_EPS = 1e-12


def validate_number(value):
    """True for finite int/float values (bool is not a numeric contract value)."""
    return (not isinstance(value, bool) and isinstance(value, (int, float))
            and math.isfinite(value))


def _fail(message):
    raise ValueError(message)


def validate_relations(relations):
    """Validate a chapter's non-empty ``relations`` list without measuring."""
    if not isinstance(relations, list) or not relations:
        _fail("relations must be a non-empty list")
    for index, relation in enumerate(relations, 1):
        if not isinstance(relation, dict):
            _fail(f"relation #{index} must be an object")
        kind = relation.get("type")
        if kind not in RELATION_TYPES:
            _fail(f"relation #{index} type must be contact, gap or clearance")
        allowed = {"objects", "type"}
        if kind == "contact":
            allowed.add("tol")
        elif kind == "gap":
            allowed.update(("min", "max"))
        else:
            allowed.add("min")
        unknown = set(relation) - allowed
        if unknown:
            _fail(f"relation #{index} has invalid fields: {', '.join(sorted(unknown))}")
        objects = relation.get("objects")
        if (not isinstance(objects, list) or len(objects) != 2 or
                any(not isinstance(name, str) or not name for name in objects)):
            _fail(f"relation #{index} objects must list exactly two non-empty object names")
        if objects[0] == objects[1]:
            _fail(f"relation #{index} objects must be two different objects")
        if kind == "contact":
            tol = relation.get("tol")
            if not validate_number(tol) or tol <= 0:
                _fail(f"relation #{index} contact.tol must be a positive finite number")
        elif kind == "gap":
            low, high = relation.get("min"), relation.get("max")
            if not validate_number(low) or low < 0:
                _fail(f"relation #{index} gap.min must be a non-negative finite number")
            if not validate_number(high) or high <= low:
                _fail(f"relation #{index} gap.max must be finite and greater than gap.min")
        else:
            low = relation.get("min")
            if not validate_number(low) or low <= 0:
                _fail(f"relation #{index} clearance.min must be a positive finite number")


def _prepared_mesh(name, meshes, prefix):
    if name not in meshes:
        _fail(f"{prefix}: missing object {name}")
    entry = meshes[name]
    if not isinstance(entry, (tuple, list)) or len(entry) != 2:
        _fail(f"{prefix}: object {name} mesh must be (vertices, triangles)")
    raw_verts, raw_tris = entry
    if len(raw_verts) == 0 or len(raw_tris) == 0:
        _fail(f"{prefix}: object {name} has an empty evaluated mesh")
    verts = []
    for point in raw_verts:
        if len(point) != 3 or any(not validate_number(c) for c in point):
            _fail(f"{prefix}: object {name} has non-finite vertex coordinates")
        verts.append((float(point[0]), float(point[1]), float(point[2])))
    triangles = []
    for triangle in raw_tris:
        if len(triangle) < 3:
            _fail(f"{prefix}: object {name} has an invalid triangle")
        i, j, k = (int(triangle[0]), int(triangle[1]), int(triangle[2]))
        if min(i, j, k) < 0 or max(i, j, k) >= len(verts):
            _fail(f"{prefix}: object {name} has an out-of-range triangle index")
        triangles.append((verts[i], verts[j], verts[k]))
    return triangles


def _expected(relation):
    if relation["type"] == "contact":
        return {"tol": relation["tol"]}
    if relation["type"] == "gap":
        return {"min": relation["min"], "max": relation["max"]}
    return {"min": relation["min"]}


def _relation_ok(kind, distance, expected):
    if kind == "contact":
        return distance <= expected["tol"] + _EPS
    if kind == "gap":
        return expected["min"] - _EPS <= distance <= expected["max"] + _EPS
    return distance >= expected["min"] - _EPS


def _relation_message(prefix, relation, distance):
    a, b = relation["objects"]
    kind = relation["type"]
    mm = distance * 1000.0
    if kind == "contact":
        limit = relation["tol"]
        return (f"{prefix}: relation {a} <-> {b} contact: surface distance "
                f"{distance:.6f} m ({mm:.2f} mm) > tol {limit:.6f} m ({limit * 1000:.2f} mm)")
    if kind == "gap":
        low, high = relation["min"], relation["max"]
        return (f"{prefix}: relation {a} <-> {b} gap: surface distance "
                f"{distance:.6f} m ({mm:.2f} mm) not in [{low:.6f}, {high:.6f}] m "
                f"[{low * 1000:.2f}, {high * 1000:.2f}] mm")
    low = relation["min"]
    return (f"{prefix}: relation {a} <-> {b} clearance: surface distance "
            f"{distance:.6f} m ({mm:.2f} mm) < min {low:.6f} m ({low * 1000:.2f} mm)")


def measure_relations(relations, meshes, chapter=None):
    """Measure all declared relations against world-space evaluated mesh tuples.

    ``meshes`` maps object names to ``(vertices, triangle_indices)`` where each
    triangle index tuple's first three entries index into vertices.  Every
    referenced object gets one BVH, shared across relations in this call; no
    undeclared object pair is queried.
    """
    prefix = f"Chapter {chapter} relations" if chapter is not None else "relations"
    try:
        validate_relations(relations)
    except ValueError as exc:
        _fail(f"{prefix}: {exc}")
    bvhs, pairs = {}, {}
    rows = []
    for relation in relations:
        a, b = relation["objects"]
        prepared = []
        for name in (a, b):
            if name not in bvhs:
                bvhs[name] = TriangleBVH(_prepared_mesh(name, meshes, prefix))
            prepared.append(bvhs[name])
        pair_key = (a, b) if a < b else (b, a)
        if pair_key not in pairs:
            left, right = (prepared[0], prepared[1]) if pair_key == (a, b) else (prepared[1], prepared[0])
            # Explicit unbounded exact query: upper-bound pruning uses strict <
            # and cannot certify a distance equal to the declared tolerance.
            result = left.query(right)
            if result is None:
                _fail(f"{prefix}: no triangle pair measured for {a} <-> {b}")
            pairs[pair_key] = result
        result = pairs[pair_key]
        distance = float(result["distance"])
        if not math.isfinite(distance):
            _fail(f"{prefix}: non-finite distance for {a} <-> {b}")
        expected = _expected(relation)
        ok = _relation_ok(relation["type"], distance, expected)
        message = "" if ok else _relation_message(prefix, relation, distance)
        rows.append({
            "chapter": chapter,
            "objects": [a, b],
            "type": relation["type"],
            "distance": distance,
            "expected": expected,
            "ok": ok,
            "metric": "surface_distance",
            "message": message,
            "candidates": int(result.get("candidates", 0)),
            "raw_tri_pairs": int(result.get("raw_tri_pairs", 0)),
            "triangles": [int(result.get("triangles_a", 0)), int(result.get("triangles_b", 0))],
            "bvh_nodes": [int(result.get("nodes_a", 0)), int(result.get("nodes_b", 0))],
        })
    return rows


def check_relations(chapter, relations, meshes):
    """Measure relations and raise on the first violated surface-distance contract."""
    rows = measure_relations(relations, meshes, chapter=chapter)
    for row in rows:
        if not row["ok"]:
            raise ValueError(row["message"])
    return rows