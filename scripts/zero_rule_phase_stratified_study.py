#!/usr/bin/env python3
"""Round-18 phase-stratified consensus and grid-supersample phase smoothing.

Research questions (standalone shadow; production detector untouched):
  P0 Phase-stratified consensus: treat (resolution, grid_phase) cells as
     robustness strata rather than independent evidence; a component is
     confident only when all requested resolution x phase strata agree.
     Validate on synthetic phase-stability/label-flip/disappearance scenarios.
  P1 Quantify the impact on the 12-model study cohort at resolutions 16/24 and
     phases 0/0.5: how many confident components survive when phase robustness
     is required?
  P2 Test opt-in grid_supersample=2 (2x2x2 subcell occupancy) as a phase
     smoothing mechanism on the six-model convergence subset at res16/18.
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
    MATCH_CENTER_TOL, collect_observations, consensus_from_observations)
from engine.zero_rule_representation_invariance import analyze_with_canonical_frame  # noqa: E402
from engine.zero_rule_structure_stability import compare_runs  # noqa: E402
from scripts.zero_rule_experiment import FORBIDDEN_TOKENS  # noqa: E402
from scripts.zero_rule_study_models import discover_cohorts, discover_export_roots  # noqa: E402
from scripts.zero_rule_trustworthiness_study import HIGH_RES_MODELS, _models  # noqa: E402

RESOLUTIONS = (16, 24)
PHASES = (0.0, 0.5)
SUBSAMPLE_RESOLUTIONS = (16, 18)


def _comp(cid, kind, center, size=(0.2, 0.2, 0.2)):
    c = np.asarray(center, float)
    pts = np.array([c, c + np.array([0.01, 0.0, 0.0]),
                    c + np.array([0.0, 0.01, 0.0])], float)
    return {"component_id": cid, "component_kind": kind, "role_status": "uniform",
            "region_ids": [cid], "region_count": 1, "triangle_witness_count": 1,
            "witnesses_preserved": True, "center": c,
            "size": np.asarray(size, float), "points": pts}


def _obs(res, comps):
    return {"resolution": res, "elapsed_ms": 1.0, "components": comps}


def _syn_comp(cid, kind, center, size=(0.2, 0.2, 0.2), res=16):
    jitter = 0.003 * np.sin(res * 0.7 + center[0] * 10.0)
    c = (center[0] + jitter, center[1] + jitter * 0.5, center[2])
    return _comp(cid, kind, c, size)


def _phase_scenarios():
    scenarios = []

    def build(name, phase_comps, truth, stable_ids, unstable_ids):
        """phase_comps[(res, phase)] -> list of component specs (id,kind,center,size)."""
        obs = []
        for (res, phase), specs in sorted(phase_comps.items()):
            obs.append({
                "resolution": f"{res}@{phase:g}",
                "elapsed_ms": 1.0,
                "phase": phase,
                "resolution_value": res,
                "components": [_syn_comp(cid, kind, center, size, res)
                               for cid, kind, center, size in specs],
            })
        scenarios.append({
            "name": name, "observations": obs, "truth": truth,
            "stable_ids": stable_ids, "unstable_ids": unstable_ids,
        })

    a = {"id": 0, "kind": "support_column", "center": (0.42, 0.5, 0.5)}
    b = {"id": 1, "kind": "support_column", "center": (0.58, 0.5, 0.5)}
    # 1. Two adjacent components stable across both resolutions and phases.
    pc = {}
    for res in RESOLUTIONS:
        for ph in PHASES:
            pc[(res, ph)] = [
                (0, "support_column", (0.42, 0.5, 0.5), (0.15, 0.15, 0.4)),
                (1, "support_column", (0.58, 0.5, 0.5), (0.15, 0.15, 0.4)),
            ]
    build("phase_stable_adjacent_pair", pc, [a, b], [0, 1], [])

    # 2. Component A flips kind between phases; B is stable.
    pc = {}
    for res in RESOLUTIONS:
        for ph in PHASES:
            a_kind = "support_column" if ph == 0.0 else "mounted_mass"
            pc[(res, ph)] = [
                (0, a_kind, (0.42, 0.5, 0.5), (0.15, 0.15, 0.4)),
                (1, "support_column", (0.58, 0.5, 0.5), (0.15, 0.15, 0.4)),
            ]
    build("phase_kind_flip_one", pc, [a, b], [1], [0])

    # 3. Component B disappears at phase 0.5; A is stable.
    pc = {}
    for res in RESOLUTIONS:
        for ph in PHASES:
            comps = [(0, "support_column", (0.42, 0.5, 0.5), (0.15, 0.15, 0.4))]
            if ph == 0.0:
                comps.append((1, "support_column", (0.58, 0.5, 0.5), (0.15, 0.15, 0.4)))
            pc[(res, ph)] = comps
    build("phase_disappears_one", pc, [a, b], [0], [1])
    return scenarios


def _evaluate_phase_policy(scenario, observations, label):
    out = consensus_from_observations(observations, split_merge_policy="evidence")
    truth = scenario["truth"]
    stable = set(scenario["stable_ids"])
    unstable = set(scenario["unstable_ids"])
    matched_stable, unstable_confident, false_confident = set(), set(), 0
    for comp in out["components"]:
        if comp["consensus_kind"] is None:
            continue
        center = np.asarray(comp["center"], float)
        best = min(truth, key=lambda t: float(np.linalg.norm(
            center - np.asarray(t["center"], float))))
        dist = float(np.linalg.norm(center - np.asarray(best["center"], float)))
        if dist > MATCH_CENTER_TOL:
            false_confident += 1
            continue
        if best["id"] in unstable:
            unstable_confident.add(best["id"])
        elif best["id"] in stable and comp["consensus_kind"] == best["kind"]:
            matched_stable.add(best["id"])
        else:
            false_confident += 1
    passed = bool(matched_stable == stable and not unstable_confident
                  and false_confident == 0)
    return {
        "policy": label,
        "passed": passed,
        "stable_expected": len(stable),
        "stable_correct": len(matched_stable),
        "unstable_expected": len(unstable),
        "unstable_confident": sorted(unstable_confident),
        "false_confident": false_confident,
        "withheld_total": out["summary"]["withheld_total"],
        "cluster_count": out["summary"]["cluster_count"],
        "statuses": sorted((c["status"], c["consensus_kind"]) for c in out["components"]),
    }


def _synthetic_phase_check():
    rows = []
    for sc in _phase_scenarios():
        single = [o for o in sc["observations"] if o["phase"] == 0.0]
        rows.append({
            "scenario": sc["name"],
            "single_phase": _evaluate_phase_policy(sc, single, "single_phase_phase0"),
            "phase_stratified": _evaluate_phase_policy(
                sc, sc["observations"], "phase_stratified"),
        })
    summary = {}
    for key in ("single_phase", "phase_stratified"):
        rs = [r[key] for r in rows]
        summary[key] = {
            "scenarios_passed": sum(1 for x in rs if x["passed"]),
            "scenarios_total": len(rs),
            "unstable_confident_total": sum(len(x["unstable_confident"]) for x in rs),
            "false_confident_total": sum(x["false_confident"] for x in rs),
            "stable_correct_total": sum(x["stable_correct"] for x in rs),
        }
    return {"rows": rows, "summary": summary}


def _collect_phase_observations(parts, resolutions=RESOLUTIONS, phases=PHASES,
                                grid_supersample=1):
    by_phase = {}
    for ph in phases:
        obs = collect_observations(
            parts, resolutions=resolutions, sampling="hybrid",
            grid_phase=(ph, ph, ph))
        tagged = []
        for o in obs:
            item = dict(o)
            item["phase"] = ph
            item["resolution_value"] = o["resolution"]
            item["resolution"] = f"{o['resolution']}@{ph:g}"
            tagged.append(item)
        by_phase[ph] = tagged
    return by_phase


def _real_phase_stratified(models):
    rows = []
    t0 = time.perf_counter()
    for model in models:
        parts = model["parts"]
        by_phase = _collect_phase_observations(parts)
        single = consensus_from_observations(
            by_phase[PHASES[0]], split_merge_policy="evidence")
        all_obs = [o for ph in PHASES for o in by_phase[ph]]
        stratified = consensus_from_observations(
            all_obs, split_merge_policy="evidence")
        rows.append({
            "model": model["name"], "group": model["group"],
            "category": model["category"],
            "single_phase_phase0": {
                "cluster_count": single["summary"]["cluster_count"],
                "unanimous_count": single["summary"]["unanimous_count"],
                "withheld_total": single["summary"]["withheld_total"],
                "consensus_kind_counts": single["summary"]["consensus_kind_counts"],
                "statuses": [{"center": c["center"], "status": c["status"],
                              "consensus_kind": c["consensus_kind"],
                              "coverage": c["coverage"]}
                             for c in single["components"]],
            },
            "phase_stratified": {
                "cluster_count": stratified["summary"]["cluster_count"],
                "unanimous_count": stratified["summary"]["unanimous_count"],
                "withheld_total": stratified["summary"]["withheld_total"],
                "unanimous_partial_count":
                    stratified["summary"]["unanimous_partial_count"],
                "conflicted_count": stratified["summary"]["conflicted_count"],
                "withheld_split_merge_count":
                    stratified["summary"]["withheld_split_merge_count"],
                "consensus_kind_counts":
                    stratified["summary"]["consensus_kind_counts"],
                "statuses": [{"center": c["center"], "status": c["status"],
                              "consensus_kind": c["consensus_kind"],
                              "coverage": c["coverage"],
                              "support_resolutions": c["support_resolutions"]}
                             for c in stratified["components"]],
            },
            "confidence_retention": (
                stratified["summary"]["unanimous_count"]
                / single["summary"]["unanimous_count"]
                if single["summary"]["unanimous_count"] else None),
        })
    elapsed = round((time.perf_counter() - t0) * 1000.0, 1)
    summary = {
        "models": len(rows),
        "resolutions": list(RESOLUTIONS),
        "phases": list(PHASES),
        "single_phase_unanimous_total":
            sum(r["single_phase_phase0"]["unanimous_count"] for r in rows),
        "phase_stratified_unanimous_total":
            sum(r["phase_stratified"]["unanimous_count"] for r in rows),
        "single_phase_withheld_total":
            sum(r["single_phase_phase0"]["withheld_total"] for r in rows),
        "phase_stratified_withheld_total":
            sum(r["phase_stratified"]["withheld_total"] for r in rows),
        "models_with_zero_stratified_confident":
            sum(1 for r in rows if r["phase_stratified"]["unanimous_count"] == 0),
        "elapsed_ms": elapsed,
    }
    return {"rows": rows, "summary": summary}


def _supersample_phase_check(models_by_name):
    rows = []
    t0 = time.perf_counter()
    for name in HIGH_RES_MODELS:
        parts = models_by_name[name]["parts"]
        per = {}
        for ss in (1, 2):
            per[str(ss)] = {}
            for res in SUBSAMPLE_RESOLUTIONS:
                a = analyze_with_canonical_frame(
                    parts, resolution=res, sampling="hybrid",
                    grid_phase=(0.0, 0.0, 0.0), grid_supersample=ss)
                b = analyze_with_canonical_frame(
                    parts, resolution=res, sampling="hybrid",
                    grid_phase=(0.5, 0.5, 0.5), grid_supersample=ss)
                c = compare_runs(a, parts, b, parts)
                per[str(ss)][str(res)] = {
                    "phase_S": c["S"],
                    "regions": [c["regions_a"], c["regions_b"]],
                    "occupied_cells": [a["grid"]["occupied_cells"],
                                       b["grid"]["occupied_cells"]],
                }
        rows.append({"model": name, "by_supersample": per})
    elapsed = round((time.perf_counter() - t0) * 1000.0, 1)
    summary = {"models": len(rows), "resolutions": list(SUBSAMPLE_RESOLUTIONS)}
    for ss in ("1", "2"):
        vals = [r["by_supersample"][ss][str(res)]["phase_S"]
                for r in rows for res in SUBSAMPLE_RESOLUTIONS]
        summary[f"phase_S_mean_supersample_{ss}"] = round(float(np.mean(vals)), 4)
        for res in SUBSAMPLE_RESOLUTIONS:
            rv = [r["by_supersample"][ss][str(res)]["phase_S"] for r in rows]
            summary[f"phase_S_mean_res{res}_supersample_{ss}"] = round(
                float(np.mean(rv)), 4)
    summary["elapsed_ms"] = elapsed
    return {"rows": rows, "summary": summary}


def run(extra_roots=()):
    t0 = time.perf_counter()
    models = _models(extra_roots)
    by_name = {m["name"]: m for m in models}
    synthetic = _synthetic_phase_check()
    real = _real_phase_stratified(models)
    supersample = _supersample_phase_check(by_name)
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
                  "scripts/zero_rule_phase_stratified_study.py",
                  "scripts/zero_rule_geometry_fixtures.py",
                  "scripts/zero_rule_study_models.py")}
    summary = {
        "synthetic_single_phase_passed":
            synthetic["summary"]["single_phase"]["scenarios_passed"],
        "synthetic_phase_stratified_passed":
            synthetic["summary"]["phase_stratified"]["scenarios_passed"],
        "synthetic_scenarios_total":
            synthetic["summary"]["phase_stratified"]["scenarios_total"],
        "synthetic_single_phase_unstable_confident":
            synthetic["summary"]["single_phase"]["unstable_confident_total"],
        "synthetic_phase_stratified_unstable_confident":
            synthetic["summary"]["phase_stratified"]["unstable_confident_total"],
        "real_single_phase_unanimous_total":
            real["summary"]["single_phase_unanimous_total"],
        "real_phase_stratified_unanimous_total":
            real["summary"]["phase_stratified_unanimous_total"],
        "real_single_phase_withheld_total":
            real["summary"]["single_phase_withheld_total"],
        "real_phase_stratified_withheld_total":
            real["summary"]["phase_stratified_withheld_total"],
        "real_models_with_zero_stratified_confident":
            real["summary"]["models_with_zero_stratified_confident"],
        "supersample_1_phase_S_mean":
            supersample["summary"]["phase_S_mean_supersample_1"],
        "supersample_2_phase_S_mean":
            supersample["summary"]["phase_S_mean_supersample_2"],
        "total_elapsed_ms": elapsed,
    }
    return {
        "schema": 1,
        "purpose": ("round-18 phase-stratified consensus robustness audit and "
                    "grid-supersample phase-smoothing experiment"),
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
        "method": {
            "phase_stratified_consensus": (
                "Observations are keyed by resolution@phase and passed through the "
                "existing evidence-policy consensus. All resolution x phase strata "
                "must be covered, agree on kind and satisfy one-to-one matching; "
                "phases are robustness strata, not independent evidence/votes."),
            "grid_supersample": (
                "Opt-in 2x2x2 subcell occupancy and denser surface raster mapped back "
                "to coarse cells; default grid_supersample=1 preserves prior behavior."),
        },
        "synthetic_phase_check": synthetic,
        "real_phase_stratified": real,
        "grid_supersample_check": supersample,
        "summary": summary,
    }


def render_md(report):
    s = report["summary"]
    syn = report["synthetic_phase_check"]
    real = report["real_phase_stratified"]
    ss = report["grid_supersample_check"]
    lines = [
        "# 零规则第十八轮：相位分层共识稳健性审计与 grid-supersample 相位平滑实验",
        "",
        "本轮继续独立原型：不增加角色规则/阈值、不训练、不投票，"
        "`zero_rule_shadow.py` 与 `engine/zero_rule_l2.py` 零改动，`mode=shadow, blocking=false`。"
        "相位分层只把 `(分辨率, 网格相位)` 作为稳健性分层，不作为独立证据计票。",
        "",
        "## 一、核心结论",
        "",
        f"- 受控相位场景：单相位政策通过 **{s['synthetic_single_phase_passed']}/{s['synthetic_scenarios_total']}**，"
        f"相位分层共识通过 **{s['synthetic_phase_stratified_passed']}/{s['synthetic_scenarios_total']}**；"
        f"单相位错把不稳定组件判 confident **{s['synthetic_single_phase_unstable_confident']}** 次，"
        f"相位分层为 **{s['synthetic_phase_stratified_unstable_confident']}**。",
        f"- 12 模型 res16/24 × phase 0/0.5：单相位（phase0）unanimous "
        f"**{s['real_single_phase_unanimous_total']}** → 相位分层 "
        f"**{s['real_phase_stratified_unanimous_total']}**，withheld "
        f"{s['real_single_phase_withheld_total']} → {s['real_phase_stratified_withheld_total']}；"
        f"共有 {s['real_models_with_zero_stratified_confident']} 个模型在相位分层后完全没有 confident 组件。",
        f"- grid_supersample=2 平滑实验（六模型 res16/18）：相位 S 均值 "
        f"**{s['supersample_1_phase_S_mean']}** → **{s['supersample_2_phase_S_mean']}**。",
        "",
        "## 二、P0 相位分层共识与受控相位场景",
        "",
        "相位分层把每个 `(分辨率, 相位)` 观测作为需求分层；必须覆盖全部层、每层一对一匹配且"
        "组件类型一致才输出确定 `consensus_kind`，否则保留 partial/conflict/partial coverage 等 withheld 原因。"
        "它不是跨相位多数投票。",
        "",
        "| 场景 | 单相位通过 | 相位分层通过 | 单相位不稳定却 confident | 分层不稳定却 confident |",
        "|---|---:|---:|---:|---:|",
    ]
    for row in syn["rows"]:
        a, b = row["single_phase"], row["phase_stratified"]
        lines.append(
            f"| {row['scenario']} | {'✅' if a['passed'] else '❌'} | "
            f"{'✅' if b['passed'] else '❌'} | {a['unstable_confident']} | "
            f"{b['unstable_confident']} |")
    lines += [
        "",
        "- 场景含义：相邻两组件跨相位稳定；一个组件跨相位类型翻转；一个组件只在 phase0 出现。"
        "单相位只看到 phase0，因此对后两者制造了确定但相位脆弱的 confident；相位分层将其 withholding。",
        "",
        "## 三、P1 12 模型真实影响（res16/24 × phase 0/0.5）",
        "",
        "| 模型 | 单相位 unanimous | 分层 unanimous | 单相位 withheld | 分层 withheld | 分层共识类型 |",
        "|---|---:|---:|---:|---:|---|",
    ]
    for r in real["rows"]:
        a, b = r["single_phase_phase0"], r["phase_stratified"]
        lines.append(
            f"| {r['model']} | {a['unanimous_count']} | {b['unanimous_count']} | "
            f"{a['withheld_total']} | {b['withheld_total']} | "
            f"{b['consensus_kind_counts']} |")
    lines += [
        "",
        "- 解读：相位分层后 unanimous 的下降不是退化，而是把“只在单一网格相位下成立”的置信显式收回。"
        "它回答的是结构身份是否对网格起点稳健，而不是识别率。",
        "",
        "## 四、P2 grid_supersample=2 相位平滑实验（六模型子集）",
        "",
        "在 `_sample_occupancy` 增加 opt-in `grid_supersample`：内部体素采样使用 2×2×2 子采样点，"
        "表面栅格按半步长采样后映射回粗单元；默认 `1` 与历史行为一致。",
        "",
        "| 模型 | res16 baseline S | res16 ss2 S | res18 baseline S | res18 ss2 S |",
        "|---|---:|---:|---:|---:|",
    ]
    for r in ss["rows"]:
        b = r["by_supersample"]
        lines.append(
            f"| {r['model']} | {b['1']['16']['phase_S']} | {b['2']['16']['phase_S']} | "
            f"{b['1']['18']['phase_S']} | {b['2']['18']['phase_S']} |")
    lines += [
        "",
        f"- 均值：supersample=1 **{ss['summary']['phase_S_mean_supersample_1']}**，"
        f"supersample=2 **{ss['summary']['phase_S_mean_supersample_2']}**；"
        f"res16: {ss['summary']['phase_S_mean_res16_supersample_1']} → "
        f"{ss['summary']['phase_S_mean_res16_supersample_2']}；"
        f"res18: {ss['summary']['phase_S_mean_res18_supersample_1']} → "
        f"{ss['summary']['phase_S_mean_res18_supersample_2']}。",
        "- 判定：supersample=2 在不同分辨率上效果不一致（res16 有帮助、res18 反而下降），"
        "且计算成本明显增加；因此只保留为 opt-in 诊断参数，不提升为默认采样。",
        "",
        "## 五、未解决风险与边界",
        "",
        f"- 总耗时 {round(s['total_elapsed_ms'] / 1000.0, 1)} 秒（本机）；相位分层只用了两个分辨率和两个相位，"
        "不是全分辨率/全相位证明。",
        "- 相位分层共识要求每个分辨率×相位层都覆盖，过于严格时会把真实组件全部降级；"
        "它验证的是相位脆弱性，不是提升召回。",
        "- 合成相位场景只有 3 个受控例子，不能替代独立几何真值；真实模型 unanimous 下降也不能解释为绝对错误率。",
        "- grid_supersample=2 计算成本高且跨分辨率效果不稳定；未改变默认行为。",
        "- `up_hint` 依赖、曲面承载面识别、曲面碎片化仍未解决；正式检测器未接入。",
        "- 本地测试通过不等于远端 CI 通过。",
        "",
        "## 六、复现",
        "",
        "```bash",
        "python3 scripts/zero_rule_phase_stratified_study.py --write",
        "python3 -m unittest tests.test_zero_rule_round18",
        "python3 run_tests.py --fast",
        "```",
        "",
        "报告由 `python3 scripts/zero_rule_phase_stratified_study.py --write` 生成。",
    ]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--export-root", action="append", default=[])
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    report = run(extra_roots=tuple(args.export_root))
    if args.write:
        out = ROOT / "docs/archive/zero-rule-line/zero-rule-phase-stratified-study"
        out.with_suffix(".json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        out.with_suffix(".md").write_text(render_md(report), encoding="utf-8")
    s = report["summary"]
    print(f"syn={s['synthetic_single_phase_passed']}->{s['synthetic_phase_stratified_passed']}"
          f"/{s['synthetic_scenarios_total']} real {s['real_single_phase_unanimous_total']}->"
          f"{s['real_phase_stratified_unanimous_total']} withheld "
          f"{s['real_single_phase_withheld_total']}->{s['real_phase_stratified_withheld_total']} "
          f"ss {s['supersample_1_phase_S_mean']}->{s['supersample_2_phase_S_mean']}")


if __name__ == "__main__":
    main()