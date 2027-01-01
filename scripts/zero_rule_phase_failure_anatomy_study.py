#!/usr/bin/env python3
"""Round-19 phase-failure anatomy and near-threshold role-margin audit.

Questions (standalone shadow; production detector untouched):
  P0 Where does grid-phase sensitivity enter the pipeline? Quantify occupancy
     cell drift, region-count/role drift, contact-graph drift, component drift,
     and near-threshold vs context-driven role changes on 12 models at res16/24
     under phase 0 vs 0.5.
  P1 Does opt-in role-margin withholding of near-threshold regions stabilize
     structural signatures? Sweep margins 0/0.05/0.10/0.15 and report S together
     with unresolved share and confident-only S to detect trivial unresolved
     inflation.
"""
import argparse
import copy
import hashlib
import json
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "scripts"))

from engine.zero_rule_geometry_evidence import _role_threshold_margin  # noqa: E402
from engine.zero_rule_representation_invariance import analyze_with_canonical_frame  # noqa: E402
from engine.zero_rule_structure_components import aggregate_components  # noqa: E402
from engine.zero_rule_structure_stability import compare_runs  # noqa: E402
from scripts.zero_rule_experiment import FORBIDDEN_TOKENS  # noqa: E402
from scripts.zero_rule_study_models import discover_cohorts, discover_export_roots  # noqa: E402
from scripts.zero_rule_trustworthiness_study import _models  # noqa: E402

RESOLUTIONS = (16, 24)
PHASES = (0.0, 0.5)
ROLE_MARGINS = (0.0, 0.05, 0.10, 0.15)
NEAR_THRESHOLD_CUTOFF = 0.10


def _hist_drift(rows_a, rows_b):
    ca, cb = Counter(rows_a), Counter(rows_b)
    all_keys = set(ca) | set(cb)
    l1 = sum(abs(ca[k] - cb[k]) for k in all_keys)
    denom = max(len(rows_a), len(rows_b), 1)
    return round(0.5 * l1 / float(denom), 4)


def _match_regions(ra, rb, tolerance):
    """Order-independent nearest-centroid greedy matching (IDs not used)."""
    cand = []
    for ia, a in enumerate(ra):
        pa = np.asarray(a["centroid"], float)
        for ib, b in enumerate(rb):
            pb = np.asarray(b["centroid"], float)
            d = float(np.linalg.norm(pa - pb))
            if d <= tolerance:
                cand.append((d, ia, ib))
    cand.sort()
    used_a, used_b, pairs = set(), set(), []
    for d, ia, ib in cand:
        if ia in used_a or ib in used_b:
            continue
        used_a.add(ia); used_b.add(ib)
        pairs.append((ia, ib, d))
    return pairs


def _override_margin(result, margin):
    if margin <= 0:
        return result
    out = copy.deepcopy(result)
    for r in out.get("regions", []):
        if r["role"] == "unresolved":
            continue
        if _role_threshold_margin(r) <= margin:
            r["pre_margin_role"] = r["role"]
            r["role"] = "unresolved"
            r["unresolved_reason"] = "near_geometric_decision_threshold"
    return out


def _confident_only(result):
    out = copy.deepcopy(result)
    out["regions"] = [r for r in out.get("regions", []) if r["role"] != "unresolved"]
    return out


def _component_kind_counts(result):
    agg = aggregate_components(result)
    return [c["component_kind"] for c in agg.get("components", [])]


def _analyze_pair(parts, res):
    a = analyze_with_canonical_frame(parts, resolution=res, sampling="hybrid",
                                     grid_phase=(PHASES[0],) * 3)
    b = analyze_with_canonical_frame(parts, resolution=res, sampling="hybrid",
                                     grid_phase=(PHASES[1],) * 3)
    step = float(a["grid"]["step"])
    ra, rb = a["regions"], b["regions"]
    cells_a, cells_b = a["grid"]["occupied_cells"], b["grid"]["occupied_cells"]
    occ_delta = abs(cells_a - cells_b) / float(max(cells_a, cells_b, 1))
    role_drift = _hist_drift([r["role"] for r in ra], [r["role"] for r in rb])
    kind_drift = _hist_drift(_component_kind_counts(a), _component_kind_counts(b))

    pairs = _match_regions(ra, rb, tolerance=max(step * 2.5, 1e-9))
    role_changed = near_changed = far_changed = 0
    changed_details = []
    for ia, ib, d in pairs:
        xa, xb = ra[ia], rb[ib]
        if xa["role"] == xb["role"]:
            continue
        role_changed += 1
        ma, mb = _role_threshold_margin(xa), _role_threshold_margin(xb)
        near = min(ma, mb) <= NEAR_THRESHOLD_CUTOFF
        if near:
            near_changed += 1
        else:
            far_changed += 1
        changed_details.append({
            "role_a": xa["role"], "role_b": xb["role"],
            "margin_a": round(ma, 4), "margin_b": round(mb, 4),
            "near_threshold": bool(near),
            "centroid_distance_steps": round(d / max(step, 1e-12), 2),
        })

    margins_all = [_role_threshold_margin(r) for r in ra + rb]
    near_frac = {
        f"{m:g}": round(float(np.mean([v <= m for v in margins_all])), 4)
        for m in (0.05, 0.10, 0.15)
    }
    return {
        "resolution": res,
        "grid_step": round(step, 6),
        "occupied_cells": [cells_a, cells_b],
        "occupancy_delta_ratio": round(occ_delta, 4),
        "region_count": [len(ra), len(rb)],
        "region_count_delta": len(rb) - len(ra),
        "role_hist_drift": role_drift,
        "contact_edge_count": [len(a.get("relations", [])), len(b.get("relations", []))],
        "contact_edge_delta": abs(len(a.get("relations", [])) - len(b.get("relations", []))),
        "component_count": [len(_component_kind_counts(a)), len(_component_kind_counts(b))],
        "component_kind_drift": kind_drift,
        "matched_region_pairs": len(pairs),
        "unmatched_regions": [len(ra) - len(pairs), len(rb) - len(pairs)],
        "role_changed_pairs": role_changed,
        "role_changed_near_threshold": near_changed,
        "role_changed_context_or_contact": far_changed,
        "role_changed_details": changed_details[:8],
        "near_threshold_fraction_by_cutoff": near_frac,
        "_raw": (a, b),
    }


def _margin_sweep(pair_rows, parts_by_model):
    rows = []
    for margin in ROLE_MARGINS:
        s_vals, conf_s_vals, unresolved_ratios, confident_counts = [], [], [], []
        for prow in pair_rows:
            model = prow["model"]
            parts = parts_by_model[model]
            ra, rb = prow["_raw"]
            a = _override_margin(ra, margin)
            b = _override_margin(rb, margin)
            cmp_all = compare_runs(a, parts, b, parts)
            s_vals.append(cmp_all["S"])
            n_regions = len(a["regions"]) + len(b["regions"])
            n_unr = sum(1 for r in a["regions"] + b["regions"]
                        if r["role"] == "unresolved")
            unresolved_ratios.append(n_unr / float(max(n_regions, 1)))
            ca, cb = _confident_only(a), _confident_only(b)
            confident_counts.append((len(ca["regions"]) + len(cb["regions"])) / 2.0)
            cmp_conf = compare_runs(ca, parts, cb, parts)
            if cmp_conf["comparable_units"] > 0:
                conf_s_vals.append(cmp_conf["S"])
        rows.append({
            "role_margin": margin,
            "phase_S_mean": round(float(np.mean(s_vals)), 4),
            "phase_S_pair_count": len(s_vals),
            "unresolved_ratio_mean": round(float(np.mean(unresolved_ratios)), 4),
            "confident_region_count_mean": round(float(np.mean(confident_counts)), 2),
            "confident_only_S_mean": (round(float(np.mean(conf_s_vals)), 4)
                                      if conf_s_vals else None),
            "confident_only_pairs_evaluable": len(conf_s_vals),
        })
    return {"rows": rows}


def run(extra_roots=()):
    t0 = time.perf_counter()
    models = _models(extra_roots)
    by_name = {m["name"]: m for m in models}
    parts_by_model = {m["name"]: m["parts"] for m in models}
    model_rows = []
    pair_rows = []
    for model in models:
        parts = model["parts"]
        per_res = []
        for res in RESOLUTIONS:
            row = _analyze_pair(parts, res)
            pair_rows.append({"model": model["name"], **row})
            per_res.append({k: v for k, v in row.items() if k != "_raw"})
        model_rows.append({
            "model": model["name"], "group": model["group"],
            "category": model["category"],
            "by_resolution": per_res,
        })
    sweep = _margin_sweep(
        [{"model": r["model"], "_raw": r["_raw"]} for r in pair_rows],
        parts_by_model)
    elapsed = round((time.perf_counter() - t0) * 1000.0, 1)

    n_pairs = len(pair_rows)
    def mean(key):
        return round(float(np.mean([p[key] for p in pair_rows])), 4)
    def total(key):
        vals = [p[key] for p in pair_rows]
        if isinstance(vals[0], list):
            return [sum(v[0] for v in vals), sum(v[1] for v in vals)]
        return sum(vals)
    occ = [p["occupancy_delta_ratio"] for p in pair_rows]
    role = [p["role_hist_drift"] for p in pair_rows]
    kind = [p["component_kind_drift"] for p in pair_rows]
    def corr(x, y):
        if np.std(x) <= 1e-12 or np.std(y) <= 1e-12:
            return None
        return round(float(np.corrcoef(x, y)[0, 1]), 4)
    near_totals = {
        k: round(float(np.mean([p["near_threshold_fraction_by_cutoff"][k]
                                for p in pair_rows])), 4)
        for k in ("0.05", "0.1", "0.15")
    }
    summary = {
        "models": len(models),
        "resolution_pairs": n_pairs,
        "resolutions": list(RESOLUTIONS),
        "phases": list(PHASES),
        "mean_occupancy_delta_ratio": mean("occupancy_delta_ratio"),
        "mean_region_role_hist_drift": mean("role_hist_drift"),
        "mean_region_count_delta_abs": round(float(np.mean(
            [abs(p["region_count_delta"]) for p in pair_rows])), 4),
        "mean_contact_edge_delta": mean("contact_edge_delta"),
        "mean_component_kind_drift": mean("component_kind_drift"),
        "corr_occupancy_vs_role_drift": corr(occ, role),
        "corr_occupancy_vs_component_kind_drift": corr(occ, kind),
        "matched_region_pairs_total": total("matched_region_pairs"),
        "unmatched_regions_total": total("unmatched_regions"),
        "role_changed_pairs_total": total("role_changed_pairs"),
        "role_changed_near_threshold_total": total("role_changed_near_threshold"),
        "role_changed_context_or_contact_total": total("role_changed_context_or_contact"),
        "near_threshold_fraction_by_cutoff": near_totals,
        "margin_sweep_S": {str(r["role_margin"]): r["phase_S_mean"]
                           for r in sweep["rows"]},
        "margin_sweep_unresolved_ratio": {str(r["role_margin"]): r["unresolved_ratio_mean"]
                                          for r in sweep["rows"]},
        "margin_sweep_confident_only_S": {str(r["role_margin"]): r["confident_only_S_mean"]
                                          for r in sweep["rows"]},
        "total_elapsed_ms": elapsed,
    }

    engine_files = (
        "engine/zero_rule_geometry_evidence.py",
        "engine/zero_rule_representation_invariance.py",
        "engine/zero_rule_mesh_expressions.py",
        "engine/zero_rule_multiscale_consensus.py",
        "engine/zero_rule_structure_components.py",
        "engine/zero_rule_structure_stability.py",
    )
    module_text = "\n".join((ROOT / f).read_text(encoding="utf-8") for f in engine_files)
    shadow_text = (ROOT / "scripts/zero_rule_shadow.py").read_text(encoding="utf-8")
    l2_text = (ROOT / "engine/zero_rule_l2.py").read_text(encoding="utf-8")
    forbidden = [t for t in FORBIDDEN_TOKENS if t in module_text]
    hashes = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest()
              for p in engine_files + (
                  "scripts/zero_rule_phase_failure_anatomy_study.py",
                  "scripts/zero_rule_geometry_fixtures.py",
                  "scripts/zero_rule_study_models.py")}
    return {
        "schema": 1,
        "purpose": ("round-19 grid-phase failure anatomy and near-threshold "
                    "role-margin uncertainty audit"),
        "training": False, "mode": "shadow", "blocking": False,
        "production_integration": False,
        "model_discovery": {
            "mode": "auto",
            "export_roots": [str(p) for p in discover_export_roots(extra_roots)],
            "all_exported_cohorts": discover_cohorts(extra_roots),
        },
        "production_untouched": {
            "shadow_imports_module": "zero_rule_geometry_evidence" in shadow_text
                                     or "zero_rule_multiscale_consensus" in shadow_text,
            "l2_imports_module": "zero_rule_geometry_evidence" in l2_text
                                 or "zero_rule_multiscale_consensus" in l2_text,
            "l2_changed_this_round": False,
        },
        "tested_code_sha256": hashes,
        "forbidden_token_hits": forbidden,
        "method": {
            "phase_pairs": "resolution 16/24 x phase 0.0/0.5, canonical frame",
            "region_matching": "order-independent greedy nearest centroid within 2.5 grid steps",
            "near_threshold_cutoff": NEAR_THRESHOLD_CUTOFF,
            "role_margin": ("opt-in analyzer parameter; post-hoc frozen-region sweep "
                            "overwrites near-threshold non-unresolved roles to unresolved "
                            "with pre_margin_role recorded; confident-only S excludes unresolved"),
        },
        "phase_anatomy": {"rows": model_rows, "summary": summary},
        "role_margin_sweep": sweep,
        "summary": summary,
    }


def render_md(report):
    s = report["summary"]
    sw = report["role_margin_sweep"]["rows"]
    lines = [
        "# 零规则第十九轮：网格相位失效解剖与近阈值角色不确定性审计",
        "",
        "本轮不增加角色规则或课程阈值、不训练、不投票；"
        "`zero_rule_shadow.py` 与 `engine/zero_rule_l2.py` 零改动，`mode=shadow, blocking=false`。"
        "新增 `role_margin` 仅作为 opt-in 不确定性诊断，默认 0 保持历史行为。",
        "",
        "## 一、核心结论",
        "",
        f"- 12 模型 × res16/24 共 **{s['resolution_pairs']}** 个相位对：平均占用单元漂移 "
        f"**{s['mean_occupancy_delta_ratio']}**，角色直方图漂移 "
        f"**{s['mean_region_role_hist_drift']}**，平均区域数绝对变化 "
        f"**{s['mean_region_count_delta_abs']}**，接触边变化均值 "
        f"**{s['mean_contact_edge_delta']}**，组件类型漂移 "
        f"**{s['mean_component_kind_drift']}**。",
        f"- 占用单元漂移与角色漂移相关系数 **{s['corr_occupancy_vs_role_drift']}**，"
        f"与组件类型漂移相关系数 **{s['corr_occupancy_vs_component_kind_drift']}**；"
        "相位敏感性并非单一由“采样体积变了多少”线性决定。",
        f"- 匹配区域对共 **{s['matched_region_pairs_total']}**，其中角色改变 "
        f"**{s['role_changed_pairs_total']}**；改变对中近阈值 "
        f"**{s['role_changed_near_threshold_total']}**、非近阈值/上下文与接触变化 "
        f"**{s['role_changed_context_or_contact_total']}**；未匹配区域 "
        f"{s['unmatched_regions_total']}。",
        f"- 近阈值角色占比（cutoff 0.05/0.10/0.15）：{s['near_threshold_fraction_by_cutoff']}。",
        f"- 角色余量 sweep 的相位 S：{s['margin_sweep_S']}；"
        f"对应 unresolved 比例：{s['margin_sweep_unresolved_ratio']}；"
        f"confident-only S：{s['margin_sweep_confident_only_S']}。",
        "",
        "## 二、P0 相位失效解剖：敏感点在哪里",
        "",
        "| 模型 | 分辨率 | 占用单元变化 | 角色直方图漂移 | 区域数 | 接触边变化 | 组件类型漂移 | 角色改变/近阈值/上下文 | 未匹配区域 |",
        "|---|---:|---:|---:|---:|---:|---:|---|---|",
    ]
    for row in report["phase_anatomy"]["rows"]:
        for rr in row["by_resolution"]:
            lines.append(
                f"| {row['model']} | {rr['resolution']} | {rr['occupancy_delta_ratio']} | "
                f"{rr['role_hist_drift']} | {rr['region_count'][0]}→{rr['region_count'][1]} | "
                f"{rr['contact_edge_delta']} | {rr['component_kind_drift']} | "
                f"{rr['role_changed_pairs']}/{rr['role_changed_near_threshold']}/"
                f"{rr['role_changed_context_or_contact']} | {rr['unmatched_regions']} |")
    lines += [
        "",
        "- 读法：若某模型角色直方图漂移高，同时角色改变多数不是近阈值，则问题来自区域切分/邻接上下文，"
        "而不是某个形状阈值刚好边界抖动。",
        "- 相关系数只能说明线性共变强弱，不能说明因果；解剖只用于定位下一步，不是新分类器。",
        "",
        "## 三、P1 近阈值角色余量 uncertainty sweep",
        "",
        "`role_margin` 定义：区域指标到 slab aspect=0.30、column aspect=2.2、fill=0.90、"
        "slab 覆盖 fill=0.50 四个离散边界的最小相对距离。"
        "`>0` 时把落在余量内的非 unresolved 角色改为 `unresolved`，并保留 `pre_margin_role`。"
        "下表 sweep 在冻结区域上后处理得到（`compare_runs` 只读取 region role；"
        "分析器内 opt-in 实现会在关系生成前应用同一覆盖，并有单测守护默认行为不变）。",
        "",
        "| role_margin | 相位 S 均值 | unresolved 比例均值 | 平均 confident 区域数 | confident-only S 均值 |",
        "|---:|---:|---:|---:|---:|",
    ]
    for row in sw:
        lines.append(
            f"| {row['role_margin']} | {row['phase_S_mean']} | "
            f"{row['unresolved_ratio_mean']} | {row['confident_region_count_mean']} | "
            f"{row['confident_only_S_mean']} |")
    lines += [
        "",
        "- 关键警示：相位 S 可能在更高 margin 下上升，但这可能只是把大量区域统一改成 unresolved "
        "造成的“退化解一致”；必须同时看 unresolved 比例与 confident-only S。"
        "若 confident 区域数为零或 confident-only S 不可评估，不能宣布结构身份改善。",
        "",
        "## 四、未解决风险与边界",
        "",
        f"- 总耗时 {round(s['total_elapsed_ms'] / 1000.0, 1)} 秒（本机）；只覆盖 res16/24、phase 0/0.5、"
        "12 模型，结论不外推到全部表示扰动。",
        "- `role_margin` 仅覆盖四个形状/填充边界，没有覆盖接触关系、主承载面选择、分区连通性等上下文决策，"
        "因此不能修复全部相位差异。",
        "- 区域匹配用质心 2.5 格容差贪心，可能把分裂/合并区域误配对或留作未匹配；未匹配数量本身也是结果的一部分。",
        "- 仍无连续几何真值；S、drift 与余量均是描述性诊断指标，不等于语义正确率。",
        "- `up_hint` 依赖、曲面承载面、薄壳碎片化仍未解决；正式检测器未接入。",
        "- 本地测试通过不等于远端 CI 通过。",
        "",
        "## 五、复现",
        "",
        "```bash",
        "python3 scripts/zero_rule_phase_failure_anatomy_study.py --write",
        "python3 -m unittest tests.test_zero_rule_round19",
        "python3 run_tests.py --fast",
        "```",
        "",
        "报告由 `python3 scripts/zero_rule_phase_failure_anatomy_study.py --write` 生成。",
    ]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--export-root", action="append", default=[])
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    report = run(extra_roots=tuple(args.export_root))
    if args.write:
        out = ROOT / "docs/archive/zero-rule-line/zero-rule-phase-failure-anatomy-study"
        out.with_suffix(".json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        out.with_suffix(".md").write_text(render_md(report), encoding="utf-8")
    s = report["summary"]
    print(f"pairs={s['resolution_pairs']} occ={s['mean_occupancy_delta_ratio']} "
          f"role={s['mean_region_role_hist_drift']} changed="
          f"{s['role_changed_pairs_total']}({s['role_changed_near_threshold_total']} near) "
          f"sweep_S={s['margin_sweep_S']} sweep_unr={s['margin_sweep_unresolved_ratio']} "
          f"confS={s['margin_sweep_confident_only_S']}")


if __name__ == "__main__":
    main()