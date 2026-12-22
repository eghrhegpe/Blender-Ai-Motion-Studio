"""Phase-independent region-partition anatomy (shadow research only).

Round-20 prototype: compare two voxel-phase runs by exact cell-volume overlap,
not by centroid proximity.  Classifies region correspondences into stable 1:1,
split, merge, complex and vanished/added components so partition mutation can
be separated from role classification changes.  Never imported by production
L2/shadow code.
"""
import math
from collections import defaultdict

SHAPE_SLAB = "slab"
SHAPE_COLUMN = "column"
SHAPE_LOW_FILL = "low_fill"
SHAPE_BOX = "box"


def shape_class(region, slab_aspect_max=0.30, column_aspect_min=2.2,
                nonbox_fill_max=0.90):
    """Shape family implied by region geometry, independent of context role."""
    size = region.get("size") or [0.0, 0.0, 0.0]
    max_h = max(float(size[0]), float(size[1]))
    aspect = float(size[2]) / max_h if max_h > 1e-12 else 0.0
    fill = float(region.get("bbox_fill_ratio") or 0.0)
    if aspect <= slab_aspect_max and fill >= 0.5:
        return SHAPE_SLAB
    if aspect >= column_aspect_min:
        return SHAPE_COLUMN
    if fill < nonbox_fill_max:
        return SHAPE_LOW_FILL
    return SHAPE_BOX


def _axis_overlap(a0, a1, b0, b1):
    return max(0.0, min(a1, b1) - max(a0, b0))


def region_overlap_matrix(cells_a, lo_a, step_a, cells_b, lo_b, step_b):
    """Exact cell-volume overlap matrix between two voxel region partitions."""
    cells_b_map = {}
    for j, cells in enumerate(cells_b):
        for c in cells:
            cells_b_map[tuple(c)] = j
    n_a, n_b = len(cells_a), len(cells_b)
    matrix = [[0.0] * n_b for _ in range(n_a)]
    if not cells_b_map:
        return matrix
    eps = 1e-12
    for i, cells in enumerate(cells_a):
        row = matrix[i]
        for c in cells:
            a_lo = [float(lo_a[k]) + c[k] * step_a for k in range(3)]
            a_hi = [x + step_a for x in a_lo]
            ranges = []
            for k in range(3):
                b_lo = float(lo_b[k])
                i0 = int(math.floor((a_lo[k] - b_lo) / step_b))
                i1 = int(math.floor((a_hi[k] - b_lo - eps) / step_b))
                ranges.append(range(i0, i1 + 1))
            for bx in ranges[0]:
                for by in ranges[1]:
                    for bz in ranges[2]:
                        j = cells_b_map.get((bx, by, bz))
                        if j is None:
                            continue
                        b_lo = [float(lo_b[k]) + (bx, by, bz)[k] * step_b
                                for k in range(3)]
                        b_hi = [x + step_b for x in b_lo]
                        ov = 1.0
                        for k in range(3):
                            ov *= _axis_overlap(a_lo[k], a_hi[k], b_lo[k], b_hi[k])
                            if ov <= eps:
                                break
                        if ov > eps:
                            row[j] += ov
    return matrix


def partition_anatomy(result_a, result_b, min_overlap_frac=0.10):
    """Compare two phase results via exact cell overlap.

    Result dicts must have been produced with ``return_cell_sets=True``.
    Returns counts plus volume/region stability and stable-1:1 role flips.
    """
    if "region_cells" not in result_a or "region_cells" not in result_b:
        raise ValueError("partition_anatomy requires return_cell_sets=True results")
    grid_a = result_a["region_grid"]
    grid_b = result_b["region_grid"]
    ra, rb = result_a.get("regions", []), result_b.get("regions", [])
    cells_a = [result_a["region_cells"].get(str(r["id"]), []) for r in ra]
    cells_b = [result_b["region_cells"].get(str(r["id"]), []) for r in rb]
    overlap = region_overlap_matrix(
        cells_a, grid_a["lo"], float(grid_a["step"]),
        cells_b, grid_b["lo"], float(grid_b["step"]))
    vol_a = [len(c) * float(grid_a["step"]) ** 3 for c in cells_a]
    vol_b = [len(c) * float(grid_b["step"]) ** 3 for c in cells_b]

    edges = defaultdict(set)
    overlap_pairs = {}
    for i in range(len(ra)):
        for j in range(len(rb)):
            ov = overlap[i][j]
            min_vol = min(vol_a[i], vol_b[j])
            if min_vol <= 0:
                continue
            if ov >= min_overlap_frac * min_vol - 1e-12:
                edges[("a", i)].add(("b", j))
                edges[("b", j)].add(("a", i))
                overlap_pairs[(i, j)] = ov

    visited = set()
    counts = {"stable_1to1": 0, "split": 0, "merge": 0,
              "complex": 0, "a_only": 0, "b_only": 0}
    region_membership = {k: 0 for k in counts}
    stable_pairs = []
    for i in range(len(ra)):
        node = ("a", i)
        if node in visited:
            continue
        stack = [node]
        comp_a, comp_b = set(), set()
        while stack:
            cur = stack.pop()
            if cur in visited:
                continue
            visited.add(cur)
            if cur[0] == "a":
                comp_a.add(cur[1])
            else:
                comp_b.add(cur[1])
            for nxt in edges.get(cur, ()):
                if nxt not in visited:
                    stack.append(nxt)
        la, lb = len(comp_a), len(comp_b)
        if la == 1 and lb == 1:
            i0, j0 = next(iter(comp_a)), next(iter(comp_b))
            key = (i0, j0)
            if key not in overlap_pairs:
                counts["a_only"] += 1
                counts["b_only"] += 1
                region_membership["a_only"] += 1
                region_membership["b_only"] += 1
                continue
            counts["stable_1to1"] += 1
            region_membership["stable_1to1"] += 2
            a, b = ra[i0], rb[j0]
            ov = overlap_pairs[key]
            union_vol = vol_a[i0] + vol_b[j0] - ov
            sa, sb = shape_class(a), shape_class(b)
            role_equal = a["role"] == b["role"]
            stable_pairs.append({
                "a_id": a["id"], "b_id": b["id"],
                "iou": round(ov / union_vol, 4) if union_vol > 0 else 0.0,
                "overlap_min_fraction": round(
                    ov / max(min(vol_a[i0], vol_b[j0]), 1e-12), 4),
                "role_a": a["role"], "role_b": b["role"],
                "role_equal": role_equal,
                "shape_a": sa, "shape_b": sb,
                "shape_equal": sa == sb,
                "context_only_role_change": (not role_equal) and sa == sb,
                "shape_family_role_change": (not role_equal) and sa != sb,
            })
        elif la == 1 and lb > 1:
            counts["split"] += 1
            region_membership["split"] += la + lb
        elif la > 1 and lb == 1:
            counts["merge"] += 1
            region_membership["merge"] += la + lb
        elif la > 1 and lb > 1:
            counts["complex"] += 1
            region_membership["complex"] += la + lb
        elif la == 1 and lb == 0:
            counts["a_only"] += 1
            region_membership["a_only"] += 1
        elif la == 0 and lb == 1:
            counts["b_only"] += 1
            region_membership["b_only"] += 1
    for j in range(len(rb)):
        node = ("b", j)
        if node not in visited:
            visited.add(node)
            counts["b_only"] += 1
            region_membership["b_only"] += 1

    total_regions = len(ra) + len(rb)
    total_volume = sum(vol_a) + sum(vol_b)
    vol_by_a_id = {r["id"]: vol_a[i] for i, r in enumerate(ra)}
    vol_by_b_id = {r["id"]: vol_b[j] for j, r in enumerate(rb)}
    stable_volume = 0.0
    for p in stable_pairs:
        stable_volume += vol_by_a_id[p["a_id"]] + vol_by_b_id[p["b_id"]]
    role_changed = [p for p in stable_pairs if not p["role_equal"]]
    return {
        "counts": counts,
        "region_membership": region_membership,
        "regions_a": len(ra), "regions_b": len(rb),
        "region_stability": (round(2.0 * counts["stable_1to1"]
                                   / max(total_regions, 1), 4)),
        "volume_stability": (round(stable_volume / total_volume, 4)
                             if total_volume > 0 else None),
        "stable_pairs": stable_pairs,
        "role_changed_stable": len(role_changed),
        "context_only_stable_changes": sum(
            1 for p in stable_pairs if p["context_only_role_change"]),
        "shape_family_stable_changes": sum(
            1 for p in stable_pairs if p["shape_family_role_change"]),
        "role_equal_stable": sum(1 for p in stable_pairs if p["role_equal"]),
    }