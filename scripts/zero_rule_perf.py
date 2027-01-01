#!/usr/bin/env python3
"""Canonical performance benchmark for the zero-rule shadow analyzer.

Protocol is explicit so experiment/stress summaries never mix different
performance samples:
  models: 3 real Blender-exported control courses (chair, desk, nightstand)
  warm:   30 repeated analyze_parts() calls per model on the same loaded parts
  cold:   first analyze_parts() call after loading each model's parts
  scope:  includes PCA/OBB metrics, ray wall-thickness probing, shared L1->L2
          BVH construction, exact triangle contact and solid-crossing checks;
          excludes Blender export, JSON file parsing and file I/O.
"""
import argparse
import hashlib
import json
import math
import statistics
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "scripts"))
from zero_rule_shadow import analyze_parts, load_output_parts  # noqa: E402
from zero_rule_experiment import export_course  # noqa: E402
from toolchain import find_blender  # noqa: E402

COURSES = ("chair", "desk", "nightstand")


def pct(values, p):
    if not values:
        return None
    xs = sorted(values)
    k = (len(xs) - 1) * p
    lo, hi = int(math.floor(k)), int(math.ceil(k))
    if lo == hi:
        return xs[lo]
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def benchmark(base_root, warm_runs=30):
    per_model = []
    warm_all = []
    cold_all = []
    l1_all, l2_all = [], []
    stat_keys = ("queries", "bvh_builds", "candidate_tri_pairs", "pruned_nodes",
                 "crossing_tri_pairs", "penetration_edges_checked", "contact_pairs", "bvh_cache_parts")
    stat_sums = {k: 0.0 for k in stat_keys}
    for course in COURSES:
        parts = [{"vertices": p["vertices"], "triangles": p["triangles"]}
                 for p in load_output_parts(base_root / course / "output" / course)]
        cold_res = analyze_parts(parts)
        cold_ms = cold_res["timings_ms"]["total"]
        warm = []
        last = None
        for _ in range(warm_runs):
            res = analyze_parts(parts)
            warm.append(res["timings_ms"]["total"])
            l1_all.append(res["timings_ms"]["l1"])
            l2_all.append(res["timings_ms"]["l2"])
            for k in stat_keys:
                stat_sums[k] += res["contact_stats"].get(k, 0)
            last = res
        warm_all.extend(warm)
        cold_all.append(cold_ms)
        per_model.append({
            "course": course, "parts": len(parts),
            "triangles": sum(len(p["triangles"]) for p in parts),
            "cold_ms": round(cold_ms, 4),
            "warm_p50_ms": round(pct(warm, 0.50), 4),
            "warm_p95_ms": round(pct(warm, 0.95), 4),
            "warm_mean_ms": round(statistics.mean(warm), 4),
            "warm_max_ms": round(max(warm), 4),
            "contact_stats": last["contact_stats"],
        })
    n = len(warm_all)
    hashed = ["engine/zero_rule_l1.py", "engine/zero_rule_l2.py", "engine/zero_rule_solid.py",
              "scripts/zero_rule_shadow.py", "scripts/zero_rule_perf.py"]
    code_hashes = {}
    for rel in hashed:
        fp = ROOT / rel
        if fp.exists():
            code_hashes[rel] = hashlib.sha256(fp.read_bytes()).hexdigest()
    return {
        "schema": 1,
        "generated_by": "scripts/zero_rule_perf.py",
        "tested_code_sha256": code_hashes,
        "protocol": {
            "models": "3 real Blender-exported control courses (chair, desk, nightstand)",
            "model_count": len(COURSES),
            "warm_runs_per_model": warm_runs,
            "total_warm_samples": n,
            "cold_definition": "first analyze_parts call after loading parts",
            "warm_definition": "repeated analyze_parts calls on same loaded parts (no persistent cross-call geometry cache)",
            "includes": ["PCA oriented extents", "ray wall-thickness probing", "shared L1->L2 BVH build",
                         "exact triangle contact distance", "solid crossing checks"],
            "excludes": ["Blender export", "wire.json/mesh.json parsing", "file I/O"],
            "base_root": str(base_root),
        },
        "aggregate": {
            "cold_mean_ms": round(statistics.mean(cold_all), 4),
            "cold_max_ms": round(max(cold_all), 4),
            "warm_mean_ms": round(statistics.mean(warm_all), 4),
            "warm_p50_ms": round(pct(warm_all, 0.50), 4),
            "warm_p95_ms": round(pct(warm_all, 0.95), 4),
            "warm_max_ms": round(max(warm_all), 4),
            "l1_mean_ms": round(statistics.mean(l1_all), 4),
            "l2_mean_ms": round(statistics.mean(l2_all), 4),
            "l1_share": round(statistics.mean(l1_all) / statistics.mean(warm_all), 4) if warm_all else None,
            "l2_share": round(statistics.mean(l2_all) / statistics.mean(warm_all), 4) if warm_all else None,
            "avg_contact_stats": {k: round(stat_sums[k] / n, 3) for k in stat_keys} if n else {},
        },
        "per_model": per_model,
    }


def render_markdown(report):
    p = report["protocol"]
    a = report["aggregate"]
    lines = ["# Zero-rule performance benchmark / 零规则检测器统一性能基准", ""]
    lines.append("本文件是性能数字的唯一事实源；实验报告和压力报告不再各自混用耗时。")
    lines.append("")
    lines.append("## 口径")
    lines.append("")
    lines.append(f"- 基准模型数：**{p['model_count']}**（{p['models']}），来自真实 Blender 导出网格。")
    lines.append(f"- 热运行：每模型 **{p['warm_runs_per_model']}** 次，共 {p['total_warm_samples']} 个样本；冷运行：加载后首次分析。")
    lines.append(f"- 包含：{'、'.join(p['includes'])}。")
    lines.append(f"- 不包含：{'、'.join(p['excludes'])}。")
    lines.append("")
    lines.append("## 汇总")
    lines.append("")
    lines.append("| 指标 | 结果 |")
    lines.append("|---|---|")
    lines.append(f"| 冷运行平均 / 最大 | {a['cold_mean_ms']} ms / {a['cold_max_ms']} ms |")
    lines.append(f"| 热运行平均 | **{a['warm_mean_ms']} ms** |")
    lines.append(f"| 热运行 P50 / P95 / 最大 | {a['warm_p50_ms']} / {a['warm_p95_ms']} / {a['warm_max_ms']} ms |")
    lines.append(f"| L1 平均（含 PCA 与壁厚射线/BVH 构建） | {a['l1_mean_ms']} ms（{a['l1_share']*100:.1f}%） |")
    lines.append(f"| L2 平均（接触查询/实体关系） | {a['l2_mean_ms']} ms（{a['l2_share']*100:.1f}%） |")
    lines.append("")
    lines.append("## 分模型")
    lines.append("")
    lines.append("| 课程 | 部件 | 三角面 | 冷 ms | 热 P50 | 热 P95 | 热均值 | 热最大 | 查询数 | 候选三角对 | 交叉检测对 |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for m in report["per_model"]:
        cs = m["contact_stats"]
        lines.append(f"| {m['course']} | {m['parts']} | {m['triangles']} | {m['cold_ms']} | {m['warm_p50_ms']} | {m['warm_p95_ms']} | {m['warm_mean_ms']} | {m['warm_max_ms']} | {cs.get('queries', 0)} | {cs.get('candidate_tri_pairs', 0)} | {cs.get('crossing_tri_pairs', 0)} |")
    lines.append("")
    lines.append("## 成本解释与边界")
    lines.append("")
    lines.append("- 相比最初的 AABB 启发式，增量成本主要来自：精确三角面接触 BVH 查询、实体交叉关系检测、PCA 主轴外接框、壁厚射线采样。")
    lines.append("- L1 与 L2 共享同一次分析内的 BVH 缓存；`bvh_builds`=0 表示 L2 没有重复建树，`bvh_cache_parts` 为共享缓存部件数。")
    lines.append("- 支持装配邻接使用 AABB 宽相位，承载面接触最终仍由精确几何验证；热缓存只复用 Python 解释器状态，不跨调用缓存几何 BVH。")
    lines.append("- 单模型耗时约数毫秒到十几毫秒，仍远低于教学交互或批处理验收阈值；如需进一步优化，可考虑跨调用 BVH 缓存与近接触候选对宽相位。")
    lines.append("")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-root", default="/tmp/zero_base")
    ap.add_argument("--warm-runs", type=int, default=30)
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    base_root = Path(args.base_root)
    if not all((base_root / c / "output" / c / "mesh.json").exists() for c in COURSES):
        print("base exports missing; exporting via Blender...", file=sys.stderr)
        blender = find_blender()
        base_root = Path(tempfile.mkdtemp(prefix="zero_perf_base_"))
        for c in COURSES:
            export_course(blender, ROOT / "courses" / c / f"{c}.json", base_root)
    report = benchmark(base_root, warm_runs=args.warm_runs)
    if args.write:
        (ROOT / "docs/archive/zero-rule-line/zero-rule-perf.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        (ROOT / "docs/archive/zero-rule-line/zero-rule-perf.md").write_text(render_markdown(report), encoding="utf-8")
    a = report["aggregate"]
    print(f"cold mean {a['cold_mean_ms']} ms; warm mean {a['warm_mean_ms']} ms; "
          f"P50 {a['warm_p50_ms']} ms; P95 {a['warm_p95_ms']} ms; models {report['protocol']['model_count']}")


if __name__ == "__main__":
    main()
