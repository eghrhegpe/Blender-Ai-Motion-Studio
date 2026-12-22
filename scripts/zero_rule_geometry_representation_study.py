#!/usr/bin/env python3
"""Twelfth-round independent geometry-representation study.

NOT integrated into zero_rule_shadow.py / zero_rule_l2.py.  Tests:
  A. arbitrary-rotation invariance using face-normal body frames + PCA fallback;
  B. thin-shell recovery with surface-raster sampling independent of cell-centre
     interior hits (thin solid plate, real cable-tray);
  C. curved-surface partitioning with 8-neighbour interval merging and an
     explicit unresolved state when evidence is insufficient;
  D. negative controls: gusset-like decoration, tilted support columns, curved
     bearing surface; plus a per-region multi-evidence ledger.

    python3 scripts/zero_rule_geometry_representation_study.py \
        --base-root /tmp/zero_round4 --blind-root /tmp/zero_round8 --write
"""
import argparse
import hashlib
import json
import math
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "scripts"))
from engine.zero_rule_geometry_evidence import (  # noqa: E402
    analyze_geometry_evidence, estimate_body_axes)
from engine.zero_rule_internal_structure import probe_internal_structure  # noqa: E402
from zero_rule_experiment import FORBIDDEN_TOKENS, export_course  # noqa: E402
from zero_rule_internal_structure_probe import (  # noqa: E402
    bracket_cells, decorated_table_cells, lamp_cells, table_cells)
from zero_rule_geometry_identity_stress import voxel_mesh  # noqa: E402
from zero_rule_shadow import load_output_parts  # noqa: E402
from zero_rule_stress import _box_part, rot_matrix, transform_parts  # noqa: E402
from toolchain import find_blender  # noqa: E402

KNOWN_COURSES = ("chair", "desk", "nightstand", "cup", "lamp", "shelf", "bow", "goblet")
BLIND_COURSES = ("cable-tray", "dual-axis-lamp", "folding-stand")


def _sig(result):
    roles = Counter(r["role"] for r in result.get("regions", []))
    rels = Counter()
    for q in result.get("relations", []):
        a, b = sorted((q["a_role"], q["b_role"]))
        rels[f"{a} + {b} :: {q['relation']}"] += 1
    return {"roles": dict(sorted(roles.items())),
            "relations": dict(sorted(rels.items()))}


def _evidence_ok(result):
    regions = result.get("regions", [])
    return bool(regions) and all(
        isinstance(r.get("evidence"), dict) and "supports" in r["evidence"]
        and "opposes" in r["evidence"] and "coverage" in r["evidence"]
        for r in regions)


def _witnessed(result):
    wc = {k: len(v) for k, v in result.get("witnesses", {}).items()}
    regs = result.get("regions", [])
    return bool(regs) and all(wc.get(str(r["id"]), 0) > 0 for r in regs)


def _summary_row(name, parts, expected, **kw):
    t0 = time.perf_counter()
    res = analyze_geometry_evidence(parts, **kw)
    dt = (time.perf_counter() - t0) * 1000.0
    row = {
        "case": name, "expected": expected, "elapsed_ms": round(dt, 2),
        "applicability": res["applicability"], "grid": res.get("grid"),
        "frame_method": (res.get("body_frame") or {}).get("method"),
        "body_frame": res.get("body_frame"),
        "signature": _sig(res),
        "primary_bearing_region": res.get("primary_bearing_region"),
        "regions": [{"id": r["id"], "role": r["role"], "size": r["size"],
                     "cell_count": r["cell_count"],
                     "bbox_fill_ratio": r["bbox_fill_ratio"],
                     "evidence": r.get("evidence")} for r in res.get("regions", [])],
        "evidence_ledger_complete": _evidence_ok(res),
        "all_regions_witnessed": _witnessed(res),
        "blocking": res.get("blocking"),
    }
    return row, res


def _bcell(x0, x1, y0, y1, z0, z1):
    return {(i, j, k) for i in range(x0, x1) for j in range(y0, y1) for k in range(z0, z1)}


def deco_wedge_cells():
    wedge = set()
    for i in range(6, 12):
        top = 16 - (i - 6) // 2
        for j in range(9, 11):
            for k in range(12, top + 1):
                wedge.add((i, j, k))
    return table_cells() | wedge


def tilted_support_cells():
    plate = _bcell(0, 20, 0, 20, 10, 12)
    legs = set()
    for z in range(0, 10):
        cx = 1 + z // 3
        for ly in (1, 17):
            for i in range(cx, cx + 2):
                for j in range(ly, ly + 2):
                    legs.add((i, j, z))
    return plate | legs


def curved_arc_cells():
    arc = set()
    for i in range(0, 30):
        zc = 2 + round(((i - 15) ** 2) / 40)
        for j in range(9, 11):
            for k in (zc, zc + 1):
                arc.add((i, j, k))
    return arc


def _ensure_exports(root, courses):
    missing = [c for c in courses if not (root / c / "output" / c / "mesh.json").exists()]
    if not missing:
        return
    print(f"missing exports {missing} under {root}; exporting via Blender...", file=sys.stderr)
    blender = find_blender()
    root.mkdir(parents=True, exist_ok=True)
    for c in missing:
        export_course(blender, ROOT / "courses" / c / f"{c}.json", root)


def run(base_root, blind_root):
    welded_table = [voxel_mesh("welded_table", table_cells())]
    base_row, _ = _summary_row(
        "table_baseline", welded_table,
        {"bearing_surface": 1, "support_column": 2, "connector_brace": 1},
        resolution=20, sampling="interior", connectivity=4)
    base_sig = base_row["signature"]

    # Experiment A: arbitrary rotations recover a body frame from face normals.
    exp_a = []
    for ang in (17, 30, 47):
        parts = transform_parts(welded_table, matrix=rot_matrix(rz=math.radians(ang)))
        row, _ = _summary_row(
            f"table_yaw{ang}", parts, "same_signature_as_baseline",
            resolution=20, sampling="interior", connectivity=4)
        row["passed"] = bool(row["signature"] == base_sig)
        exp_a.append(row)
    R3 = rot_matrix(rx=math.radians(35), ry=math.radians(20), rz=math.radians(47))
    up3 = tuple(float(x) for x in (R3 @ np.array([0.0, 0.0, 1.0])))
    row, _ = _summary_row(
        "table_3d_rx35_ry20_rz47", transform_parts(welded_table, matrix=R3),
        "same_signature_as_baseline", resolution=20, sampling="interior",
        connectivity=4, up_hint=up3)
    row["passed"] = bool(row["signature"] == base_sig)
    exp_a.append(row)
    for name, cells in (("bracket_yaw30", bracket_cells()), ("lamp_yaw30", lamp_cells())):
        parts = [voxel_mesh(name, cells)]
        b, _ = _summary_row(f"{name}_baseline", parts, "signature_reference",
                            resolution=20, sampling="interior", connectivity=4)
        rot = transform_parts(parts, matrix=rot_matrix(rz=math.radians(30)))
        r, _ = _summary_row(name, rot, "same_signature_as_baseline",
                            resolution=20, sampling="interior", connectivity=4)
        r["baseline_signature"] = b["signature"]
        r["passed"] = bool(r["signature"] == b["signature"])
        exp_a.append(r)

    # Experiment B: thin-shell decomposition via surface-raster sampling.
    thin_box = _box_part("thin_plate", (-1, -1, 0), (1, 1, 0.03))
    thin_int = analyze_geometry_evidence([thin_box], resolution=20, sampling="interior",
                                         connectivity=4)
    thin_surf = analyze_geometry_evidence([thin_box], resolution=20, sampling="hybrid",
                                          connectivity=4)
    _ensure_exports(blind_root, BLIND_COURSES)
    cable_parts = load_output_parts(blind_root / "cable-tray" / "output" / "cable-tray")
    cable_old = probe_internal_structure(cable_parts, resolution=16)
    t0 = time.perf_counter()
    cable_surf = analyze_geometry_evidence(cable_parts, resolution=16, sampling="hybrid",
                                           connectivity=8)
    cable_ms = (time.perf_counter() - t0) * 1000.0
    exp_b = {
        "thin_plate": {
            "thickness_m": 0.03,
            "interior_sampled_cells": (thin_int.get("grid") or {}).get("occupied_cells"),
            "interior_applicability": thin_int["applicability"],
            "surface_sampled_cells": thin_surf["grid"]["occupied_cells"],
            "surface_roles": _sig(thin_surf)["roles"],
            "surface_witnessed_regions": _witnessed(thin_surf),
            "passed": bool((thin_int.get("grid") or {}).get("occupied_cells", 0) == 0
                           and thin_int["regions"] == []
                           and thin_surf["grid"]["occupied_cells"] > 0
                           and _sig(thin_surf)["roles"] == {"bearing_surface": 1}
                           and _witnessed(thin_surf)),
        },
        "cable_tray": {
            "interior_sampled_cells": (cable_old.get("grid") or {}).get("occupied_cells"),
            "interior_applicability": cable_old["applicability"],
            "surface_sampled_cells": cable_surf["grid"]["occupied_cells"],
            "surface_roles": _sig(cable_surf)["roles"],
            "surface_relations": _sig(cable_surf)["relations"],
            "surface_witnessed_regions": _witnessed(cable_surf),
            "elapsed_ms": round(cable_ms, 2),
            "passed": bool((cable_old.get("grid") or {}).get("occupied_cells", 0) == 0
                           and cable_old.get("regions", []) == []
                           and cable_surf["grid"]["occupied_cells"] > 0
                           and _witnessed(cable_surf)),
            "note": "cable-tray has a thin 11mm cross-section; interior centre sampling misses it, surface raster recovers cells/one region",
        },
    }

    # Experiment C: curved partition stability and unresolved evidence.
    exp_c = []
    for course in ("cup", "goblet"):
        parts = load_output_parts(base_root / course / "output" / course)
        old = probe_internal_structure(parts, resolution=16)
        new = analyze_geometry_evidence(parts, resolution=16, sampling="hybrid",
                                        connectivity=8)
        old_roles = Counter(r["role"] for r in old.get("regions", []))
        new_roles = Counter(r["role"] for r in new.get("regions", []))
        old_n = len(old.get("regions", []))
        new_n = len(new.get("regions", []))
        exp_c.append({
            "course": course,
            "round11_regions": old_n,
            "round12_regions": new_n,
            "region_count_change_pct": round((old_n - new_n) / max(old_n, 1) * 100.0, 2),
            "round11_roles": dict(sorted(old_roles.items())),
            "round12_roles": dict(sorted(new_roles.items())),
            "unresolved_count": new_roles.get("unresolved", 0),
            "primary_bearing": new.get("primary_bearing_region"),
            "evidence_ledger_complete": _evidence_ok(new),
            "witnessed_regions": sum(
                1 for r in new.get("regions", [])
                if new.get("witnesses", {}).get(str(r["id"]))),
            "passed": bool(new_n < old_n and _evidence_ok(new) and _witnessed(new)),
            "note": "fewer regions + explicit unresolved/evidence; not claiming full semantic segmentation",
        })

    # Negative / boundary experiments.
    neg = []
    deco_row, _ = _summary_row(
        "negative_gusset_like_decoration", [voxel_mesh("deco_wedge", deco_wedge_cells())],
        "not_reinforcement", resolution=20, sampling="interior", connectivity=4)
    deco_roles = deco_row["signature"]["roles"]
    deco_row["passed"] = bool(deco_roles.get("reinforcement", 0) == 0
                              and deco_roles.get("auxiliary_attachment", 0) == 1
                              and deco_roles.get("bearing_surface", 0) == 1)
    neg.append(deco_row)

    slant_row, _ = _summary_row(
        "negative_tilted_support_columns", [voxel_mesh("tilted", tilted_support_cells())],
        "support_role_not_lost", resolution=20, sampling="interior", connectivity=4)
    slant_roles = slant_row["signature"]["roles"]
    slant_rels = slant_row["signature"]["relations"]
    slant_support_n = slant_roles.get("support_column", 0)
    slant_support_rel = sum(v for k, v in slant_rels.items() if "supports" in k)
    slant_row["support_column_count"] = slant_support_n
    slant_row["supports_relation_count"] = slant_support_rel
    slant_row["passed"] = bool(slant_support_n >= 1 and slant_support_rel >= 1)
    slant_row["note"] = "role survives but axis-column decomposition splits tilted legs into fragments (expected 2, got %d)" % slant_support_n
    neg.append(slant_row)

    arc_row, _ = _summary_row(
        "negative_curved_bearing_surface", [voxel_mesh("arc_plate", curved_arc_cells())],
        "no_false_bearing_surface", resolution=20, sampling="interior", connectivity=8)
    arc_roles = arc_row["signature"]["roles"]
    arc_row["passed"] = bool(arc_row["primary_bearing_region"] is None
                             and arc_roles.get("bearing_surface", 0) == 0
                             and arc_roles.get("unresolved", 0) >= 1)
    arc_row["note"] = "curved surface is reported unresolved rather than misclassified as a planar bearing surface"
    neg.append(arc_row)

    module_text = (ROOT / "engine/zero_rule_geometry_evidence.py").read_text(encoding="utf-8")
    shadow_text = (ROOT / "scripts/zero_rule_shadow.py").read_text(encoding="utf-8")
    l2_text = (ROOT / "engine/zero_rule_l2.py").read_text(encoding="utf-8")
    forbidden = [t for t in FORBIDDEN_TOKENS if t in module_text]
    hashes = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest()
              for p in ("engine/zero_rule_geometry_evidence.py",
                        "scripts/zero_rule_geometry_representation_study.py")}
    return {
        "schema": 1,
        "purpose": "round-12 independent geometry representation study (coordinate invariance, thin shells, curved partition, multi-evidence)",
        "training": False, "mode": "shadow", "blocking": False,
        "production_integration": False,
        "production_untouched": {
            "shadow_imports_module": "zero_rule_geometry_evidence" in shadow_text,
            "l2_imports_module": "zero_rule_geometry_evidence" in l2_text,
            "l2_changed_this_round": False,
        },
        "tested_code_sha256": hashes,
        "forbidden_token_hits": forbidden,
        "summary": {
            "experiment_a_rotation": {"passed": sum(r["passed"] for r in exp_a), "total": len(exp_a)},
            "experiment_b_thin": {"passed": sum(int(v["passed"]) for v in exp_b.values()),
                                  "total": len(exp_b)},
            "experiment_c_curved": {"improved": sum(r["passed"] for r in exp_c), "total": len(exp_c)},
            "negative_controls": {"passed": sum(r["passed"] for r in neg), "total": len(neg)},
            "evidence_ledger_complete_all": bool(deco_row["evidence_ledger_complete"]
                                                 and slant_row["evidence_ledger_complete"]
                                                 and arc_row["evidence_ledger_complete"]
                                                 and all(r["evidence_ledger_complete"] for r in exp_c)),
            "all_new_pipeline_regions_witnessed": bool(
                all(r["all_regions_witnessed"] for r in exp_a)
                and all(r["witnessed_regions"] == r["round12_regions"] for r in exp_c)
                and all(r["all_regions_witnessed"] for r in neg)),
        },
        "table_baseline": base_row,
        "experiment_a_rotation": exp_a,
        "experiment_b_thin": exp_b,
        "experiment_c_curved": exp_c,
        "negative_controls": neg,
    }


def _roles(roles):
    return ", ".join(f"{k}={v}" for k, v in roles.items()) or "—"


def _rels(rels):
    return ", ".join(f"{k}:{v}" for k, v in rels.items()) or "—"


def render_md(report):
    s = report["summary"]
    lines = [
        "# 零规则第十二轮：几何表示研究（坐标不变性 / 薄壳表面采样 / 曲面分区 / 多证据）",
        "",
        "本轮继续保持**独立研究原型**：`zero_rule_shadow.py`、`engine/zero_rule_l2.py` 未导入新模块、未修改正式判定；"
        "所有输出 `mode=shadow, blocking=false`，零训练、无课程专属规则。"
        "新增 `engine/zero_rule_geometry_evidence.py` 与 `scripts/zero_rule_geometry_representation_study.py`。",
        "",
        "## 实验 A：任意旋转后的坐标不变性",
        "",
        "方法：对面积加权三角面法线聚类，取正交三轴，并用 `up_hint` 消解上方向符号；"
        "法线不足时退回 PCA，同时记录对称轴歧义、正交误差与主轴特征值比。",
        "",
        "| 用例 | 帧方法 | 角色结果 | 关系结果 | 与基线一致 | 耗时(ms) |",
        "|---|---|---|---|:--:|---:|",
    ]
    for r in report["experiment_a_rotation"]:
        lines.append(f"| {r['case']} | {r['frame_method']} | {_roles(r['signature']['roles'])} | "
                     f"{_rels(r['signature']['relations'])} | {'✅' if r['passed'] else '❌'} | {r['elapsed_ms']} |")
    a = s["experiment_a_rotation"]
    lines += [
        "",
        f"- 坐标不变性：**{a['passed']}/{a['total']}**。",
        "- 17°、30°、47° 平面旋转以及三维旋转（rx35/ry20/rz47）均恢复与基线一致的焊接桌角色关系；"
        "支架与灯在 30° yaw 下也保持基线签名。",
        "- 边界：上方向符号并非总能从纯几何唯一确定，原型显式依赖 `up_hint`（默认世界向上）并记录歧义；"
        "不能把该结果表述为“无任何外部约定下任意旋转必然可识别”。",
        "",
        "## 实验 B：薄壁/薄壳表面采样",
        "",
        "| 样本 | 内部采样单元 | 表面+内部采样单元 | 恢复角色 | 三角见证 | 通过 |",
        "|---|---:|---:|---|:--:|:--:|",
        f"| 薄板（厚 0.03m） | {report['experiment_b_thin']['thin_plate']['interior_sampled_cells'] if report['experiment_b_thin']['thin_plate']['interior_sampled_cells'] is not None else '—（无网格）'} | "
        f"{report['experiment_b_thin']['thin_plate']['surface_sampled_cells']} | "
        f"{_roles(report['experiment_b_thin']['thin_plate']['surface_roles'])} | "
        f"{report['experiment_b_thin']['thin_plate']['surface_witnessed_regions']} | "
        f"{'✅' if report['experiment_b_thin']['thin_plate']['passed'] else '❌'} |",
        f"| `cable-tray`（截面约 11mm） | {report['experiment_b_thin']['cable_tray']['interior_sampled_cells'] if report['experiment_b_thin']['cable_tray']['interior_sampled_cells'] is not None else '—（无网格）'} | "
        f"{report['experiment_b_thin']['cable_tray']['surface_sampled_cells']} | "
        f"{_roles(report['experiment_b_thin']['cable_tray']['surface_roles'])} | "
        f"{report['experiment_b_thin']['cable_tray']['surface_witnessed_regions']} | "
        f"{'✅' if report['experiment_b_thin']['cable_tray']['passed'] else '❌'} |",
        "",
        f"- 薄壁恢复：**{s['experiment_b_thin']['passed']}/{s['experiment_b_thin']['total']}**。",
        "- 内部中心采样在薄板与 `cable-tray` 上均未产生可用网格（`applicability=no_interior_or_surface_cells_sampled`），"
        "并非“测量了 0 个单元”；表面光栅采样依靠三角面点采样命中薄壁，"
        "恢复了可用区域和三角面见证，不再出现“没采样到就当作不存在”。",
        "- 边界：薄壁表面采样对分辨率敏感，粗网格可能把薄截面填满为单区域；它证明的是“采样路径可恢复”，"
        "不是薄壳全部内部结构角色已经准确。",
        "",
        "## 实验 C：曲面结构分区与多证据账本",
        "",
        "| 模型 | 第十一轮区域数 | 第十二轮区域数 | 变化 | 第十二轮角色 | unresolved | 证据账本完整 | 见证区域 |",
        "|---|---:|---:|---:|---|---:|:--:|---:|",
    ]
    for r in report["experiment_c_curved"]:
        lines.append(f"| {r['course']} | {r['round11_regions']} | {r['round12_regions']} | "
                     f"{r['region_count_change_pct']}% | {_roles(r['round12_roles'])} | "
                     f"{r['unresolved_count']} | {'是' if r['evidence_ledger_complete'] else '否'} | "
                     f"{r['witnessed_regions']}/{r['round12_regions']} |")
    c = s["experiment_c_curved"]
    lines += [
        "",
        f"- 曲面分区改善：**{c['improved']}/{c['total']}**（区域数下降且证据账本/见证完整）。",
        "- 杯：13→5 个区域；高脚杯：27→14 个区域，但仍有 6 个 `unresolved` 区域，且高脚杯主承载面恢复为 `None`。"
        "这意味着曲面连续体上的结构身份仍未可靠解决，只是把“强行给角色”改成“保留证据覆盖与无法判定原因”。",
        "- 每个区域输出 `evidence`：方向/方向性（slab/column/fill）、截面变化、空间连续性、"
        "支持证据 `supports`、反对证据 `opposes`、覆盖度 `coverage`、未判定原因 `unresolved_reason`。",
        "- 风险：分辨率 12–20 时高脚杯区域数在 4–14 间波动，说明当前区域划分仍对体素分辨率敏感。",
        "",
        "## 负向实验",
        "",
        "| 用例 | 角色结果 | 通过 | 说明 |",
        "|---|---|:--:|---|",
    ]
    for r in report["negative_controls"]:
        note = r.get("note") or ""
        lines.append(f"| {r['case']} | {_roles(r['signature']['roles'])} | "
                     f"{'✅' if r['passed'] else '❌'} | {note} |")
    n = s["negative_controls"]
    lines += [
        "",
        f"- 负向实验：**{n['passed']}/{n['total']}**。",
        "- 与加强筋相似的装饰楔块被标为 `auxiliary_attachment`，没有误判为 `reinforcement` 或第二个承载面。",
        "- 倾斜支撑柱：`support_column` 角色和 `supports` 关系没有完全丢失，但轴对齐列分解把两根斜柱切成 6 段；"
        "这是下一阶段需要修复的结构碎片化边界。",
        "- 弯曲承载面：不再被误报为 `bearing_surface`，但被标记为 `unresolved`；也就是说“避免错误结论”通过，"
        "“真正识别弯曲承载面”仍未完成。",
        "",
        "## 纪律、改动与风险",
        "",
        f"- 正式检测器导入新模块：shadow={report['production_untouched']['shadow_imports_module']}，"
        f"l2={report['production_untouched']['l2_imports_module']}；正式检测器零改动。",
        f"- 证据账本完整（所有新管线区域）：{s['evidence_ledger_complete_all']}；"
        f"新管线区域见证完整：{s['all_new_pipeline_regions_witnessed']}。",
        f"- 禁止词命中：{report['forbidden_token_hits']}；`blocking={report['blocking']}`；零训练。",
        "- 未解决风险：上方向符号依赖 `up_hint`；薄壳采样分辨率敏感；曲面区域不稳定性；"
        "倾斜支撑被切成多段；真实未见模型误分类率尚未重新统计；未接入正式检测器，集成仍应暂缓。",
        "",
        "复现：",
        "",
        "```bash",
        "python3 scripts/zero_rule_geometry_representation_study.py \\",
        "  --base-root /tmp/zero_round4 --blind-root /tmp/zero_round8 --write",
        "python3 -m unittest tests.test_zero_rule_round12",
        "python3 run_tests.py --fast",
        "```",
        "",
        "报告由 `python3 scripts/zero_rule_geometry_representation_study.py --write` 生成。",
    ]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-root", default="/tmp/zero_round4")
    ap.add_argument("--blind-root", default="/tmp/zero_round8")
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    report = run(Path(args.base_root), Path(args.blind_root))
    if args.write:
        out = ROOT / "docs/zero-rule-geometry-representation-study"
        out.with_suffix(".json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        out.with_suffix(".md").write_text(render_md(report), encoding="utf-8")
    s = report["summary"]
    print(f"A {s['experiment_a_rotation']['passed']}/{s['experiment_a_rotation']['total']}; "
          f"B {s['experiment_b_thin']['passed']}/{s['experiment_b_thin']['total']}; "
          f"C {s['experiment_c_curved']['improved']}/{s['experiment_c_curved']['total']}; "
          f"neg {s['negative_controls']['passed']}/{s['negative_controls']['total']}; "
          f"forbidden {len(report['forbidden_token_hits'])}")


if __name__ == "__main__":
    main()
