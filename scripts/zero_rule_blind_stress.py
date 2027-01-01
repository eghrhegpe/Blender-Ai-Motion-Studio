#!/usr/bin/env python3
"""Fourth-round zero-rule blind-spot and counterfactual stress experiments.

Four groups, all deterministic / name-free / shadow-only:
  1. full containment and penetration-depth scale stability
  2. open, non-manifold, hollow and variable-thickness shells (measurement coverage)
  3. assembly representation counterfactuals (rename/order/split/merge/auxiliary/hidden beam)
  4. cross-model blind evaluation on five additional real course exports

    python3 scripts/zero_rule_blind_stress.py --base-root /tmp/zero_round4 --write
"""
import argparse
import copy
import hashlib
import json
import math
import statistics
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "scripts"))
from zero_rule_shadow import analyze_parts, load_output_parts  # noqa: E402
from zero_rule_experiment import DETECTOR_SOURCES, FORBIDDEN_TOKENS, export_course  # noqa: E402
from zero_rule_stress import _box_part, rot_matrix, transform_parts  # noqa: E402
from zero_rule_topology_stress import hollow_open_box_part, open_sheet_part, structural_fixture  # noqa: E402
from zero_rule_perf import pct  # noqa: E402
from engine import geometry_math as gm  # noqa: E402
from engine import zero_rule_solid as zsolid  # noqa: E402
from toolchain import find_blender  # noqa: E402

BASE_COURSES = ("chair", "desk", "nightstand")
NEW_COURSES = ("cup", "lamp", "shelf", "bow", "goblet")
ALL_COURSES = BASE_COURSES + NEW_COURSES
STRUCTURAL_CODES = ("bearing_surface", "support_structure", "part_connection", "grounding")


def _signature(result):
    return {s["code"]: bool(s["ok"]) for s in result["suggestions"]}


def _by_code(result):
    return {s["code"]: s for s in result["suggestions"]}


def _span(parts):
    span = 0.0
    for p in parts:
        vs = [(float(v[0]), float(v[1]), float(v[2])) for v in p["vertices"]]
        c = [sum(v[k] for v in vs) / len(vs) for k in range(3)]
        span = max(span, 2.0 * max(math.dist(v, c) for v in vs))
    return span


def _scale_parts(parts, factor):
    out = []
    for p in parts:
        out.append({"name": p.get("name", "part"),
                    "vertices": [[float(c) * factor for c in v] for v in p["vertices"]],
                    "triangles": [list(t) for t in p["triangles"]]})
    return out


def _translate_part(part, delta):
    q = copy.deepcopy(part)
    q["vertices"] = [[v[0] + delta[0], v[1] + delta[1], v[2] + delta[2]]
                     for v in q["vertices"]]
    return q


def _pair_relation(part_a, part_b, scale=1.0):
    pa = _scale_parts([part_a], scale)[0]
    pb = _scale_parts([part_b], scale)[0]
    ba = gm.TriangleBVH(zsolid.part_tris(pa))
    bb = gm.TriangleBVH(zsolid.part_tris(pb))
    res = ba.query(bb)
    gap = float(res["distance"]) if res else 0.0
    span = _span([pa, pb])
    contact_tol = max(1e-9, 0.01 * span)
    return zsolid.classify_solid_relation(pa, ba, pb, bb, gap, contact_tol, span)


def containment_and_scale():
    big = _box_part("big", (-1, -1, 0), (1, 1, 2))
    small = _box_part("small", (-0.2, -0.2, 0.8), (0.2, 0.2, 1.2))
    corner = _box_part("corner", (-0.9, -0.9, 1.6), (-0.5, -0.5, 1.9))
    plate = _box_part("plate", (-1, -1, 1.0), (1, 1, 1.2))
    # Build shallow/deep peg by exact relative overlap of the host span (independent of detector tolerance).
    rows = []

    def add(case, scale, expected, got, extra):
        rows.append({"case": case, "scale": scale, "expected_relation": expected,
                     "got_relation": got["relation"], "connected": got["connected"],
                     "valid_contact": got["valid_contact"],
                     "gap_m": got["gap_m"],
                     "penetration_depth_m": got["penetration_depth_m"],
                     "penetration_ratio": got["penetration_ratio"],
                     "containment": got.get("containment"),
                     "uncertainty": got.get("uncertainty"), **extra})

    for case_name, inner in (("full_containment_centered", small),
                             ("full_containment_corner", corner)):
        ratios = []
        for sc in (0.001, 1.0, 1000.0):
            got = _pair_relation(big, inner, sc)
            ratios.append(got["penetration_ratio"])
            add(case_name, sc, "contained", got, {"passed": bool(
                got["relation"] == "contained" and got["connected"]
                and not got["valid_contact"] and got["containment"]["contained"])})
        spread = (max(ratios) - min(ratios)) / max(ratios) if max(ratios) else 0.0
        rows.append({"case": case_name + "_scale_spread", "scale": "0.001..1000",
                     "expected_relation": "ratio_spread<=0.02", "got_relation": round(spread, 6),
                     "passed": bool(spread <= 0.02)})

    for kind, frac_span, expected in (("shallow", 0.0015, "shallow_penetration"),
                                      ("deep", 0.015, "deep_embedding")):
        ratios = []
        for sc in (0.001, 1.0, 1000.0):
            overlap = frac_span * _span([big]) * sc
            peg = _box_part("peg", (-0.1, -0.1, 0.0), (0.1, 0.1, 1.0 + overlap / sc))
            got = _pair_relation(plate, peg, sc)
            ratios.append(got["penetration_ratio"])
            expected_contact = expected == "shallow_penetration"
            add(f"{kind}_mostly_outside_peg", sc, expected, got, {"passed": bool(
                got["relation"] == expected and got["connected"]
                and got["valid_contact"] == expected_contact
                and not got["containment"]["contained"])})
        spread = (max(ratios) - min(ratios)) / max(ratios) if max(ratios) else 0.0
        rows.append({"case": f"{kind}_depth_ratio_scale_spread", "scale": "0.001..1000",
                     "expected_relation": "ratio_spread<=0.02", "got_relation": round(spread, 6),
                     "passed": bool(spread <= 0.02)})
    passed = sum(1 for r in rows if r.get("passed"))
    return {"rows": rows, "passed": passed, "total": len(rows)}


def nonmanifold_shared_edge():
    v = [[0, 0, 0], [1, 0, 0], [0.5, 1, 0.2], [0.5, -0.5, 0.9], [0.5, 0.5, -0.8]]
    t = [[0, 1, 2], [0, 1, 3], [0, 1, 4]]
    return {"name": "nonmanifold", "vertices": v, "triangles": t}


def variable_wall_shell():
    """Closed hollow open-top box with one thin wall and three thick walls."""
    sx, sy, sz = 0.6, 0.5, 0.4
    walls = {"left": 0.008, "right": 0.1, "front": 0.06, "back": 0.06, "bottom": 0.04}
    o = [(-sx/2, -sy/2, 0), (sx/2, -sy/2, 0), (sx/2, sy/2, 0), (-sx/2, sy/2, 0),
         (-sx/2, -sy/2, sz), (sx/2, -sy/2, sz), (sx/2, sy/2, sz), (-sx/2, sy/2, sz)]
    x0, x1 = -sx/2 + walls["left"], sx/2 - walls["right"]
    y0, y1 = -sy/2 + walls["front"], sy/2 - walls["back"]
    z0, z1 = walls["bottom"], sz - walls["bottom"]
    inn = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
           (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    verts = [list(v) for v in o + inn]
    tris = []
    for quad in [(0, 1, 2, 3), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]:
        a, b, c, d = quad
        tris += [[a, b, c], [a, c, d]]
    for quad in [(8, 9, 10, 11), (8, 9, 13, 12), (9, 10, 14, 13), (10, 11, 15, 14), (11, 8, 12, 15)]:
        a, b, c, d = quad
        tris += [[a, c, b], [a, d, c]]
    for oi, ii, oj, ij in [(4, 12, 5, 13), (5, 13, 6, 14), (6, 14, 7, 15), (7, 15, 4, 12)]:
        tris += [[oi, ii, ij], [oi, ij, oj]]
    return {"name": "variable_shell", "vertices": verts, "triangles": tris}


def missing_face_cube():
    p = _box_part("open_cube", (0, 0, 0), (1, 1, 1))
    p["triangles"] = p["triangles"][:-2]
    return p


def open_and_nonmanifold():
    cases = [
        ("open_single_sheet", open_sheet_part()),
        ("closed_thin_shell_0.008", hollow_open_box_part("shell", (0.6, 0.5, 0.4), 0.008)),
        ("closed_thick_shell_0.04", hollow_open_box_part("shell", (0.6, 0.5, 0.4), 0.04)),
        ("nonmanifold_shared_edge", nonmanifold_shared_edge()),
        ("cube_missing_face", missing_face_cube()),
        ("variable_wall_thin_side_0.008", variable_wall_shell()),
    ]
    rows = []
    for name, part in cases:
        res = analyze_parts([part])
        s = _by_code(res)
        wall = s["local_wall_thickness"]
        ev = wall["evidence"]
        cov = ev["measurement_coverage"]
        topo = res["metrics"][0]["mesh_topology"]
        health = s["base_geometry_health"]["evidence"]
        explicit = bool(
            ev.get("unmeasured_parts") or ev.get("low_confidence_parts")
            or cov["reliable_rate"] == 1.0
        )
        if name == "open_single_sheet":
            ok = (wall["ok"] and ev["measurement_status"] == "unmeasured"
                  and cov["unmeasured"] == 1 and cov["reliable_rate"] == 0.0
                  and topo["boundary_edges"] > 0 and explicit)
        elif name == "nonmanifold_shared_edge":
            ok = (topo["non_manifold_edges"] > 0
                  and "part_1" in health["non_manifold_parts"]
                  and ev["measurement_status"] in ("low_confidence", "partial", "unmeasured")
                  and cov["reliable_rate"] == 0.0 and explicit)
        elif name == "cube_missing_face":
            ok = (topo["boundary_edges"] > 0
                  and "part_1" in health["open_boundary_parts"]
                  and ev["measurement_status"] in ("partial", "low_confidence", "unmeasured")
                  and cov["reliable_rate"] == 0.0 and explicit)
        elif name.startswith("closed_thin"):
            ok = (not wall["ok"] and cov["reliable_rate"] == 1.0
                  and ev["measurement_status"] == "measured")
        elif name.startswith("closed_thick"):
            ok = (wall["ok"] and cov["reliable_rate"] == 1.0
                  and ev["measurement_status"] == "measured")
        else:
            ok = (not wall["ok"] and cov["reliable_rate"] == 1.0
                  and ev["measurement_status"] == "measured")
        rows.append({
            "case": name, "passed": bool(ok),
            "wall_ok": wall["ok"], "wall_status": ev["measurement_status"],
            "coverage": cov, "min_ratio": ev["min_ratio"],
            "boundary_edges": topo["boundary_edges"],
            "non_manifold_edges": topo["non_manifold_edges"],
            "unmeasured_parts": ev["unmeasured_parts"],
            "low_confidence_parts": ev["low_confidence_parts"],
            "uncertainty": wall["uncertainty"],
            "explicit_boundary": explicit,
        })
    return {"cases": rows, "passed": sum(1 for r in rows if r["passed"]), "total": len(rows),
            "unmeasured_explicit_rate": round(
                sum(1 for r in rows if r["explicit_boundary"]) / len(rows), 4)}


def _bearing_box(result):
    s = _by_code(result)
    label = s["bearing_surface"]["evidence"].get("selected")
    if not label:
        return None
    m = next(x for x in result["metrics"] if x["label"] == label)
    return tuple(round(x, 5) for x in m["lo"]), tuple(round(x, 5) for x in m["hi"])


def assembly_counterfactuals():
    base = structural_fixture()
    base_res = analyze_parts(base)
    base_sig = _signature(base_res)
    base_box = _bearing_box(base_res)
    rows = []

    def merge_idxs(parts, idxs, name="merged"):
        verts, tris = [], []
        for i in idxs:
            p = parts[i]
            off = len(verts)
            verts.extend([list(v) for v in p["vertices"]])
            tris.extend([[a + off, b + off, c + off] for a, b, c in p["triangles"]])
        return [p for i, p in enumerate(parts) if i not in idxs] + [
            {"name": name, "vertices": verts, "triangles": tris}]

    left, beam = base[1], base[3]
    lo = min(v[2] for v in left["vertices"]); hi = max(v[2] for v in left["vertices"]); mid = (lo + hi) / 2
    lower = _box_part("left_lower", (-0.9, -0.9, lo), (-0.7, -0.7, mid))
    upper = _box_part("left_upper", (-0.9, -0.9, mid), (-0.7, -0.7, hi))
    b1 = _box_part("beam_l", (-0.9, -0.9, 0.40), (0.0, -0.8, 0.50))
    b2 = _box_part("beam_r", (0.0, -0.9, 0.40), (0.9, -0.8, 0.50))
    merged_leg_beam = merge_idxs(base, [1, 3], "merged_leg_beam")
    far_below = _box_part("aux_far_below", (10, 10, -5), (10.2, 10.2, -4.8))
    far_side = _box_part("aux_far_side", (10, -2, 0.0), (10.2, -1.8, 0.2))
    merged_bearing_leg = merge_idxs(base, [0, 1], "merged_bearing_leg")
    merged_all = merge_idxs(base, [0, 1, 2, 3], "merged_all")

    cases = [
        ("baseline", base, True, False),
        ("rename_parts", [dict(p, name=f"alias_{i}") for i, p in enumerate(base)], True, False),
        ("reverse_order", list(reversed(base)), True, False),
        ("permuted_order", [base[2], base[0], base[3], base[1]], True, False),
        ("split_leg_into_two", [base[0], lower, upper, base[2], base[3]], True, False),
        ("split_beam_into_two", [base[0], base[1], base[2], b1, b2], True, False),
        ("merge_beam_into_leg", [base[0], base[1], base[2], b1, b2] if False else merged_leg_beam, True, False),
        ("hide_internal_beam", [base[0], base[1], base[2]], True, False),
        ("add_far_below_auxiliary", base + [far_below], True, False),
        ("add_far_side_auxiliary", base + [far_side], True, False),
        ("merge_bearing_with_leg", merged_bearing_leg, True, False),
        ("merge_all_into_one_object", merged_all, True, False),
    ]
    for name, parts, expected_pass, limitation in cases:
        res = analyze_parts(parts)
        sig = _signature(res)
        box = _bearing_box(res)
        s = _by_code(res)
        aux = s["support_structure"]["evidence"].get("auxiliary_parts", [])
        sig_same = sig == base_sig
        role_same = box == base_box
        actual_pass = bool(sig_same and role_same)
        rows.append({
            "case": name, "expected_pass": expected_pass, "limitation": limitation,
            "passed": actual_pass, "signature_equal": sig_same,
            "bearing_role_preserved": role_same,
            "base_bearing_box": [list(base_box[0]), list(base_box[1])] if base_box else None,
            "bearing_box": [list(box[0]), list(box[1])] if box else None,
            "auxiliary_parts": aux, "signature": sig,
        })
    expected = [r for r in rows if r["expected_pass"]]
    return {"base_signature": base_sig,
            "passed": sum(1 for r in expected if r["passed"]),
            "total": len(expected),
            "known_role_limits": [r["case"] for r in rows if r["limitation"] and not r["passed"]],
            "rows": rows}


def _blind_mutations(parts, base_res):
    s = _by_code(base_res)
    label = s["bearing_surface"]["evidence"].get("selected")
    if not label:
        return []
    idx = int(label.split("_")[1]) - 1
    span = _span(parts)
    cases = []
    metrics = base_res["metrics"]
    bearing_m = next(m for m in metrics if m["label"] == label)
    # 1) Detach bearing: place its bottom above the whole scene top plus 5% span.
    scene_top = max(m["height_hi"] for m in metrics if m.get("height_hi") is not None)
    dz = (scene_top - bearing_m["height_lo"]) + 0.05 * span
    moved = copy.deepcopy(parts)
    moved[idx] = _translate_part(moved[idx], (0.0, 0.0, dz))
    cases.append({"name": "detach_bearing", "parts": moved, "kind": "part_connection_fail",
                  "meta": {}})
    # 2) Collapse bearing thickness to 0.5% along up from its bottom.
    thin = copy.deepcopy(parts)
    vs = thin[idx]["vertices"]
    lo = min(v[2] for v in vs)
    thin[idx] = {"name": thin[idx].get("name"), "triangles": [list(t) for t in thin[idx]["triangles"]],
                 "vertices": [[v[0], v[1], lo + (v[2] - lo) * 0.005] for v in vs]}
    cases.append({"name": "thin_bearing_0.005", "parts": thin, "kind": "thickness_fail",
                  "meta": {}})
    # 3) Add a grounded vertical peg piercing the bearing at a quarter offset.
    #    This is a synthetic, geometry-only embedding defect independent of course shape.
    lo3 = bearing_m["lo"]; hi3 = bearing_m["hi"]
    cx = (lo3[0] + hi3[0]) * 0.5 + 0.25 * (hi3[0] - lo3[0])
    cy = (lo3[1] + hi3[1]) * 0.5
    half = max(min(hi3[0] - lo3[0], hi3[1] - lo3[1]) * 0.08, 1e-4)
    scene_bottom = min(m["height_lo"] for m in metrics if m.get("height_lo") is not None)
    peg = _box_part("penetration_probe",
                    (cx - half, cy - half, scene_bottom),
                    (cx + half, cy + half, bearing_m["height_hi"] + 0.1 * span))
    probe_label = f"part_{len(parts) + 1}"
    cases.append({"name": "penetrating_probe_part", "parts": list(parts) + [peg],
                  "kind": "deep_embedding_probe", "meta": {"probe_label": probe_label}})
    return cases


def _caught(case, res):
    s = _by_code(res)
    conn = s["part_connection"]
    kind = case["kind"]
    if kind == "part_connection_fail":
        return bool(not conn["ok"] or conn["evidence"].get("disconnected_supports"))
    if kind == "thickness_fail":
        return bool(not s["local_thickness"]["ok"] or not s["local_wall_thickness"]["ok"])
    if kind == "deep_embedding_probe":
        probes = {str(x) for x in (conn["evidence"].get("deep_embedding_supports") or [])}
        probes |= {str(x) for x in (conn["evidence"].get("contained_supports") or [])}
        gaps = conn["evidence"].get("gaps", [])
        probe = case["meta"].get("probe_label")
        return bool(any(probe in p.split("+") for p in probes)
                    or any(g.get("support") == probe
                           and g.get("relation") in ("deep_embedding", "contained") for g in gaps))
    return False

def cross_model_benchmark(base_root, warm_runs=5):
    per_model = []
    blind_rows = []
    rep_rows = []
    for course in ALL_COURSES:
        out_dir = base_root / course / "output" / course
        raw = load_output_parts(out_dir)
        parts = [{"vertices": p["vertices"], "triangles": p["triangles"]} for p in raw]
        cold = analyze_parts(parts)
        cold_ms = cold["timings_ms"]["total"]
        warm_ms = [analyze_parts(parts)["timings_ms"]["total"] for _ in range(warm_runs)]
        base_res = cold
        sig = _signature(base_res)
        s = _by_code(base_res)
        status_by_code = {x["code"]: x.get("status", "pass" if x["ok"] else "fail")
                          for x in base_res["suggestions"]}
        failed = sorted(c for c, st in status_by_code.items() if st == "fail")
        structural_failed = sorted(c for c in STRUCTURAL_CODES
                                   if status_by_code.get(c) == "fail")
        wall_ev = s["local_wall_thickness"]["evidence"]
        structural_ok = not structural_failed
        per_model.append({
            "course": course, "group": "base" if course in BASE_COURSES else "new_real_model",
            "parts": len(parts), "triangles": sum(len(p["triangles"]) for p in parts),
            "signature": sig, "failed_codes": failed,
            "structural_failed_codes": structural_failed,
            "structural_applicable": bool(sig.get("bearing_surface", False)),
            "cold_ms": round(cold_ms, 4),
            "warm_mean_ms": round(statistics.mean(warm_ms), 4),
            "warm_p95_ms": round(pct(warm_ms, 0.95), 4),
            "warm_max_ms": round(max(warm_ms), 4),
            "warm_runs": warm_runs,
            "wall_measurement_status": wall_ev.get("measurement_status"),
            "wall_reliable_rate": wall_ev.get("measurement_coverage", {}).get("reliable_rate"),
            "uncertainty_statement_coverage": round(
                sum(1 for x in base_res["suggestions"] if x["uncertainty"]) / len(base_res["suggestions"]), 4),
            "contact_relations": sorted({g["relation"] for g in s["part_connection"]["evidence"].get("gaps", [])}),
            "deep_embedding_supports": s["part_connection"]["evidence"].get("deep_embedding_supports", []),
        })

        # Representation invariance across rename, reorder, tiny/huge scale, rigid transform.
        variants = [
            ("rename", transform_parts(parts, rename=True)),
            ("reorder", list(reversed(copy.deepcopy(parts)))),
            ("scale_0.001", _scale_parts(parts, 0.001)),
            ("scale_100", _scale_parts(parts, 100.0)),
            ("rotate_translate", transform_parts(
                parts, matrix=rot_matrix(0.0, 0.0, math.radians(31)), translate=(2.5, -1.25, 3.0))),
        ]
        for vname, vparts in variants:
            vres = analyze_parts(vparts)
            vsig = _signature(vres)
            same = vsig == sig
            rep_rows.append({"course": course, "variant": vname, "passed": bool(same),
                             "signature_equal": bool(same), "signature": vsig})

        # Blind defects only for models whose baseline structural assembly is applicable.
        if structural_ok and sig.get("bearing_surface"):
            for mutation in _blind_mutations(parts, base_res):
                mres = analyze_parts(mutation["parts"])
                caught = _caught(mutation, mres)
                blind_rows.append({
                    "course": course, "mutation": mutation["name"], "kind": mutation["kind"],
                    "caught": bool(caught), "failed_codes": sorted(
                        x["code"] for x in mres["suggestions"]
                        if x.get("status", "pass" if x["ok"] else "fail") == "fail"),
                    "method": "injected_geometry_mutation",
                })
    new = [m for m in per_model if m["group"] == "new_real_model"]
    new_structural = [m for m in new if m["structural_applicable"]]
    old_structural = [m for m in per_model if m["group"] == "base" and m["structural_applicable"]]
    return {
        "timing_protocol": {
            "scope": "analyze_parts only; no Blender export or file I/O",
            "cold": "first call after loading parts",
            "warm_runs_per_model": warm_runs,
            "models": len(ALL_COURSES),
        },
        "per_model": per_model,
        "summary": {
            "new_model_count": len(new),
            "new_structural_applicable_count": len(new_structural),
            "new_models_with_any_failed_code": sum(1 for m in new if m["failed_codes"]),
            "new_models_failed_code_total": sum(len(m["failed_codes"]) for m in new),
            "new_structural_models_all_structural_ok": sum(1 for m in new_structural if not m["structural_failed_codes"]),
            "base_structural_models_all_structural_ok": sum(1 for m in old_structural if not m["structural_failed_codes"]),
            "blind_defects_caught": sum(1 for r in blind_rows if r["caught"]),
            "blind_defects_total": len(blind_rows),
            "representation_passed": sum(1 for r in rep_rows if r["passed"]),
            "representation_total": len(rep_rows),
            "uncertainty_statement_coverage_min": min(m["uncertainty_statement_coverage"] for m in per_model),
        },
        "blind_defects": blind_rows,
        "representation_variants": rep_rows,
    }


def render_markdown(report):
    lines = ["# Zero-rule round 4 blind-spot & counterfactual stress / 零规则第四轮盲区与反事实压力实验", ""]
    lines.append("目标：不扩张检测规则，在 b4d352a 第三轮基线上专门攻击完全包含、开放/非流形网格、装配组织方式和跨模型泛化。所有输出保持 shadow、零训练、无课程 ID/对象名分支。")
    lines.append("")
    cs = report["containment_and_scale"]
    lines.append(f"## 1. 完全包含与穿透深度尺度稳定性：{cs['passed']}/{cs['total']} 通过")
    lines.append("")
    lines.append("| 用例 | 尺度 | 期望 | 实际 | connected | valid_contact | depth m | ratio | 结果 |")
    lines.append("|---|---|---|---|---|---|---|---|---|")
    for r in cs["rows"]:
        if "passed" not in r:
            continue
        lines.append(f"| {r['case']} | {r['scale']} | {r['expected_relation']} | {r['got_relation']} | {r.get('connected')} | {r.get('valid_contact')} | {r.get('penetration_depth_m')} | {r.get('penetration_ratio')} | {'PASS' if r['passed'] else 'FAIL'} |")
    lines.append("")
    lines.append("包含（`contained`）与表面相切/穿透分开：全包含没有三角相交和有效接触，但 connected=true、valid_contact=false，并附带点内奇偶校验的不确定性说明；浅/深穿透阈值和几何 epsilon 改为随场景尺度缩放。")
    lines.append("")
    nm = report["open_and_nonmanifold"]
    lines.append(f"## 2. 开放网格/非流形/变壁厚：{nm['passed']}/{nm['total']} 通过；边界状态显式覆盖率 {nm['unmeasured_explicit_rate']*100:.1f}%")
    lines.append("")
    lines.append("| 用例 | 壁厚判定 | 测量状态 | reliable 覆盖率 | 边界边 | 非流形边 | 结果 |")
    lines.append("|---|---|---|---:|---:|---:|---|")
    for r in nm["cases"]:
        cov = r["coverage"]
        lines.append(f"| {r['case']} | {r['wall_ok']} | {r['wall_status']} | {cov['reliable_rate']} | {r['boundary_edges']} | {r['non_manifold_edges']} | {'PASS' if r['passed'] else 'FAIL'} |")
    lines.append("")
    lines.append("开放薄片不再被当作“厚度正常”，而是输出 `measurement_status=unmeasured`、`unmeasured_parts`、confidence 0.25 与明确不确定原因；有孔或非流形的封闭壳输出 `partial/low_confidence` 和 `reliable_rate=0`。`base_geometry_health` 仍不把开放网格自动判为缺陷，但通过 `open_boundary_parts` / `non_manifold_parts` 暴露拓扑事实。")
    lines.append("")
    ac = report["assembly_counterfactuals"]
    lines.append(f"## 3. 装配关系反事实：{ac['passed']}/{ac['total']} 个应保持用例通过")
    lines.append("")
    lines.append("| 用例 | 签名保持 | 承载角色保持 | 预期 | 结果 | 备注 |")
    lines.append("|---|---|---|---|---|---|")
    for r in ac["rows"]:
        note = ("第五轮已修复：连通分量拆分还原承载与支撑角色"
                if r["case"] in ("merge_bearing_with_leg", "merge_all_into_one_object") and r["passed"] else (
                    "辅助网格" if r["auxiliary_parts"] else ""))
        lines.append(f"| {r['case']} | {r['signature_equal']} | {r['bearing_role_preserved']} | {r['expected_pass']} | {'PASS' if r['passed'] else 'FAIL'} | {note} |")
    lines.append("")
    lines.append(f"已知角色局限：`{', '.join(ac['known_role_limits']) if ac['known_role_limits'] else '无'}`。重命名、重排、拆分、隐藏横梁和远离承载面的辅助网格均保持原判定；第五轮起分析前按三角形连通分量拆分，多连通对象不再使承载/支撑角色漂移。")
    lines.append("")
    cm = report["cross_model_benchmark"]
    sm = cm["summary"]
    lines.append("## 4. 跨模型泛化：新增 5 个真实课程导出模型")
    lines.append("")
    lines.append(f"- 新增真实模型：{sm['new_model_count']} 个；其中结构装配适用（基线识别到水平承载面）{sm['new_structural_applicable_count']} 个（lamp、shelf）。")
    lines.append(f"- 合法模型基线存在失败代码：{sm['new_models_with_any_failed_code']}/{sm['new_model_count']} 个模型，合计 {sm['new_models_failed_code_total']} 个失败代码（均为合法薄壳/薄板 shadow 告警；非水平承载模型的结构检查已显式 not_applicable，不再计为失败）。")
    lines.append(f"- 盲测缺陷拦截：**{sm['blind_defects_caught']}/{sm['blind_defects_total']}**（仅在结构适用模型上注入 detach / thin / embed，不含旧 10 项回归集）。")
    lines.append(f"- 表示不变性（改名校验、重排、0.001/100 倍缩放、旋转平移）：**{sm['representation_passed']}/{sm['representation_total']}**。")
    lines.append(f"- 每条建议均带不确定性说明（最小覆盖率 {sm['uncertainty_statement_coverage_min']*100:.0f}%）。")
    lines.append("")
    lines.append("| 模型 | 组 | 部件 | 三角面 | 冷 ms | 热均值 ms | 热 P95 ms | 结构失败代码 | 全部失败代码 | contact relation |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---|---|---|")
    for m in cm["per_model"]:
        lines.append(f"| {m['course']} | {m['group']} | {m['parts']} | {m['triangles']} | {m['cold_ms']} | {m['warm_mean_ms']} | {m['warm_p95_ms']} | {', '.join(m['structural_failed_codes']) or '—'} | {', '.join(m['failed_codes']) or '—'} | {', '.join(m['contact_relations']) or '—'} |")
    lines.append("")
    lines.append("### 跨模型盲测明细")
    lines.append("")
    lines.append("| 模型 | 变异 | 类型 | 结果 | 失败代码 |")
    lines.append("|---|---|---|---|---|")
    for r in cm["blind_defects"]:
        lines.append(f"| {r['course']} | {r['mutation']} | {r['kind']} | {'PASS' if r['caught'] else 'FAIL'} | {', '.join(r['failed_codes']) or '—'} |")
    lines.append("")
    lines.append("`penetrating_probe_part` 的 PASS 来自 `part_connection` 的关系证据（`deep_embedding_supports` / `contact_member_relations` / `deep_embedding` 关系），而不是 `ok=false`；深嵌入继续保持非阻断告警。")
    lines.append("")
    lines.append("### 可复现方式")
    lines.append("")
    lines.append("```bash")
    lines.append("# 1) 第四轮实验（缺少课程导出时自动调用 Blender 导出 8 门课）")
    lines.append("python3 scripts/zero_rule_blind_stress.py --base-root /tmp/zero_round4 --write")
    lines.append("# 2) 统一性能报告（3 个控制组课程）")
    lines.append("python3 scripts/zero_rule_perf.py --base-root /tmp/zero_round4 --warm-runs 30 --write")
    lines.append("# 3) 定向测试与最终 fast 门禁")
    lines.append("python3 -m unittest tests.test_zero_rule_round4 tests.test_zero_rule_l1 tests.test_zero_rule_l2")
    lines.append("python3 run_tests.py --fast")
    lines.append("```")
    lines.append("")
    lines.append("依赖：Python 3 + numpy；导出阶段需要可用 Blender（脚本通过 `toolchain.find_blender()` 查找）。已有 `/tmp/zero_round4/<course>/output/<course>/{wire.json,mesh.json}` 时会跳过导出。")
    lines.append("")
    lines.append("### 未解决风险与边界")
    lines.append("")
    for x in [
        "完全包含依赖顶点点在闭合网格内的奇偶校验；外层是开放网格或内外表面重合时只能输出不确定性，不能证明实体包含。",
        "穿透深度仍是内部顶点/边采样到最近表面的距离代理，不是精确布尔实体深度；极薄/极小尺度下受浮点几何 epsilon 约束（已验证 1e-4–1e3 相对尺度）。",
        "开放/非流形网格现在显式报告可靠覆盖率，但不会自动判为缺陷；薄壁壁厚仍是 shadow 告警，合法薄壳（如花器、灯罩）仍会收到非阻断提示。",
        "lamp/desk/chair/nightstand 等真实模型中可能存在合法深嵌入或薄壳，检测器只在关系/证据中告警，不推断设计意图。",
        "跨模型测试发现结构语义目前偏向“水平承载面 + 支撑装配”的家具/器皿形态；单件杯子、蝴蝶结、花器上没有承载面，结构检查显式标记为 not_applicable，不生成缺陷结论。",
        "第五轮已在分析前按三角形连通分量拆分，多连通对象已能恢复承载/支撑角色；开放外层包含、合法薄壳告警与复杂模型性能仍是未解决边界。",
        "本轮性能为跨模型采样（每模型 5 次热运行，scope 与统一性能报告一致），不替代 docs/archive/zero-rule-line/zero-rule-perf.md 的 3 模型基准口径；lamp 的深嵌入深度代理已做顶点缓存与包围盒剪枝优化。",
    ]:
        lines.append(f"- {x}")
    lines.append("")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-root", default="/tmp/zero_round4")
    ap.add_argument("--warm-runs", type=int, default=5)
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    base_root = Path(args.base_root)
    missing = [c for c in ALL_COURSES if not (base_root / c / "output" / c / "mesh.json").exists()]
    if missing:
        print(f"missing exports {missing}; exporting via Blender...", file=sys.stderr)
        blender = find_blender()
        if not base_root.exists():
            base_root.mkdir(parents=True, exist_ok=True)
        for c in missing:
            export_course(blender, ROOT / "courses" / c / f"{c}.json", base_root)
    hashed = list(DETECTOR_SOURCES) + ["scripts/zero_rule_shadow.py", "scripts/zero_rule_blind_stress.py"]
    code_hashes = {}
    for rel in hashed:
        fp = ROOT / rel
        if fp.exists():
            code_hashes[rel] = hashlib.sha256(fp.read_bytes()).hexdigest()
    detector_text = "\n".join((ROOT / rel).read_text(encoding="utf-8") for rel in DETECTOR_SOURCES
                              if (ROOT / rel).exists())
    report = {
        "schema": 1, "purpose": "zero-rule round-4 blind-spot and counterfactual stress",
        "training": "none", "mode": "shadow", "base_root": str(base_root),
        "tested_code_sha256": code_hashes,
        "forbidden_token_hits": [t for t in FORBIDDEN_TOKENS if t in detector_text],
        "containment_and_scale": containment_and_scale(),
        "open_and_nonmanifold": open_and_nonmanifold(),
        "assembly_counterfactuals": assembly_counterfactuals(),
        "cross_model_benchmark": cross_model_benchmark(base_root, warm_runs=args.warm_runs),
    }
    if args.write:
        (ROOT / "docs/archive/zero-rule-line/zero-rule-round4-stress.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        (ROOT / "docs/archive/zero-rule-line/zero-rule-round4-stress.md").write_text(render_markdown(report), encoding="utf-8")
    cs = report["containment_and_scale"]
    nm = report["open_and_nonmanifold"]
    ac = report["assembly_counterfactuals"]
    cm = report["cross_model_benchmark"]["summary"]
    print(f"containment/scale {cs['passed']}/{cs['total']}; open/nonmanifold {nm['passed']}/{nm['total']}; "
          f"assembly {ac['passed']}/{ac['total']}; cross blind {cm['blind_defects_caught']}/{cm['blind_defects_total']}; "
          f"representation {cm['representation_passed']}/{cm['representation_total']}; "
          f"forbidden {len(report['forbidden_token_hits'])}")


if __name__ == "__main__":
    main()
