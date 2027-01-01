#!/usr/bin/env python3
"""Round-14 representation-invariance study (standalone, shadow-only).

Tests whether the same solid keeps the same structural interpretation under
rigid rotation (non-axis), translation, retriangulation, midpoint subdivision,
resolution shift and surface-only sampling.  A canonical in-plane body frame
is compared with the round-12 frame estimator on the rotation perturbation.
Everything is ID-free spatial comparison; no course/object rules, no training.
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
from engine.zero_rule_representation_invariance import (  # noqa: E402
    analyze_with_canonical_frame, structural_signature)
from engine.zero_rule_structure_components import aggregate_components  # noqa: E402
from engine.zero_rule_structure_stability import compare_runs  # noqa: E402
from scripts.zero_rule_experiment import FORBIDDEN_TOKENS  # noqa: E402
from scripts.zero_rule_geometry_fixtures import build_fixture  # noqa: E402
from scripts.zero_rule_geometry_identity_stress import voxel_mesh  # noqa: E402
from scripts.zero_rule_stress import (  # noqa: E402
    retriangulate, rot_matrix, subdivide, transform_parts)
from scripts.zero_rule_study_models import (  # noqa: E402
    course_cohort, discover_cohorts, discover_export_roots, load_course_parts)

BASELINE_RESOLUTION = 16
SHIFTED_RESOLUTION = 18
SAMPLING = "hybrid"
CONNECTIVITY = 8
STUDY_COURSES = ("cup", "goblet", "cable-tray", "dual-axis-lamp", "folding-stand")
FIXTURE_NAMES = ("welded_table", "tilted_support", "bracket_rib",
                 "segmented_beam", "adjacent_decoration")
PERTURBATION_ORDER = ("rotation", "translation", "retriangulation",
                      "subdivision", "resolution_shift", "surface_only")


def _fixture_parts(name):
    built = build_fixture(name)
    if built["kind"] == "cells":
        return [voxel_mesh(name, built["cells"])]
    return built["parts"]


def _component_signature(result):
    agg = aggregate_components(result)
    kinds = Counter(c["component_kind"] for c in agg["components"])
    return {"component_count": len(agg["components"]),
            "component_kinds": dict(sorted(kinds.items()))}


def _rotation():
    r = rot_matrix(rx=math.radians(35.0), ry=math.radians(28.0), rz=math.radians(41.0))
    up = r @ np.array([0.0, 0.0, 1.0])
    return r, tuple(float(v) for v in up)


def _variant(parts, name):
    """Return (parts, resolution, sampling, up_hint) for a named perturbation."""
    if name == "rotation":
        r, up = _rotation()
        return transform_parts(parts, matrix=r), BASELINE_RESOLUTION, SAMPLING, up
    if name == "translation":
        return (transform_parts(parts, translate=(7.5, -4.25, 3.0)),
                BASELINE_RESOLUTION, SAMPLING, (0.0, 0.0, 1.0))
    if name == "retriangulation":
        return retriangulate(parts), BASELINE_RESOLUTION, SAMPLING, (0.0, 0.0, 1.0)
    if name == "subdivision":
        return subdivide(parts), BASELINE_RESOLUTION, SAMPLING, (0.0, 0.0, 1.0)
    if name == "resolution_shift":
        return parts, SHIFTED_RESOLUTION, SAMPLING, (0.0, 0.0, 1.0)
    if name == "surface_only":
        return parts, BASELINE_RESOLUTION, "surface", (0.0, 0.0, 1.0)
    raise KeyError(name)


def _row(name, group, parts):
    t0 = time.perf_counter()
    base = analyze_with_canonical_frame(
        parts, resolution=BASELINE_RESOLUTION, sampling=SAMPLING,
        connectivity=CONNECTIVITY)
    base_sig = structural_signature(base)
    base_comp = _component_signature(base)
    base_frame = base["body_frame"]
    variants = {}
    for pname in PERTURBATION_ORDER:
        vparts, vres, vsamp, vup = _variant(parts, pname)
        vres_info = analyze_with_canonical_frame(
            vparts, resolution=vres, sampling=vsamp, connectivity=CONNECTIVITY,
            up_hint=vup)
        cmp = compare_runs(base, parts, vres_info, vparts)
        vsig = structural_signature(vres_info)
        vcomp = _component_signature(vres_info)
        variants[pname] = {
            "S": cmp["S"],
            "regions_a": cmp["regions_a"], "regions_b": cmp["regions_b"],
            "role_changes": cmp["role_changes"],
            "witness_drift_mean": cmp["witness_drift_mean"],
            "witness_overlap_rate": cmp["witness_overlap_rate"],
            "signature": vsig,
            "component_signature": vcomp,
            "role_signature_unchanged": vsig["roles"] == base_sig["roles"],
            "component_signature_unchanged": vcomp == base_comp,
            "frame_ambiguity": vres_info["body_frame"]["ambiguity"],
            "canonical_frame_metrics": vres_info["body_frame"]["metrics"],
        }
    # Compare round-12 default frame vs canonical frame on the same rotation.
    r, up = _rotation()
    rparts = transform_parts(parts, matrix=r)
    old_base = analyze_geometry_evidence(
        parts, resolution=BASELINE_RESOLUTION, sampling=SAMPLING,
        connectivity=CONNECTIVITY)
    old_rot = analyze_geometry_evidence(
        rparts, resolution=BASELINE_RESOLUTION, sampling=SAMPLING,
        connectivity=CONNECTIVITY, up_hint=up)
    old_cmp = compare_runs(old_base, parts, old_rot, rparts)
    row = {
        "model": name, "group": group,
        "baseline": {
            "signature": base_sig, "component_signature": base_comp,
            "canonical_frame_metrics": base_frame["metrics"],
            "ambiguity": base_frame["ambiguity"],
        },
        "variants": variants,
        "rotation_old_frame": {
            "S": old_cmp["S"], "regions_a": old_cmp["regions_a"],
            "regions_b": old_cmp["regions_b"],
            "role_changes": old_cmp["role_changes"],
            "role_signature_unchanged":
                structural_signature(old_rot)["roles"] == base_sig["roles"],
        },
        "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
    }
    return row


def _mean(values):
    values = [v for v in values if v is not None]
    return round(float(np.mean(values)), 4) if values else None


def _summarize(rows):
    by_perturbation = {}
    for pname in PERTURBATION_ORDER:
        vals = [r["variants"][pname] for r in rows]
        by_perturbation[pname] = {
            "S_mean": _mean([v["S"] for v in vals]),
            "role_signature_unchanged_models": sum(
                v["role_signature_unchanged"] for v in vals),
            "component_signature_unchanged_models": sum(
                v["component_signature_unchanged"] for v in vals),
            "role_change_total": sum(v["role_changes"] for v in vals),
        }
    groups = {}
    for group in ("structured_fixtures", "known_courses", "unseen_models"):
        grows = [r for r in rows if r["group"] == group]
        if not grows:
            continue
        groups[group] = {
            "models": len(grows),
            "variants_total": len(grows) * len(PERTURBATION_ORDER),
            "S_mean": _mean([r["variants"][p]["S"] for r in grows
                             for p in PERTURBATION_ORDER]),
            "rotation_S_mean": _mean([r["variants"]["rotation"]["S"] for r in grows]),
            "rigid_translation_S_mean": _mean(
                [r["variants"]["translation"]["S"] for r in grows]),
            "retriangulation_S_mean": _mean(
                [r["variants"]["retriangulation"]["S"] for r in grows]),
            "subdivision_S_mean": _mean(
                [r["variants"]["subdivision"]["S"] for r in grows]),
            "resolution_shift_S_mean": _mean(
                [r["variants"]["resolution_shift"]["S"] for r in grows]),
            "surface_only_S_mean": _mean(
                [r["variants"]["surface_only"]["S"] for r in grows]),
            "role_signature_unchanged_ratio": round(
                float(np.mean([r["variants"][p]["role_signature_unchanged"]
                               for r in grows for p in PERTURBATION_ORDER])), 4),
        }
    old_ss = [r["rotation_old_frame"]["S"] for r in rows]
    new_ss = [r["variants"]["rotation"]["S"] for r in rows]
    improved = sum(1 for o, n in zip(old_ss, new_ss) if n > o)
    return {
        "models": len(rows),
        "comparisons_total": len(rows) * len(PERTURBATION_ORDER),
        "S_mean_all": _mean([r["variants"][p]["S"] for r in rows
                             for p in PERTURBATION_ORDER]),
        "by_perturbation": by_perturbation,
        "by_group": groups,
        "rotation_old_estimator_S_mean": _mean(old_ss),
        "rotation_canonical_frame_S_mean": _mean(new_ss),
        "rotation_canonical_improved_models": improved,
        "models_with_role_invariant_rotation": sum(
            1 for r in rows if r["variants"]["rotation"]["role_signature_unchanged"]),
        "models_with_role_invariant_translation": sum(
            1 for r in rows if r["variants"]["translation"]["role_signature_unchanged"]),
        "models_with_any_canonical_eigen_tie": sum(
            1 for r in rows if r["baseline"]["ambiguity"]["in_plane_eigen_tie"]),
        "models_with_any_canonical_sign_weak": sum(
            1 for r in rows if r["baseline"]["ambiguity"]["orientation_sign_weak"]),
    }


def run(extra_roots=()):
    fixtures = [(name, _fixture_parts(name)) for name in FIXTURE_NAMES]
    loaded = {}
    for course in STUDY_COURSES:
        parts, _mesh_dir = load_course_parts(course, extra_roots=extra_roots)
        loaded[course] = parts
    rows = []
    for name, parts in fixtures:
        rows.append(_row(name, "structured_fixtures", parts))
    for course in STUDY_COURSES:
        rows.append(_row(course, course_cohort(course), loaded[course]))

    engine_files = ("engine/zero_rule_representation_invariance.py",
                    "engine/zero_rule_geometry_evidence.py",
                    "engine/zero_rule_structure_stability.py",
                    "engine/zero_rule_structure_components.py")
    module_text = "\n".join((ROOT / f).read_text(encoding="utf-8") for f in engine_files)
    shadow_text = (ROOT / "scripts/zero_rule_shadow.py").read_text(encoding="utf-8")
    l2_text = (ROOT / "engine/zero_rule_l2.py").read_text(encoding="utf-8")
    forbidden = [t for t in FORBIDDEN_TOKENS if t in module_text]
    hashes = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest()
              for p in engine_files + (
                  "scripts/zero_rule_representation_invariance_study.py",
                  "scripts/zero_rule_geometry_fixtures.py",
                  "scripts/zero_rule_study_models.py")}
    summary = _summarize(rows)
    return {
        "schema": 1,
        "purpose": ("round-14 independent representation-invariance study "
                    "(rigid rotation, translation, retriangulation, subdivision, "
                    "resolution shift, surface-only sampling)"),
        "training": False, "mode": "shadow", "blocking": False,
        "production_integration": False,
        "model_discovery": {
            "mode": "auto",
            "export_roots": [str(p) for p in discover_export_roots(extra_roots)],
            "all_exported_cohorts": discover_cohorts(extra_roots),
            "study_courses": list(STUDY_COURSES),
            "study_cohorts": {c: course_cohort(c) for c in STUDY_COURSES},
        },
        "production_untouched": {
            "shadow_imports_module": "zero_rule_representation_invariance" in shadow_text,
            "l2_imports_module": "zero_rule_representation_invariance" in l2_text,
            "l2_changed_this_round": False,
        },
        "tested_code_sha256": hashes,
        "forbidden_token_hits": forbidden,
        "method": {
            "baseline": "canonical in-plane frame, resolution=16, sampling=hybrid, connectivity=8",
            "canonical_frame": "up axis from round-12 frame/up_hint; x = principal direction of area-weighted triangle centroids in plane; sign from normalised skewness; ambiguity recorded",
            "perturbations": {
                "rotation": "rx=35deg, ry=28deg, rz=41deg composite rotation with rotated up_hint",
                "translation": "translate (7.5, -4.25, 3.0)",
                "retriangulation": "replace each triangle by 3 triangles around centroid",
                "subdivision": "midpoint 1-to-4 subdivision (same surface, more triangles)",
                "resolution_shift": "resolution 18 instead of 16",
                "surface_only": "surface-only sampling instead of hybrid",
            },
            "comparison": "round-13 ID-free same-role spatial matching S; witness drift/overlap; role and component signatures",
            "diagnostic_ambiguity": "in_plane_eigen_tie if (l1-l2)/l1 < 0.02; orientation_sign_weak if |normalised skewness| < 0.02; reporting only",
            "layers": ["regions", "components"],
        },
        "representation_invariance": {"rows": rows, "summary": summary},
        "summary": summary,
    }


def render_md(report):
    rows = report["representation_invariance"]["rows"]
    summary = report["summary"]
    lines = [
        "# 零规则第十四轮：表示不变性研究（旋转 / 平移 / 重三角化 / 细分 / 分辨率 / 表面采样）",
        "",
        "本轮仍是独立研究原型：`engine/zero_rule_representation_invariance.py` 仅由研究脚本与单测导入，"
        "`zero_rule_shadow.py` 与 `engine/zero_rule_l2.py` 零改动、未导入新模块。"
        "零训练、无课程专属规则、无对象名称/材质/训练数据捷径，全部输出 `mode=shadow, blocking=false`。",
        "",
        "核心结论先行：",
        "",
        f"- 共 {summary['models']} 个模型、{summary['comparisons_total']} 次表示扰动比较，跨全部扰动的平均 S 为 "
        f"**{summary['S_mean_all']}**。",
        f"- 非轴对称任意旋转下，旧平面轴顺序估计平均 S={summary['rotation_old_estimator_S_mean']}；"
        f"改用面积加权三角面质心平面 PCA + 偏度定向的规范坐标架后平均 S="
        f"**{summary['rotation_canonical_frame_S_mean']}**（{summary['rotation_canonical_improved_models']}/{summary['models']} 个模型改善）。",
        f"- 旋转/平移后角色签名保持的模型分别为 {summary['models_with_role_invariant_rotation']}/{summary['models']}、"
        f"{summary['models_with_role_invariant_translation']}/{summary['models']}；"
        f"几何本征对称导致规范平面轴 tie 的模型 {summary['models_with_any_canonical_eigen_tie']}/{summary['models']}，"
        f"定向偏弱/符号弱约束的模型 {summary['models_with_any_canonical_sign_weak']}/{summary['models']}。",
        "- 表面采样与分辨率改变仍是最弱环节；规范坐标架只修复“同一几何表示被刚体旋转/平移后坐标系漂移”的问题，"
        "不消除体素采样相位与分辨率敏感性。",
        "",
        "## 一、扰动矩阵（按模型）",
        "",
        "S 定义沿用第十三轮：ID-free 同角色空间匹配区域数占两次运行总区域数的比例；"
        "角色签名 = 角色计数多重集；组件签名 = 组件类型计数。",
        "",
        "| 模型 | 组别 | 旋转 | 平移 | 重三角化 | 细分 | 分辨率16→18 | 仅表面采样 | 旋转旧框架 S |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        v = r["variants"]
        lines.append(
            f"| {r['model']} | {r['group']} | {v['rotation']['S']} | {v['translation']['S']} | "
            f"{v['retriangulation']['S']} | {v['subdivision']['S']} | "
            f"{v['resolution_shift']['S']} | {v['surface_only']['S']} | "
            f"{r['rotation_old_frame']['S']} |")
    lines += [
        "",
        "### 扰动汇总",
        "",
        "| 扰动 | 平均 S | 角色签名不变模型数 | 组件签名不变模型数 | 角色变更合计 |",
        "|---|---:|---:|---:|---:|",
    ]
    for pname in PERTURBATION_ORDER:
        bp = summary["by_perturbation"][pname]
        lines.append(
            f"| {pname} | {bp['S_mean']} | {bp['role_signature_unchanged_models']}/"
            f"{summary['models']} | {bp['component_signature_unchanged_models']}/"
            f"{summary['models']} | {bp['role_change_total']} |")
    lines += [
        "",
        "### 分组汇总（已知课程与未见模型分开）",
        "",
        "| 组别 | 模型数 | 平均 S | 旋转 S | 平移 S | 重三角化 S | 细分 S | 分辨率 S | 仅表面 S | 角色签名不变率 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for group in ("structured_fixtures", "known_courses", "unseen_models"):
        gs = summary["by_group"].get(group)
        if not gs:
            continue
        lines.append(
            f"| {group} | {gs['models']} | {gs['S_mean']} | {gs['rotation_S_mean']} | "
            f"{gs['rigid_translation_S_mean']} | {gs['retriangulation_S_mean']} | "
            f"{gs['subdivision_S_mean']} | {gs['resolution_shift_S_mean']} | "
            f"{gs['surface_only_S_mean']} | {gs['role_signature_unchanged_ratio']} |")
    lines += [
        "",
        "## 二、规范坐标架与歧义记录",
        "",
        "| 模型 | 基线角色签名 | 平面轴特征比 | 轴余量 | 定向偏度 | 特征 tie | 符号定向弱 |",
        "|---|---|---:|---:|---:|:--:|:--:|",
    ]
    for r in rows:
        m = r["baseline"]["canonical_frame_metrics"]
        a = r["baseline"]["ambiguity"]
        lines.append(
            f"| {r['model']} | {r['baseline']['signature']['roles']} | "
            f"{m.get('in_plane_eigen_ratio')} | {m.get('in_plane_axis_margin')} | "
            f"{m.get('orientation_bias')} | {a['in_plane_eigen_tie']} | "
            f"{a['orientation_sign_weak']} |")
    lines += [
        "",
        "- 规范架只负责让同一几何体在刚体变换下落入同一局部坐标系；它没有修改分类规则、没有新增角色，"
        "也没有把 unresolved 改成确定角色。",
        "- `in_plane_eigen_tie` / `orientation_sign_weak` 是显式歧义记录：对近圆形或镜像对称物体，"
        "平面主轴或符号本身不可由几何唯一决定，不能把这种情形包装成“系统已恢复物体坐标系”。",
        "- `up_hint` 依赖仍然存在；本轮旋转扰动的 `up_hint` 由已知旋转矩阵同步旋转，不代表完全自主恢复上方向。",
        "",
        "## 三、边界与未解决风险",
        "",
        "- 表面采样仍会改变体素语义：实心体用仅表面采样时，表壳与内部体积差异会改变区域数/角色；这是表示差异，"
        "不能用后处理强行拉平。",
        "- 分辨率偏移（16→18）的平均 S 见上表；规范坐标架不解决体素网格相位和离散化阈值边界。",
        "- 重三角化/细分会改变三角面见证编号与采样落点，即使角色未变，见证覆盖率也可能下降；"
        "本轮只报告 ID-free S 与见证统计，不声称三角面级见证跨重三角化完全一致。",
        "- 未见模型误分类率与远端 CI 仍未独立核验；所有结论仅在上述 10 个模型与 6 类扰动上成立。",
        "- 正式检测器未接入；`zero_rule_l2.py`、`zero_rule_shadow.py` 无改动。",
        "",
        "## 四、复现",
        "",
        "```bash",
        "python3 scripts/zero_rule_representation_invariance_study.py --write",
        "python3 -m unittest tests.test_zero_rule_round14",
        "python3 run_tests.py --fast",
        "```",
        "",
        "报告由 `python3 scripts/zero_rule_representation_invariance_study.py --write` 生成。",
    ]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--export-root", action="append", default=[],
                    help="extra export root; otherwise auto-detected")
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    report = run(extra_roots=tuple(args.export_root))
    if args.write:
        out = ROOT / "docs/archive/zero-rule-line/zero-rule-representation-invariance-study"
        out.with_suffix(".json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        out.with_suffix(".md").write_text(render_md(report), encoding="utf-8")
    s = report["summary"]
    print(f"invariance models={s['models']} comparisons={s['comparisons_total']} "
          f"S_all={s['S_mean_all']} rot_old={s['rotation_old_estimator_S_mean']} "
          f"rot_canon={s['rotation_canonical_frame_S_mean']} "
          f"improved={s['rotation_canonical_improved_models']}/{s['models']}")


if __name__ == "__main__":
    main()