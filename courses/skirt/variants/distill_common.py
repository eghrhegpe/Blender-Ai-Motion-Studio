"""Frozen skirt-cage identity and XY reflection; not a general symmetry guess."""
import numpy as np
from fit_geometry import _points, _rings


def mirror_indices(obj):
    points = _points(obj)
    base = np.asarray(points, dtype=float)
    if base.shape != (288, 3) or not np.isfinite(base).all():
        raise ValueError("expected finite fitted 288-point skirt cage")
    _, top = _rings(obj, points)
    edges = {tuple(sorted(e.vertices)) for e in obj.data.edges}
    graph = [set() for _ in base]
    for a, b in edges:
        graph[a].add(b)
        graph[b].add(a)
    index = np.full(len(base), -1, dtype=int)
    frontier, visited = set(top["vertex_list"]), set()
    row_count = 0
    mirrored = base[:, :2] * [-1., 1.]
    while frontier:
        row = np.asarray(sorted(frontier), dtype=int)
        if len(row) != 32:
            raise ValueError("expected nine 32-vertex skirt rows from waist")
        separation = np.linalg.norm(mirrored[row, None] - base[None, row, :2], axis=2)
        index[row] = row[np.argmin(separation, axis=1)]
        visited.update(frontier)
        frontier = set().union(*(graph[a] for a in frontier)) - visited
        row_count += 1
    if row_count != 9 or len(visited) != len(base) or len(set(index.tolist())) != len(base):
        raise ValueError("X-reflection must cover every cage point once")
    if not np.array_equal(index[index], np.arange(len(base))):
        raise ValueError("X-reflection is not reciprocal")
    reflected_edges = {tuple(sorted((int(index[a]), int(index[b])))) for a,b in edges}
    if reflected_edges != edges:
        raise ValueError("X-reflection does not preserve cage edges")
    error = float(np.linalg.norm(mirrored - base[index, :2], axis=1).max())
    if error > 2e-6:
        raise ValueError(f"X-reflection XY error {error:.8g} m")
    return index


def validated_teacher(teacher, obj):
    """Reject a trajectory from another fitted cage before training any key."""
    base = np.asarray(_points(obj), dtype=float)
    recorded = np.asarray(teacher["baseline"], dtype=float)
    if base.shape != (288, 3) or recorded.shape != base.shape:
        raise ValueError("unexpected teacher cage shape")
    if not np.isfinite(recorded).all() or np.max(np.abs(base-recorded)) > 2e-6:
        raise ValueError("teacher baseline does not match the open fitted cage")
    for name in ("moving", "standing"):
        rows = np.asarray(teacher[name])
        if rows.shape != (68, 288, 3) or not np.isfinite(rows).all():
            raise ValueError("invalid teacher trajectory")
    return base
