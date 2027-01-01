#!/usr/bin/env python3
"""Third-round zero-rule topology/structure-role stress experiments.

Covers:
  1. solid-relation discrimination (touching / shallow penetration / deep embedding / near gap / far gap)
  2. non-convex local geometry (hollow thin shell, local thin fin, open sheet, real controls)
  3. structural role stability (split leg, split beam, merge beam into leg)

All checks are deterministic, name-free and shadow-only.  Base course meshes
come from real Blender exports (--base-root, auto-exported if missing).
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
from zero_rule_experiment import export_course  # noqa: E402
from zero_rule_stress import _box_part, subdivide, retriangulate  # noqa: E402
from engine import zero_rule_solid as zsolid  # noqa: E402
from toolchain import find_blender  # noqa: E402

COURSES = ("chair", "desk", "nightstand")


def shifted_bearing(parts, result, dz):
    out = copy.deepcopy(parts)
    label = next(s for s in result["suggestions"] if s["code"] == "bearing_surface")["evidence"]["selected"]
    idx = int(label.split("_")[1]) - 1
    for v in out[idx]["vertices"]:
        v[2] += dz
    return out, label


def relation_of(result):
    conn = next(s for s in result["suggestions"] if s["code"] == "part_connection")
    gaps = conn["evidence"]["gaps"]
    if len(gaps) != 1:
        # choose worst gap ratio for multi-support groups
        g = max(gaps, key=lambda x: (not x["touches"], x["gap_ratio"]))
    else:
        g = gaps[0]
    return conn["ok"], g, conn


def hollow_open_box_part(name, size, wall):
    """One connected thin-walled open-top box mesh (outer + inner + rim)."""
    sx, sy, sz = size
    o = [(-sx/2, -sy/2, 0), (sx/2, -sy/2, 0), (sx/2, sy/2, 0), (-sx/2, sy/2, 0),
         (-sx/2, -sy/2, sz), (sx/2, -sy/2, sz), (sx/2, sy/2, sz), (-sx/2, sy/2, sz)]
    ix, iy, iz = sx - 2*wall, sy - 2*wall, sz - wall
    inn = [(-ix/2, -iy/2, wall), (ix/2, -iy/2, wall), (ix/2, iy/2, wall), (-ix/2, iy/2, wall),
           (-ix/2, -iy/2, iz), (ix/2, -iy/2, iz), (ix/2, iy/2, iz), (-ix/2, iy/2, iz)]
    verts = o + inn
    tris = []
    # outer bottom + 4 outer sides
    for quad in [(0,1,2,3), (0,1,5,4), (1,2,6,5), (2,3,7,6), (3,0,4,7)]:
        a, b, c, d = quad
        tris += [[a, b, c], [a, c, d]]
    # inner surfaces (flipped not required by ray metrics; keep closed orientation-friendly)
    for quad in [(8,9,10,11), (8,9,13,12), (9,10,14,13), (10,11,15,14), (11,8,12,15)]:
        a, b, c, d = quad
        tris += [[a, c, b], [a, d, c]]
    # top rim connecting outer top ring (4..7) to inner top ring (12..15)
    for oi, ii, oj, ij in [(4,12,5,13), (5,13,6,14), (6,14,7,15), (7,15,4,12)]:
        tris += [[oi, ii, ij], [oi, ij, oj]]
    return {"name": name, "vertices": [list(v) for v in verts], "triangles": tris}


def open_sheet_part(name="sheet"):
    v = [[-1, -1, 1], [1, -1, 1], [1, 1, 1], [-1, 1, 1]]
    return {"name": name, "vertices": v, "triangles": [[0, 1, 2], [0, 2, 3]]}


def solid_relation_experiments(base_parts):
    rows = []
    for course in COURSES:
        parts = base_parts[course]
        base = analyze_parts(parts)
        tol = next(s for s in base["suggestions"] if s["code"] == "part_connection")["evidence"]["contact_tolerance"]
        tol = tol.get("value", tol) if isinstance(tol, dict) else tol
        l1 = next(s for s in base["suggestions"] if s["code"] == "bearing_surface")
        base_scale = max(m.get("max_span", 0) for m in base["metrics"])
        pen_tol = zsolid.penetration_tolerance(base_scale)
        cases = [
            ("touching", 0.0, "touching", True),
            ("shallow_penetration", -0.3 * pen_tol, "shallow_penetration", True),
            ("deep_embedding", -3.0 * pen_tol, "deep_embedding", True),
            ("near_gap", 2.0 * tol, "near_gap", False),
            ("far_gap", 8.0 * tol, "far_gap", False),
        ]
        for name, dz, expected, connected in cases:
            mod, bearing = shifted_bearing(parts, base, dz)
            res = analyze_parts(mod)
            ok, gap, conn = relation_of(res)
            got = gap["relation"]
            rows.append({
                "course": course, "case": name, "expected_relation": expected,
                "got_relation": got, "relation_match": got == expected,
                "connected_expected": connected, "connection_ok": ok,
                "ok": bool(got == expected and ok == connected),
                "gap_m": gap["gap_m"], "dz": round(dz, 6),
                "penetration_depth_m": gap["relation_detail"].get("penetration_depth_m"),
                "penetration_tolerance_m": gap["relation_detail"].get("penetration_tolerance_m"),
                "bearing": bearing,
                "uncertainty": gap["relation_detail"].get("uncertainty"),
            })
    # through-plate case: a grounded leg pierces a thin bearing completely
    plate = _box_part("plate", (-1, -1, 1.0), (1, 1, 1.2))
    leg = _box_part("leg", (-0.9, -0.9, 0.0), (-0.7, -0.7, 1.4))
    res = analyze_parts([plate, leg])
    ok, gap, _conn = relation_of(res)
    rows.append({
        "course": "synthetic", "case": "through_plate_embedding",
        "expected_relation": "deep_embedding", "got_relation": gap["relation"],
        "relation_match": gap["relation"] == "deep_embedding",
        "connected_expected": True, "connection_ok": ok,
        "ok": bool(gap["relation"] == "deep_embedding" and ok),
        "gap_m": gap["gap_m"], "dz": None,
        "penetration_depth_m": gap["relation_detail"].get("penetration_depth_m"),
        "penetration_tolerance_m": gap["relation_detail"].get("penetration_tolerance_m"),
        "bearing": "part_1",
        "uncertainty": gap["relation_detail"].get("uncertainty"),
    })
    return rows


def nonconvex_experiments(base_parts):
    rows = []
    cases = [
        ("hollow_thin_shell_0.008", hollow_open_box_part("shell", (0.6, 0.5, 0.4), 0.008), False),
        ("hollow_thick_shell_0.04", hollow_open_box_part("shell", (0.6, 0.5, 0.4), 0.04), True),
        ("open_sheet_unmeasured", open_sheet_part(), True),
    ]
    # local thin fin fused into a thick plate (two connected/disconnected islands in one part)
    plate = _box_part("plate", (-1.0, -1.0, 1.0), (1.0, 1.0, 1.2))
    fin = _box_part("fin", (-0.004, -0.004, 1.2), (0.004, 0.004, 1.8))
    verts = [list(v) for v in plate["vertices"]] + [list(v) for v in fin["vertices"]]
    off = len(plate["vertices"])
    tris = [list(t) for t in plate["triangles"]] + [[a+off, b+off, c+off] for a, b, c in fin["triangles"]]
    cases.append(("thick_plate_plus_thin_fin_0.008", {"vertices": verts, "triangles": tris}, False))
    # control: thick fin 0.2 (welded proportions)
    fin2 = _box_part("fin", (-0.1, -0.1, 1.2), (0.1, 0.1, 1.8))
    verts2 = [list(v) for v in plate["vertices"]] + [list(v) for v in fin2["vertices"]]
    tris2 = [list(t) for t in plate["triangles"]] + [[a+off, b+off, c+off] for a, b, c in fin2["triangles"]]
    cases.append(("thick_plate_plus_thick_fin_0.2", {"vertices": verts2, "triangles": tris2}, True))

    for name, part, expected_safe in cases:
        res = analyze_parts([part])
        wall = next(s for s in res["suggestions"] if s["code"] == "local_wall_thickness")
        obb = next(s for s in res["suggestions"] if s["code"] == "local_thickness")
        no_obb_flag = obb["ok"]
        flagged = not wall["ok"]
        rows.append({
            "case": name, "expected_safe": expected_safe,
            "ok": bool(wall["ok"] == expected_safe),
            "wall_ok": wall["ok"], "wall_min_ratio": wall["evidence"]["min_ratio"],
            "wall_samples": wall["evidence"]["parts"][0]["samples"] if wall["evidence"]["parts"] else 0,
            "obb_ok": no_obb_flag, "obb_min_aspect": obb["evidence"]["min_aspect"],
            "wall_flagged": flagged,
            "note": "wall proxy flags thin non-convex walls that PCA OBB aspect misses",
        })
    # real control models should not be wall-flagged
    control_flags = []
    for course in COURSES:
        res = analyze_parts(base_parts[course])
        wall = next(s for s in res["suggestions"] if s["code"] == "local_wall_thickness")
        control_flags.append({"course": course, "wall_ok": wall["ok"],
                              "min_ratio": wall["evidence"]["min_ratio"]})
    return {"cases": rows, "real_controls": control_flags,
            "control_false_positives": sum(0 if c["wall_ok"] else 1 for c in control_flags)}


def structural_fixture():
    plate = _box_part("plate", (-1.0, -1.0, 1.0), (1.0, 1.0, 1.2))
    left = _box_part("left_leg", (-0.9, -0.9, 0.0), (-0.7, -0.7, 1.0))
    right = _box_part("right_leg", (0.7, -0.9, 0.0), (0.9, -0.7, 1.0))
    beam = _box_part("beam", (-0.9, -0.9, 0.40), (0.9, -0.8, 0.50))
    return [plate, left, right, beam]


def structural_experiments():
    base = structural_fixture()
    base_res = analyze_parts(base)
    base_sig = {s["code"]: s["ok"] for s in base_res["suggestions"]}
    sup = next(s for s in base_res["suggestions"] if s["code"] == "support_structure")
    rows = []

    def add(name, parts, expected_members=None):
        res = analyze_parts(parts)
        sig = {s["code"]: s["ok"] for s in res["suggestions"]}
        s = {x["code"]: x for x in res["suggestions"]}
        ok = sig == base_sig and all(sig.values())
        rows.append({
            "case": name, "ok": ok, "base_signature": base_sig, "signature": sig,
            "support_groups": [r["part"] for r in s["support_structure"]["evidence"]["supports"]],
            "members": expected_members,
            "relation": s["part_connection"]["evidence"]["gaps"][0]["relation"] if s["part_connection"]["evidence"]["gaps"] else None,
        })

    add("baseline_legs_plus_beam", base)
    # split left leg into two stacked touching halves
    left = base[1]
    lo = min(v[2] for v in left["vertices"]); hi = max(v[2] for v in left["vertices"])
    mid = (lo + hi) / 2.0
    lower = _box_part("left_lower", (-0.9, -0.9, lo), (-0.7, -0.7, mid))
    upper = _box_part("left_upper", (-0.9, -0.9, mid), (-0.7, -0.7, hi))
    add("split_leg_into_two_touching_parts", [base[0], lower, upper, base[2], base[3]])
    # split beam into two touching halves along x
    beam = base[3]
    b1 = _box_part("beam_l", (-0.9, -0.9, 0.40), (0.0, -0.8, 0.50))
    b2 = _box_part("beam_r", (0.0, -0.9, 0.40), (0.9, -0.8, 0.50))
    add("split_beam_into_two_touching_parts", [base[0], base[1], base[2], b1, b2])
    # merge beam + left leg into one part (two disconnected islands in one object)
    ll = base[1]
    verts = [list(v) for v in ll["vertices"]] + [list(v) for v in beam["vertices"]]
    off = len(ll["vertices"])
    tris = [list(t) for t in ll["triangles"]] + [[a+off, b+off, c+off] for a, b, c in beam["triangles"]]
    merged = {"name": "merged_leg_beam", "vertices": verts, "triangles": tris}
    add("merge_beam_into_leg_object", [base[0], merged, base[2]])
    return {"base_skeleton_codes": [s["code"] for s in base_res["suggestions"]],
            "base_support_groups": [r["part"] for r in sup["evidence"]["supports"]],
            "cases": rows}


def render_markdown(report):
    lines = ["# Zero-rule topology & structure-role stress / 零规则实体拓扑与结构角色压力实验", ""]
    lines.append("目标：在不引入训练、课程 ID、对象名或课程专属阈值的前提下，验证实体关系、非凸局部壁厚和结构装配角色的几何语义稳定性。")
    lines.append("")
    s = report["solid_relations"]
    passed = sum(1 for r in s if r["ok"])
    lines.append(f"## 1. 实体关系区分：{passed}/{len(s)} 通过")
    lines.append("")
    lines.append("| 课程 | 用例 | 期望关系 | 实际关系 | 连接判定 | gap m | 穿透深度 m | 结果 |")
    lines.append("|---|---|---|---|---|---|---|---|")
    for r in s:
        lines.append(f"| {r['course']} | {r['case']} | {r['expected_relation']} | {r['got_relation']} | {r['connection_ok']} | {r['gap_m']} | {r['penetration_depth_m']} | {'PASS' if r['ok'] else 'FAIL'} |")
    lines.append("")
    n = report["nonconvex"]
    npass = sum(1 for r in n["cases"] if r["ok"])
    lines.append(f"## 2. 非凸几何与局部壁厚：{npass}/{len(n['cases'])} 通过；真实控制组误报 {n['control_false_positives']}/{len(n['real_controls'])}")
    lines.append("")
    lines.append("| 用例 | 壁厚代理通过 | 壁厚最小比值 | OBB 通过 | OBB 最小比值 | 结果 |")
    lines.append("|---|---|---|---|---|---|")
    for r in n["cases"]:
        lines.append(f"| {r['case']} | {r['wall_ok']} | {r['wall_min_ratio']} | {r['obb_ok']} | {r['obb_min_aspect']} | {'PASS' if r['ok'] else 'FAIL'} |")
    lines.append("")
    lines.append("壁厚代理用于非凸薄壁与局部薄刺，OBB 主轴外接框仍作为板件/薄片的主指标；抽屉等薄壁壳体可能是有意设计，因此壁厚仅作为 shadow 证据与独立建议。")
    lines.append("")
    st = report["structural_roles"]
    spass = sum(1 for r in st["cases"] if r["ok"])
    lines.append(f"## 3. 结构角色稳定性：{spass}/{len(st['cases'])} 通过")
    lines.append("")
    lines.append("| 用例 | 支持组 | 连接关系 | 结果 |")
    lines.append("|---|---|---|---|")
    for r in st["cases"]:
        lines.append(f"| {r['case']} | {', '.join(r['support_groups'])} | {r['relation']} | {'PASS' if r['ok'] else 'FAIL'} |")
    lines.append("")
    lines.append("## 4. 约束与未解决风险")
    lines.append("")
    for x in [
        "穿透深度使用内部顶点/边采样到最近表面的距离代理，不是精确布尔实体深度；完全包含且表面不相交的实体仍可能落入 gap 分类。",
        "浅穿透被当作仍连接（valid_contact=true）并给出 relation 证据；是否缺陷需结合设计意图，未升级为阻断。",
        "近间隙/远间隙只给几何分类；装饰性间隙 vs 意外断连的意图无法仅由几何确定。",
        "壁厚射线代理只在采样三角面质心探测；开放薄片（无闭合背面）可能无法测量并输出不确定。",
        "支持装配邻接使用 AABB 宽相位粗筛；非接触的隐藏内部支撑仍可能漏判。",
        "所有输出保持 shadow、blocking=false、零训练。",
    ]:
        lines.append(f"- {x}")
    lines.append("")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-root", default="/tmp/zero_base")
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    base_root = Path(args.base_root)
    if not all((base_root / c / "output" / c / "mesh.json").exists() for c in COURSES):
        print("base exports missing; exporting via Blender...", file=sys.stderr)
        blender = find_blender()
        base_root = Path(tempfile.mkdtemp(prefix="zero_topo_base_"))
        for c in COURSES:
            export_course(blender, ROOT / "courses" / c / f"{c}.json", base_root)
    base_parts = {c: load_output_parts(base_root / c / "output" / c) for c in COURSES}
    hashed = ["engine/zero_rule_l1.py", "engine/zero_rule_l2.py", "engine/zero_rule_solid.py",
              "scripts/zero_rule_topology_stress.py"]
    code_hashes = {}
    for rel in hashed:
        fp = ROOT / rel
        if fp.exists():
            code_hashes[rel] = hashlib.sha256(fp.read_bytes()).hexdigest()
    report = {
        "schema": 1,
        "purpose": "zero-rule solid topology, non-convex wall thickness and structural-role stress",
        "training": "none",
        "base_root": str(base_root),
        "tested_code_sha256": code_hashes,
        "performance_report": "docs/archive/zero-rule-line/zero-rule-perf.md",
        "solid_relations": solid_relation_experiments(base_parts),
        "nonconvex": nonconvex_experiments(base_parts),
        "structural_roles": structural_experiments(),
    }
    if args.write:
        (ROOT / "docs/archive/zero-rule-line/zero-rule-topology-stress.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        (ROOT / "docs/archive/zero-rule-line/zero-rule-topology-stress.md").write_text(render_markdown(report), encoding="utf-8")
    sr = report["solid_relations"]
    print(f"solid relations {sum(r['ok'] for r in sr)}/{len(sr)}")
    nc = report["nonconvex"]
    print(f"nonconvex {sum(r['ok'] for r in nc['cases'])}/{len(nc['cases'])}; controls fp {nc['control_false_positives']}")
    st = report["structural_roles"]
    print(f"structural roles {sum(r['ok'] for r in st['cases'])}/{len(st['cases'])}")


if __name__ == "__main__":
    main()
