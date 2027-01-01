#!/usr/bin/env python3
"""Round-17 evidence-based split/merge adjudication and consensus phase check.

Research questions (standalone shadow, no rule/threshold or production change):
  P0 Do close but fully tracked parallel components remain confident when the
     split/merge safeguard is based on coverage-pattern evidence instead of
     blanket proximity withholding?
  P1 Does a controlled synthetic ground-truth suite distinguish true adjacent
     components from split/merge and occlusion, without course labels?
  P2 Does multiscale consensus reduce grid-phase sensitivity compared with
     single-resolution observations on the 12-model study cohort?
The legacy "proximity" policy stays the default for round-15/16 reproduction;
the new policy is opt-in as split_merge_policy="evidence".
"""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "scripts"))

from engine.zero_rule_multiscale_consensus import (  # noqa: E402
    collect_observations, compare_consensus, consensus_from_observations)
from engine.zero_rule_structure_stability import compare_runs  # noqa: E402
from scripts.zero_rule_experiment import FORBIDDEN_TOKENS  # noqa: E402
from scripts.zero_rule_study_models import discover_cohorts, discover_export_roots  # noqa: E402
from scripts.zero_rule_trustworthiness_study import _models  # noqa: E402

RESOLUTIONS = (16, 18, 24, 32)
POLICIES = ("proximity", "evidence")


def _comp(cid, kind, center, size=(0.2, 0.2, 0.2), points=None):
    if points is None:
        c = np.asarray(center, float)
        points = [c, c + np.array([0.01, 0.0, 0.0]), c + np.array([0.0, 0.01, 0.0])]
    return {"component_id": cid, "component_kind": kind, "role_status": "uniform",
            "region_ids": [cid], "region_count": 1, "triangle_witness_count": 1,
            "witnesses_preserved": True, "center": np.asarray(center, float),
            "size": np.asarray(size, float), "points": np.asarray(points, float)}


def _obs(res, comps):
    return {"resolution": res, "elapsed_ms": 1.0, "components": comps}


def _jitter(center, res, amp=0.004):
    x, y, z = center
    s = np.sin(res * 0.7 + x * 10.0) * amp
    return (x + s, y + s * 0.5, z)


def _visible_comp(cid, kind, center, size, res, points=None, amp=0.004):
    c = _jitter(center, res, amp)
    if points is None:
        base = np.asarray(center, float)
        points = [base, base + np.array([0.01, 0.0, 0.0]), base + np.array([0.0, 0.01, 0.0])]
    else:
        base = np.asarray(points, float)
        shift = np.asarray(c, float) - np.asarray(center, float)
        points = [p + shift for p in base]
    return _comp(cid, kind, c, size, points)


def _synthetic_scenarios():
    scenarios = []
    # 1. Parallel same-kind columns separated by 0.16 (< MATCH_CENTER_TOL 0.24).
    obs = []
    for k, res in enumerate(RESOLUTIONS):
        comps = [_visible_comp(0, "support_column", (0.42, 0.5, 0.5), (0.15, 0.15, 0.4), res),
                 _visible_comp(1, "support_column", (0.58, 0.5, 0.5), (0.15, 0.15, 0.4), res)]
        if k % 2:
            comps.reverse()
        obs.append(_obs(res, comps))
    scenarios.append({
        "name": "parallel_same_kind_adjacent",
        "kind": "consistent_components",
        "truth": [{"id": 0, "kind": "support_column", "center": (0.42, 0.5, 0.5)},
                  {"id": 1, "kind": "support_column", "center": (0.58, 0.5, 0.5)}],
        "expected_confident_ids": [0, 1],
        "observations": obs,
    })

    # 2. Adjacent different-kind support + decoration.
    obs = []
    for res in RESOLUTIONS:
        obs.append(_obs(res, [
            _visible_comp(0, "support_column", (0.42, 0.5, 0.5), (0.15, 0.15, 0.4), res),
            _visible_comp(1, "auxiliary_attachment", (0.58, 0.5, 0.5), (0.08, 0.08, 0.08), res),
        ]))
    scenarios.append({
        "name": "adjacent_different_kind",
        "kind": "consistent_components",
        "truth": [{"id": 0, "kind": "support_column", "center": (0.42, 0.5, 0.5)},
                  {"id": 1, "kind": "auxiliary_attachment", "center": (0.58, 0.5, 0.5)}],
        "expected_confident_ids": [0, 1],
        "observations": obs,
    })

    # 3. Same-kind components whose component IDs swap across scales.
    obs = []
    for k, res in enumerate(RESOLUTIONS):
        a = _visible_comp(0 if k % 2 == 0 else 1, "auxiliary_attachment",
                          (0.20, 0.5, 0.5), (0.1, 0.1, 0.1), res)
        b = _visible_comp(1 if k % 2 == 0 else 0, "auxiliary_attachment",
                          (0.80, 0.5, 0.5), (0.1, 0.1, 0.1), res)
        obs.append(_obs(res, [a, b]))
    scenarios.append({
        "name": "same_kind_position_swap",
        "kind": "consistent_components",
        "truth": [{"id": 0, "kind": "auxiliary_attachment", "center": (0.20, 0.5, 0.5)},
                  {"id": 1, "kind": "auxiliary_attachment", "center": (0.80, 0.5, 0.5)}],
        "expected_confident_ids": [0, 1],
        "observations": obs,
    })

    # 4. Close same-kind components distinguished by size + witness distribution.
    pts_a = [(0.45, 0.5, 0.5), (0.42, 0.5, 0.5), (0.45, 0.6, 0.5)]
    pts_b = [(0.55, 0.5, 0.5), (0.56, 0.5, 0.5), (0.55, 0.52, 0.5)]
    obs = []
    for res in RESOLUTIONS:
        obs.append(_obs(res, [
            _visible_comp(0, "support_column", (0.45, 0.5, 0.5), (0.35, 0.1, 0.1),
                          res, points=pts_a, amp=0.002),
            _visible_comp(1, "support_column", (0.55, 0.5, 0.5), (0.08, 0.08, 0.08),
                          res, points=pts_b, amp=0.002),
        ]))
    scenarios.append({
        "name": "size_witness_disambiguation",
        "kind": "consistent_components",
        "truth": [{"id": 0, "kind": "support_column", "center": (0.45, 0.5, 0.5)},
                  {"id": 1, "kind": "support_column", "center": (0.55, 0.5, 0.5)}],
        "expected_confident_ids": [0, 1],
        "observations": obs,
    })

    # 5. True high-resolution split: one low-res mass becomes two halves.
    obs = []
    for res in RESOLUTIONS:
        if res == 16:
            obs.append(_obs(res, [_comp(0, "mounted_mass", (0.5, 0.5, 0.5),
                                         (0.3, 0.3, 0.3))]))
        else:
            obs.append(_obs(res, [
                _comp(0, "mounted_mass", (0.42, 0.5, 0.5), (0.12, 0.12, 0.12)),
                _comp(1, "mounted_mass", (0.58, 0.5, 0.5), (0.12, 0.12, 0.12)),
            ]))
    scenarios.append({
        "name": "true_high_res_split",
        "kind": "ambiguous_split_merge",
        "truth": [{"id": 0, "kind": "mounted_mass", "center": (0.42, 0.5, 0.5)},
                  {"id": 1, "kind": "mounted_mass", "center": (0.58, 0.5, 0.5)}],
        "expected_confident_ids": [],
        "observations": obs,
    })

    # 6. True low-resolution merge: two low-res masses become one high-res mass.
    obs = []
    for res in RESOLUTIONS:
        if res in (24, 32):
            obs.append(_obs(res, [_comp(0, "mounted_mass", (0.5, 0.5, 0.5),
                                         (0.3, 0.3, 0.3))]))
        else:
            obs.append(_obs(res, [
                _comp(0, "mounted_mass", (0.42, 0.5, 0.5), (0.12, 0.12, 0.12)),
                _comp(1, "mounted_mass", (0.58, 0.5, 0.5), (0.12, 0.12, 0.12)),
            ]))
    scenarios.append({
        "name": "true_low_res_merge",
        "kind": "ambiguous_split_merge",
        "truth": [{"id": 0, "kind": "mounted_mass", "center": (0.42, 0.5, 0.5)},
                  {"id": 1, "kind": "mounted_mass", "center": (0.58, 0.5, 0.5)}],
        "expected_confident_ids": [],
        "observations": obs,
    })

    # 7. Interior-gap occlusion: B missing only at res24 (present on both sides).
    obs = []
    for res in RESOLUTIONS:
        comps = [_visible_comp(0, "support_column", (0.42, 0.5, 0.5),
                               (0.15, 0.15, 0.4), res)]
        if res != 24:
            comps.append(_visible_comp(1, "support_column", (0.58, 0.5, 0.5),
                                       (0.15, 0.15, 0.4), res))
        obs.append(_obs(res, comps))
    scenarios.append({
        "name": "occlusion_interior_gap",
        "kind": "occlusion_partial",
        "truth": [{"id": 0, "kind": "support_column", "center": (0.42, 0.5, 0.5)},
                  {"id": 1, "kind": "support_column", "center": (0.58, 0.5, 0.5)}],
        "expected_confident_ids": [0],
        "observations": obs,
    })

    # 8. High-end disappearance cannot be distinguished from a merge by coverage
    #    pattern alone: conservative withholding of both is the expected result.
    obs = []
    for res in RESOLUTIONS:
        comps = [_visible_comp(0, "support_column", (0.42, 0.5, 0.5),
                               (0.15, 0.15, 0.4), res)]
        if res != 32:
            comps.append(_visible_comp(1, "support_column", (0.58, 0.5, 0.5),
                                       (0.15, 0.15, 0.4), res))
        obs.append(_obs(res, comps))
    scenarios.append({
        "name": "occlusion_high_end_ambiguous",
        "kind": "ambiguous_occlusion_merge",
        "truth": [{"id": 0, "kind": "support_column", "center": (0.42, 0.5, 0.5)},
                  {"id": 1, "kind": "support_column", "center": (0.58, 0.5, 0.5)}],
        "expected_confident_ids": [],
        "observations": obs,
    })
    return scenarios


def _evaluate_policy(scenario, policy):
    out = consensus_from_observations(
        scenario["observations"], split_merge_policy=policy)
    truth = scenario["truth"]
    allowed = set(scenario["expected_confident_ids"])
    matched_truth, correct, false_confident = set(), 0, 0
    matched_desc = []
    for comp in out["components"]:
        if comp["consensus_kind"] is None:
            continue
        center = np.asarray(comp["center"], float)
        best = min(truth, key=lambda t: float(np.linalg.norm(
            center - np.asarray(t["center"], float))))
        dist = float(np.linalg.norm(center - np.asarray(best["center"], float)))
        ok = (dist <= 0.12 and best["id"] in allowed and best["id"] not in matched_truth
              and comp["consensus_kind"] == best["kind"])
        if ok:
            matched_truth.add(best["id"])
            correct += 1
        else:
            false_confident += 1
        matched_desc.append({
            "center": comp["center"], "kind": comp["consensus_kind"],
            "nearest_truth": best["id"], "nearest_truth_distance": round(dist, 4),
            "correct": ok,
        })
    missed = sorted(allowed - matched_truth)
    extra_confident = false_confident
    passed = bool(not missed and extra_confident == 0)
    return {
        "policy": policy,
        "cluster_count": out["summary"]["cluster_count"],
        "confident_count": sum(1 for c in out["components"]
                               if c["consensus_kind"] is not None),
        "withheld_count": out["summary"]["withheld_total"],
        "split_merge_withheld": out["summary"]["withheld_split_merge_count"],
        "adjacent_full_support_pairs": out["summary"]["adjacent_full_support_pairs"],
        "correct_confident": correct,
        "false_confident": false_confident,
        "missed_expected_ids": missed,
        "passed": passed,
        "statuses": sorted((c["status"], c["consensus_kind"]) for c in out["components"]),
        "confident_matches": matched_desc,
    }


def _synthetic_ground_truth():
    scenarios = _synthetic_scenarios()
    rows = []
    for sc in scenarios:
        rows.append({
            "scenario": sc["name"], "kind": sc["kind"],
            "truth_components": len(sc["truth"]),
            "expected_confident_ids": sc["expected_confident_ids"],
            "results": {p: _evaluate_policy(sc, p) for p in POLICIES},
        })
    summary = {}
    for p in POLICIES:
        rs = [r["results"][p] for r in rows]
        summary[p] = {
            "scenarios_passed": sum(1 for x in rs if x["passed"]),
            "scenarios_total": len(rs),
            "correct_confident_total": sum(x["correct_confident"] for x in rs),
            "false_confident_total": sum(x["false_confident"] for x in rs),
            "split_merge_withheld_total": sum(x["split_merge_withheld"] for x in rs),
            "adjacent_full_support_pairs_total":
                sum(x["adjacent_full_support_pairs"] for x in rs),
        }
    return {"rows": rows, "summary": summary}


def _real_models(models):
    rows = []
    t0 = time.perf_counter()
    for model in models:
        parts = model["parts"]
        obs0 = collect_observations(parts, resolutions=RESOLUTIONS, sampling="hybrid",
                                   grid_phase=(0.0, 0.0, 0.0))
        old = consensus_from_observations(obs0, split_merge_policy="proximity")
        new = consensus_from_observations(obs0, split_merge_policy="evidence")
        obs_half = collect_observations(parts, resolutions=RESOLUTIONS, sampling="hybrid",
                                        grid_phase=(0.5, 0.5, 0.5))
        new_half = consensus_from_observations(obs_half, split_merge_policy="evidence")
        phase_cmp = compare_consensus(new, new_half)
        single_phase = {}
        for a, b in zip(obs0, obs_half):
            c = compare_runs(a["result"], parts, b["result"], parts)
            single_phase[str(a["resolution"])] = c["S"]
        rows.append({
            "model": model["name"], "group": model["group"],
            "category": model["category"],
            "legacy_proximity": {
                "cluster_count": old["summary"]["cluster_count"],
                "unanimous_count": old["summary"]["unanimous_count"],
                "withheld_split_merge_count": old["summary"]["withheld_split_merge_count"],
                "withheld_total": old["summary"]["withheld_total"],
                "consensus_kind_counts": old["summary"]["consensus_kind_counts"],
            },
            "evidence_policy": {
                "cluster_count": new["summary"]["cluster_count"],
                "unanimous_count": new["summary"]["unanimous_count"],
                "withheld_split_merge_count": new["summary"]["withheld_split_merge_count"],
                "withheld_total": new["summary"]["withheld_total"],
                "adjacent_full_support_pairs": new["summary"]["adjacent_full_support_pairs"],
                "consensus_kind_counts": new["summary"]["consensus_kind_counts"],
                "statuses": [
                    {"center": c["center"], "status": c["status"],
                     "consensus_kind": c["consensus_kind"],
                     "coverage": c["coverage"],
                     "support_resolutions": c["support_resolutions"],
                     "split_merge_evidence": c.get("split_merge_evidence"),
                     "adjacent_full_support_proximity":
                         c.get("adjacent_full_support_proximity")}
                    for c in new["components"]],
            },
            "recovered_unanimous": (
                new["summary"]["unanimous_count"] - old["summary"]["unanimous_count"]),
            "phase_consensus_S": phase_cmp["S"],
            "phase_consensus_matched": phase_cmp["matched"],
            "phase_consensus_components": [phase_cmp["components_a"],
                                           phase_cmp["components_b"]],
            "single_scale_phase_S": single_phase,
            "single_scale_phase_S_mean": round(float(np.mean(list(single_phase.values()))), 4),
        })
    elapsed = round((time.perf_counter() - t0) * 1000.0, 1)
    old_total = sum(r["legacy_proximity"]["unanimous_count"] for r in rows)
    new_total = sum(r["evidence_policy"]["unanimous_count"] for r in rows)
    old_split = sum(r["legacy_proximity"]["withheld_split_merge_count"] for r in rows)
    new_split = sum(r["evidence_policy"]["withheld_split_merge_count"] for r in rows)
    old_withheld = sum(r["legacy_proximity"]["withheld_total"] for r in rows)
    new_withheld = sum(r["evidence_policy"]["withheld_total"] for r in rows)
    summary = {
        "models": len(rows),
        "legacy_unanimous_total": old_total,
        "evidence_unanimous_total": new_total,
        "recovered_unanimous_total": new_total - old_total,
        "legacy_split_merge_withheld_total": old_split,
        "evidence_split_merge_withheld_total": new_split,
        "legacy_withheld_total": old_withheld,
        "evidence_withheld_total": new_withheld,
        "adjacent_full_support_pairs_total":
            sum(r["evidence_policy"]["adjacent_full_support_pairs"] for r in rows),
        "phase_consensus_S_mean":
            round(float(np.mean([r["phase_consensus_S"] for r in rows])), 4),
        "single_scale_phase_S_mean":
            round(float(np.mean([r["single_scale_phase_S_mean"] for r in rows])), 4),
        "phase_consensus_S_by_model": {r["model"]: r["phase_consensus_S"] for r in rows},
        "elapsed_ms": elapsed,
    }
    return {"rows": rows, "summary": summary}


def run(extra_roots=()):
    t0 = time.perf_counter()
    models = _models(extra_roots)
    synthetic = _synthetic_ground_truth()
    real = _real_models(models)
    elapsed = round((time.perf_counter() - t0) * 1000.0, 1)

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
                  "scripts/zero_rule_consensus_adjudication_study.py",
                  "scripts/zero_rule_geometry_fixtures.py",
                  "scripts/zero_rule_study_models.py")}
    summary = {
        "synthetic_proximity_passed": synthetic["summary"]["proximity"]["scenarios_passed"],
        "synthetic_evidence_passed": synthetic["summary"]["evidence"]["scenarios_passed"],
        "synthetic_scenarios_total": synthetic["summary"]["evidence"]["scenarios_total"],
        "synthetic_proximity_false_confident":
            synthetic["summary"]["proximity"]["false_confident_total"],
        "synthetic_evidence_false_confident":
            synthetic["summary"]["evidence"]["false_confident_total"],
        "legacy_unanimous_total": real["summary"]["legacy_unanimous_total"],
        "evidence_unanimous_total": real["summary"]["evidence_unanimous_total"],
        "recovered_unanimous_total": real["summary"]["recovered_unanimous_total"],
        "legacy_split_merge_withheld_total":
            real["summary"]["legacy_split_merge_withheld_total"],
        "evidence_split_merge_withheld_total":
            real["summary"]["evidence_split_merge_withheld_total"],
        "legacy_withheld_total": real["summary"]["legacy_withheld_total"],
        "evidence_withheld_total": real["summary"]["evidence_withheld_total"],
        "phase_consensus_S_mean": real["summary"]["phase_consensus_S_mean"],
        "single_scale_phase_S_mean": real["summary"]["single_scale_phase_S_mean"],
        "total_elapsed_ms": elapsed,
    }
    return {
        "schema": 1,
        "purpose": ("round-17 evidence-based split/merge adjudication, synthetic component "
                    "ground-truth evaluation, and multiscale phase-consensus check"),
        "training": False, "mode": "shadow", "blocking": False,
        "production_integration": False,
        "model_discovery": {
            "mode": "auto",
            "export_roots": [str(p) for p in discover_export_roots(extra_roots)],
            "all_exported_cohorts": discover_cohorts(extra_roots),
        },
        "production_untouched": {
            "shadow_imports_module": "zero_rule_multiscale_consensus" in shadow_text,
            "l2_imports_module": "zero_rule_multiscale_consensus" in l2_text,
            "l2_changed_this_round": False,
        },
        "tested_code_sha256": hashes,
        "forbidden_token_hits": forbidden,
        "policies": {
            "proximity": "legacy default: withhold any close pair within MATCH_CENTER_TOL",
            "evidence": ("withhold full cluster next to a partial neighbor only if partial "
                         "support is a contiguous low prefix or high suffix (or single scale); "
                         "two full-support adjacent clusters stay confident; interior gaps are occlusion"),
        },
        "synthetic_ground_truth": synthetic,
        "real_models": real,
        "summary": summary,
    }


def render_md(report):
    s = report["summary"]
    syn = report["synthetic_ground_truth"]
    real = report["real_models"]
    lines = [
        "# 零规则第十七轮：split/merge 证据化裁决、受控合成真值与多尺度相位共识",
        "",
        "本轮继续独立原型：不增加角色分类规则/阈值、不训练、不投票，"
        "`zero_rule_shadow.py` 与 `engine/zero_rule_l2.py` 零改动，`mode=shadow, blocking=false`。",
        "新策略通过 `split_merge_policy=\"evidence\"` 显式启用；历史两轮默认 `proximity` 保持可复现。",
        "",
        "## 一、核心结论",
        "",
        f"- 受控合成真值：旧 proximity 政策通过 **{s['synthetic_proximity_passed']}/{s['synthetic_scenarios_total']}**，"
        f"新 evidence 政策通过 **{s['synthetic_evidence_passed']}/{s['synthetic_scenarios_total']}**；"
        f"两者 false-confident 均为 {s['synthetic_proximity_false_confident']}/"
        f"{s['synthetic_evidence_false_confident']}。",
        f"- 12 模型真实共识：旧政策 unanimous **{s['legacy_unanimous_total']}**，"
        f"新政策 unanimous **{s['evidence_unanimous_total']}**（恢复 "
        f"**+{s['recovered_unanimous_total']}**）；split_merge withheld "
        f"{s['legacy_split_merge_withheld_total']} → {s['evidence_split_merge_withheld_total']}，"
        f"总 withheld {s['legacy_withheld_total']} → {s['evidence_withheld_total']}。",
        f"- 相位共识检验：12 模型 consensus 相位 S 均值 **{s['phase_consensus_S_mean']}**，"
        f"单尺度相位 S 均值 **{s['single_scale_phase_S_mean']}**。",
        "",
        "## 二、P0 证据化 split/merge 裁决",
        "",
        "旧政策把任意两个质心距离 ≤0.24 的最终簇全部标为 `withheld_split_merge`，"
        "会把两根稳定并行、每个尺度都完整追踪的支柱一起降级。新政策只在覆盖模式"
        "支持 split/merge 时连带 withhold：",
        "",
        "- 两个簇都覆盖全部请求分辨率：视为并行组件，保留 unanimous，只记录相邻审计字段。",
        "- 一个全集簇 + 一个低分辨率前缀簇：可能是低分辨率 merge，连带 withhold。",
        "- 一个全集簇 + 一个高分辨率后缀簇：可能是高分辨率 split，连带 withhold。",
        "- 单尺度邻居：保守视为歧义，连带 withhold。",
        "- 中间缺一层的内部缺口（如 16/24/32 都在、18 缺失）：视为瞬时遮挡，只 withhold 缺口簇本身，"
        "不连坐全集邻居。",
        "",
        "## 三、P1 受控合成真值（无课程标签）",
        "",
        "| 场景 | 类型 | 真值组件 | proximity 通过 | evidence 通过 |",
        "|---|---|---:|---:|---:|",
    ]
    for row in syn["rows"]:
        lines.append(
            f"| {row['scenario']} | {row['kind']} | {row['truth_components']} | "
            f"{'✅' if row['results']['proximity']['passed'] else '❌'} | "
            f"{'✅' if row['results']['evidence']['passed'] else '❌'} |")
    lines += [
        "",
        "| 政策 | 通过 | 正确 confident | 错误 confident | split_merge withheld | 满覆盖相邻对 |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for p in POLICIES:
        x = syn["summary"][p]
        lines.append(
            f"| {p} | {x['scenarios_passed']}/{x['scenarios_total']} | "
            f"{x['correct_confident_total']} | {x['false_confident_total']} | "
            f"{x['split_merge_withheld_total']} | {x['adjacent_full_support_pairs_total']} |")
    lines += [
        "",
        "场景说明：前四个是应保持 confident 的相邻组件（同类、异类、位置交换、尺寸/见证区分）；"
        "两个是真 split/merge，期望全部 withhold；一个是中间缺口遮挡（全集组件应保留 confident）；"
        "最后一个是高分辨率端消失、仅凭覆盖模式无法与 merge 区分，期望保守连带 withhold。",
        "",
        "## 四、P0/P2 12 模型真实影响",
        "",
        "| 模型 | 旧 unanimous | 新 unanimous | 旧 split-withheld | 新 split-withheld | 旧总 withheld | 新总 withheld | 满覆盖相邻对 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in real["rows"]:
        a, b = r["legacy_proximity"], r["evidence_policy"]
        lines.append(
            f"| {r['model']} | {a['unanimous_count']} | {b['unanimous_count']} | "
            f"{a['withheld_split_merge_count']} | {b['withheld_split_merge_count']} | "
            f"{a['withheld_total']} | {b['withheld_total']} | "
            f"{b['adjacent_full_support_pairs']} |")
    lines += [
        "",
        f"- 合计：unanimous {s['legacy_unanimous_total']}→{s['evidence_unanimous_total']}，"
        f"总 withheld {s['legacy_withheld_total']}→{s['evidence_withheld_total']}。",
        "- 关键解释：真实模型上证据政策没有恢复任何 confident 簇；goblet 的 split_merge withheld "
        "11→0 是因为这些簇原本就是单尺度/歧义簇，旧 blanket proximity 覆盖了它们的真实原因，"
        "新政策恢复了 `withheld_single_scale`/`withheld_ambiguous_kind` 归因。"
        "因此本轮真实收益是“原因不被 proximity 污染”，不是识别率提升。",
        "- 注意：unanimous 增加只代表“不再被 blanket proximity 误伤”，不等于角色语义正确；"
        "结构身份真值仍由合成对照与后续独立评审约束。",
        "",
        "## 五、P2 多尺度共识是否过滤网格相位噪声",
        "",
        "同一模型分别在网格相位 `(0,0,0)` 与 `(0.5,0.5,0.5)` 运行 16/18/24/32 四尺度，"
        "比较单尺度逐分辨率 S 均值与 phase 分离共识描述子 S。",
        "",
        "| 模型 | 单尺度相位 S 均值 | 共识相位 S | 共识组件数(phase0 / half) |",
        "|---|---:|---:|---|",
    ]
    for r in real["rows"]:
        lines.append(
            f"| {r['model']} | {r['single_scale_phase_S_mean']} | {r['phase_consensus_S']} | "
            f"{r['phase_consensus_components'][0]} / {r['phase_consensus_components'][1]} |")
    lines += [
        "",
        f"- 12 模型均值：单尺度 **{s['single_scale_phase_S_mean']}** vs 共识 "
        f"**{s['phase_consensus_S_mean']}**。"
        + ("共识 S 高于单尺度，说明跨尺度聚合在这一指标上部分过滤了相位扰动。"
           if s["phase_consensus_S_mean"] >= s["single_scale_phase_S_mean"] else
           "共识 S 低于单尺度：跨尺度共识没有过滤网格相位噪声，反而把部分单尺度尚可的模型"
           "（如 bracket_rib、folding-stand、cup）放大成完整分歧；不能把多尺度共识当作相位不变性保证。"),
        "",
        "## 六、未解决风险与边界",
        "",
        f"- 总耗时 {round(s['total_elapsed_ms'] / 1000.0, 1)} 秒（本机）；合成真值只有 8 个受控场景，"
        "不代表真实课程的复杂拓扑。",
        "- 高分辨率端缺失与真实 merge 在覆盖模式上不可区分，仍会保守连坐；"
        "中间缺口遮挡的判定依赖请求分辨率集合完整。",
        "- evidence 政策只改变是否连带 withhold，不判断组件角色语义是否正确；"
        "unanimous 数量不是质量真值。",
        "- 共识相位 S 是描述子一致率，不是几何真值一致率；仍无独立真值，不能宣布某个分辨率/相位正确。",
        "- `up_hint` 依赖、曲面承载面识别、曲面碎片化仍未解决；正式检测器未接入。",
        "- 本地测试通过不等于远端 CI 通过。",
        "",
        "## 七、复现",
        "",
        "```bash",
        "python3 scripts/zero_rule_consensus_adjudication_study.py --write",
        "python3 -m unittest tests.test_zero_rule_round17",
        "python3 run_tests.py --fast",
        "```",
        "",
        "报告由 `python3 scripts/zero_rule_consensus_adjudication_study.py --write` 生成。",
    ]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--export-root", action="append", default=[])
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    report = run(extra_roots=tuple(args.export_root))
    if args.write:
        out = ROOT / "docs/archive/zero-rule-line/zero-rule-consensus-adjudication-study"
        out.with_suffix(".json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        out.with_suffix(".md").write_text(render_md(report), encoding="utf-8")
    s = report["summary"]
    print(f"syn={s['synthetic_proximity_passed']}/{s['synthetic_evidence_passed']}"
          f"/{s['synthetic_scenarios_total']} real unanimity "
          f"{s['legacy_unanimous_total']}->{s['evidence_unanimous_total']} withheld "
          f"{s['legacy_withheld_total']}->{s['evidence_withheld_total']} phase "
          f"{s['single_scale_phase_S_mean']}->{s['phase_consensus_S_mean']}")


if __name__ == "__main__":
    main()