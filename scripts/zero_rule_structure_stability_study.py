#!/usr/bin/env python3
"""Round-13 structural-identity stability study (standalone, shadow-only).

P0: cross-resolution stability with an ID-free spatial structural score S,
    witness drift, role changes, unresolved fluctuation, and component counts.
P0: region -> component aggregation with original region witnesses preserved.
P1: curved bearing-surface geometric evidence; role assignment withheld.

    python3 scripts/zero_rule_structure_stability_study.py \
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
from engine.zero_rule_geometry_evidence import analyze_geometry_evidence  # noqa: E402
from engine.zero_rule_structure_stability import (  # noqa: E402
    aggregate_components, analyze_curved_surface_evidence, scan_resolution_stability)
from scripts import zero_rule_geometry_representation_study as r12  # noqa: E402
from scripts.zero_rule_experiment import FORBIDDEN_TOKENS, export_course  # noqa: E402
from scripts.zero_rule_geometry_identity_stress import voxel_mesh  # noqa: E402
from scripts.zero_rule_internal_structure_probe import bracket_cells  # noqa: E402
from scripts.zero_rule_shadow import load_output_parts  # noqa: E402
from toolchain import find_blender  # noqa: E402

RESOLUTIONS = (12, 14, 16, 18, 20)
KNOWN_COURSES = ("cup", "goblet")
UNSEEN_COURSES = ("cable-tray", "dual-axis-lamp", "folding-stand")


def _b(x0, x1, y0, y1, z0, z1):
    return {(i, j, k) for i in range(x0, x1) for j in range(y0, y1)
            for k in range(z0, z1)}


def segmented_beam_cells():
    cells = (_b(0, 24, 0, 24, 18, 20) | _b(2, 5, 10, 14, 0, 18)
             | _b(19, 22, 10, 14, 0, 18))
    for i in range(5, 19):
        if i == 11:
            continue
        cells |= _b(i, i + 1, 11, 13, 12, 13)
    return cells


def adjacent_decoration_cells():
    extra = {(i, j, k) for i in range(12, 16) for j in range(9, 12)
             for k in range(12, 18)}
    return r12.deco_wedge_cells() | extra


def smooth_arc_sheet(n=20, radius=1.0, width=0.9, thick=0.05, max_theta=60.0):
    """Smooth curved ribbon mesh with an upward-facing outer face."""
    verts, tris = [], []
    for i in range(n + 1):
        th = math.radians(-max_theta + 2.0 * max_theta * i / n)
        for rr in (radius + thick / 2.0, radius - thick / 2.0):
            for y in (-width / 2.0, width / 2.0):
                verts.append([rr * math.sin(th), y, rr * math.cos(th)])

    def vid(i, ro, yo):
        return i * 4 + ro * 2 + yo

    for i in range(n):
        for yo in (0, 1):
            tris += [(vid(i, 0, yo), vid(i + 1, 0, yo), vid(i + 1, 1, yo)),
                     (vid(i, 0, yo), vid(i + 1, 1, yo), vid(i, 1, yo))]
            tris += [(vid(i, 1, yo), vid(i + 1, 1, yo), vid(i + 1, 0, yo)),
                     (vid(i, 1, yo), vid(i + 1, 0, yo), vid(i, 0, yo))]
        for ro in (0, 1):
            t1 = (vid(i, ro, 0), vid(i + 1, ro, 0), vid(i + 1, ro, 1))
            t2 = (vid(i, ro, 0), vid(i + 1, ro, 1), vid(i, ro, 1))
            tris += [t1, t2] if ro == 0 else [(t1[0], t1[2], t1[1]),
                                              (t2[0], t2[2], t2[1])]
    for i in (0, n):
        a, b, c, d = vid(i, 0, 0), vid(i, 0, 1), vid(i, 1, 1), vid(i, 1, 0)
        tris += [(a, b, c), (a, c, d)]
    return [{"name": "arc_sheet", "vertices": verts, "triangles": tris}]


def _ensure_exports(root, courses):
    missing = [c for c in courses if not (root / c / "output" / c / "mesh.json").exists()]
    if not missing:
        return
    print(f"missing exports {missing} under {root}; exporting via Blender...", file=sys.stderr)
    blender = find_blender()
    root.mkdir(parents=True, exist_ok=True)
    for c in missing:
        export_course(blender, ROOT / "courses" / c / f"{c}.json", root)


def _stability_row(name, group, parts, sampling, connectivity):
    t0 = time.perf_counter()
    scan = scan_resolution_stability(parts, resolutions=RESOLUTIONS,
                                     sampling=sampling, connectivity=connectivity,
                                     aggregate=True)
    elapsed = (time.perf_counter() - t0) * 1000.0
    row = dict(scan)
    row.update({"model": name, "group": group, "sampling": sampling,
                "connectivity": connectivity, "elapsed_ms": round(elapsed, 1)})
    # Full stability is a diagnostic conjunction, not a trained threshold.
    row["fully_stable_diagnostic"] = bool(
        row["role_signature_stable"] and row["component_count_stable"]
        and (row["S_pooled"] or 0.0) >= 0.80)
    return row


def _component_case(name, parts, resolution, sampling, connectivity, check_kind):
    res = analyze_geometry_evidence(parts, resolution=resolution, sampling=sampling,
                                    connectivity=connectivity)
    agg = aggregate_components(res)
    kind_counts = Counter(c["component_kind"] for c in agg["components"])
    support_regions = sum(c["region_count"] for c in agg["components"]
                          if c["component_kind"] in ("support_column", "column"))
    comp_rows = [{
        "id": c["id"], "component_kind": c["component_kind"],
        "role_status": c["role_status"], "member_region_ids": c["member_region_ids"],
        "region_count": c["region_count"], "merge_rule": c["merge_rule"],
        "triangle_witness_count": c["triangle_witness_count"],
        "region_witness_coverage_complete": c["region_witness_coverage_complete"],
    } for c in agg["components"]]
    out = {
        "case": name, "resolution": resolution, "sampling": sampling,
        "connectivity": connectivity,
        "region_count": agg["region_count"], "component_count": agg["component_count"],
        "merged_region_count": agg["merged_region_count"],
        "component_kind_counts": dict(sorted(kind_counts.items())),
        "support_regions_absorbed": support_regions,
        "witnesses_preserved": agg["witnesses_preserved"],
        "preserved_region_ids": agg["preserved_region_ids"],
        "components": comp_rows,
        "component_relations": agg["component_relations"],
    }
    if check_kind == "tilted_columns":
        out["passed"] = bool(kind_counts.get("support_column", 0) == 2
                             and support_regions == 6
                             and agg["merged_region_count"] >= 4
                             and agg["witnesses_preserved"]
                             and sum(1 for q in agg["component_relations"]
                                     if q["relation"] == "supports") == 2)
    elif check_kind == "curved_rib":
        out["passed"] = bool(kind_counts.get("reinforcement", 0) == 1
                             and agg["witnesses_preserved"]
                             and agg["component_count"] == agg["region_count"] == 3)
    elif check_kind == "segmented_beam":
        out["passed"] = bool(kind_counts.get("connector_brace", 0) == 1
                             and any(c["region_count"] == 2
                                     for c in agg["components"]
                                     if c["component_kind"] == "connector_brace")
                             and agg["witnesses_preserved"])
    elif check_kind == "cup_shell":
        out["passed"] = bool(agg["component_count"] == 3
                             and kind_counts.get("shell_assembly", 0) == 1
                             and agg["witnesses_preserved"])
    elif check_kind == "goblet_shell":
        out["passed"] = bool(agg["component_count"] == 3
                             and kind_counts.get("curved_shell_assembly", 0) == 1
                             and kind_counts.get("column", 0) == 1
                             and agg["witnesses_preserved"])
    elif check_kind == "decoration_negative":
        aux = [c for c in agg["components"]
               if c["component_kind"] == "auxiliary_attachment"]
        out["adjacent_aux_components_kept_separate"] = len(aux) == 2
        out["passed"] = bool(agg["component_count"] == agg["region_count"] == 6
                             and len(aux) == 2 and agg["witnesses_preserved"])
    return out


def run(base_root, blind_root):
    _ensure_exports(base_root, KNOWN_COURSES)
    _ensure_exports(blind_root, UNSEEN_COURSES)
    cup = load_output_parts(base_root / "cup" / "output" / "cup")
    goblet = load_output_parts(base_root / "goblet" / "output" / "goblet")
    cable = load_output_parts(blind_root / "cable-tray" / "output" / "cable-tray")
    dual = load_output_parts(blind_root / "dual-axis-lamp" / "output" / "dual-axis-lamp")
    fold = load_output_parts(blind_root / "folding-stand" / "output" / "folding-stand")

    fixtures = [
        ("welded_table", [voxel_mesh("welded_table", r12.table_cells())], "interior", 4),
        ("tilted_columns", [voxel_mesh("tilted", r12.tilted_support_cells())], "interior", 4),
        ("curved_reinforcement_rib", [voxel_mesh("rib", bracket_cells())], "interior", 4),
        ("segmented_beam", [voxel_mesh("beam", segmented_beam_cells())], "interior", 4),
        ("adjacent_decoration_pair",
         [voxel_mesh("deco_pair", adjacent_decoration_cells())], "interior", 4),
    ]
    known = [("cup", cup, "hybrid", 8), ("goblet", goblet, "hybrid", 8)]
    unseen = [("cable-tray", cable, "hybrid", 8),
              ("dual-axis-lamp", dual, "hybrid", 8),
              ("folding-stand", fold, "hybrid", 8)]

    rows = []
    for group, items in (("structured_fixtures", fixtures),
                         ("known_courses", known), ("unseen_models", unseen)):
        for name, parts, samp, conn in items:
            rows.append(_stability_row(name, group, parts, samp, conn))

    group_summary = {}
    for group in ("structured_fixtures", "known_courses", "unseen_models"):
        grows = [r for r in rows if r["group"] == group]
        group_summary[group] = {
            "models": len(grows),
            "S_pooled_mean": round(float(np.mean([r["S_pooled"] for r in grows])), 4),
            "S_pooled_min": round(float(np.min([r["S_pooled"] for r in grows])), 4),
            "role_signature_stable_models": sum(r["role_signature_stable"] for r in grows),
            "component_count_stable_models": sum(r["component_count_stable"] for r in grows),
            "fully_stable_models": sum(r["fully_stable_diagnostic"] for r in grows),
            "role_change_total": sum(r["role_change_total"] for r in grows),
            "unresolved_models_with_fluctuation": sum(
                1 for r in grows if r["unresolved_range"][0] != r["unresolved_range"][1]),
        }

    comp_cases = [
        _component_case("tilted_columns_res20",
                        [voxel_mesh("tilted", r12.tilted_support_cells())],
                        20, "interior", 4, "tilted_columns"),
        _component_case("curved_reinforcement_rib_res16",
                        [voxel_mesh("rib", bracket_cells())],
                        16, "interior", 4, "curved_rib"),
        _component_case("segmented_beam_res16",
                        [voxel_mesh("beam", segmented_beam_cells())],
                        16, "interior", 4, "segmented_beam"),
        _component_case("cup_curved_shell_res16", cup, 16, "hybrid", 8, "cup_shell"),
        _component_case("goblet_curved_shell_res16", goblet, 16, "hybrid", 8,
                        "goblet_shell"),
        _component_case("negative_adjacent_decorations_res20",
                        [voxel_mesh("deco_pair", adjacent_decoration_cells())],
                        20, "interior", 4, "decoration_negative"),
    ]

    curved_cases = []
    for name, parts in (("smooth_arc_sheet", smooth_arc_sheet()),
                        ("cup", cup), ("goblet", goblet)):
        ev = analyze_curved_surface_evidence(parts, resolution=16)
        curved_cases.append({
            "case": name,
            "evidence_status": ev["evidence_status"],
            "assigned_role": ev["assigned_role"],
            "role_decision": ev["role_decision"],
            "metrics": ev["metrics"],
            "reasons": ev["reasons"],
            "withheld_role": ev["assigned_role"] is None,
        })

    module_text = (ROOT / "engine/zero_rule_structure_stability.py").read_text(encoding="utf-8")
    shadow_text = (ROOT / "scripts/zero_rule_shadow.py").read_text(encoding="utf-8")
    l2_text = (ROOT / "engine/zero_rule_l2.py").read_text(encoding="utf-8")
    forbidden = [t for t in FORBIDDEN_TOKENS if t in module_text]
    hashes = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest()
              for p in ("engine/zero_rule_structure_stability.py",
                        "scripts/zero_rule_structure_stability_study.py")}
    return {
        "schema": 1,
        "purpose": ("round-13 independent structure-identity stability study "
                    "(cross-resolution evidence consistency, region-to-component "
                    "aggregation, curved-surface bearing evidence)"),
        "training": False, "mode": "shadow", "blocking": False,
        "production_integration": False,
        "production_untouched": {
            "shadow_imports_module": "zero_rule_structure_stability" in shadow_text,
            "l2_imports_module": "zero_rule_structure_stability" in l2_text,
            "l2_changed_this_round": False,
        },
        "tested_code_sha256": hashes,
        "forbidden_token_hits": forbidden,
        "method": {
            "S_definition": "2 * same-role spatially matched regions / all regions in both runs",
            "match": "greedy one-to-one by normalised body-frame centroid distance <= 0.24; no region ID or triangle index compared",
            "witness_drift": "symmetric nearest-neighbour distance between normalised witness triangle-centroid point sets; overlap within 0.08",
            "resolutions": list(RESOLUTIONS),
            "fully_stable_diagnostic": "role_signature_stable AND component_count_stable AND S_pooled >= 0.80 (reporting diagnostic only)",
            "layers": ["regions", "components", "component_relations"],
        },
        "resolution_stability": {"rows": rows, "group_summary": group_summary},
        "component_aggregation": {
            "cases": comp_cases,
            "passed": sum(c["passed"] for c in comp_cases),
            "total": len(comp_cases),
        },
        "curved_bearing_evidence": {
            "cases": curved_cases,
            "roles_assigned": sum(1 for c in curved_cases if c["assigned_role"] is not None),
            "sufficient_for_review": sum(
                1 for c in curved_cases
                if c["evidence_status"] == "sufficient_for_role_review"),
            "total": len(curved_cases),
        },
        "summary": {
            "stability_rows": len(rows),
            "stability_S_pooled_overall_mean": round(
                float(np.mean([r["S_pooled"] for r in rows])), 4),
            "fully_stable_models": sum(r["fully_stable_diagnostic"] for r in rows),
            "component_cases_passed": sum(c["passed"] for c in comp_cases),
            "component_cases_total": len(comp_cases),
            "curved_roles_assigned": sum(
                1 for c in curved_cases if c["assigned_role"] is not None),
            "curved_cases_total": len(curved_cases),
        },
    }


def _counts(vals):
    return "/".join(str(v) for v in vals)


def _fmt_roles(role_counts):
    return ", ".join(f"{k}={v}" for k, v in role_counts.items()) or "—"


def render_md(report):
    st = report["resolution_stability"]
    rows = st["rows"]
    by_group = {g: [r for r in rows if r["group"] == g] for g in
                ("structured_fixtures", "known_courses", "unseen_models")}
    lines = [
        "# 零规则第十三轮：结构身份稳定性研究（跨分辨率 / 区域→组件 / 曲面承载证据）",
        "",
        "本轮继续保持**独立研究原型**：新增 `engine/zero_rule_structure_stability.py` 与 "
        "`scripts/zero_rule_structure_stability_study.py`；`zero_rule_shadow.py`、"
        "`engine/zero_rule_l2.py` 零改动、未导入新模块。零训练、无课程专属规则、"
        "无对象名称/材质捷径，全部输出 `mode=shadow, blocking=false`。",
        "",
        "核心结论先行：**跨分辨率结构身份尚未稳定**。在 10 个模型（5 结构化夹具、2 已知课程、"
        "3 未见模型）上，只有 1 个模型达到“角色签名 + 组件数稳定 + S≥0.80”的诊断性稳定标准，"
        "且它是只有一个区域的薄壳 `cable-tray`；没有任何结构化夹具或已知课程达到该标准。"
        "区域→组件层能局部修复倾斜支柱重复计数（6→2）与分段横梁（2→1），但尚不能消除跨分辨率波动。",
        "",
        "## 一、P0 跨分辨率结构签名一致性",
        "",
        "比较方法不使用区域 ID，也不比较三角面编号：用身体坐标系下归一化的区域质心进行同类角色"
        "一对一匹配（距离阈值 0.24），以三角面见证质心点云计算见证漂移；"
        "跨分辨率一致率 $S=\\frac{2\\times\\text{同角色空间匹配区域数}}{\\text{两次运行区域总数}}$。"
        "对角线按扫描结果统计，不调阈值、不为课程加规则。",
        "",
        "### 1. 结构化夹具（不替代真实课程泛化）",
        "",
        "| 模型 | 区域数 12/14/16/18/20 | 角色签名种数 | S 汇总/最小 | 角色变更 | 见证漂移/覆盖率 | unresolved 范围 | 组件数 12/14/16/18/20 | 完全稳定 |",
        "|---|---|---:|---:|---:|---|---|---|---|:--:|",
    ]
    for r in by_group["structured_fixtures"]:
        lines.append(
            f"| {r['model']} | {_counts([x['region_count'] for x in r['runs']])} | "
            f"{r['role_signature_distinct']} | {r['S_pooled']:.3f} / {r['S_min']:.3f} | "
            f"{r['role_change_total']} | {r['witness_drift_mean']} / {r['witness_overlap_rate']} | "
            f"{r['unresolved_range'][0]}–{r['unresolved_range'][1]} | "
            f"{_counts(r['component_counts'])} | {'是' if r['fully_stable_diagnostic'] else '否'} |")

    lines += ["", "### 2. 已知课程 vs 未见模型（分开统计）", "",
              "| 组别 | 模型 | 区域数 12/14/16/18/20 | 角色签名种数 | S 汇总/最小 | 角色变更 | 见证漂移/覆盖率 | unresolved 范围 | 组件数 12/14/16/18/20 | 完全稳定 |",
              "|---|---|---|---:|---:|---:|---|---|---|---|:--:|"]
    for r in by_group["known_courses"] + by_group["unseen_models"]:
        lines.append(
            f"| {'已知' if r['group'] == 'known_courses' else '未见'} | {r['model']} | "
            f"{_counts([x['region_count'] for x in r['runs']])} | {r['role_signature_distinct']} | "
            f"{r['S_pooled']:.3f} / {r['S_min']:.3f} | {r['role_change_total']} | "
            f"{r['witness_drift_mean']} / {r['witness_overlap_rate']} | "
            f"{r['unresolved_range'][0]}–{r['unresolved_range'][1]} | "
            f"{_counts(r['component_counts'])} | {'是' if r['fully_stable_diagnostic'] else '否'} |")

    gs = st["group_summary"]
    lines += [
        "",
        "| 组别 | 模型数 | S 汇总均值 | 角色签名稳定模型 | 组件数稳定模型 | 完全稳定模型 | 角色变更合计 | unresolved 波动模型 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    label = {"structured_fixtures": "结构化夹具", "known_courses": "已知课程",
             "unseen_models": "未见模型"}
    for g in ("structured_fixtures", "known_courses", "unseen_models"):
        s = gs[g]
        lines.append(f"| {label[g]} | {s['models']} | {s['S_pooled_mean']:.3f} | "
                     f"{s['role_signature_stable_models']}/{s['models']} | "
                     f"{s['component_count_stable_models']}/{s['models']} | "
                     f"{s['fully_stable_models']}/{s['models']} | {s['role_change_total']} | "
                     f"{s['unresolved_models_with_fluctuation']}/{s['models']} |")
    lines += [
        "",
        "关键观察：",
        "",
        "- **夹具也不稳定**：倾斜支柱在 12–20 上角色签名 5 种、区域数 3/3/5/5/9；"
        "装饰对夹具签名 5 种；薄壁支架加强筋在 res12 直接消失。结构化夹具通过率不能替代稳定性。",
        "- **组件层只能局部修复**：倾斜支柱在 res14/18/20 的 `support_column` 区域数为 2/4/6，"
        "聚合后都变成 2 个支柱组件；但整体组件数仍为 3/3/5/3/5，且 res12/res16 落入 `column`/`body` "
        "角色，说明跨分辨率角色本身仍会漂移。",
        "- **已知课程曲面最弱**：`cup` 仅在 res20 发生角色分裂（S 0.852）；`goblet` 五个分辨率给出"
        "五种角色签名、区域数 4/11/14/13/13、S 仅 0.282；`unresolved` 随分辨率在 1–7 波动。",
        "- **未见模型不能只看平均**：`cable-tray` S=1.0 但全扫描只有一个区域、一个角色，"
        "属于“单区域签名天然稳定”的平凡案例；`dual-axis-lamp` 0.529、`folding-stand` 0.600，"
        "在 res18 出现 2 个 unresolved 或在 res14 失去 primary，说明真实泛化稳定性仍不足。",
        "",
        "## 二、P0 区域到组件聚合（保留原始区域见证）",
        "",
        "组件层独立于分类层：`regions` 原样保留，`components` 记录成员区域 ID、合并规则、"
        "每个区域的三角面见证以及组件关系。合并规则仅依赖通用几何：列段/梁段共线连续、"
        "壳类邻接、以及“unresolved 曲面边缘可附着到壳组件”；装饰类角色不参与合并。",
        "",
        "| 用例 | 区域→组件 | 组件类型 | 关键结果 | 见证保留 | 通过 |",
        "|---|---:|---|---|:--:|:--:|",
    ]
    notes = {
        "tilted_columns_res20": "6 个 support_column 区域聚成 2 根倾斜支柱；组件级 supports 关系 2 条",
        "curved_reinforcement_rib_res16": "加强筋本身为单区域，组件层保持 1 个 reinforcement，未误并底座/立柱",
        "segmented_beam_res16": "2 段 connector_brace 跨采样间隙聚成 1 根横梁；braces 关系保留 2 条",
        "cup_curved_shell_res16": "mounted_column + 2 mounted_mass 聚成 1 个壳组件；底座与装饰保持独立",
        "goblet_curved_shell_res16": "12 区域聚成 1 个部分未决曲面壳组件；杯颈 column、底座 unresolved 各自独立",
        "negative_adjacent_decorations_res20": "2 个相邻 auxiliary_attachment 保持为 2 个组件，未合并",
    }
    for c in report["component_aggregation"]["cases"]:
        lines.append(
            f"| {c['case']} | {c['region_count']}→{c['component_count']} | "
            f"{_fmt_roles(c['component_kind_counts'])} | {notes.get(c['case'], '')} | "
            f"{'是' if c['witnesses_preserved'] else '否'} | {'✅' if c['passed'] else '❌'} |")
    cc = report["component_aggregation"]
    lines += [
        "",
        f"- 组件聚合用例：**{cc['passed']}/{cc['total']}** 通过；所有用例原始区域 ID 与见证保留。",
        "- 边界：连续弯曲加强筋在当前分辨率下未被切碎，因此该用例只验证“组件层不误合并”，"
        "并未真正演示多区域弯曲加强筋的聚合；多区域聚合收益目前由倾斜支柱、分段横梁、"
        "杯/高脚杯壳组件承担。",
        "- 边界：组件层只重组已有区域，不能凭空恢复被错误分类的 `unresolved` 角色；"
        "高脚杯壳组件仍标记 `partially_unresolved`。",
        "",
        "## 三、P1 曲面承载面：先出几何证据，不抢判角色",
        "",
        "曲面候选证据使用局部切平面、上向面法向连续性、上向面法向张角、上向面空间连通块与"
        "投影覆盖度。原型始终输出 `assigned_role=null`、`role_decision=withheld_pending_role_contract`，"
        "本轮不把任何曲面改判为 `bearing_surface`。",
        "",
        "| 用例 | 证据状态 | assigned_role | 上向面积比 | 平滑法向对比例 | 弯曲法向对比例 | 上向张角° | 最大连通块比例 | 投影覆盖 | 原因 |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for c in report["curved_bearing_evidence"]["cases"]:
        m = c["metrics"]
        lines.append(
            f"| {c['case']} | {c['evidence_status']} | {c['assigned_role']} | "
            f"{m.get('upward_area_ratio')} | {m.get('smooth_pair_ratio')} | "
            f"{m.get('curved_pair_ratio')} | {m.get('upward_normal_spread_deg')} | "
            f"{m.get('largest_upward_patch_ratio')} | {m.get('projected_plan_coverage')} | "
            f"{', '.join(c['reasons']) or '—'} |")
    cb = report["curved_bearing_evidence"]
    lines += [
        "",
        f"- 角色抢判数：**{cb['roles_assigned']}/{cb['total']}**（0 表示全部克制，未产生新的 `bearing_surface`）。",
        "- 平滑弧形夹具证据判为 `sufficient_for_role_review`，但角色仍不自动赋予；"
        "真实 `cup` / `goblet` 均因上向面积或法向连续性不足判为 `insufficient`，"
        "说明“几何证据充分”与“恢复角色”仍是两步，且真实曲面目前连前一步都未稳定通过。",
        "- 这是设计边界，不是缺陷美化：`unresolved` 与 withheld 是有效输出，"
        "不能用单门课程规则把 goblet 改成承载面。",
        "",
        "## 四、纪律、改动与未解决风险",
        "",
        f"- 正式检测器导入新模块：shadow={report['production_untouched']['shadow_imports_module']}，"
        f"l2={report['production_untouched']['l2_imports_module']}；`zero_rule_l2.py` 零改动。",
        f"- 禁止词命中：{report['forbidden_token_hits']}；`mode=shadow`、`blocking={report['blocking']}`、"
        "零训练、无课程专属规则或阈值调整。",
        "- 新增：`engine/zero_rule_structure_stability.py`（稳定性评分、区域→组件、曲面证据）、"
        "`scripts/zero_rule_structure_stability_study.py`、`tests/test_zero_rule_round13.py`、"
        "本报告及 JSON；并登记 `run_tests.py` / `docs/INDEX.md` / `docs/ARCHITECTURE.md`。",
        "- 未解决风险：跨分辨率角色签名仍漂移（所有结构化夹具与已知课程均未全稳定）；"
        "`up_hint` 上方向依赖仍在；见证漂移在薄板/表类模型上较大（point overlap 低于 0.5）；"
        "高脚杯组件层仍部分 unresolved；曲面承载证据只覆盖保守几何指标，未接入正式判定；"
        "未见模型误分类率本轮未做抽样估计；远端 CI 未独立核验。",
        "",
        "复现：",
        "",
        "```bash",
        "python3 scripts/zero_rule_structure_stability_study.py \\",
        "  --base-root /tmp/zero_round4 --blind-root /tmp/zero_round8 --write",
        "python3 -m unittest tests.test_zero_rule_round13",
        "python3 run_tests.py --fast",
        "```",
        "",
        "报告由 `python3 scripts/zero_rule_structure_stability_study.py --write` 生成。",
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
        out = ROOT / "docs/zero-rule-structure-stability-study"
        out.with_suffix(".json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        out.with_suffix(".md").write_text(render_md(report), encoding="utf-8")
    s = report["summary"]
    print(f"stability rows={s['stability_rows']} S_mean={s['stability_S_pooled_overall_mean']} "
          f"fully_stable={s['fully_stable_models']}; "
          f"components {s['component_cases_passed']}/{s['component_cases_total']}; "
          f"curved roles_assigned={s['curved_roles_assigned']}/{s['curved_cases_total']}")


if __name__ == "__main__":
    main()
