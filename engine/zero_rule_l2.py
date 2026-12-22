"""Shadow-mode L2 part-relationship proposals (Blender-free, name-free).

Relations are derived from height along ``up``, bounding boxes and, when part
triangles are supplied, cached BVHs with exact triangle-to-triangle surface
distance and deterministic solid-relation classification.  No course id,
object name or lesson contract is consulted; all outputs are advisory.
"""
import math

from engine import geometry_math as gm
from engine import zero_rule_l1 as zl1
from engine import zero_rule_solid as zsolid

GROUND_FRAC = 0.02
CONTACT_FRAC = 0.01
NEAR_GAP_FACTOR = 5.0


def _suggestion(code, ok, confidence, uncertainty, evidence, parts="", status=None):
    if status is None:
        status = "pass" if ok else "fail"
    return {
        "code": code, "mode": "shadow", "blocking": False,
        "ok": bool(ok), "status": status,
        "confidence": round(float(confidence), 2),
        "uncertainty": list(uncertainty), "evidence": evidence,
        "parts": parts,
    }


def _fallback_box_gap(a, b):
    total = 0.0
    for k in range(3):
        d = max(0.0, a["lo"][k] - b["hi"][k], b["lo"][k] - a["hi"][k])
        total += d * d
    return math.sqrt(total)


def _union_find_groups(nodes, edges):
    parent = {n: n for n in nodes}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in edges:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra
    groups = {}
    for n in nodes:
        groups.setdefault(find(n), []).append(n)
    return [sorted(g, key=lambda s: int(s.split("_")[1]) if s.startswith("part_") else s)
            for g in groups.values()]


def analyze_l2(metrics, parts=None, bvh_cache=None):
    suggestions = []
    bearing, _bearing_clusters, _cluster_tol = zl1.select_bearing(
        metrics, parts=parts, bvh_cache=bvh_cache)
    good = [m for m in metrics if m.get("finite") and m.get("height_lo") is not None]
    if not good:
        empty = {"parts": 0}
        return {"suggestions": [
            _suggestion("support_structure", False, 0.1, ["no valid parts"], empty),
            _suggestion("part_connection", False, 0.1, ["no valid parts"], empty),
            _suggestion("grounding", False, 0.1, ["no valid parts"], empty),
        ], "support_parts": [], "bearing_label": None, "stats": {}}
    # Primary assembly scope: when a horizontal bearing exists, unrelated
    # auxiliary meshes far outside 2x the bearing's own extent must not become
    # the only grounded support or redefine scene ground.  Distant parts are
    # reported explicitly instead of silently discarded.
    auxiliary_parts = []
    if bearing is not None:
        bearing_extent = max(bearing.get("max_span", 0.0),
                             bearing.get("horizontal_span", 0.0))
        scope_radius = max(2.0 * bearing_extent, 1e-9)
        scope_parts = []
        for m in good:
            if m["label"] == bearing["label"] or _fallback_box_gap(m, bearing) <= scope_radius:
                scope_parts.append(m)
            else:
                auxiliary_parts.append(m["label"])
    else:
        scope_parts = list(good)
    ground_height = min(m["height_lo"] for m in scope_parts)
    top_height = max(m["height_hi"] for m in scope_parts)
    scene_height = max(top_height - ground_height, 1e-9)
    scene_span = max(m.get("max_span", 0.0) for m in scope_parts)
    ground_tol = max(1e-9, GROUND_FRAC * scene_height)
    contact_tol = max(1e-9, CONTACT_FRAC * scene_span)

    metrics_by_label = {m["label"]: m for m in good}
    parts_by_label = {}
    if parts is not None:
        for i, p in enumerate(parts):
            parts_by_label[f"part_{i + 1}"] = p

    stats = {"queries": 0, "bvh_builds": 0, "candidate_tri_pairs": 0,
             "raw_tri_pairs": 0, "visited_node_pairs": 0,
             "pruned_nodes": 0, "crossing_tri_pairs": 0, "penetration_edges_checked": 0,
             "point_in_mesh_tests": 0, "containment_candidates": 0, "containment_checks": 0}
    bvh_cache = {} if bvh_cache is None else bvh_cache
    pair_cache = {}

    def get_bvh(label):
        if label in bvh_cache:
            return bvh_cache[label]
        part = parts_by_label.get(label)
        if part is None:
            bvh_cache[label] = None
            return None
        tris = zsolid.part_tris(part)
        if not tris:
            bvh_cache[label] = None
            return None
        bvh = gm.TriangleBVH(tris)
        bvh_cache[label] = bvh
        stats["bvh_builds"] += 1
        return bvh

    proximity_cache = {}

    def _pair_key(label_a, label_b):
        return (label_a, label_b) if label_a <= label_b else (label_b, label_a)

    def gap_between(label_a, label_b, upper_bound=None):
        """Exact minimum surface gap.  With upper_bound only searches <= bound.

        Returns (gap, method, exact).  When exact is False, gap is a lower
        bound (AABB or the supplied bound) sufficient to prove disconnected.
        """
        key = _pair_key(label_a, label_b)
        if key in pair_cache:
            return pair_cache[key]
        ma, mb = metrics_by_label[label_a], metrics_by_label[label_b]
        ba, bb = get_bvh(label_a), get_bvh(label_b)
        if ba is not None and bb is not None:
            if upper_bound is None:
                res = ba.query(bb)
            else:
                # cached positive/negative proximity result for this bound
                pkey = (key, upper_bound)
                if pkey in proximity_cache:
                    return proximity_cache[pkey]
                res = ba.query(bb, upper_bound=upper_bound)
            if res is not None:
                stats["queries"] += 1
                stats["candidate_tri_pairs"] += res.get("candidates", 0)
                stats["pruned_nodes"] += res.get("pruned_nodes", 0)
                stats["raw_tri_pairs"] += res.get("raw_tri_pairs", 0)
                stats["visited_node_pairs"] += res.get("visited_node_pairs", 0)
                out = (float(res["distance"]), "triangle_bvh", True)
                pair_cache[key] = out
                if upper_bound is not None:
                    proximity_cache[pkey] = out
                return out
            if upper_bound is not None:
                # proven farther than upper_bound; not an exact distance
                out = (float(upper_bound), "gt_upper_bound", False)
                proximity_cache[pkey] = out
                return out
        out = (_fallback_box_gap(ma, mb), "aabb", upper_bound is None)
        if upper_bound is None:
            pair_cache[key] = out
        return out

    def surfaces_contact(label_a, label_b):
        """Rotation-invariant contact predicate for the support graph.

        The AABB gap is only a broad phase lower bound; a rotated pair can have
        overlapping AABBs while its true surfaces are farther than the contact
        tolerance.  Verify every candidate with the exact surface distance.
        """
        box_gap = _fallback_box_gap(metrics_by_label[label_a], metrics_by_label[label_b])
        if box_gap > contact_tol:
            return False
        if parts is None or label_a not in parts_by_label or label_b not in parts_by_label:
            return True
        ba, bb = get_bvh(label_a), get_bvh(label_b)
        if ba is None or bb is None:
            return False
        stats["queries"] += 1
        return ba.any_within(bb, contact_tol)

    bearing_label = None if bearing is None else bearing["label"]
    # Touching horizontal plate fragments (e.g. a seam split into two parts)
    # form one composite bearing surface, so support/contact verdicts do not
    # depend on part granularity.
    bearing_group = []
    if bearing is not None:
        bearing_group = [bearing]
        remaining = [m for m in metrics if m.get("finite") and m.get("horizontal_plate")
                     and m["label"] != bearing_label]
        changed = True
        while changed:
            changed = False
            for m in list(remaining):
                if any(surfaces_contact(m["label"], b["label"]) for b in bearing_group):
                    bearing_group.append(m)
                    remaining.remove(m)
                    changed = True
    bearing_labels = {m["label"] for m in bearing_group}

    non_bearing = [m for m in scope_parts if m["label"] not in bearing_labels]
    if parts is not None:
        # Support assemblies: touching non-bearing parts anchored to the ground
        # are treated as one support chain (handles split legs/braces/beams).
        # AABB gap is a conservative broad phase; candidate adjacency edges are
        # verified with exact triangle surface contact within contact_tol.
        edges = []
        for i, ma in enumerate(non_bearing):
            for mb in non_bearing[i + 1:]:
                # With no bearing candidate structural checks are not applicable;
                # keep the cheap broad-phase graph instead of paying exact
                # contact queries for vessel-like meshes.
                if bearing is None:
                    linked = _fallback_box_gap(ma, mb) <= contact_tol
                else:
                    linked = surfaces_contact(ma["label"], mb["label"])
                if linked:
                    edges.append((ma["label"], mb["label"]))
        groups = _union_find_groups([m["label"] for m in non_bearing], edges)
        all_groups = groups
        support_groups = []
        for members in groups:
            grounded = [x for x in members
                        if abs(metrics_by_label[x]["height_lo"] - ground_height) <= ground_tol]
            if not grounded:
                continue
            support_groups.append({
                "part": "+".join(members), "members": members,
                "grounded_members": grounded,
                "bottom_z": round(min(metrics_by_label[x]["height_lo"] for x in members), 6),
                "top_z": round(max(metrics_by_label[x]["height_hi"] for x in members), 6),
            })
    else:
        all_groups = [[m["label"]] for m in non_bearing]
        support_groups = []
        for m in non_bearing:
            if abs(m["height_lo"] - ground_height) <= ground_tol:
                support_groups.append({
                    "part": m["label"], "members": [m["label"]],
                    "grounded_members": [m["label"]],
                    "bottom_z": m["height_lo"], "top_z": m["height_hi"],
                })
    support_rows = [{"part": g["part"], "members": g["members"],
                     "bottom_z": g["bottom_z"], "top_z": g["top_z"]}
                    for g in support_groups]
    # A horizontal plate can itself be the scene's lowest component (a lamp
    # base, a single-piece tray, or a base with parts mounted above it).  The
    # below-bearing support check then has no separate grounded support to
    # inspect; report not_applicable instead of manufacturing a failure.
    self_grounded_no_support = bool(
        bearing is not None and not support_groups
        and abs(bearing["height_lo"] - ground_height) <= ground_tol)
    structural_na = bool(bearing is None or self_grounded_no_support)
    structural_applicability = (
        "no_horizontal_bearing" if bearing is None
        else ("bearing_is_ground_contact_without_separate_supports"
              if self_grounded_no_support else "applicable"))
    support_unc_extra = []
    if bearing is None:
        support_unc_extra.append("no horizontal bearing candidate; structural support roles are not applicable")
    elif self_grounded_no_support:
        support_unc_extra.append(
            "selected horizontal plate is itself at the scene ground level and no separate grounded "
            "support member exists below it; below-bearing support check is not applicable "
            "(plate may be a base, a suspended member, or a single-piece shape)")

    # Overhead attachment relation: parts above the selected bearing are
    # followed as a contact chain (exact surface contact when triangle data is
    # available).  This is deliberately separate from the below-bearing support
    # verdict and does not claim tension vs compression or external anchoring.
    overhead_rows, overhead_members = [], []
    overhead_near_tol = NEAR_GAP_FACTOR * contact_tol
    if bearing is not None:
        for m in non_bearing:
            if m["height_lo"] >= bearing["height_hi"] - contact_tol:
                overhead_members.append(m["label"])
    overhead_set = set(overhead_members)
    unanchored = []
    for members in all_groups:
        above = [x for x in members if x in overhead_set]
        if not above:
            continue
        anchored = any(
            surfaces_contact(x, b["label"]) for x in members for b in bearing_group)
        row = {"members": above, "anchored": anchored}
        if not anchored:
            cands = []
            for member in above:
                for b in bearing_group:
                    cands.append((_fallback_box_gap(metrics_by_label[member], b),
                                  member, b["label"]))
            cands.sort()
            _, member, nearest = cands[0]
            gap, method, _exact = gap_between(member, nearest, upper_bound=None)
            if gap <= contact_tol:
                rel = "touching"
            elif gap <= overhead_near_tol:
                rel = "near_gap"
            else:
                rel = "far_gap"
            row.update({"nearest_member": member, "nearest_bearing": nearest,
                        "gap_m": round(gap, 6), "method": method,
                        "relation": rel})
            unanchored.append(row)
        overhead_rows.append(row)
    if bearing is None:
        overhead_status = "not_applicable"
        overhead_applicability = "no_horizontal_bearing"
    elif not overhead_members:
        overhead_status = "not_applicable"
        overhead_applicability = "no_parts_above_selected_bearing"
    elif not unanchored:
        overhead_status = "pass"
        overhead_applicability = "contact_chain_above_bearing"
    elif all(r["relation"] == "near_gap" for r in unanchored):
        overhead_status = "uncertain"
        overhead_applicability = "contact_chain_above_bearing_gap_within_near_band"
    else:
        overhead_status = "fail"
        overhead_applicability = "contact_chain_above_bearing_far_gap"

    structural_status = "not_applicable" if structural_na else (
        "pass" if (support_groups and bearing is not None) else "fail")
    suggestions.append(_suggestion(
        "support_structure",
        bool(support_groups) and bearing is not None,
        0.78 if auxiliary_parts else (0.84 if support_groups and bearing is not None else 0.35),
        ["ground contact along up + exact surface-contact adjacency (AABB only as broad phase); hidden internal supports may be missed",
         "parts beyond 2x bearing extent are reported as auxiliary, not treated as supports",
         "roles describe geometric relations only; design intent is not inferred"]
        + support_unc_extra,
        {"bearing": bearing_label, "bearing_group": sorted(bearing_labels),
         "ground_z": round(ground_height, 6),
         "ground_tolerance": round(ground_tol, 6), "supports": support_rows,
         "auxiliary_parts": sorted(auxiliary_parts),
         "applicability": structural_applicability},
        ",".join(g["part"] for g in support_groups),
        status=structural_status,
    ))

    grounding_ok = bool(support_groups) and all(
        abs(row["bottom_z"] - ground_height) <= ground_tol for row in support_rows)
    grounding_status = "not_applicable" if structural_na else ("pass" if grounding_ok else "fail")
    grounding_unc_extra = []
    if bearing is None:
        grounding_unc_extra.append("no horizontal bearing candidate; grounding role check is not applicable")
    elif self_grounded_no_support:
        grounding_unc_extra.append("no separate grounded support member; grounding role check is not applicable")
    suggestions.append(_suggestion(
        "grounding", grounding_ok,
        0.86 if support_groups else 0.35,
        ["checks primary support assembly bottom heights only; does not inspect local foot faces",
         "distant auxiliary parts are excluded from ground reference and listed in evidence"]
        + grounding_unc_extra,
        {"ground_z": round(ground_height, 6), "tolerance": round(ground_tol, 6),
         "excluded_distant_parts": sorted(auxiliary_parts),
         "max_bottom_deviation": round(max((abs(r["bottom_z"] - ground_height) for r in support_rows),
                                           default=0.0), 6),
         "supports": [r["part"] for r in support_rows],
         "applicability": structural_applicability},
        ",".join(r["part"] for r in support_rows if abs(r["bottom_z"] - ground_height) > ground_tol),
        status=grounding_status,
    ))

    gaps, disconnected, deep_concerns, shallow_contacts, contained_concerns = [], [], [], [], []
    member_relations = []
    if bearing_group:
        for row in support_groups:
            # Candidate broad phase: sorted AABB gaps first; search exact only
            # near the tolerance or for the single nearest disconnected pair.
            candidates = []
            for member in row["members"]:
                for b in bearing_group:
                    box_gap = _fallback_box_gap(metrics_by_label[member], b)
                    candidates.append((box_gap, member, b["label"]))
            candidates.sort()
            best = None
            for box_gap, member, nearest in candidates:
                if best is not None and box_gap > best[0]:
                    break
                gap, method, exact = gap_between(member, nearest, upper_bound=contact_tol)
                if exact and (best is None or gap < best[0]
                              or (gap == best[0] and (member, nearest) < (best[2], best[3]))):
                    best = (gap, method, member, nearest)
            if best is None:
                # disconnected: compute one exact gap for the nearest AABB pair
                _, member, nearest = candidates[0]
                gap, method, _exact = gap_between(member, nearest, upper_bound=None)
                best = (gap, method, member, nearest)
            gap, method, member, nearest = best
            relation = None
            if parts is not None and member in parts_by_label and nearest in parts_by_label:
                ba, bb = get_bvh(member), get_bvh(nearest)
                if ba is not None and bb is not None:
                    relation = zsolid.classify_solid_relation(
                        parts_by_label[member], ba, parts_by_label[nearest], bb,
                        gap, contact_tol, scene_span, near_gap_factor=NEAR_GAP_FACTOR)
                    stats["crossing_tri_pairs"] += relation.get("crossing_pairs_tested", 0)
                    stats["penetration_edges_checked"] += relation.get("edges_checked", 0)
                    stats["point_in_mesh_tests"] += relation.get("point_in_mesh_tests", 0)
                    stats["containment_checks"] += relation.get("containment_checks", 0)
                    if relation.get("nested_bbox"):
                        stats["containment_candidates"] += 1
            if relation is None:
                if gap <= contact_tol:
                    rel_name = "touching"
                elif gap <= NEAR_GAP_FACTOR * contact_tol:
                    rel_name = "near_gap"
                else:
                    rel_name = "far_gap"
                relation = {"relation": rel_name, "gap_m": round(gap, 6),
                            "penetration_depth_m": 0.0, "penetration_ratio": 0.0,
                            "penetration_tolerance_m": round(zsolid.penetration_tolerance(scene_span), 6),
                            "crossing": False, "crossing_pairs_tested": 0,
                            "inside_vertices_a": 0, "inside_vertices_b": 0,
                            "containment": {"contained": False, "direction": None,
                                            "a_inside_b": False, "b_inside_a": False,
                                            "inside_fraction": 0.0},
                            "connected": gap <= contact_tol,
                            "valid_contact": gap <= contact_tol,
                            "uncertainty": ["AABB/surface distance only (parts not supplied)"
                                            if parts is None else "triangle data unavailable"]}
            ratio = gap / contact_tol
            gaps.append({
                "support": row["part"], "support_members": row["members"],
                "nearest_member": member, "nearest_bearing": nearest,
                "gap_m": round(gap, 6), "method": method,
                "gap_ratio": round(ratio, 4),
                "risk_score": round(gap / (gap + contact_tol), 4),
                "touches": relation["connected"],
                "relation": relation["relation"],
                "relation_detail": relation,
            })
            if not relation["connected"]:
                disconnected.append(row["part"])
            elif relation["relation"] == "deep_embedding":
                deep_concerns.append(row["part"])
            elif relation["relation"] == "contained":
                contained_concerns.append(row["part"])
            elif relation["relation"] == "shallow_penetration":
                shallow_contacts.append(row["part"])

            # A support group may expose several grounded members to the same
            # bearing (e.g. hidden/internal support embedded while a visible
            # leg touches normally).  Inspect every member whose AABB reaches
            # contact tolerance so one nearest member cannot hide others.
            if parts is not None and len(row["members"]) > 1:
                for om in row["members"]:
                    if om == member or om not in metrics_by_label:
                        continue
                    cands2 = [(_fallback_box_gap(metrics_by_label[om], b), b["label"])
                              for b in bearing_group]
                    bg2, bn2 = min(cands2)
                    if bg2 > contact_tol or om not in parts_by_label or bn2 not in parts_by_label:
                        continue
                    # Skip members whose AABB merely encloses the bearing bbox
                    # (e.g. a large shell around a diffuser): exact pair search
                    # there is both expensive and non-diagnostic for penetration.
                    mo = metrics_by_label[om]
                    mb = metrics_by_label[bn2]
                    if all(mo["lo"][k] <= mb["lo"][k] and mo["hi"][k] >= mb["hi"][k]
                           for k in range(3)):
                        continue
                    g2, meth2, exact2 = gap_between(om, bn2, upper_bound=contact_tol)
                    if not exact2 or g2 > contact_tol:
                        continue
                    ba2, bb2 = get_bvh(om), get_bvh(bn2)
                    if ba2 is None or bb2 is None:
                        continue
                    rel2 = zsolid.classify_solid_relation(
                        parts_by_label[om], ba2, parts_by_label[bn2], bb2,
                        g2, contact_tol, scene_span, near_gap_factor=NEAR_GAP_FACTOR)
                    stats["crossing_tri_pairs"] += rel2.get("crossing_pairs_tested", 0)
                    stats["penetration_edges_checked"] += rel2.get("edges_checked", 0)
                    stats["point_in_mesh_tests"] += rel2.get("point_in_mesh_tests", 0)
                    stats["containment_checks"] += rel2.get("containment_checks", 0)
                    if rel2.get("nested_bbox"):
                        stats["containment_candidates"] += 1
                    member_relations.append({
                        "support": row["part"], "member": om, "bearing": bn2,
                        "gap_m": round(g2, 6), "method": meth2,
                        "relation": rel2["relation"],
                        "penetration_depth_m": rel2.get("penetration_depth_m"),
                        "penetration_ratio": rel2.get("penetration_ratio"),
                    })
                    if rel2["relation"] == "deep_embedding" and row["part"] not in deep_concerns:
                        deep_concerns.append(row["part"])
                    elif rel2["relation"] == "contained" and row["part"] not in contained_concerns:
                        contained_concerns.append(row["part"])
    connection_ok = bool(bearing_group and support_groups and not disconnected)
    unc = ["exact triangle surface distance; solid relation distinguishes contact vs crossing; penetration depth is an edge/vertex proxy",
           "far gaps may be intentional decorative clearance; intent is not inferred"]
    if deep_concerns:
        unc.append("deep embedding detected; not automatically a defect without design intent")
    if contained_concerns:
        unc.append("full solid containment detected; no surface contact is shared and intent is not inferred")
    connection_status = "not_applicable" if structural_na else ("pass" if connection_ok else "fail")
    if bearing is None:
        unc.append("no horizontal bearing candidate; support-to-bearing connection check is not applicable")
    elif self_grounded_no_support:
        unc.append("no separate support member to check against the bearing; connection check is not applicable")
    suggestions.append(_suggestion(
        "part_connection", connection_ok,
        0.84 if bearing_group and support_groups else 0.3,
        unc,
        {"bearing": bearing_label, "bearing_group": sorted(bearing_labels),
         "contact_tolerance": round(contact_tol, 6),
         "gaps": gaps, "disconnected_supports": disconnected,
         "contact_member_relations": member_relations,
         "deep_embedding_supports": deep_concerns,
         "contained_supports": contained_concerns,
         "shallow_penetration_supports": shallow_contacts,
         "near_gap_threshold": round(NEAR_GAP_FACTOR * contact_tol, 6),
         "max_gap_ratio": round(max((g["gap_ratio"] for g in gaps), default=0.0), 4),
         "applicability": structural_applicability},
        ",".join(disconnected),
        status=connection_status,
    ))
    support_evidence = suggestions[0]["evidence"]
    support_evidence["overhead_attachment"] = {
        "status": overhead_status,
        "applicability": overhead_applicability,
        "members": sorted(overhead_members),
        "unanchored_groups": unanchored,
    }
    if overhead_members:
        suggestions.append(_suggestion(
        "overhead_attachment",
        overhead_status == "pass",
        0.72 if overhead_status != "not_applicable" else 0.3,
        ["follows the contact chain of parts above the selected bearing; load direction (tension vs compression) is not inferred",
         "external anchoring outside the model is not inferred; far gaps may be intentional decoration",
         "exact surface contact is used when triangle data is available, AABB only as broad phase"],
        {"bearing": bearing_label,
         "bearing_group": sorted(bearing_labels),
         "overhead_members": sorted(overhead_members),
         "overhead_groups": overhead_rows,
         "unanchored_groups": unanchored,
         "contact_tolerance": round(contact_tol, 6),
         "near_gap_threshold": round(overhead_near_tol, 6),
         "applicability": overhead_applicability},
        ",".join(x for r in unanchored for x in r["members"]),
        status=overhead_status,
        ))
    stats["contact_pairs"] = len(gaps)
    return {"suggestions": suggestions,
            "support_parts": [g["part"] for g in support_groups],
            "bearing_label": bearing_label, "stats": stats}
