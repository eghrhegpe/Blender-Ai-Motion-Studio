#!/usr/bin/env python3
"""Fifth-round zero-rule structure identity and role-invariance experiments.

Four counterfactual groups plus worst-model performance accounting:
  A. object merge / split organization invariance
  B. structure-role stability under rename / order / mesh order / auxiliary parts
  C. applicability counterfactual for non-horizontal-bearing vessels
  D. legal thin-shell / opening-state / support-method measurement states

All checks remain deterministic, name-free, course-ID-free, shadow-only and
blocking=False.  Every suggestion carries one of four states:
pass / fail / uncertain / not_applicable.

    python3 scripts/zero_rule_identity_stress.py --base-root /tmp/zero_round4 --write
"""
import argparse
import copy
import hashlib
import json
import math
import random
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "scripts"))
from zero_rule_shadow import analyze_parts, load_output_parts, split_parts_by_component  # noqa: E402
from zero_rule_experiment import DETECTOR_SOURCES, FORBIDDEN_TOKENS, export_course  # noqa: E402
from zero_rule_stress import _box_part, transform_parts  # noqa: E402
from zero_rule_topology_stress import (  # noqa: E402
    hollow_open_box_part, open_sheet_part, structural_fixture)
from zero_rule_blind_stress import (  # noqa: E402
    ALL_COURSES, STRUCTURAL_CODES, nonmanifold_shared_edge, variable_wall_shell)
from zero_rule_perf import pct  # noqa: E402
from toolchain import find_blender  # noqa: E402

STRUCTURAL_COURSES = ("chair", "desk", "nightstand", "lamp", "shelf")
NON_BEARING_COURSES = ("cup", "bow", "goblet")
VALID_STATES = ("pass", "fail", "uncertain", "not_applicable")


def _by_code(result):
    return {s["code"]: s for s in result["suggestions"]}


def _box(metrics_by_label, label):
    m = metrics_by_label.get(label)
    if not m:
        return None
    return tuple(round(float(x), 4) for x in list(m["lo"]) + list(m["hi"]))


def semantic_fingerprint(result, include_aux=True):
    """Label- and object-order-independent structural/semantic fingerprint."""
    by = _by_code(result)
    metrics = {m["label"]: m for m in result["metrics"]}
    bearing_label = by["bearing_surface"]["evidence"].get("selected")
    support_rows = by["support_structure"]["evidence"].get("supports", [])
    support_boxes = []
    for row in support_rows:
        members = row.get("members") or [row.get("part")]
        boxes = sorted(b for b in (_box(metrics, x) for x in members) if b is not None)
        support_boxes.append(boxes)
    gaps = []
    for g in by["part_connection"]["evidence"].get("gaps", []):
        gaps.append((g.get("relation"), round(float(g.get("gap_m", 0.0)), 5),
                     round(float(g.get("gap_ratio", 0.0)), 4)))
    aux_labels = by["support_structure"]["evidence"].get("auxiliary_parts", [])
    fp = {
        "states": {s["code"]: s.get("status") for s in result["suggestions"]},
        "bearing_box": _box(metrics, bearing_label) if bearing_label else None,
        "support_boxes": sorted(support_boxes),
        "relation_rows": sorted(gaps),
        "analyzed_parts": result.get("analyzed_parts", len(result["metrics"])),
    }
    if include_aux:
        fp["aux_boxes"] = sorted(b for b in (_box(metrics, x) for x in aux_labels) if b is not None)
    return fp


def _changed_keys(a, b):
    keys = sorted(set(a) | set(b))
    return [k for k in keys if a.get(k) != b.get(k)]


def merge_parts_groups(parts, groups):
    out = []
    for gi, group in enumerate(groups):
        verts, tris = [], []
        for si in group:
            p = parts[si]
            off = len(verts)
            verts.extend([list(map(float, v)) for v in p["vertices"]])
            tris.extend([[int(t[0]) + off, int(t[1]) + off, int(t[2]) + off]
                         for t in p["triangles"]])
        out.append({"name": f"obj_{gi}", "vertices": verts, "triangles": tris})
    return out


def _rename(parts):
    out = copy.deepcopy(parts)
    for i, p in enumerate(out):
        p["name"] = f"renamed_{len(out) - i}"
    return out


def shuffle_mesh_order(parts, seed=17):
    rng = random.Random(seed)
    out = []
    for p in parts:
        n = len(p["vertices"])
        order = list(range(n))
        rng.shuffle(order)
        inv = {old: new for new, old in enumerate(order)}
        verts = [list(p["vertices"][i]) for i in order]
        tris = [[inv[int(t[0])], inv[int(t[1])], inv[int(t[2])]] for t in p["triangles"]]
        rng.shuffle(tris)
        out.append({"name": p.get("name"), "vertices": verts, "triangles": tris})
    return out


def _aux_cubes(parts, count):
    span = 0.0
    for p in parts:
        vs = p["vertices"]
        if not vs:
            continue
        lo = [min(v[k] for v in vs) for k in range(3)]
        hi = [max(v[k] for v in vs) for k in range(3)]
        span = max(span, max(hi[k] - lo[k] for k in range(3)))
    span = max(span, 1e-3)
    out = []
    for i in range(count):
        x0 = 8.0 * span + i * 1.0 * span
        size = 0.08 * span
        out.append(_box_part(f"aux_{i}", (x0, 0.0, 0.0), (x0 + size, size, size)))
    return out


def object_organization_invariance(base_root):
    base_fixture = structural_fixture()
    cases = [("synthetic_table", base_fixture)]
    for c in STRUCTURAL_COURSES:
        cases.append((c, load_output_parts(base_root / c / "output" / c)))
    rows = []
    for name, parts in cases:
        base = analyze_parts(parts)
        base_fp = semantic_fingerprint(base)
        n = len(parts)
        by = _by_code(base)
        comp_map = {m["label"]: m for m in base.get("component_map", [])}
        b_label = by["bearing_surface"]["evidence"].get("selected")
        b_src = comp_map.get(b_label, {}).get("source_part_index")
        s_src = None
        for row in by["support_structure"]["evidence"].get("supports", []):
            for mem in row.get("members") or []:
                src = comp_map.get(mem, {}).get("source_part_index")
                if src is not None and src != b_src:
                    s_src = src
                    break
            if s_src is not None:
                break
        variants = {
            "all_objects_merged_one_object": [list(range(n))],
            "pairwise_merged_objects": [list(range(i, min(i + 2, n)))
                                        for i in range(0, n, 2)],
            "all_merged_reversed_concatenation": [list(reversed(range(n)))],
        }
        if b_src is not None and s_src is not None:
            others = [i for i in range(n) if i not in (b_src, s_src)]
            groups = [sorted([b_src, s_src])] + [[i] for i in others]
            groups.sort(key=lambda g: min(g))
            variants["bearing_merged_with_support_object"] = groups
        for vname, groups in variants.items():
            variant_parts = merge_parts_groups(parts, groups)
            res = analyze_parts(variant_parts)
            fp = semantic_fingerprint(res)
            equal = fp == base_fp and res.get("analyzed_parts") == base.get("analyzed_parts")
            rows.append({
                "case": name, "variant": vname, "passed": bool(equal),
                "source_parts": n, "analyzed_parts": res.get("analyzed_parts"),
                "base_analyzed_parts": base.get("analyzed_parts"),
                "changed_keys": _changed_keys(base_fp, fp),
                "states": fp["states"],
            })
    passed = sum(1 for r in rows if r["passed"])
    return {"rows": rows, "passed": passed, "total": len(rows),
            "cases": len(cases)}


def role_stability(base_root):
    cases = [("synthetic_table", structural_fixture())]
    for c in STRUCTURAL_COURSES:
        cases.append((c, load_output_parts(base_root / c / "output" / c)))
    rows = []
    for name, parts in cases:
        base = analyze_parts(parts)
        base_fp = semantic_fingerprint(base)
        base_role = semantic_fingerprint(base, include_aux=False)
        base_role.pop("analyzed_parts", None)
        variants = [
            ("rename_only", _rename(parts), base_fp),
            ("reverse_object_order", list(reversed(copy.deepcopy(parts))), base_fp),
            ("rename_and_reverse_order", list(reversed(_rename(parts))), base_fp),
            ("shuffle_vertex_and_triangle_order", shuffle_mesh_order(parts), base_fp),
        ]
        for vname, vparts, target_fp in variants:
            res = analyze_parts(vparts)
            fp = semantic_fingerprint(res)
            rows.append({
                "case": name, "variant": vname, "passed": bool(fp == target_fp),
                "changed_keys": _changed_keys(target_fp, fp),
                "analyzed_parts": res.get("analyzed_parts"),
                "states": fp["states"],
            })
        # auxiliary object count / isolation counterfactual
        aux1 = copy.deepcopy(parts) + _aux_cubes(parts, 1)
        aux3 = copy.deepcopy(parts) + _aux_cubes(parts, 3)
        res_aux1 = analyze_parts(aux1)
        res_aux3 = analyze_parts(aux3)
        fp_aux1 = semantic_fingerprint(res_aux1)
        fp_aux3 = semantic_fingerprint(res_aux3)
        role_aux1 = semantic_fingerprint(res_aux1, include_aux=False)
        role_aux3 = semantic_fingerprint(res_aux3, include_aux=False)
        role_aux1.pop("analyzed_parts", None)
        role_aux3.pop("analyzed_parts", None)
        rows.append({
            "case": name, "variant": "add_one_far_auxiliary_part",
            "passed": bool(role_aux1 == base_role and len(fp_aux1["aux_boxes"]) == 1),
            "changed_keys": _changed_keys(base_role, role_aux1),
            "aux_count": len(fp_aux1["aux_boxes"]),
            "states": fp_aux1["states"],
        })
        rows.append({
            "case": name, "variant": "add_three_far_auxiliary_parts",
            "passed": bool(role_aux3 == base_role and len(fp_aux3["aux_boxes"]) == 3),
            "changed_keys": _changed_keys(base_role, role_aux3),
            "aux_count": len(fp_aux3["aux_boxes"]),
            "states": fp_aux3["states"],
        })
        # auxiliary merged into an existing object vs separate object: same decomposition result
        n = len(aux1)
        merged_groups = [list(range(len(parts)))]
        merged_groups[0].append(len(parts))  # merge aux into first source object
        merged_groups += [[i] for i in range(len(parts) + 1, n)]
        res_aux_merged = analyze_parts(merge_parts_groups(aux1, merged_groups))
        fp_merged = semantic_fingerprint(res_aux_merged)
        rows.append({
            "case": name, "variant": "auxiliary_merged_into_existing_object",
            "passed": bool(fp_merged == fp_aux1),
            "changed_keys": _changed_keys(fp_aux1, fp_merged),
            "aux_count": len(fp_merged["aux_boxes"]),
            "states": fp_merged["states"],
        })
    passed = sum(1 for r in rows if r["passed"])
    return {"rows": rows, "passed": passed, "total": len(rows), "cases": len(cases)}


def applicability_counterfactual(base_root):
    rows = []
    nonbearing = [("synthetic_closed_box", [_box_part("cube", (-0.3, -0.3, 0.0),
                                                       (0.3, 0.3, 0.6))])]
    for c in NON_BEARING_COURSES:
        nonbearing.append((c, load_output_parts(base_root / c / "output" / c)))
    for name, parts in nonbearing:
        res = analyze_parts(parts)
        by = _by_code(res)
        statuses = {s["code"]: s["status"] for s in res["suggestions"]}
        structural_status = {c: statuses.get(c) for c in STRUCTURAL_CODES}
        structural_fail = [c for c in STRUCTURAL_CODES if statuses.get(c) == "fail"]
        na_structural = [c for c in STRUCTURAL_CODES if statuses.get(c) == "not_applicable"]
        reasons_ok = all(
            any("not applicable" in u.lower() for u in by[c].get("uncertainty", []))
            for c in na_structural)
        geometry_ok = (statuses.get("base_geometry_health") == "pass"
                       and statuses.get("local_wall_thickness") in ("pass", "fail", "uncertain"))
        passed = (not structural_fail and len(na_structural) == len(STRUCTURAL_CODES)
                  and reasons_ok and geometry_ok
                  and all(v in VALID_STATES for v in statuses.values())
                  and by["bearing_surface"]["evidence"].get("selected") is None
                  and by["support_structure"]["evidence"].get("applicability") == "no_horizontal_bearing")
        rows.append({
            "case": name, "kind": "non_horizontal_bearing", "passed": bool(passed),
            "statuses": statuses, "structural_status": structural_status,
            "structural_fail_codes": structural_fail,
            "not_applicable_codes": na_structural,
            "local_wall_status": statuses.get("local_wall_thickness"),
            "wall_measurement_status": by["local_wall_thickness"]["evidence"].get("measurement_status"),
            "bearing_selected": by["bearing_surface"]["evidence"].get("selected"),
        })
    applicable = [("synthetic_table", structural_fixture())]
    for c in STRUCTURAL_COURSES:
        applicable.append((c, load_output_parts(base_root / c / "output" / c)))
    for name, parts in applicable:
        res = analyze_parts(parts)
        by = _by_code(res)
        statuses = {s["code"]: s["status"] for s in res["suggestions"]}
        structural_status = {c: statuses.get(c) for c in STRUCTURAL_CODES}
        passed = (all(statuses.get(c) == "pass" for c in STRUCTURAL_CODES)
                  and by["bearing_surface"]["evidence"].get("selected") is not None
                  and all(v in VALID_STATES for v in statuses.values()))
        rows.append({
            "case": name, "kind": "horizontal_bearing", "passed": bool(passed),
            "statuses": statuses, "structural_status": structural_status,
            "structural_fail_codes": [c for c in STRUCTURAL_CODES if statuses.get(c) == "fail"],
            "not_applicable_codes": [c for c in STRUCTURAL_CODES
                                     if statuses.get(c) == "not_applicable"],
            "bearing_selected": by["bearing_surface"]["evidence"].get("selected"),
        })
    passed = sum(1 for r in rows if r["passed"])
    return {"rows": rows, "passed": passed, "total": len(rows),
            "structural_false_defects": sum(len(r["structural_fail_codes"])
                                            for r in rows if r["kind"] == "non_horizontal_bearing")}


def _shell_row(case, part, expected_state, note=""):
    res = analyze_parts([part])
    wall = _by_code(res)["local_wall_thickness"]
    ev = wall["evidence"]
    status = wall["status"]
    row = {
        "case": case, "expected_state": expected_state, "status": status,
        "wall_ok": bool(wall["ok"]),
        "measurement_status": ev.get("measurement_status"),
        "coverage": ev.get("measurement_coverage"),
        "wall_ratio": ev.get("min_ratio"), "risk_score": ev.get("risk_score"),
        "thin_parts": ev.get("thin_parts"),
        "topology": [m.get("mesh_topology") for m in res["metrics"]],
        "uncertainty": wall.get("uncertainty", []),
        "note": note,
    }
    if expected_state == "either":
        row["passed"] = bool(status in ("pass", "fail") and ev.get("measurement_status") == "measured")
    else:
        row["passed"] = bool(status == expected_state)
    return row


def shell_and_intent_counterfactual():
    rows = []
    sweep = []
    for w in (0.004, 0.008, 0.02, 0.04, 0.08):
        expected = "fail" if w <= 0.008 else ("pass" if w >= 0.04 else "either")
        row = _shell_row(f"closed_shell_thickness_{w}", hollow_open_box_part(
            "shell", (0.6, 0.5, 0.4), w), expected, "thickness sweep, geometry topology unchanged")
        rows.append(row)
        sweep.append({k: row[k] for k in ("case", "status", "measurement_status",
                                          "wall_ratio", "risk_score", "coverage", "passed")})
    # only top two sweep rows go into the main pass/fail count; middle rows are diagnostic
    main_rows = [r for r in rows]
    # topologically open shell: remove two rim triangles -> unknown thickness must be uncertain
    holed = copy.deepcopy(hollow_open_box_part("holed_shell", (0.6, 0.5, 0.4), 0.008))
    holed["triangles"] = holed["triangles"][:-2]
    rows.append(_shell_row("thin_shell_with_top_rim_hole", holed, "uncertain",
                           "opening state changed; wall measurement cannot be treated as normal"))
    # single-layer open sheet -> unmeasured, uncertain (never pass)
    rows.append(_shell_row("single_layer_open_sheet", open_sheet_part(), "uncertain",
                           "single-layer surface has no wall thickness to measure"))
    # non-manifold mesh -> low-confidence / uncertain
    rows.append(_shell_row("nonmanifold_shared_edge", nonmanifold_shared_edge(), "uncertain",
                           "non-manifold topology makes wall sampling unreliable"))
    # variable thickness thin wall -> reliable thin defect signal (measurement anomaly)
    rows.append(_shell_row("variable_wall_thin_side", variable_wall_shell(), "fail",
                           "one thin wall among thick walls is a local measurement anomaly"))
    # support method counterfactual: same fixture, one leg moved away from bearing (design intent unknown)
    base_parts = structural_fixture()
    base_res = analyze_parts(base_parts)
    base_conn = _by_code(base_res)["part_connection"]
    detached = copy.deepcopy(base_parts)
    detached[2] = transform_parts([detached[2]], translate=(0.5, 0.0, 0.0))[0]
    det_res = analyze_parts(detached)
    det_by = _by_code(det_res)
    det_conn = det_by["part_connection"]
    intent_text = " ".join(det_conn.get("uncertainty", [])).lower()
    rows.append({
        "case": "support_method_attached_vs_detached_leg",
        "expected_state": "fail", "status": det_conn["status"],
        "wall_ok": None, "measurement_status": det_by["local_wall_thickness"]["evidence"].get("measurement_status"),
        "coverage": det_by["local_wall_thickness"]["evidence"].get("measurement_coverage"),
        "wall_ratio": det_by["local_wall_thickness"]["evidence"].get("min_ratio"),
        "risk_score": det_conn["evidence"]["gaps"][0].get("risk_score") if det_conn["evidence"].get("gaps") else None,
        "thin_parts": None,
        "topology": [m.get("mesh_topology") for m in det_res["metrics"]],
        "uncertainty": det_conn.get("uncertainty", []),
        "note": "same fixture; leg moved away from bearing; geometric relation fails without inferring intent",
        "attached_state": base_conn["status"],
        "relation": det_conn["evidence"]["gaps"][0].get("relation") if det_conn["evidence"].get("gaps") else None,
        "design_intent_not_inferred": bool(("intentional" in intent_text) or ("intent" in intent_text)),
        "passed": bool(base_conn["status"] == "pass" and det_conn["status"] == "fail"
                       and (("intentional" in intent_text) or ("intent" in intent_text))),
    })
    # also check wall uncertainty explicitly exposes intentional thin-shell possibility
    wall_text = " ".join(_by_code(analyze_parts([hollow_open_box_part(
        "shell", (0.6, 0.5, 0.4), 0.008)]))["local_wall_thickness"].get("uncertainty", [])).lower()
    rows.append({
        "case": "thin_shell_design_intent_not_decided",
        "expected_state": "uncertainty_disclosure", "status": "fail",
        "wall_ok": None, "measurement_status": "measured", "coverage": None,
        "wall_ratio": None, "risk_score": None, "thin_parts": None, "topology": None,
        "uncertainty": _by_code(analyze_parts([hollow_open_box_part(
            "shell", (0.6, 0.5, 0.4), 0.008)]))["local_wall_thickness"].get("uncertainty", []),
        "note": "thin shell is flagged geometrically while uncertainty records it may be intentional",
        "passed": bool("intentional" in wall_text),
    })
    # Diagnostic middle sweep rows do not count as failed checks; endpoints + all states are checked.
    sweep_ok = all(r["passed"] for r in main_rows if not r["case"].endswith(("0.02", "0.04", "0.08")))
    # make endpoints explicit: 0.004/0.008 thin=fail; 0.04/0.08 thick=pass
    endpoints_ok = all(r["passed"] for r in main_rows if any(
        r["case"].endswith(x) for x in ("0.004", "0.008", "0.04", "0.08")))
    counted = [r for r in rows if not (r["case"].startswith("closed_shell_thickness_") and r["expected_state"] == "either")]
    passed = sum(1 for r in counted if r["passed"])
    return {
        "rows": rows, "sweep": sweep,
        "passed": passed, "total": len(counted),
        "thickness_endpoints_ok": bool(endpoints_ok),
        "covers_thickness_change": True,
        "covers_opening_state": True,
        "covers_support_change": True,
        "design_intent_auto_judgement": False,
    }


def performance_counterfactual(base_root, warm_runs=5):
    rows = []
    for course in ALL_COURSES:
        parts = load_output_parts(base_root / course / "output" / course)
        t0 = time.perf_counter()
        cold_res = analyze_parts(parts)
        cold = (time.perf_counter() - t0) * 1000.0
        warm = []
        last = cold_res
        for _ in range(warm_runs):
            t0 = time.perf_counter()
            last = analyze_parts(parts)
            warm.append((time.perf_counter() - t0) * 1000.0)
        stats = dict(last.get("contact_stats", {}))
        raw = stats.get("raw_tri_pairs", 0)
        cand = stats.get("candidate_tri_pairs", 0)
        reduction = round(1.0 - (cand / raw), 4) if raw else None
        rows.append({
            "course": course, "source_parts": len(parts),
            "analyzed_parts": last.get("analyzed_parts"),
            "cold_ms": round(cold, 4),
            "warm_mean_ms": round(statistics.mean(warm), 4),
            "p50_ms": round(pct(warm, 0.5), 4),
            "p95_ms": round(pct(warm, 0.95), 4),
            "max_ms": round(max(warm), 4),
            "stats": stats,
            "bvh_queries": stats.get("queries", 0),
            "containment_candidates": stats.get("containment_candidates", 0),
            "containment_checks": stats.get("containment_checks", 0),
            "point_in_mesh_tests": stats.get("point_in_mesh_tests", 0),
            "raw_candidate_tri_pairs": raw,
            "candidate_tri_pairs": cand,
            "pruning_candidate_reduction": reduction,
            "component_timings_ms": last.get("component_timings_ms", []),
        })
    worst = max(rows, key=lambda r: r["p95_ms"])
    # Pair-level containment probe demonstrates the accounting path is non-zero.
    # (Structural L2 reaches this path only when a grounded support member has a
    # nested AABB with the bearing and a separation larger than contact tolerance.)
    from engine import geometry_math as gm  # noqa: E402
    from engine import zero_rule_solid as zsolid  # noqa: E402
    big = _box_part("big", (-1, -1, 0), (1, 1, 2))
    small = _box_part("small", (-0.2, -0.2, 0.8), (0.2, 0.2, 1.2))
    ba = gm.TriangleBVH(zsolid.part_tris(big))
    bb = gm.TriangleBVH(zsolid.part_tris(small))
    q = ba.query(bb)
    span = max(2.0 * max(math.dist(v, (0.0, 0.0, 1.0)) for v in big["vertices"]),
               2.0 * max(math.dist(v, (0.0, 0.0, 1.0)) for v in small["vertices"]))
    rel = zsolid.classify_solid_relation(big, ba, small, bb, float(q["distance"]),
                                         max(1e-9, 0.01 * span), span)
    probe_stats = {
        "bvh_queries": 1,
        "candidate_tri_pairs": q.get("candidates", 0),
        "raw_tri_pairs": q.get("raw_tri_pairs", 0),
        "containment_candidates": 1 if rel.get("nested_bbox") else 0,
        "containment_checks": rel.get("containment_checks", 0),
        "point_in_mesh_tests": rel.get("point_in_mesh_tests", 0),
        "relation": rel.get("relation"),
    }
    return {
        "warm_runs": warm_runs,
        "rows": rows,
        "worst_model": worst["course"],
        "worst_model_p95_ms": worst["p95_ms"],
        "worst_model_stats": worst["stats"],
        "worst_model_component_timings_ms": worst["component_timings_ms"],
        "containment_counter_probe": probe_stats,
        "counter_fields": [
            "containment_candidates", "containment_checks", "point_in_mesh_tests",
            "bvh_queries", "component_timings_ms", "raw_candidate_tri_pairs",
            "candidate_tri_pairs", "visited_node_pairs", "pruned_nodes",
            "pruning_candidate_reduction",
        ],
    }


def render_markdown(report):
    A = report["object_organization_invariance"]
    B = report["role_stability"]
    C = report["applicability_counterfactual"]
    D = report["shell_and_intent_counterfactual"]
    P = report["performance"]
    lines = [
        "# Zero-rule round-5 structure identity & role invariance / 零规则结构身份与角色不变性实验",
        "",
        "目标：验证同一份几何在对象合并/拆分、命名与网格顺序变化、辅助件变化下，检测器是否仍理解同一结构；"
        "显式区分 `pass / fail / uncertain / not_applicable` 四种状态，不新增缺陷规则、不调课程专属阈值、不升级阻断、不推断设计意图。",
        "",
        "所有结果为 `mode=shadow, blocking=false`；零训练、无课程 ID、无对象名、无课程专属阈值。",
        "",
        "## A. 对象合并与拆分不变性",
        "",
        f"应保持用例通过：**{A['passed']}/{A['total']}**（{A['cases']} 个模型/桌子抽象）。"
        "每个对象先按三角形连通分量拆分，再进入 L1/L2；结构语义按bearing/support几何盒与关系指纹比较，不看标签顺序。",
        "",
        "| 模型 | 表示变体 | 通过 | 拆分前后分量 | 差异键 |",
        "|---|---|:--:|---|---|",
    ]
    for r in A["rows"]:
        lines.append(f"| {r['case']} | {r['variant']} | {'PASS' if r['passed'] else 'FAIL'} | "
                     f"{r['base_analyzed_parts']}→{r['analyzed_parts']} | {','.join(r['changed_keys']) or '-'} |")
    lines += [
        "", "## B. 结构角色稳定性",
        "",
        f"通过：**{B['passed']}/{B['total']}**。可见辅助对象不改变地面/支撑组；"
        "把辅助网格并入现有对象后，连通分量拆分应得到与独立辅助对象相同的语义指纹。",
        "",
        "| 模型 | 变体 | 通过 | 辅助件数 | 差异键 |",
        "|---|---|:--:|---:|---|",
    ]
    for r in B["rows"]:
        lines.append(f"| {r['case']} | {r['variant']} | {'PASS' if r['passed'] else 'FAIL'} | "
                     f"{r.get('aux_count', '-')} | {','.join(r['changed_keys']) or '-'} |")
    lines += [
        "", "## C. 适用范围反事实（四态）",
        "",
        f"通过：**{C['passed']}/{C['total']}**；非水平承载模型结构误判为缺陷：**{C['structural_false_defects']}**。"
        "对杯子、蝴蝶结、高脚杯与单闭盒，结构检查显式为 `not_applicable`，不再输出结构性 fail。",
        "",
        "| 模型 | 类型 | 通过 | 结构状态 | 结构 fail | n/a 代码 |",
        "|---|---|:--:|---|---|---|",
    ]
    for r in C["rows"]:
        st = ", ".join(f"{k}={v}" for k, v in r["structural_status"].items())
        lines.append(f"| {r['case']} | {r['kind']} | {'PASS' if r['passed'] else 'FAIL'} | "
                     f"{st} | {','.join(r['structural_fail_codes']) or '-'} | "
                     f"{','.join(r['not_applicable_codes']) or '-'} |")
    lines += [
        "", "## D. 合法薄壳、开口状态与支撑方式",
        "",
        f"通过：**{D['passed']}/{D['total']}**；厚度端点区分：**{D['thickness_endpoints_ok']}**。"
        "厚度不足只表示几何测量异常，不自动解释为设计缺陷；单层片/开口壳体/非流形网格输出 `uncertain`，"
        "薄但有明确测量证据的闭合壳输出 `fail`，且 uncertainty 保留“可能是有意设计”的说明。",
        "",
        "| 用例 | 期望 | 实际状态 | 测量状态 | 覆盖率(reliable/total) | 壁厚比 | 通过 | 备注 |",
        "|---|---|---|---|---|---:|:--:|---|",
    ]
    for r in D["rows"]:
        cov = r.get("coverage") or {}
        cov_s = "-" if not cov else f"{cov.get('reliable', 0)}/{cov.get('total', 0)}"
        lines.append(f"| {r['case']} | {r['expected_state']} | {r['status']} | "
                     f"{r.get('measurement_status') or '-'} | {cov_s} | "
                     f"{r.get('wall_ratio') if r.get('wall_ratio') is not None else '-'} | "
                     f"{'PASS' if r['passed'] else 'FAIL'} | {r.get('note', '')} |")
    lines += [
        "", "## E. 最坏模型性能与内部计数",
        "",
        f"热运行次数：{P['warm_runs']}；最坏模型：**{P['worst_model']}**，P95 = **{P['worst_model_p95_ms']} ms**。"
        "不把最慢模型藏在平均值里；薄壳/容器的各分量耗时单独保留。",
        "",
        "| 模型 | 源部件 | 分析分量 | 冷 ms | 热均 ms | P50 ms | P95 ms | 最大 ms | 查询 | 候选/原始三角对 | 剪枝后减少 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|",
    ]
    for r in P["rows"]:
        lines.append(f"| {r['course']} | {r['source_parts']} | {r['analyzed_parts']} | "
                     f"{r['cold_ms']} | {r['warm_mean_ms']} | {r['p50_ms']} | {r['p95_ms']} | "
                     f"{r['max_ms']} | {r['bvh_queries']} | {r['candidate_tri_pairs']}/{r['raw_candidate_tri_pairs']} | "
                     f"{r['pruning_candidate_reduction']} |")
    ws = P["worst_model_stats"]
    probe = P["containment_counter_probe"]
    lines += [
        "",
        f"最坏模型内部计数：containment_candidates={ws.get('containment_candidates', 0)}，"
        f"containment_checks={ws.get('containment_checks', 0)}，"
        f"point_in_mesh_tests={ws.get('point_in_mesh_tests', 0)}，"
        f"bvh_queries={ws.get('queries', 0)}，"
        f"visited_node_pairs={ws.get('visited_node_pairs', 0)}，"
        f"pruned_nodes={ws.get('pruned_nodes', 0)}。",
        "最坏模型各连通分量 L1 耗时（ms）：" + "；".join(
            f"{r.get('label')}({r.get('source_name') or 'component'})={r.get('ms')}"
            for r in P.get("worst_model_component_timings_ms", [])),
        f"包含关系计数探针（大盒内含小盒，直接实体关系统计路径）：containment_candidates={probe['containment_candidates']}，"
        f"containment_checks={probe['containment_checks']}，point_in_mesh_tests={probe['point_in_mesh_tests']}，"
        f"bvh_queries={probe['bvh_queries']}，relation={probe.get('relation')}。"
        "最坏模型结构路径未出现嵌套 AABB 支撑候选，因此其包含候选计数为 0；不虚构包含检查工作量。",
        "",
        "## 四种状态与保留边界",
        "",
        "- `pass`：有充分证据支持通过。",
        "- `fail`：有充分证据支持几何异常（不等于自动判定设计错误）。",
        "- `uncertain`：测量或证据不足（开放片、带缺口薄壳、非流形、低置信度采样）。",
        "- `not_applicable`：当前结构不适用该方法（非水平承载模型的结构角色检查）。",
        "",
        "保留：contained 关系、尺度感知容差、拓扑/壁厚可信度、辅助对象隔离、shadow 非阻断。",
        "未解决：合法薄壳的 shadow 告警仍诚实保留；结构角色仍偏向水平承载面；长耗时模型 lamp 仍显著慢于控制组；"
        "未自动推断设计意图，也未通过课程专属阈值消除任何合法告警。",
        "",
        "复现：",
        "",
        "```bash",
        f"python3 scripts/zero_rule_identity_stress.py --base-root {report['base_root']} --warm-runs {P['warm_runs']} --write",
        "python3 -m unittest tests.test_zero_rule_round5 tests.test_zero_rule_round4 tests.test_zero_rule_l1 tests.test_zero_rule_l2",
        "python3 run_tests.py --fast",
        "```",
        "",
    ]
    return "\n".join(lines).rstrip("\n") + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-root", default="/tmp/zero_round4")
    ap.add_argument("--warm-runs", type=int, default=5)
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    base_root = Path(args.base_root)
    missing = [c for c in ALL_COURSES
               if not (base_root / c / "output" / c / "mesh.json").exists()]
    if missing:
        print(f"missing exports {missing}; exporting via Blender...", file=sys.stderr)
        blender = find_blender()
        base_root.mkdir(parents=True, exist_ok=True)
        for c in missing:
            export_course(blender, ROOT / "courses" / c / f"{c}.json", base_root)
    hashed = list(DETECTOR_SOURCES) + ["scripts/zero_rule_shadow.py",
                                       "scripts/zero_rule_identity_stress.py"]
    code_hashes = {}
    for rel in hashed:
        fp = ROOT / rel
        if fp.exists():
            code_hashes[rel] = hashlib.sha256(fp.read_bytes()).hexdigest()
    detector_text = "\n".join((ROOT / rel).read_text(encoding="utf-8")
                              for rel in DETECTOR_SOURCES if (ROOT / rel).exists())
    report = {
        "schema": 1,
        "purpose": "zero-rule round-5 structure identity and role-invariance stress",
        "training": "none", "mode": "shadow", "blocking": False,
        "base_root": str(base_root),
        "tested_code_sha256": code_hashes,
        "forbidden_token_hits": [t for t in FORBIDDEN_TOKENS if t in detector_text],
        "valid_states": list(VALID_STATES),
        "object_organization_invariance": object_organization_invariance(base_root),
        "role_stability": role_stability(base_root),
        "applicability_counterfactual": applicability_counterfactual(base_root),
        "shell_and_intent_counterfactual": shell_and_intent_counterfactual(),
        "performance": performance_counterfactual(base_root, warm_runs=args.warm_runs),
    }
    if args.write:
        (ROOT / "docs/archive/zero-rule-line/zero-rule-identity-stress.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        (ROOT / "docs/archive/zero-rule-line/zero-rule-identity-stress.md").write_text(
            render_markdown(report), encoding="utf-8")
    A = report["object_organization_invariance"]
    B = report["role_stability"]
    C = report["applicability_counterfactual"]
    D = report["shell_and_intent_counterfactual"]
    P = report["performance"]
    print(f"A merge/split {A['passed']}/{A['total']}; B role {B['passed']}/{B['total']}; "
          f"C applicability {C['passed']}/{C['total']} (struct FP {C['structural_false_defects']}); "
          f"D shell/intent {D['passed']}/{D['total']}; "
          f"worst model P95 {P['worst_model']} {P['worst_model_p95_ms']}ms; "
          f"forbidden {len(report['forbidden_token_hits'])}")


if __name__ == "__main__":
    main()
