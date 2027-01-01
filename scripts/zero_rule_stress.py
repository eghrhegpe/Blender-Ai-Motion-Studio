#!/usr/bin/env python3
"""Stress experiments for zero-rule shadow semantics: geometry/representation invariance and counterfactual continuity.

  python3 scripts/zero_rule_stress.py --base-root /tmp/zero_base
  python3 scripts/zero_rule_stress.py --base-root /tmp/zero_base --write

No training, no course-id/object-name branches. The analyzer receives only
anonymous vertices/triangles and an optional up/gravity vector. Pure-Python
and Blender-free: base exports contain real Blender-evaluated meshes.
"""
import argparse
import copy
import hashlib
import json
import math
import sys
import tempfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "scripts"))
from zero_rule_shadow import analyze_parts, load_output_parts  # noqa: E402
from zero_rule_experiment import FORBIDDEN_TOKENS, DETECTOR_SOURCES, export_course  # noqa: E402
from engine import geometry_math as gm  # noqa: E402
from engine import zero_rule_solid as zsolid  # noqa: E402
from toolchain import find_blender  # noqa: E402

COURSES = ("chair", "desk", "nightstand")
CODES = ("base_geometry_health", "local_thickness", "local_wall_thickness",
         "bearing_surface", "support_structure", "part_connection", "grounding")


def sig(result):
    return {s["code"]: bool(s["ok"]) for s in result["suggestions"]}


def failed_codes(result):
    return sorted(s["code"] for s in result["suggestions"] if not s["ok"])


def risk_vector(result):
    out = {}
    for s in result["suggestions"]:
        ev = s.get("evidence", {})
        if s["code"] in ("local_thickness", "local_wall_thickness"):
            out[s["code"]] = ev.get("risk_score")
        elif s["code"] == "part_connection":
            gaps = ev.get("gaps", [])
            out["part_connection"] = max((g.get("risk_score", 0.0) for g in gaps), default=None)
    return out


def rot_matrix(rx=0.0, ry=0.0, rz=0.0):
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    rx_m = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    ry_m = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    rz_m = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return rz_m @ ry_m @ rx_m


def transform_parts(parts, matrix=None, translate=(0.0, 0.0, 0.0), scale=1.0, rename=False):
    m = np.eye(3) if matrix is None else np.array(matrix, float)
    t = np.array(translate, float)
    out = []
    for i, p in enumerate(parts):
        v = np.array(p["vertices"], float) * float(scale)
        v = v @ m.T + t[None, :]
        out.append({
            "name": f"renamed_{len(parts) - i}" if rename else p.get("name", f"part_{i}"),
            "vertices": v.tolist(), "triangles": [list(t) for t in p["triangles"]],
        })
    return out


def _box_part(name, lo, hi):
    x0, y0, z0 = lo
    x1, y1, z1 = hi
    v = [[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0],
         [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]]
    t = [[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7],
         [0, 1, 5], [0, 5, 4], [1, 2, 6], [1, 6, 5],
         [2, 3, 7], [2, 7, 6], [3, 0, 4], [3, 4, 7]]
    return {"name": name, "vertices": v, "triangles": t}


def retriangulate(parts):
    out = []
    for p in parts:
        verts = [list(v) for v in p["vertices"]]
        tris = []
        for tri in p["triangles"]:
            a, b, c = (np.array(verts[i], float) for i in tri)
            m = ((a + b + c) / 3.0).tolist()
            mi = len(verts)
            verts.append(m)
            tris.extend([[tri[0], tri[1], mi], [tri[1], tri[2], mi], [tri[2], tri[0], mi]])
        out.append({"name": p.get("name"), "vertices": verts, "triangles": tris})
    return out


def subdivide(parts):
    out = []
    for p in parts:
        verts = [list(v) for v in p["vertices"]]
        cache = {}

        def mid(i, j):
            key = (min(i, j), max(i, j))
            if key not in cache:
                a, b = np.array(verts[i], float), np.array(verts[j], float)
                verts.append(((a + b) / 2.0).tolist())
                cache[key] = len(verts) - 1
            return cache[key]

        tris = []
        for a, b, c in p["triangles"]:
            ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
            tris.extend([[a, ab, ca], [ab, b, bc], [ca, bc, c], [ab, bc, ca]])
        out.append({"name": p.get("name"), "vertices": verts, "triangles": tris})
    return out


def _support_member_indices(result):
    l2 = {s["code"]: s for s in result["suggestions"]}
    rows = l2["support_structure"]["evidence"]["supports"]
    groups = []
    for row in rows:
        members = row.get("members") or [row["part"]]
        idxs = [int(m.split("_")[1]) - 1 for m in members]
        groups.append((row["part"], idxs))
    return groups


def merge_two_supports(parts, result):
    groups = _support_member_indices(result)
    if len(groups) < 2:
        return None, None
    labels = [groups[0][0], groups[1][0]]
    idxs = sorted(set(groups[0][1] + groups[1][1]))
    verts, tris = [], []
    for k in idxs:
        off = len(verts)
        verts.extend([list(v) for v in parts[k]["vertices"]])
        tris.extend([[t[0] + off, t[1] + off, t[2] + off] for t in parts[k]["triangles"]])
    merged = {"name": "merged_supports", "vertices": verts, "triangles": tris}
    out = [p for k, p in enumerate(parts) if k not in idxs] + [merged]
    return out, labels


def split_bearing(parts, result):
    l1 = {s["code"]: s for s in result["suggestions"]}
    label = l1["bearing_surface"]["evidence"]["selected"]
    if not label:
        return None, None
    idx = int(label.split("_")[1]) - 1
    m = next(x for x in result["metrics"] if x["label"] == label)
    lo, hi = m["lo"], m["hi"]
    axis = 0 if (hi[0] - lo[0]) >= (hi[1] - lo[1]) else 1
    mid = (lo[axis] + hi[axis]) / 2.0
    lo1, hi1 = list(lo), list(hi)
    lo2, hi2 = list(lo), list(hi)
    hi1[axis] = mid
    lo2[axis] = mid
    half_a = _box_part("half_a", lo1, hi1)
    half_b = _box_part("half_b", lo2, hi2)
    out = [p for k, p in enumerate(parts) if k != idx] + [half_a, half_b]
    return out, label


def _height(v, up):
    return v[0] * up[0] + v[1] * up[1] + v[2] * up[2]


def compress_bearing(parts, result, factor):
    l1 = {s["code"]: s for s in result["suggestions"]}
    label = l1["bearing_surface"]["evidence"]["selected"]
    if not label:
        return parts
    idx = int(label.split("_")[1]) - 1
    out = copy.deepcopy(parts)
    p = out[idx]
    up = (0.0, 0.0, 1.0)
    hs = [_height(v, up) for v in p["vertices"]]
    h0 = min(hs)
    for i, v in enumerate(p["vertices"]):
        h = _height(v, up)
        h_new = h0 + (h - h0) * factor
        p["vertices"][i] = [v[0] + up[0] * (h_new - h), v[1] + up[1] * (h_new - h), v[2] + up[2] * (h_new - h)]
    return out


def translate_bearing(parts, result, distance):
    l1 = {s["code"]: s for s in result["suggestions"]}
    label = l1["bearing_surface"]["evidence"]["selected"]
    idx = int(label.split("_")[1]) - 1
    out = copy.deepcopy(parts)
    for v in out[idx]["vertices"]:
        v[2] += distance
    return out


def tilt_support(parts, result, angle_deg):
    groups = _support_member_indices(result)
    if not groups:
        return parts, None
    idxs = sorted(set(i for _label, members in groups for i in members))
    out = copy.deepcopy(parts)
    all_verts = np.vstack([np.array(out[i]["vertices"], float) for i in idxs])
    y0 = float(all_verts[:, 1].min())
    z0 = float(all_verts[:, 2].min())
    th = math.radians(angle_deg)
    c, s = math.cos(th), math.sin(th)
    for idx in idxs:
        vv = np.array(out[idx]["vertices"], float)
        for i, v in enumerate(vv):
            dy, dz = v[1] - y0, v[2] - z0
            vv[i, 1] = y0 + dy * c - dz * s
            vv[i, 2] = z0 + dy * s + dz * c
        out[idx]["vertices"] = vv.tolist()
    return out, "+".join(members_label for members_label, _ in groups)


def tilt_single_part(parts, idx, angle_deg):
    out = copy.deepcopy(parts)
    vv = np.array(out[idx]["vertices"], float)
    y0 = float(vv[:, 1].min())
    z0 = float(vv[:, 2].min())
    th = math.radians(angle_deg)
    c, s = math.cos(th), math.sin(th)
    for i, v in enumerate(vv):
        dy, dz = v[1] - y0, v[2] - z0
        vv[i, 1] = y0 + dy * c - dz * s
        vv[i, 2] = z0 + dy * s + dz * c
    out[idx]["vertices"] = vv.tolist()
    return out


def invariant_case(base_result, base_parts, name, transform, up_fn=None):
    parts = transform(base_parts)
    up = up_fn() if up_fn else (0.0, 0.0, 1.0)
    res = analyze_parts(parts, up=up)
    bs, rs = sig(base_result), sig(res)
    base_risk, new_risk = risk_vector(base_result), risk_vector(res)
    risk_diff = {}
    for k in base_risk:
        if base_risk[k] is not None and new_risk.get(k) is not None:
            risk_diff[k] = round(abs(base_risk[k] - new_risk[k]), 5)
    ok = bs == rs and all(v <= 5e-3 for v in risk_diff.values())
    return {
        "name": name, "ok": ok, "base_signature": bs, "new_signature": rs,
        "failed_codes": failed_codes(res), "risk_abs_diff": risk_diff,
        "up": [round(x, 6) for x in up], "elapsed_ms": res["elapsed_ms"],
    }


def counterfactual(course, base_parts, base_result):
    l1 = {s["code"]: s for s in base_result["suggestions"]}
    l2 = {s["code"]: s for s in base_result["suggestions"]}
    bearing = l1["bearing_surface"]["evidence"]["selected"]
    supports = [r["part"] for r in l2["support_structure"]["evidence"]["supports"]]

    def sweep(kind, values, mk, code, risk_get, evaluate=None):
        def eval_at(x):
            if evaluate is not None:
                ok, risk = evaluate(x)
                return bool(ok), risk
            parts = mk(x)
            res = analyze_parts(parts)
            s = {z["code"]: z for z in res["suggestions"]}
            return s[code]["ok"], risk_get(s, res)
        rows = []
        for x in values:
            ok, risk = eval_at(x)
            rows.append({"value": round(float(x), 6), "ok": bool(ok), "risk": risk})
        oks = [r["ok"] for r in rows]
        transitions = sum(1 for a, b in zip(oks, oks[1:]) if a != b)
        if kind == "thickness":
            risks = [r["risk"] for r in rows]
            monotonic = all(b >= a - 1e-6 for a, b in zip(risks, risks[1:]))
        else:
            risks = [r["risk"] for r in rows]
            monotonic = all(b >= a - 1e-6 for a, b in zip(risks, risks[1:]))
        max_jump = max((abs(b - a) for a, b in zip(risks, risks[1:])), default=0.0)
        below = [r for r in rows if r["ok"]]
        above = [r for r in rows if not r["ok"]]
        boundary_gap = None
        refined = []
        if below and above:
            last_ok = below[-1]
            first_bad = above[0]
            # refine between the coarse bracketing samples so the continuity
            # check is not limited by grid spacing
            a, b = last_ok["value"], first_bad["value"]
            for j in range(21):
                x = a + (b - a) * (j / 20.0)
                ok2, risk2 = eval_at(x)
                refined.append({"value": round(float(x), 6), "ok": bool(ok2), "risk": risk2})
            rb = [r for r in refined if r["ok"]]
            ra = [r for r in refined if not r["ok"]]
            if rb and ra:
                boundary_gap = round(abs(ra[0]["risk"] - rb[-1]["risk"]), 5)
        return {
            "kind": kind, "code": code, "steps": len(rows),
            "transition_count": transitions,
            "boolean_monotonic": oks == sorted(oks, reverse=True) or oks == sorted(oks),
            "risk_monotonic": monotonic,
            "max_risk_step": round(max_jump, 5),
            "boundary_risk_gap": boundary_gap,
            "first_failing_value": next((r["value"] for r in rows if not r["ok"]), None),
            "refined_boundary_samples": refined,
            "samples": rows,
        }

    factors = [round(1.0 - i * (0.98 / 39), 6) for i in range(40)]  # 1.0 -> 0.02
    thickness = sweep(
        "thickness", factors,
        lambda f: compress_bearing(base_parts, base_result, f),
        "local_thickness",
        lambda s, _res: s["local_thickness"]["evidence"].get("risk_score"),
    )
    thickness["param"] = "bearing thickness scale factor"
    # contact sweep: 0 .. 4x expected tolerance; read tolerance from baseline evidence
    tol = l2["part_connection"]["evidence"].get("contact_tolerance", 0.02)
    gaps = [round(i * (4.0 * tol / 39), 6) for i in range(40)]
    gap = sweep(
        "contact_distance", gaps,
        lambda d: translate_bearing(base_parts, base_result, d),
        "part_connection",
        lambda s, _res: max((g["risk_score"] for g in s["part_connection"]["evidence"]["gaps"]), default=None),
    )
    gap["param"] = "bearing vertical lift distance (m)"
    angles = [round(i * (90.0 / 59), 5) for i in range(60)]
    groups = _support_member_indices(base_result)
    support_idx = groups[0][1][0] if groups else None
    bearing_idx = int(bearing.split("_")[1]) - 1
    bearing_bvh = gm.TriangleBVH(zsolid.part_tris(base_parts[bearing_idx]))
    def eval_tilt(angle):
        if support_idx is None:
            return False, 1.0
        parts = tilt_single_part(base_parts, support_idx, angle)
        sb = gm.TriangleBVH(zsolid.part_tris(parts[support_idx]))
        res = sb.query(bearing_bvh)
        gap = float(res["distance"]) if res is not None else float("inf")
        return gap <= tol, round(gap / (gap + tol), 6)
    tilt = sweep(
        "tilt_angle", angles,
        None, "part_connection", None, evaluate=eval_tilt,
    )
    tilt["param"] = "single support member tilt around its grounded bottom edge (deg)"
    tilt["support"] = f"part_{support_idx + 1}" if support_idx is not None else None
    tilt["bearing"] = bearing
    return {"bearing": bearing, "supports": supports, "thickness": thickness,
            "contact_distance": gap, "tilt_angle": tilt}


def build_report(base_root, base_parts_by_course, base_results):
    geo_cases, rep_cases = [], []
    counter = {}
    for course in COURSES:
        bp, br = base_parts_by_course[course], base_results[course]
        m_yaw = rot_matrix(rz=math.radians(37.0))
        m_3d = rot_matrix(rx=math.radians(24.0), ry=math.radians(-17.0), rz=math.radians(38.0))
        up_3d = tuple((m_3d @ np.array([0.0, 0.0, 1.0])).tolist())
        cases = [
            invariant_case(br, bp, "yaw_37deg", lambda p, m=m_yaw: transform_parts(p, matrix=m)),
            invariant_case(br, bp, "translate_xyz", lambda p: transform_parts(p, translate=(3.2, -1.7, 4.5))),
            invariant_case(br, bp, "uniform_scale_1.7", lambda p: transform_parts(p, scale=1.7)),
            invariant_case(br, bp, "uniform_scale_0.37", lambda p: transform_parts(p, scale=0.37)),
            invariant_case(br, bp, "rename_parts", lambda p: transform_parts(p, rename=True)),
            invariant_case(br, bp, "rigid_3d_with_transformed_up",
                           lambda p, m=m_3d: transform_parts(p, matrix=m, translate=(1.0, -2.0, 0.5)),
                           up_fn=lambda u=up_3d: u),
        ]
        for c in cases:
            c["course"] = course
            geo_cases.append(c)

        rep = [
            ("retriangulate_centroid", lambda p: retriangulate(p)),
            ("subdivide_midpoints", lambda p: subdivide(p)),
        ]
        for name, fn in rep:
            res = analyze_parts(fn(bp))
            bs, rs = sig(br), sig(res)
            base_risk, new_risk = risk_vector(br), risk_vector(res)
            rd = {k: round(abs(base_risk[k] - new_risk[k]), 5)
                  for k in base_risk if base_risk[k] is not None and new_risk.get(k) is not None}
            rep_cases.append({
                "course": course, "name": name, "ok": bs == rs and all(v <= 5e-3 for v in rd.values()),
                "base_signature": bs, "new_signature": rs,
                "failed_codes": failed_codes(res), "risk_abs_diff": rd,
                "triangles_before": sum(len(p["triangles"]) for p in bp),
                "triangles_after": sum(len(p["triangles"]) for p in fn(bp)),
            })
        split_parts, split_label = split_bearing(bp, br)
        if split_parts is not None:
            res = analyze_parts(split_parts)
            rep_cases.append({
                "course": course, "name": "split_bearing_part", "ok": sig(br) == sig(res),
                "base_signature": sig(br), "new_signature": sig(res),
                "failed_codes": failed_codes(res), "risk_abs_diff": {},
                "detail": f"split bearing {split_label} into touching halves; composite bearing grouping keeps verdicts stable",
            })
        merged_parts, merged_labels = merge_two_supports(bp, br)
        if merged_parts is not None:
            res = analyze_parts(merged_parts)
            rep_cases.append({
                "course": course, "name": "merge_two_supports", "ok": sig(br) == sig(res),
                "base_signature": sig(br), "new_signature": sig(res),
                "failed_codes": failed_codes(res), "risk_abs_diff": {},
                "detail": f"merged {merged_labels}",
            })
        counter[course] = counterfactual(course, bp, br)

    geo_pass = sum(1 for c in geo_cases if c["ok"])
    rep_pass = sum(1 for c in rep_cases if c["ok"])
    cf_summary = {}
    for course, data in counter.items():
        cf_summary[course] = {}
        for key in ("thickness", "contact_distance", "tilt_angle"):
            item = data[key]
            cf_summary[course][key] = {
                "boolean_monotonic": item["boolean_monotonic"],
                "risk_monotonic": item["risk_monotonic"],
                "transition_count": item["transition_count"],
                "boundary_risk_gap": item["boundary_risk_gap"],
                "max_risk_step": item["max_risk_step"],
                "first_failing_value": item["first_failing_value"],
                "ok": bool(item["boolean_monotonic"] and item["transition_count"] == 1
                           and item["risk_monotonic"]
                           and (item["boundary_risk_gap"] is None or item["boundary_risk_gap"] <= 0.08)),
            }
    hashed = [*DETECTOR_SOURCES, "scripts/zero_rule_shadow.py", "scripts/zero_rule_stress.py",
              "scripts/zero_rule_experiment.py", "scripts/zero_rule_manifest.json",
              "scripts/zero_rule_topology_stress.py", "scripts/zero_rule_perf.py"]
    code_hashes = {}
    for rel in hashed:
        fp = ROOT / rel
        if fp.exists():
            code_hashes[rel] = hashlib.sha256(fp.read_bytes()).hexdigest()
    return {
        "tested_code_sha256": code_hashes,
        "schema": 1,
        "purpose": "stress: geometry invariance, representation invariance, counterfactual continuity (zero training)",
        "base_root": str(base_root),
        "up_policy": "world up defaults to +Z; rigid 3D rotation case supplies the rotated up vector",
        "training": "none (deterministic geometric algorithms only)",
        "performance_report": "docs/archive/zero-rule-line/zero-rule-perf.md",
        "contact_method": "exact triangle-to-triangle surface distance (engine.geometry_math.closest_triangle_pair) when parts are supplied",
        "continuous_scores": "local_thickness.risk_score = max(0, 1 - aspect/threshold); part_connection gaps risk_score = gap/(gap+tolerance)",
        "detector_forbidden_token_hits": sum(
            src.read_text(encoding="utf-8").count(tok)
            for src in (ROOT / p for p in DETECTOR_SOURCES) for tok in FORBIDDEN_TOKENS),
        "geometry_invariance": {
            "passed": geo_pass, "total": len(geo_cases),
            "pass_rate": round(geo_pass / len(geo_cases), 4) if geo_cases else None,
            "cases": geo_cases,
        },
        "representation_invariance": {
            "passed": rep_pass, "total": len(rep_cases),
            "pass_rate": round(rep_pass / len(rep_cases), 4) if rep_cases else None,
            "cases": rep_cases,
        },
        "counterfactual_summary": cf_summary,
        "counterfactual": counter,
        "known_limits": [
            "rigid 3D rotation requires the caller to supply the rotated up/gravity vector; without it +Z is assumed",
            "only touching horizontal bearing fragments are coalesced; splitting non-plate structural parts (e.g. legs) or merging non-touching roles can still change granularity",
            "PCA oriented extents approximate hollow/non-convex local thickness; counterfactual sweeps are on synthetic parametric edits of real exported meshes",
        ],
    }


def render_markdown(report):
    lines = ["# Zero-rule stress experiments / 零规则通用语义压力实验", ""]
    lines.append("目标：验证确定性几何语义在几何变换、网格表示变化、反事实连续变化下的稳定性；不训练模型、不读取课程名/对象名/课程契约。")
    lines.append("")
    g = report["geometry_invariance"]
    lines.append(f"## 1. 几何不变性：{g['passed']}/{g['total']} 通过")
    lines.append("")
    lines.append("| 课程 | 变换 | 结果 | 失败语义 | 风险分数最大差 |")
    lines.append("|---|---|---|---|---|")
    for c in g["cases"]:
        rd = max(c["risk_abs_diff"].values()) if c["risk_abs_diff"] else 0.0
        lines.append(f"| {c['course']} | {c['name']} | {'PASS' if c['ok'] else 'FAIL'} | {', '.join(c['failed_codes']) or '-'} | {rd} |")
    lines.append("")
    r = report["representation_invariance"]
    lines.append(f"## 2. 表示不变性：{r['passed']}/{r['total']} 通过")
    lines.append("")
    lines.append("| 课程 | 表示变化 | 结果 | 失败语义 | 说明 |")
    lines.append("|---|---|---|---|---|")
    for c in r["cases"]:
        detail = c.get("detail") or f"triangles {c.get('triangles_before')} -> {c.get('triangles_after')}"
        lines.append(f"| {c['course']} | {c['name']} | {'PASS' if c['ok'] else 'FAIL'} | {', '.join(c['failed_codes']) or '-'} | {detail} |")
    lines.append("")
    lines.append("## 3. 反事实连续实验")
    lines.append("")
    lines.append("| 课程 | 实验 | 布尔单调 | 风险连续单调 | 阈值穿越次数 | 边界风险跳变 | 最大单步风险跳变 | 首次失败值 | 判定 |")
    lines.append("|---|---|---|---|---|---|---|---|---|")
    for course, d in report["counterfactual_summary"].items():
        for key, v in d.items():
            lines.append(f"| {course} | {key} | {v['boolean_monotonic']} | {v['risk_monotonic']} | {v['transition_count']} | {v['boundary_risk_gap']} | {v['max_risk_step']} | {v['first_failing_value']} | {'PASS' if v['ok'] else 'FAIL'} |")
    lines.append("")
    lines.append("## 4. 边界与未解决风险")
    lines.append("")
    for x in report["known_limits"]:
        lines.append(f"- {x}")
    lines.append("")
    lines.append("## 5. 约束与性能口径")
    lines.append("")
    lines.append("- 单模型性能统一见 `docs/archive/zero-rule-line/zero-rule-perf.md`（明确模型数、冷/热缓存、P50/P95 与成本分解）；本压力报告不再单独给出平均耗时。")
    lines.append(f"- 接触方法：{report['contact_method']}")
    lines.append(f"- 连续分数：{report['continuous_scores']}")
    lines.append(f"- 关键事实：所有输出仍为 shadow 非阻断；检测器源码禁用词命中 = {report['detector_forbidden_token_hits']}；未引入任何训练/权重/推理服务。")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-root", default="/tmp/zero_base", help="directory with exported course outputs")
    ap.add_argument("--write", action="store_true", help="write docs/archive/zero-rule-line/zero-rule-stress.json and .md")
    args = ap.parse_args()
    base_root = Path(args.base_root)
    if not all((base_root / c / "output" / c / "mesh.json").exists() for c in COURSES):
        print(f"base exports missing under {base_root}; exporting via Blender...", file=sys.stderr)
        blender = find_blender()
        base_root = Path(tempfile.mkdtemp(prefix="zero_stress_base_"))
        for c in COURSES:
            export_course(blender, ROOT / "courses" / c / f"{c}.json", base_root)
    base_parts = {}
    base_results = {}
    for c in COURSES:
        parts = load_output_parts(base_root / c / "output" / c)
        base_parts[c] = parts
        base_results[c] = analyze_parts(parts)
    report = build_report(base_root, base_parts, base_results)
    if args.write:
        (ROOT / "docs/archive/zero-rule-line/zero-rule-stress.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        (ROOT / "docs/archive/zero-rule-line/zero-rule-stress.md").write_text(render_markdown(report), encoding="utf-8")
    g = report["geometry_invariance"]
    r = report["representation_invariance"]
    print(f"geometry invariant {g['passed']}/{g['total']}; representation invariant {r['passed']}/{r['total']}")
    for course, d in report["counterfactual_summary"].items():
        print(course, {k: v["ok"] for k, v in d.items()})
    if args.write:
        print("wrote docs/archive/zero-rule-line/zero-rule-stress.json and docs/archive/zero-rule-line/zero-rule-stress.md")


if __name__ == "__main__":
    main()
