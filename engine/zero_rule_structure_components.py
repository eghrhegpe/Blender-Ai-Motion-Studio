"""Region -> structural-component aggregation for zero-rule research.

Keeps geometry regions intact and records member IDs, merge rule, and per-region
triangle witnesses.  Standalone shadow research; never imported by L2.
"""
from collections import Counter

import numpy as np

GAP_TOL_STEPS = 2.5           # collinear region gap for component merge
COLUMN_CONTINUATION_MIN = 0.70
SHELL_ROLES = {"body", "mounted_mass", "mounted_column"}
COLUMN_ROLES = {"support_column", "column"}
BEAM_ROLES = {"connector_brace", "reinforcement"}
NON_AGGREGATABLE = {"auxiliary_attachment", "auxiliary_plate", "secondary_plate"}


def _continuation_ok(a, b, step):
    ca = np.array(a["centroid"], float)
    cb = np.array(b["centroid"], float)
    delta = cb - ca
    dist = float(np.linalg.norm(delta))
    if dist <= 1e-9:
        return True
    if a["role"] in COLUMN_ROLES and b["role"] in COLUMN_ROLES:
        return abs(delta[2]) / dist >= COLUMN_CONTINUATION_MIN
    if a["role"] in BEAM_ROLES and b["role"] in BEAM_ROLES:
        dom = int(np.argmax(np.abs(delta)))
        if abs(delta[dom]) / dist >= 0.80:
            # gap between bounding extents along dominant axis
            ea = float(a["size"][dom]); eb = float(b["size"][dom])
            gap = dist - 0.5 * (ea + eb)
            if gap <= GAP_TOL_STEPS * step:
                others = [k for k in range(3) if k != dom]
                if all(abs(delta[k]) <= max(1.5 * step, 0.35 * max(float(a["size"][k]),
                                                                   float(b["size"][k])))
                       for k in others):
                    return True
        return bool(a["id"] in b.get("neighbors", []) or b["id"] in a.get("neighbors", []))
    return False


def aggregate_components(result):
    """Aggregate geometry regions into structural components, preserving witnesses."""
    regions = result.get("regions") or []
    by_id = {r["id"]: r for r in regions}
    if not regions:
        return {"components": [], "component_relations": [],
                "region_count": 0, "component_count": 0,
                "merged_region_count": 0, "preserved_region_ids": [],
                "witnesses_preserved": True}
    step = float((result.get("grid") or {}).get("step") or 0.0) or 1e-6
    parent = {r["id"]: r["id"] for r in regions}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    adj = []
    for r in regions:
        for n in r.get("neighbors", []):
            if n in by_id and r["id"] < n:
                adj.append((r, by_id[n]))

    # Rule 1a: adjacent collinear column segments.
    for a, b in adj:
        if a["role"] == b["role"] and a["role"] in COLUMN_ROLES:
            if _continuation_ok(a, b, step):
                union(a["id"], b["id"])
    # Rule 1b: collinear beam/reinforcement segments, including small sampling gaps.
    for i, a in enumerate(regions):
        if a["role"] not in BEAM_ROLES:
            continue
        for b in regions[i + 1:]:
            if b["role"] != a["role"]:
                continue
            if _continuation_ok(a, b, step):
                union(a["id"], b["id"])

    # Rule 2: shell assembly = connected shell-role regions; unresolved curved rim
    # regions may attach to a shell component, but never to decoration or columns.
    for a, b in adj:
        if a["role"] in SHELL_ROLES and b["role"] in SHELL_ROLES:
            union(a["id"], b["id"])
    shell_connected = {rid for rid, r in by_id.items()
                       if r["role"] in SHELL_ROLES}
    changed = True
    while changed:
        changed = False
        for r in regions:
            if r["role"] != "unresolved" or r["id"] in shell_connected:
                continue
            targets = [n for n in r.get("neighbors", [])
                       if n in shell_connected and by_id[n]["role"] in SHELL_ROLES | {"unresolved"}]
            if targets:
                shell_connected.add(r["id"])
                for n in targets:
                    union(r["id"], n)
                changed = True

    groups = {}
    for r in regions:
        groups.setdefault(find(r["id"]), []).append(r)
    comps = []
    comp_of_region = {}
    witnesses_in = result.get("witnesses") or {}
    for cid, members in enumerate(sorted(groups.values(),
                                         key=lambda g: (min(x["id"] for x in g),))):
        ids = sorted(x["id"] for x in members)
        for rid in ids:
            comp_of_region[rid] = cid
        roles = Counter(x["role"] for x in members)
        if len(members) == 1:
            kind = members[0]["role"]
            role_status = "uniform"
            rule = "single_region"
        elif set(roles) == {"unresolved"}:
            kind = "unresolved_group"
            role_status = "unresolved"
            rule = "adjacent_same_role"
        elif set(roles) <= SHELL_ROLES:
            kind = "shell_assembly"
            role_status = "uniform" if len(roles) == 1 else "mixed_roles"
            rule = "adjacent_shell_roles"
        elif set(roles) <= SHELL_ROLES | {"unresolved"}:
            kind = "curved_shell_assembly"
            role_status = "partially_unresolved"
            rule = "adjacent_shell_with_unresolved_rim"
        elif len(roles) == 1 and next(iter(roles)) in COLUMN_ROLES:
            kind = next(iter(roles))
            role_status = "uniform"
            rule = "collinear_adjacent_column_segments"
        elif len(roles) == 1 and next(iter(roles)) in BEAM_ROLES:
            kind = next(iter(roles))
            role_status = "uniform"
            rule = "collinear_beam_segments_with_gap_tolerance"
        else:
            kind = "mixed_" + "_".join(sorted(roles))
            role_status = "mixed_roles"
            rule = "specified_continuation"
        w_by_region = {}
        total_w = 0
        for rid in ids:
            ws = witnesses_in.get(str(rid), [])
            w_by_region[str(rid)] = ws
            total_w += len(ws)
        comps.append({
            "id": cid,
            "component_kind": kind,
            "role_status": role_status,
            "role_counts": dict(sorted(roles.items())),
            "member_region_ids": ids,
            "region_count": len(ids),
            "merged_from_regions": len(ids) > 1,
            "merge_rule": rule,
            "witnesses_by_region": w_by_region,
            "triangle_witness_count": total_w,
            "region_witness_coverage_complete": all(
                len(w_by_region[str(rid)]) > 0 for rid in ids),
        })
    rels = {}
    for q in result.get("relations") or []:
        ca, cb = comp_of_region.get(q["a"]), comp_of_region.get(q["b"])
        if ca is None or cb is None or ca == cb:
            continue
        key = (min(ca, cb), max(ca, cb), q["relation"])
        item = rels.setdefault(key, {"a": key[0], "b": key[1], "relation": key[2],
                                     "supporting_region_pairs": 0})
        item["supporting_region_pairs"] += 1
    comp_rels = sorted(rels.values(), key=lambda x: (x["a"], x["b"], x["relation"]))
    return {
        "components": comps,
        "component_relations": comp_rels,
        "region_count": len(regions),
        "component_count": len(comps),
        "merged_region_count": sum(len(c["member_region_ids"]) - 1 for c in comps),
        "preserved_region_ids": sorted(by_id),
        "witnesses_preserved": all(
            len(c["witnesses_by_region"][str(rid)]) == len(witnesses_in.get(str(rid), []))
            for c in comps for rid in c["member_region_ids"]),
    }
