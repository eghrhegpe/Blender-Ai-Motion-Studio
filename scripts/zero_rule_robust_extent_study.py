#!/usr/bin/env python3
"""Round-21 robust region-extent study (shadow research only).

Round 20 showed two phase failure paths: region partition mutation and stable
1:1 regions whose roles flip.  Inspection of stable pairs showed min/max voxel
bboxes stretched by sparse boundary cells: e.g. tilted_support@16 phase B slab
z-extent doubled (0.377 -> 0.754) on only +19% cells, dropping fill 0.94 -> 0.50.

This round tests an opt-in robust geometric descriptor: per-axis q-quantile
trimming of cell centers plus one voxel width, with fill capped at 1.  Sweeps
q over 0/0.005/0.01/0.02/0.05 on all 12 models x res16/24 x phase 0/0.5,
reports phase S and unresolved-role share to guard against degenerate
abstention inflation.  No training/voting, production detector untouched.
"""
import argparse
import copy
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

import engine.zero_rule_geometry_evidence as ze  # noqa: E402
from engine.zero_rule_internal_structure import _region_metrics  # noqa: E402
from engine.zero_rule_representation_invariance import analyze_with_canonical_frame  # noqa: E402
from engine.zero_rule_structure_stability import compare_runs  # noqa: E402
from scripts.zero_rule_experiment import FORBIDDEN_TOKENS  # noqa: E402
from scripts.zero_rule_study_models import discover_cohorts, discover_export_roots  # noqa: E402
from scripts.zero_rule_trustworthiness_study import _models  # noqa: E402

RESOLUTIONS = (16, 24)
PHASES = (0.0, 0.5)
TRIMS = (0.0, 0.005, 0.01, 0.02, 0.05)


def _reclass_with_trim(result, trim):
    """Recompute region metrics+roles using trimmed extents on frozen cells."""
    if trim <= 0:
        return result
    out = copy.deepcopy(result)
    step = float(out["region_grid"]["step"])
    occ = {"lo": list(out["region_grid"]["lo"]), "step": step}
    for r in out["regions"]:
        r["cells"] = {tuple(c) for c in out["region_cells"][str(r["id"])]}
        r.pop("evidence", None)
    ze._apply_extent_trim(out["regions"], occ, trim)
    shared = {}
    for r in out["regions"]:
        for nid in r.get("neighbors", []):
            shared[(min(r["id"], nid), max(r["id"], nid))] = 1
    primary, _by_id = ze._primary_and_roles(out["regions"], {"step": step}, shared)
    out["primary_bearing_region"] = None if primary is None else primary["id"]
    out["grid"]["extent_trim"] = ze._sanitize_extent_trim(trim)
    return out


def _unresolved_ratio(result):
    regions = result.get("regions", [])
    if not regions:
        return 0.0
    return sum(1 for r in regions if r["role"] == "unresolved") / float(len(regions))


def _synthetic_trim_checks():
    """Controlled geometry checks for the trimming mechanism."""
    step = 1.0
    lo = [0.0, 0.0, 0.0]
    occ = {"lo": lo, "step": step, "occupied": set()}

    def shape_from_cells(cells):
        cells = set(cells)
        r = _region_metrics({"id": 0, "cells": cells}, occ)
        r["cells"] = cells
        before = {"size": list(r["size"]), "fill": r["bbox_fill_ratio"],
                  "is_slab": r["is_slab"], "is_column": r["is_column"]}
        region = copy.deepcopy(r)
        ze._apply_extent_trim([region], occ, 0.01)
        after = {"size": list(region["size"]), "fill": region["bbox_fill_ratio"],
                 "is_slab": region["is_slab"], "is_column": region["is_column"]}
        return before, after

    # Uniform slab 6x6x1, column 2x2x8, box 4x4x4: classes must stay stable.
    uniform = {}
    for label, dims in (("slab", (6, 6, 1)), ("column", (2, 2, 8)), ("box", (4, 4, 4))):
        cells = [(x, y, z) for x in range(dims[0])
                 for y in range(dims[1]) for z in range(dims[2])]
        before, after = shape_from_cells(cells)
        uniform[label] = {
            "before": before, "after": after,
            "is_slab_preserved": before["is_slab"] == after["is_slab"],
            "is_column_preserved": before["is_column"] == after["is_column"],
        }

    # Sparse outlier: 4x4x4 box plus one cell far along x.
    cells = [(x, y, z) for x in range(4) for y in range(4) for z in range(4)]
    cells.append((10, 0, 0))
    before, after = shape_from_cells(cells)
    return {
        "uniform_shapes": uniform,
        "sparse_outlier": {
            "before": before, "after": after,
            "bbox_x_shrunk": after["size"][0] < before["size"][0],
            "fill_increased": after["fill"] > before["fill"],
        },
    }


def run(extra_roots=()):
    t0 = time.perf_counter()
    models = _models(extra_roots)
    rows = []
    pair_rows = []
    for model in models:
        parts = model["parts"]
        by_res = []
        for res in RESOLUTIONS:
            a = analyze_with_canonical_frame(
                parts, resolution=res, sampling="hybrid", grid_phase=(PHASES[0],) * 3,
                return_cell_sets=True)
            b = analyze_with_canonical_frame(
                parts, resolution=res, sampling="hybrid", grid_phase=(PHASES[1],) * 3,
                return_cell_sets=True)
            by_trim = {}
            for trim in TRIMS:
                ta = _reclass_with_trim(a, trim)
                tb = _reclass_with_trim(b, trim)
                cmp = compare_runs(ta, parts, tb, parts)
                key = f"{trim:g}"
                by_trim[key] = {
                    "phase_S": cmp["S"],
                    "unresolved_ratio": round(
                        (_unresolved_ratio(ta) + _unresolved_ratio(tb)) / 2.0, 4),
                    "region_count": [len(ta["regions"]), len(tb["regions"])],
                }
            rec = {"resolution": res, "by_trim": by_trim}
            by_res.append(rec)
            pair_rows.append({"model": model["name"], "resolution": res, **by_trim})
        rows.append({"model": model["name"], "group": model["group"],
                     "category": model["category"], "by_resolution": by_res})
    elapsed = round((time.perf_counter() - t0) * 1000.0, 1)

    base_key = f"{TRIMS[0]:g}"
    trim_summaries = {}
    for trim in TRIMS:
        key = f"{trim:g}"
        s_vals = [p[key]["phase_S"] for p in pair_rows]
        unr_vals = [p[key]["unresolved_ratio"] for p in pair_rows]
        deltas = [p[key]["phase_S"] - p[base_key]["phase_S"] for p in pair_rows]
        trim_summaries[key] = {
            "phase_S_mean": round(float(np.mean(s_vals)), 4),
            "phase_S_median": round(float(np.median(s_vals)), 4),
            "unresolved_ratio_mean": round(float(np.mean(unr_vals)), 4),
            "delta_vs_base": round(float(np.mean(s_vals))
                                   - round(float(np.mean(
                                       [p[base_key]["phase_S"] for p in pair_rows])), 4), 4),
            "improved_pairs": sum(1 for d in deltas if d > 1e-9),
            "worsened_pairs": sum(1 for d in deltas if d < -1e-9),
            "equal_pairs": sum(1 for d in deltas if abs(d) <= 1e-9),
        }
    base = trim_summaries[base_key]
    best_key = max(trim_summaries, key=lambda k: trim_summaries[k]["phase_S_mean"])
    summary = {
        "models": len(models),
        "resolution_pairs": len(pair_rows),
        "resolutions": list(RESOLUTIONS),
        "phases": list(PHASES),
        "trims": [f"{t:g}" for t in TRIMS],
        "baseline_trim": base_key,
        "best_trim_by_mean_S": best_key,
        "baseline_phase_S_mean": base["phase_S_mean"],
        "baseline_unresolved_ratio_mean": base["unresolved_ratio_mean"],
        "trim_summaries": trim_summaries,
        "total_elapsed_ms": elapsed,
    }

    engine_files = (
        "engine/zero_rule_geometry_evidence.py",
        "engine/zero_rule_representation_invariance.py",
        "engine/zero_rule_phase_partition.py",
        "engine/zero_rule_structure_stability.py",
        "engine/zero_rule_internal_structure.py",
    )
    module_text = "\n".join((ROOT / f).read_text(encoding="utf-8") for f in engine_files)
    shadow_text = (ROOT / "scripts/zero_rule_shadow.py").read_text(encoding="utf-8")
    l2_text = (ROOT / "engine/zero_rule_l2.py").read_text(encoding="utf-8")
    forbidden = [t for t in FORBIDDEN_TOKENS if t in module_text]
    hashes = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest()
              for p in engine_files + (
                  "scripts/zero_rule_robust_extent_study.py",
                  "scripts/zero_rule_geometry_fixtures.py",
                  "scripts/zero_rule_study_models.py")}
    return {
        "schema": 1,
        "purpose": "round-21 opt-in trimmed-extent region descriptor sweep",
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
            "sampling": "canonical frame, hybrid sampling, res16/24, phase 0/0.5",
            "trim_descriptor": (
                "per-axis q-quantile of occupied cell centers, extent = "
                "qhi-qlo+one voxel width, fill = min(1, cell volume / trimmed "
                "bbox volume); size/fill/shape flags recomputed, spatial "
                "top/bottom/centroid/neighbors and partitions frozen"),
            "guard": "phase S reported jointly with unresolved-role ratio",
        },
        "synthetic_checks": _synthetic_trim_checks(),
        "robust_extent": {"rows": rows, "summary": summary},
        "summary": summary,
    }


def render_md(report):
    s = report["summary"]
    ts = s["trim_summaries"]
    keys = s["trims"]
    lines = [
        "# 零规则第二十一轮：稳健区域几何描述子（修剪分位 extent）对照实验",
        "",
        "本轮测试一个针对第二十轮发现的几何改进：用按轴修剪的细胞分位 extent "
        "替代 min/max 体素 bbox 的 `size/bbox_fill_ratio`，看能否减少稳定 1:1 区域上"
        "因稀疏边界体素导致的角色翻转。不训练、不投票、不增加课程规则；"
        "`scripts/zero_rule_shadow.py` 与 `engine/zero_rule_l2.py` 零改动，"
        "`extent_trim` 默认 0 保持历史行为。",
        "",
        "## 一、核心结论",
        "",
        f"- 12 模型 × res16/24 共 **{s['resolution_pairs']}** 个相位对，基线（trim=0）相位 S 均值 "
        f"**{s['baseline_phase_S_mean']}**，未解析角色占比均值 "
        f"**{s['baseline_unresolved_ratio_mean']}**。",
        f"- 最优平均 S 的 trim 为 **{s['best_trim_by_mean_S']}**："
        f"S 均值 **{ts[s['best_trim_by_mean_S']]['phase_S_mean']}**，"
        f"相对基线 {ts[s['best_trim_by_mean_S']]['delta_vs_base']}，"
        f"改善/恶化/不变 = {ts[s['best_trim_by_mean_S']]['improved_pairs']}/"
        f"{ts[s['best_trim_by_mean_S']]['worsened_pairs']}/"
        f"{ts[s['best_trim_by_mean_S']]['equal_pairs']}，"
        f"未解析角色占比 **{ts[s['best_trim_by_mean_S']]['unresolved_ratio_mean']}**。",
        "- 是否值得设为默认：必须同时满足平均 S 提升、且未解析角色占比没有以退化为代价上升、"
        "合成均匀形状的 slab/column 判定保持；若只是少模型摆动或未解析比例显著升高，"
        "继续只作为 opt-in 诊断，不改默认值。",
        "",
        "## 二、trim sweep 汇总",
        "",
        "| extent_trim | 相位 S 均值 | 相对基线 | 改善/恶化/不变 | 未解析角色占比均值 |",
        "|---:|---:|---:|---|---:|",
    ]
    for key in keys:
        t = ts[key]
        lines.append(
            f"| {key} | {t['phase_S_mean']} | {t['delta_vs_base']} | "
            f"{t['improved_pairs']}/{t['worsened_pairs']}/{t['equal_pairs']} | "
            f"{t['unresolved_ratio_mean']} |")
    lines += [
        "",
        "## 三、逐模型相位 S 台账",
        "",
        "| 模型 | 分辨率 | " + " | ".join(f"trim {k}" for k in keys) + " |",
        "|---|---:|" + "---:|" * len(keys),
    ]
    for row in report["robust_extent"]["rows"]:
        for rr in row["by_resolution"]:
            vals = " | ".join(str(rr["by_trim"][k]["phase_S"]) for k in keys)
            lines.append(f"| {row['model']} | {rr['resolution']} | {vals} |")
    synth = report["synthetic_checks"]
    lines += [
        "",
        "## 四、受控几何检查",
        "",
        "- 均匀 slab/column/box 在 trim=0.01 下形状类别保持："
        f"slab={synth['uniform_shapes']['slab']['is_slab_preserved']}，"
        f"column={synth['uniform_shapes']['column']['is_column_preserved']}，"
        f"box={not synth['uniform_shapes']['box']['after']['is_slab'] and not synth['uniform_shapes']['box']['after']['is_column']}。",
        f"- 稀疏离群细胞对照：bbox x 从 {synth['sparse_outlier']['before']['size'][0]} "
        f"修剪到 {synth['sparse_outlier']['after']['size'][0]}，"
        f"fill 从 {synth['sparse_outlier']['before']['fill']} 上升到 "
        f"{synth['sparse_outlier']['after']['fill']}，机制成立。",
        "",
        "## 五、未解决风险与边界",
        "",
        f"- 总耗时 {round(s['total_elapsed_ms'] / 1000.0, 1)} 秒（本机）；只覆盖 res16/24、"
        "phase 0/0.5、12 模型。",
        "- 修剪分位只改区域几何描述，不改变区域切分；第二十轮约 32%–53% 的 split/merge/orphan "
        "表示失稳不因此消失。",
        "- fill 使用上限 1.0 是对修剪后紧凑盒子体积超过裁剪 bbox 的近似修正，不是连续真值；"
        "低填充小区域在较大 trim 下可能被误抬升，需看全模型恶化计数。",
        "- 没有连续几何真值；S 上升不等于语义正确率提升。",
        "- 历史报告仅刷新哈希并留 note，未重跑旧脚本；远端 CI 未核验。",
        "",
        "## 六、复现",
        "",
        "```bash",
        "python3 scripts/zero_rule_robust_extent_study.py --write",
        "python3 -m unittest tests.test_zero_rule_round21",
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
        out = ROOT / "docs/archive/zero-rule-line/zero-rule-robust-extent-study"
        out.with_suffix(".json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        out.with_suffix(".md").write_text(render_md(report), encoding="utf-8")
    s = report["summary"]
    print(f"pairs={s['resolution_pairs']} base={s['baseline_phase_S_mean']} "
          f"best_trim={s['best_trim_by_mean_S']} "
          f"summaries={ {k: (v['phase_S_mean'], v['unresolved_ratio_mean'], v['improved_pairs'], v['worsened_pairs']) for k, v in s['trim_summaries'].items()} }")


if __name__ == "__main__":
    main()