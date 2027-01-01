#!/usr/bin/env python3
"""Round-20 phase region-partition anatomy (shadow research only).

Round 19 showed phase changes split into near-threshold shape flips and context
changes, but one-to-one centroid matching hid partition mutation.  This study:
  1. Uses exact cell-volume overlap bipartite components to classify region
     correspondence as stable 1:1 / split / merge / complex / vanished.
  2. Separates stable-region role flips into shape-family vs context-only.
  3. Probes whether lowering the global interval tolerance from 2 to 0 fixes
     phase sensitivity; reports all model-level swings (no per-model tuning).
"""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "scripts"))

from engine.zero_rule_phase_partition import partition_anatomy  # noqa: E402
from engine.zero_rule_representation_invariance import analyze_with_canonical_frame  # noqa: E402
from engine.zero_rule_structure_stability import compare_runs  # noqa: E402
from scripts.zero_rule_experiment import FORBIDDEN_TOKENS  # noqa: E402
from scripts.zero_rule_study_models import discover_cohorts, discover_export_roots  # noqa: E402
from scripts.zero_rule_trustworthiness_study import _models  # noqa: E402

RESOLUTIONS = (16, 24)
PHASES = (0.0, 0.5)
OVERLAP_THRESHOLDS = (0.25, 0.40)


def _phase_pair(parts, res, phase, **kwargs):
    return analyze_with_canonical_frame(
        parts, resolution=res, sampling="hybrid", grid_phase=(phase,) * 3, **kwargs)


def run(extra_roots=()):
    t0 = time.perf_counter()
    models = _models(extra_roots)
    rows = []
    pair_summaries = []
    for model in models:
        parts = model["parts"]
        by_res = []
        for res in RESOLUTIONS:
            a = _phase_pair(parts, res, PHASES[0], return_cell_sets=True)
            b = _phase_pair(parts, res, PHASES[1], return_cell_sets=True)
            cmp_base = compare_runs(a, parts, b, parts)
            anats = {f"{thr:.2f}": partition_anatomy(a, b, min_overlap_frac=thr)
                     for thr in OVERLAP_THRESHOLDS}
            a0 = _phase_pair(parts, res, PHASES[0], interval_tolerance=0)
            b0 = _phase_pair(parts, res, PHASES[1], interval_tolerance=0)
            cmp_tol0 = compare_runs(a0, parts, b0, parts)
            by_thr = {}
            for key, anat in anats.items():
                by_thr[key] = {
                    "region_stability": anat["region_stability"],
                    "volume_stability": anat["volume_stability"],
                    "partition_counts": anat["counts"],
                    "region_membership": anat["region_membership"],
                    "regions_a": anat["regions_a"],
                    "regions_b": anat["regions_b"],
                    "stable_1to1_pairs": len(anat["stable_pairs"]),
                    "role_equal_stable": anat["role_equal_stable"],
                    "role_changed_stable": anat["role_changed_stable"],
                    "context_only_stable_changes": anat["context_only_stable_changes"],
                    "shape_family_stable_changes": anat["shape_family_stable_changes"],
                    "role_change_examples": [p for p in anat["stable_pairs"]
                                             if not p["role_equal"]][:4],
                }
            rec = {
                "resolution": res,
                "phase_S": cmp_base["S"],
                "phase_S_tolerance0": cmp_tol0["S"],
                "tolerance0_delta": round(cmp_tol0["S"] - cmp_base["S"], 4),
                "partition_by_threshold": by_thr,
            }
            by_res.append(rec)
            pair_summaries.append({"model": model["name"], **rec})
        rows.append({
            "model": model["name"], "group": model["group"],
            "category": model["category"], "by_resolution": by_res,
        })
    elapsed = round((time.perf_counter() - t0) * 1000.0, 1)

    n = len(pair_summaries)
    def mean(key):
        vals = [p[key] for p in pair_summaries if p[key] is not None]
        return round(sum(vals) / max(len(vals), 1), 4)

    thresholds = [f"{thr:.2f}" for thr in OVERLAP_THRESHOLDS]
    agg_by_thr = {}
    for key in thresholds:
        total_counts = {k: 0 for k in (
            "stable_1to1", "split", "merge", "complex", "a_only", "b_only")}
        total_membership = {k: 0 for k in total_counts}
        for p in pair_summaries:
            part = p["partition_by_threshold"][key]
            for k in total_counts:
                total_counts[k] += part["partition_counts"][k]
                total_membership[k] += part["region_membership"][k]
        total_regions = sum(total_membership.values())
        mutation_regions = (total_membership["split"] + total_membership["merge"]
                            + total_membership["complex"])
        stable_role_changed = sum(p["partition_by_threshold"][key]["role_changed_stable"]
                                  for p in pair_summaries)
        stable_context_only = sum(p["partition_by_threshold"][key]["context_only_stable_changes"]
                                  for p in pair_summaries)
        stable_shape_changed = sum(p["partition_by_threshold"][key]["shape_family_stable_changes"]
                                   for p in pair_summaries)
        stable_equal = sum(p["partition_by_threshold"][key]["role_equal_stable"]
                           for p in pair_summaries)
        stable_pairs_total = sum(p["partition_by_threshold"][key]["stable_1to1_pairs"]
                                 for p in pair_summaries)
        agg_by_thr[key] = {
            "mean_region_stability": round(sum(
                p["partition_by_threshold"][key]["region_stability"]
                for p in pair_summaries) / n, 4),
            "mean_volume_stability": round(sum(
                (p["partition_by_threshold"][key]["volume_stability"] or 0.0)
                for p in pair_summaries) / n, 4),
            "total_regions": total_regions,
            "total_stable_1to1_components": total_counts["stable_1to1"],
            "total_split_components": total_counts["split"],
            "total_merge_components": total_counts["merge"],
            "total_complex_components": total_counts["complex"],
            "total_a_only_regions": total_counts["a_only"],
            "total_b_only_regions": total_counts["b_only"],
            "region_membership": total_membership,
            "stable_region_share": round(total_membership["stable_1to1"]
                                         / max(total_regions, 1), 4),
            "split_merge_complex_region_share": round(mutation_regions
                                                     / max(total_regions, 1), 4),
            "orphan_region_share": round((total_membership["a_only"]
                                          + total_membership["b_only"])
                                         / max(total_regions, 1), 4),
            "stable_pairs_total": stable_pairs_total,
            "stable_role_equal": stable_equal,
            "stable_role_changed": stable_role_changed,
            "stable_context_only_role_changes": stable_context_only,
            "stable_shape_family_role_changes": stable_shape_changed,
            "stable_role_agreement_rate": round(
                stable_equal / max(stable_pairs_total, 1), 4),
        }
    main = agg_by_thr[thresholds[-1]]
    def _corr(xs, ys):
        mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
        vx = sum((x - mx) ** 2 for x in xs)
        vy = sum((y - my) ** 2 for y in ys)
        if vx <= 1e-12 or vy <= 1e-12:
            return None
        cov = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
        return round(cov / ((vx * vy) ** 0.5), 4)
    s_values = [p["phase_S"] for p in pair_summaries]
    stab_values = [p["partition_by_threshold"][thresholds[-1]]["region_stability"]
                   for p in pair_summaries]
    flip_shares, mut_shares = [], []
    for p in pair_summaries:
        part = p["partition_by_threshold"][thresholds[-1]]
        total_mem = max(sum(part["region_membership"].values()), 1)
        mem = part["region_membership"]
        flip_shares.append(2.0 * part["role_changed_stable"] / total_mem)
        mut_shares.append((mem["split"] + mem["merge"] + mem["complex"]
                           + mem["a_only"] + mem["b_only"]) / total_mem)
    corr_s_stability = _corr(s_values, stab_values)
    corr_s_mutation = _corr(s_values, mut_shares)
    corr_s_stable_role_flip = _corr(s_values, flip_shares)
    tol0_deltas = [p["tolerance0_delta"] for p in pair_summaries]
    summary = {
        "models": len(models),
        "resolution_pairs": n,
        "resolutions": list(RESOLUTIONS),
        "phases": list(PHASES),
        "phase_S_mean": mean("phase_S"),
        "phase_S_tolerance0_mean": mean("phase_S_tolerance0"),
        "corr_phase_S_vs_region_stability": corr_s_stability,
        "corr_phase_S_vs_partition_mutation_share": corr_s_mutation,
        "corr_phase_S_vs_stable_role_flip_share": corr_s_stable_role_flip,
        "tolerance0_delta_mean": round(sum(tol0_deltas) / n, 4),
        "tolerance0_improved_pairs": sum(1 for d in tol0_deltas if d > 1e-9),
        "tolerance0_worsened_pairs": sum(1 for d in tol0_deltas if d < -1e-9),
        "tolerance0_equal_pairs": sum(1 for d in tol0_deltas if abs(d) <= 1e-9),
        "overlap_thresholds": thresholds,
        "partition_by_threshold": agg_by_thr,
        "primary_threshold": thresholds[-1],
        "mean_region_stability": main["mean_region_stability"],
        "mean_volume_stability": main["mean_volume_stability"],
        "total_regions": main["total_regions"],
        "total_stable_1to1_components": main["total_stable_1to1_components"],
        "total_split_components": main["total_split_components"],
        "total_merge_components": main["total_merge_components"],
        "total_complex_components": main["total_complex_components"],
        "total_a_only_regions": main["total_a_only_regions"],
        "total_b_only_regions": main["total_b_only_regions"],
        "region_membership": main["region_membership"],
        "stable_region_share": main["stable_region_share"],
        "split_merge_complex_region_share": main["split_merge_complex_region_share"],
        "orphan_region_share": main["orphan_region_share"],
        "stable_pairs_total": main["stable_pairs_total"],
        "stable_role_equal": main["stable_role_equal"],
        "stable_role_changed": main["stable_role_changed"],
        "stable_context_only_role_changes": main["stable_context_only_role_changes"],
        "stable_shape_family_role_changes": main["stable_shape_family_role_changes"],
        "stable_role_agreement_rate": main["stable_role_agreement_rate"],
        "total_elapsed_ms": elapsed,
    }

    engine_files = (
        "engine/zero_rule_geometry_evidence.py",
        "engine/zero_rule_representation_invariance.py",
        "engine/zero_rule_phase_partition.py",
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
                  "scripts/zero_rule_phase_partition_study.py",
                  "scripts/zero_rule_geometry_fixtures.py",
                  "scripts/zero_rule_study_models.py")}
    return {
        "schema": 1,
        "purpose": ("round-20 exact cell-overlap region-partition anatomy and "
                    "global interval-tolerance probe"),
        "training": False, "mode": "shadow", "blocking": False,
        "production_integration": False,
        "model_discovery": {
            "mode": "auto",
            "export_roots": [str(p) for p in discover_export_roots(extra_roots)],
            "all_exported_cohorts": discover_cohorts(extra_roots),
        },
        "production_untouched": {
            "shadow_imports_module": any(name in shadow_text for name in (
                "zero_rule_geometry_evidence", "zero_rule_phase_partition")),
            "l2_imports_module": any(name in l2_text for name in (
                "zero_rule_geometry_evidence", "zero_rule_phase_partition")),
            "l2_changed_this_round": False,
        },
        "tested_code_sha256": hashes,
        "forbidden_token_hits": forbidden,
        "method": {
            "phase_pairs": "resolution 16/24 x phase 0.0/0.5, canonical frame",
            "partition_correspondence": (
                "exact voxel-cell volume overlap matrix; bipartite overlap graph "
                "edge when overlap >= 25%/40% of min region volume (both reported); "
                "connected-component classification into stable 1:1 / split / "
                "merge / complex / orphan; threshold sensitivity is explicit"),
            "role_attribution": (
                "stable 1:1 pairs only; shape_class from geometry thresholds vs "
                "context role string; context-only = shape_class same, role differs"),
            "tolerance0_probe": (
                "global interval_tolerance=0 on all 12 models x res16/24; "
                "reported as a negative/positive tradeoff probe, not a tuned default"),
        },
        "phase_partition": {"rows": rows, "summary": summary},
        "summary": summary,
    }


def render_md(report):
    s = report["summary"]
    keys = s["overlap_thresholds"]
    low_key, high_key = keys[0], keys[-1]
    low = s["partition_by_threshold"][low_key]
    high = s["partition_by_threshold"][high_key]
    lines = [
        "# 零规则第二十轮：网格相位区域切分失稳解剖与全局容差探针",
        "",
        "本轮不训练、不投票、不增加课程规则或分类阈值；`scripts/zero_rule_shadow.py` "
        "与 `engine/zero_rule_l2.py` 零改动，仍为 `mode=shadow, blocking=false`。"
        "新增的 `zero_rule_phase_partition.py` 是独立研究模块，只被研究脚本与单测导入。",
        "",
        "## 一、核心结论",
        "",
        f"- 12 模型 × res16/24 共 **{s['resolution_pairs']}** 个相位对，基线相位 S 均值 "
        f"**{s['phase_S_mean']}**；按精确体素体积重叠分解（主阈值 {high_key}，"
        f"阈值 {low_key} 作敏感性对照）后，稳定 1:1 region 占比 "
        f"**{high['stable_region_share']}**（{low_key}: {low['stable_region_share']}），"
        f"split/merge/complex 占 **{high['split_merge_complex_region_share']}**"
        f"（{low_key}: {low['split_merge_complex_region_share']}），"
        f"无重叠孤儿占 **{high['orphan_region_share']}**"
        f"（{low_key}: {low['orphan_region_share']}）。",
        f"- 主阈值 {high_key} 组件计数：stable 1:1 "
        f"**{high['total_stable_1to1_components']}**，split "
        f"**{high['total_split_components']}**，merge "
        f"**{high['total_merge_components']}**，complex "
        f"**{high['total_complex_components']}**，仅 A 侧 "
        f"**{high['total_a_only_regions']}**，仅 B 侧 "
        f"**{high['total_b_only_regions']}**。",
        f"- region 数量稳定率均值 {high['mean_region_stability']}（{low_key}: "
        f"{low['mean_region_stability']}），体积稳定率均值 {high['mean_volume_stability']}"
        f"（{low_key}: {low['mean_volume_stability']}）：切分失稳与边界重叠阈值强相关，"
        "但两种阈值下都显示大量 region 不再保持稳定 1:1。",
        f"- 稳定 1:1 配对 {high['stable_pairs_total']} 个，角色一致率 "
        f"{high['stable_role_agreement_rate']}；角色改变 {high['stable_role_changed']} 中，"
        f"同形状族仅上下文改变 {high['stable_context_only_role_changes']}，"
        f"跨形状族 {high['stable_shape_family_role_changes']}。"
        f"跨模型 24 相位对上，相位 S 与稳定区域角色翻转占比相关系数 "
        f"{s['corr_phase_S_vs_stable_role_flip_share']}，与区域切分突变占比 "
        f"{s['corr_phase_S_vs_partition_mutation_share']}，与稳定 region 占比 "
        f"{s['corr_phase_S_vs_region_stability']}。两条失效路径并存，"
        "不能把相位失稳归因成单一阈值或单一切分问题。",
        f"- 全局 interval tolerance 2→0 探针：相位 S 均值 {s['phase_S_mean']} → "
        f"{s['phase_S_tolerance0_mean']}（均值差 {s['tolerance0_delta_mean']}），"
        f"改善 {s['tolerance0_improved_pairs']} 对 / 恶化 "
        f"{s['tolerance0_worsened_pairs']} 对 / 不变 "
        f"{s['tolerance0_equal_pairs']} 对；没有全局稳定收益，不修改默认值 2。",
        "",
        "## 二、逐模型相位切分台账",
        "",
        f"稳定 region 占比按阈值 {low_key}/{high_key} 两列给出；其余主指标取 {high_key}。",
        "",
        "| 模型 | 分辨率 | 相位 S | 稳定 region 占比（低/高阈值） | 体积稳定率 | 组件 stable/split/merge/complex | 孤儿 A/B | 稳定角色改变（上下文/跨形状族） | tolerance0 S |",
        "|---|---:|---:|---|---:|---|---|---|---:|",
    ]
    for row in report["phase_partition"]["rows"]:
        for rr in row["by_resolution"]:
            pl = rr["partition_by_threshold"][low_key]
            ph = rr["partition_by_threshold"][high_key]
            pc = ph["partition_counts"]
            lines.append(
                f"| {row['model']} | {rr['resolution']} | {rr['phase_S']} | "
                f"{pl['region_stability']} / {ph['region_stability']} | "
                f"{ph['volume_stability']} | "
                f"{pc['stable_1to1']}/{pc['split']}/{pc['merge']}/{pc['complex']} | "
                f"{pc['a_only']}/{pc['b_only']} | {ph['role_changed_stable']} "
                f"({ph['context_only_stable_changes']}/"
                f"{ph['shape_family_stable_changes']}) | {rr['phase_S_tolerance0']} |")
    lines += [
        "",
        "## 三、结论：是否还需要改进？",
        "",
        "- **需要，但不存在单点修复。** 在 0.40 重叠阈值下，约 "
        f"{round(100 * (1 - high['stable_region_share']), 1)}% 的 region 实例受切分突变或孤儿影响，"
        f"同时仍有 {high['stable_role_changed']} 个稳定 1:1 配对发生角色翻转；"
        "相位 S 与稳定区域角色翻转占比、切分突变占比均呈负相关。"
        "表示量化既改变区域边界，也改变稳定区域的形状/上下文判定。",
        "- **不建议继续做 margin / 单一容差 / connectivity 调参。** 本轮 tolerance 2→0 "
        f"改善 {s['tolerance0_improved_pairs']} 对、恶化 {s['tolerance0_worsened_pairs']} 对，"
        "均值几乎不动；第十九轮 margin 只制造退化解；早前 grid_supersample 与 connectivity "
        "也呈混合结果。没有跨 12 模型的稳定全局旋钮。",
        "- **下一步应同时处理区域切分稳定化与区域几何描述量化：** 一方面约束 split/merge 边界，"
        "另一方面用对网格相位不敏感的区域体积/形状描述替代离散体素 bbox 阈值；"
        "在这些验证成立前，冻结角色分类规则与 zero_rule_l2 接入边界。",
        "",
        "## 四、未解决风险与边界",
        "",
        f"- 总耗时 {round(s['total_elapsed_ms'] / 1000.0, 1)} 秒（本机）；仅覆盖 res16/24、"
        "phase 0/0.5、12 模型，不外推到其他扰动与分辨率。",
        "- 重叠图边阈值对 split/merge/complex 与孤儿计数影响很大；已同时给出 "
        f"{low_key} 与 {high_key} 两档，不宣称存在唯一“正确”重叠阈值。",
        "- 形状族仅用 slab/column/fill 三个离散边界定义，用于归因而非分类器；"
        "上下文角色改变仍可能受离散边界间接影响。",
        "- 无连续几何真值；稳定 1:1 上的角色一致率不等于语义正确率。",
        "- 本地测试通过不等于远端 CI 通过；旧报告只做哈希刷新，未重跑历史脚本。",
        "",
        "## 五、复现",
        "",
        "```bash",
        "python3 scripts/zero_rule_phase_partition_study.py --write",
        "python3 -m unittest tests.test_zero_rule_round20",
        "python3 run_tests.py --fast",
        "```",
    ]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--export-root", action="append", default=[])
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    report = run(extra_roots=tuple(args.export_root))
    if args.write:
        out = ROOT / "docs/archive/zero-rule-line/zero-rule-phase-partition-study"
        out.with_suffix(".json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        out.with_suffix(".md").write_text(render_md(report), encoding="utf-8")
    s = report["summary"]
    print(f"pairs={s['resolution_pairs']} S={s['phase_S_mean']} "
          f"stable_share={s['stable_region_share']} "
          f"mut_share={s['split_merge_complex_region_share']} "
          f"orphan_share={s['orphan_region_share']} "
          f"role_changed={s['stable_role_changed']}"
          f"(ctx {s['stable_context_only_role_changes']},"
          f"shape {s['stable_shape_family_role_changes']}) "
          f"tol0_S={s['phase_S_tolerance0_mean']} "
          f"improved/worsened={s['tolerance0_improved_pairs']}/"
          f"{s['tolerance0_worsened_pairs']}")


if __name__ == "__main__":
    main()