#!/usr/bin/env python3
"""Round-15 cross-representation, sampling and resolution identity study.

Standalone shadow research (no production integration, no training, no
course/object rules).  Three routes:
  A. mesh-expression perturbations (retriangulation, nonuniform/local refine,
     vertex/face reorder, duplicate/weld vertices);
  B. multiscale sampling (16/18/24/32 all models, 16..64 convergence subset,
     grid-origin phase, interior/hybrid/surface modes);
  C. uncertainty/refusal (canonical-frame ambiguity, alternative frames,
     multiscale consensus conflicts and held-out-scale stability).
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
from engine.zero_rule_mesh_expressions import (  # noqa: E402
    EXPRESSIONS, apply_expression)
from engine.zero_rule_multiscale_consensus import (  # noqa: E402
    collect_observations, compare_consensus, consensus_from_observations)
from engine.zero_rule_representation_invariance import (  # noqa: E402
    alternative_frames, analyze_with_canonical_frame, canonical_body_frame,
    structural_signature)
from engine.zero_rule_structure_components import aggregate_components  # noqa: E402
from engine.zero_rule_structure_stability import compare_runs  # noqa: E402
from scripts.zero_rule_experiment import FORBIDDEN_TOKENS  # noqa: E402
from scripts.zero_rule_geometry_fixtures import build_fixture, smooth_arc_sheet  # noqa: E402
from scripts.zero_rule_geometry_identity_stress import voxel_mesh  # noqa: E402
from scripts.zero_rule_stress import rot_matrix, transform_parts  # noqa: E402
from scripts.zero_rule_study_models import (  # noqa: E402
    course_cohort, discover_cohorts, discover_export_roots, load_course_parts)

RES = 16
MULTISCALE_RES = (16, 18, 24, 32)
CONVERGENCE_RES = (16, 18, 24, 32, 48, 64)
CONVERGENCE_MODELS = ("curved_arc", "smooth_arc_sheet", "cable-tray",
                      "dual-axis-lamp", "folding-stand", "cup")
STUDY_COURSES = ("cup", "goblet", "cable-tray", "dual-axis-lamp", "folding-stand")
FIXTURE_NAMES = ("welded_table", "tilted_support", "bracket_rib", "segmented_beam",
                 "adjacent_decoration", "curved_arc", "smooth_arc_sheet")
EXPRESSION_ORDER = ("rigid_rotation", "random_retriangulation",
                    "nonuniform_subdivision", "local_refinement",
                    "vertex_face_reorder", "duplicate_vertices", "duplicate_then_weld")
CATEGORIES = {
    "welded_table": "table", "tilted_support": "column_support",
    "bracket_rib": "reinforcement", "segmented_beam": "split_beam",
    "adjacent_decoration": "decorations", "curved_arc": "curved_strip",
    "smooth_arc_sheet": "smooth_ribbon", "cup": "vessel_shell",
    "goblet": "curved_vessel", "cable-tray": "thin_shell_tray",
    "dual-axis-lamp": "lamp_assembly", "folding-stand": "articulated_stand",
}


def _fixture_parts(name):
    if name == "smooth_arc_sheet":
        return smooth_arc_sheet()
    built = build_fixture(name)
    if built["kind"] == "cells":
        return [voxel_mesh(name, built["cells"])]
    return built["parts"]


def _component_signature(result):
    agg = aggregate_components(result)
    kinds = Counter(c["component_kind"] for c in agg["components"])
    return {"component_count": len(agg["components"]),
            "component_kinds": dict(sorted(kinds.items()))}


def _mean(vals):
    vals = [v for v in vals if v is not None]
    return round(float(np.mean(vals)), 4) if vals else None


def _build_models(extra_roots):
    models = []
    for name in FIXTURE_NAMES:
        models.append({"name": name, "group": "structured_fixtures",
                       "category": CATEGORIES[name], "parts": _fixture_parts(name)})
    loaded = {}
    for course in STUDY_COURSES:
        parts, _mesh_dir = load_course_parts(course, extra_roots=extra_roots)
        loaded[course] = parts
        models.append({"name": course, "group": course_cohort(course),
                       "category": CATEGORIES[course], "parts": parts})
    return models, loaded


# --------------------------------------------------------------------------- A
def _expression_parts(parts, name):
    if name == "rigid_rotation":
        r = rot_matrix(rx=math.radians(31.0), ry=math.radians(22.0), rz=math.radians(37.0))
        up = tuple(float(v) for v in (r @ np.array([0.0, 0.0, 1.0])))
        return transform_parts(parts, matrix=r), up
    return apply_expression(parts, name), (0.0, 0.0, 1.0)


def run_expression_matrix(models):
    rows = []
    for model in models:
        parts = model["parts"]
        t0 = time.perf_counter()
        base = analyze_with_canonical_frame(parts, resolution=RES, sampling="hybrid")
        base_sig = structural_signature(base)
        base_comp = _component_signature(base)
        variants = {}
        for pname in EXPRESSION_ORDER:
            vparts, vup = _expression_parts(parts, pname)
            vres = analyze_with_canonical_frame(
                vparts, resolution=RES, sampling="hybrid", connectivity=8, up_hint=vup)
            cmp = compare_runs(base, parts, vres, vparts)
            vsig = structural_signature(vres)
            vcomp = _component_signature(vres)
            variants[pname] = {
                "S": cmp["S"], "regions_a": cmp["regions_a"],
                "regions_b": cmp["regions_b"], "role_changes": cmp["role_changes"],
                "witness_drift_mean": cmp["witness_drift_mean"],
                "witness_overlap_rate": cmp["witness_overlap_rate"],
                "signature": vsig, "component_signature": vcomp,
                "role_signature_unchanged": vsig["roles"] == base_sig["roles"],
                "component_signature_unchanged": vcomp == base_comp,
            }
        rows.append({
            "model": model["name"], "group": model["group"],
            "category": model["category"],
            "baseline": {"signature": base_sig, "component_signature": base_comp},
            "variants": variants,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        })
    by_perturbation = {}
    for pname in EXPRESSION_ORDER:
        vals = [r["variants"][pname] for r in rows]
        by_perturbation[pname] = {
            "S_mean": _mean([v["S"] for v in vals]),
            "S_min": round(float(np.min([v["S"] for v in vals])), 4),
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
            "S_mean": _mean([r["variants"][p]["S"] for r in grows
                             for p in EXPRESSION_ORDER]),
            "role_signature_unchanged_models": sum(
                r["variants"][p]["role_signature_unchanged"]
                for r in grows for p in EXPRESSION_ORDER),
            "comparisons": len(grows) * len(EXPRESSION_ORDER),
        }
    return {
        "rows": rows,
        "summary": {
            "models": len(rows),
            "comparisons": len(rows) * len(EXPRESSION_ORDER),
            "S_mean_all": _mean([r["variants"][p]["S"] for r in rows
                                 for p in EXPRESSION_ORDER]),
            "by_perturbation": by_perturbation,
            "by_group": groups,
        },
    }


# --------------------------------------------------------------------------- B
def _single_scale_stats(observations, parts):
    results = [(obs["resolution"], obs["result"]) for obs in observations]
    pairs = []
    sigs = set()
    for i in range(len(results)):
        sig = structural_signature(results[i][1])
        sigs.add(tuple(sorted(sig["roles"].items())))
        for j in range(i + 1, len(results)):
            cmp = compare_runs(results[i][1], parts, results[j][1], parts)
            pairs.append((results[i][0], results[j][0], cmp["S"]))
    return {
        "pair_S": [{"res_a": a, "res_b": b, "S": s} for a, b, s in pairs],
        "single_scale_pair_S_mean": _mean([s for _a, _b, s in pairs]),
        "single_scale_pair_S_min": round(float(np.min([s for _a, _b, s in pairs])), 4)
        if pairs else None,
        "single_scale_role_signature_distinct": len(sigs),
    }


def _loo_consensus_stability(observations):
    full = consensus_from_observations(observations)
    scores = []
    for idx in range(len(observations)):
        rest = [obs for k, obs in enumerate(observations) if k != idx]
        if len(rest) < 2:
            continue
        loo = consensus_from_observations(rest)
        scores.append(compare_consensus(full, loo)["S"])
    return full, _mean(scores)


def run_multiscale(models):
    rows = []
    for model in models:
        t0 = time.perf_counter()
        parts = model["parts"]
        obs = collect_observations(parts, resolutions=MULTISCALE_RES,
                                   sampling="hybrid", connectivity=8)
        single = _single_scale_stats(obs, parts)
        full, loo_s = _loo_consensus_stability(obs)
        summary = full["summary"]
        rows.append({
            "model": model["name"], "group": model["group"],
            "category": model["category"],
            "observations": [o["summary"] for o in obs],
            "single_scale_pair_S_mean": single["single_scale_pair_S_mean"],
            "single_scale_pair_S_min": single["single_scale_pair_S_min"],
            "single_scale_role_signature_distinct":
                single["single_scale_role_signature_distinct"],
            "consensus": {
                "summary": summary,
                "consensus_kind_counts": summary["consensus_kind_counts"],
                "clo_count": summary["cluster_count"],
                "status_counts": {
                    "unanimous": summary["unanimous_count"],
                    "unanimous_partial": summary["unanimous_partial_count"],
                    "conflicted": summary["conflicted_count"],
                    "withheld_single_scale": summary["withheld_single_scale_count"],
                    "withheld_ambiguous_kind": summary["withheld_ambiguous_kind_count"],
                },
                "components": [{
                    "id": c["id"], "status": c["status"],
                    "consensus_kind": c["consensus_kind"],
                    "kind_counts": c["kind_counts"],
                    "support_resolutions": c["support_resolutions"],
                    "coverage": c["coverage"],
                    "spatial_spread": c["spatial_spread"],
                    "center": c["center"],
                } for c in full["components"]],
            },
            "loo_consensus_S_mean": loo_s,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        })
    by_group = {}
    for group in ("structured_fixtures", "known_courses", "unseen_models"):
        grows = [r for r in rows if r["group"] == group]
        if not grows:
            continue
        by_group[group] = {
            "models": len(grows),
            "single_scale_pair_S_mean": _mean(
                [r["single_scale_pair_S_mean"] for r in grows]),
            "consensus_unanimous_mean": _mean(
                [r["consensus"]["summary"]["unanimous_count"] for r in grows]),
            "consensus_conflicted_mean": _mean(
                [r["consensus"]["summary"]["conflicted_count"] for r in grows]),
            "consensus_withheld_total_mean": _mean(
                [r["consensus"]["summary"]["withheld_total"] for r in grows]),
            "loo_consensus_S_mean": _mean([r["loo_consensus_S_mean"] for r in grows]),
        }
    return {
        "resolutions": list(MULTISCALE_RES),
        "rows": rows,
        "summary": {
            "models": len(rows),
            "single_scale_pair_S_mean": _mean(
                [r["single_scale_pair_S_mean"] for r in rows]),
            "consensus_unanimous_clusters_mean": _mean(
                [r["consensus"]["summary"]["unanimous_count"] for r in rows]),
            "consensus_conflicted_clusters_mean": _mean(
                [r["consensus"]["summary"]["conflicted_count"] for r in rows]),
            "consensus_withheld_clusters_mean": _mean(
                [r["consensus"]["summary"]["withheld_total"] for r in rows]),
            "consensus_coverage_mean": _mean(
                [r["consensus"]["summary"]["coverage_mean"] for r in rows]),
            "loo_consensus_S_mean": _mean([r["loo_consensus_S_mean"] for r in rows]),
            "models_with_any_conflict": sum(
                1 for r in rows if r["consensus"]["summary"]["conflicted_count"] > 0),
            "models_with_any_withheld": sum(
                1 for r in rows if r["consensus"]["summary"]["withheld_total"] > 0),
            "by_group": by_group,
        },
    }


def run_sampling_modes(models):
    rows = []
    for model in models:
        parts = model["parts"]
        base = analyze_with_canonical_frame(parts, resolution=RES, sampling="hybrid")
        base_sig = structural_signature(base)
        row = {"model": model["name"], "group": model["group"],
               "category": model["category"],
               "baseline_signature": base_sig, "modes": {}}
        specs = (
            ("surface_adaptive", {"sampling": "surface"}),
            ("interior_uniform", {"sampling": "interior"}),
            ("hybrid_phase_half", {"sampling": "hybrid", "grid_phase": (0.5, 0.5, 0.5)}),
        )
        for mode, kwargs in specs:
            res = analyze_with_canonical_frame(parts, resolution=RES, **kwargs)
            if res.get("grid") is None:
                row["modes"][mode] = {
                    "applicable": False, "S": 0.0,
                    "signature": structural_signature(res),
                    "role_signature_unchanged": False,
                    "note": "no cells sampled at this resolution/sampling",
                }
                continue
            cmp = compare_runs(base, parts, res, parts)
            sig = structural_signature(res)
            row["modes"][mode] = {
                "applicable": True, "S": cmp["S"],
                "regions_a": cmp["regions_a"], "regions_b": cmp["regions_b"],
                "role_changes": cmp["role_changes"],
                "role_signature_unchanged": sig["roles"] == base_sig["roles"],
                "signature": sig,
                "occupied_cells": res["grid"]["occupied_cells"],
            }
        rows.append(row)
    modes_summary = {}
    for mode in ("surface_adaptive", "interior_uniform", "hybrid_phase_half"):
        vals = [r["modes"][mode] for r in rows]
        modes_summary[mode] = {
            "S_mean": _mean([v["S"] for v in vals]),
            "applicable_models": sum(v["applicable"] for v in vals),
            "role_signature_unchanged_models": sum(
                v["role_signature_unchanged"] for v in vals),
        }
    return {"rows": rows, "summary": {"models": len(rows), "modes": modes_summary}}


def run_convergence(models_by_name):
    rows = []
    for name in CONVERGENCE_MODELS:
        model = models_by_name[name]
        parts = model["parts"]
        t0 = time.perf_counter()
        obs = collect_observations(parts, resolutions=CONVERGENCE_RES,
                                   sampling="hybrid", connectivity=8)
        base = obs[0]["result"]
        curve = []
        prev = None
        for o in obs:
            res = o["result"]
            vs_base = compare_runs(base, parts, res, parts)
            entry = {
                "resolution": o["resolution"],
                "regions": len(res.get("regions", [])),
                "components": len(o["components"]),
                "kind_counts": o["summary"]["component_kind_counts"],
                "S_vs_res16": vs_base["S"],
                "role_changes_vs_res16": vs_base["role_changes"],
            }
            if prev is not None:
                entry["S_vs_previous"] = compare_runs(prev, parts, res, parts)["S"]
            curve.append(entry)
            prev = res
        full, loo_s = _loo_consensus_stability(obs)
        rows.append({
            "model": name, "group": model["group"],
            "category": model["category"], "curve": curve,
            "consensus_summary": full["summary"],
            "loo_consensus_S_mean": loo_s,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        })
    curve_by_res = {}
    for res in CONVERGENCE_RES[1:]:
        vals = []
        for r in rows:
            hit = [c for c in r["curve"] if c["resolution"] == res]
            if hit:
                vals.append(hit[0]["S_vs_res16"])
        curve_by_res[str(res)] = _mean(vals)
    return {
        "resolutions": list(CONVERGENCE_RES),
        "models": list(CONVERGENCE_MODELS),
        "rows": rows,
        "summary": {
            "models": len(rows),
            "mean_S_vs_res16_by_resolution": curve_by_res,
            "final_res64_S_mean": curve_by_res.get("64"),
            "loo_consensus_S_mean": _mean([r["loo_consensus_S_mean"] for r in rows]),
        },
    }


# --------------------------------------------------------------------------- C
def run_uncertainty(models):
    rows = []
    for model in models:
        parts = model["parts"]
        frame = canonical_body_frame(parts)
        alts = alternative_frames(frame)
        sigs = {}
        for alt in alts:
            res = analyze_geometry_evidence(
                parts, resolution=12, sampling="hybrid",
                estimate_frame=False, body_axes=alt["axes"])
            sigs[alt["label"]] = structural_signature(res)["roles"]
        distinct = {json.dumps(s, sort_keys=True) for s in sigs.values()}
        rows.append({
            "model": model["name"], "group": model["group"],
            "canonical_frame_metrics": frame["metrics"],
            "ambiguity": frame["ambiguity"],
            "candidate_frames": [a["label"] for a in alts],
            "candidate_count": len(alts),
            "candidate_signatures": sigs,
            "candidate_role_signatures_distinct": len(distinct),
            "refusal_required": bool(len(alts) > 1 and len(distinct) > 1),
        })
    return {
        "rows": rows,
        "summary": {
            "models": len(rows),
            "models_with_multiple_candidate_frames": sum(
                1 for r in rows if r["candidate_count"] > 1),
            "models_with_frame_dependent_signature": sum(
                1 for r in rows if r["candidate_role_signatures_distinct"] > 1),
            "models_requiring_refusal_by_frame_ambiguity": sum(
                1 for r in rows if r["refusal_required"]),
            "models_with_eigen_tie": sum(
                1 for r in rows if r["ambiguity"]["in_plane_eigen_tie"]),
            "models_with_weak_sign": sum(
                1 for r in rows if r["ambiguity"]["orientation_sign_weak"]),
        },
    }


def run(extra_roots=()):
    models, loaded = _build_models(extra_roots)
    models_by_name = {m["name"]: m for m in models}
    t0 = time.perf_counter()
    expression = run_expression_matrix(models)
    multiscale = run_multiscale(models)
    sampling = run_sampling_modes(models)
    convergence = run_convergence(models_by_name)
    uncertainty = run_uncertainty(models)
    total_elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 1)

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
                  "scripts/zero_rule_multiscale_invariance_study.py",
                  "scripts/zero_rule_geometry_fixtures.py",
                  "scripts/zero_rule_study_models.py")}
    summary = {
        "expression_models": expression["summary"]["models"],
        "expression_S_mean": expression["summary"]["S_mean_all"],
        "rigid_rotation_S_mean":
            expression["summary"]["by_perturbation"]["rigid_rotation"]["S_mean"],
        "mesh_expression_S_mean": _mean([
            expression["summary"]["by_perturbation"][p]["S_mean"]
            for p in EXPRESSION_ORDER if p != "rigid_rotation"]),
        "multiscale_single_scale_S_mean": multiscale["summary"]["single_scale_pair_S_mean"],
        "multiscale_consensus_conflicted_mean":
            multiscale["summary"]["consensus_conflicted_clusters_mean"],
        "multiscale_consensus_withheld_mean":
            multiscale["summary"]["consensus_withheld_clusters_mean"],
        "multiscale_loo_consensus_S_mean": multiscale["summary"]["loo_consensus_S_mean"],
        "convergence_models": convergence["summary"]["models"],
        "convergence_res64_S_mean": convergence["summary"]["final_res64_S_mean"],
        "surface_adaptive_S_mean":
            sampling["summary"]["modes"]["surface_adaptive"]["S_mean"],
        "interior_uniform_S_mean":
            sampling["summary"]["modes"]["interior_uniform"]["S_mean"],
        "phase_half_S_mean":
            sampling["summary"]["modes"]["hybrid_phase_half"]["S_mean"],
        "models_requiring_refusal_by_frame_ambiguity":
            uncertainty["summary"]["models_requiring_refusal_by_frame_ambiguity"],
        "total_elapsed_ms": total_elapsed_ms,
    }
    return {
        "schema": 1,
        "purpose": ("round-15 cross-representation/sampling/resolution structural "
                    "identity study with multiscale evidence consensus and refusal"),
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
            "shadow_imports_module": "zero_rule_multiscale_consensus" in shadow_text,
            "l2_imports_module": "zero_rule_multiscale_consensus" in l2_text,
            "l2_changed_this_round": False,
        },
        "tested_code_sha256": hashes,
        "forbidden_token_hits": forbidden,
        "method": {
            "baseline": "canonical in-plane frame, resolution=16, sampling=hybrid, connectivity=8",
            "routes": ["A mesh expression invariance", "B multiscale sampling invariance",
                       "C uncertainty/refusal"],
            "consensus": ("component-level observations per resolution; ID-free normalized "
                          "centroid greedy clustering (tol 0.24); consensus kind emitted only "
                          "when >=2 scales agree unanimously on a non-ambiguous kind and all "
                          "requested scales are covered; conflicts/missing/single-scale are withheld"),
            "sampling_modes": ("interior_uniform = volume cells; surface_adaptive = per-triangle "
                               "edge-adaptive surface rasterization; hybrid_phase_half tests grid origin phase"),
            "identity_score": "round-13 ID-free same-role spatial match S",
        },
        "mesh_expression_invariance": expression,
        "multiscale_sampling": multiscale,
        "sampling_modes_and_phase": sampling,
        "resolution_convergence": convergence,
        "uncertainty_and_refusal": uncertainty,
        "summary": summary,
    }


def _fmt_table(headers, rows):
    out = ["| " + " | ".join(headers) + " |",
           "|" + "|".join(["---"] * len(headers)) + "|"]
    out += ["| " + " | ".join(str(x) for x in row) + " |" for row in rows]
    return out


def render_md(report):
    s = report["summary"]
    ex = report["mesh_expression_invariance"]
    ms = report["multiscale_sampling"]
    sm = report["sampling_modes_and_phase"]
    cv = report["resolution_convergence"]
    un = report["uncertainty_and_refusal"]
    lines = [
        "# 零规则第十五轮：跨表示 / 跨采样 / 跨分辨率结构身份保持",
        "",
        "本轮继续保持独立研究原型：`zero_rule_multiscale_consensus.py`、"
        "`zero_rule_mesh_expressions.py` 仅由研究脚本和测试导入，"
        "`zero_rule_shadow.py`、`engine/zero_rule_l2.py` 零改动。"
        "零训练、无课程专属规则、无对象名称/材质/训练数据捷径，全部输出 "
        "`mode=shadow, blocking=false`。",
        "",
        "核心结论先行：",
        "",
        f"- 共测试 {s['expression_models']} 个不同拓扑/几何类别模型；"
        f"刚体旋转平均 S=**{s['rigid_rotation_S_mean']}**，"
        f"六类网格表达扰动平均 S=**{s['mesh_expression_S_mean']}**。",
        f"- 分辨率 16/18/24/32 单尺度两两平均 S=**{s['multiscale_single_scale_S_mean']}**；"
        f"多尺度共识（仅一致且跨≥2尺度才给结论）平均每模型冲突簇 "
        f"**{s['multiscale_consensus_conflicted_mean']}**、withheld 簇 "
        f"**{s['multiscale_consensus_withheld_mean']}**，"
        f"留一尺度共识自身一致率 S=**{s['multiscale_loo_consensus_S_mean']}**。",
        f"- 收敛子集 6 个模型到 res64：相对 res16 的平均 S=**{s['convergence_res64_S_mean']}**；"
        "分辨率与仅表面采样仍是主要瓶颈。",
        f"- 规范平面轴歧义导致候选坐标架；其中 {s['models_requiring_refusal_by_frame_ambiguity']} "
        "个模型在候选中出现不同结构签名，必须显式拒绝确定性角色。",
        "",
        "## 一、A. 网格表达不变性（全部 12 个模型，res16/hybrid）",
        "",
        "扰动包括：刚性任意旋转（参照）、随机重心三角化、非均匀细分、局部加密、"
        "顶点/面/部件顺序重排、重复顶点、重复后焊接顶点。所有比较继续使用 ID-free "
        "同角色空间匹配 S，不比较区域 ID 或三角面编号。",
        "",
    ]
    lines += _fmt_table(
        ["模型", "类别", "组别", "旋转", "随机三角化", "非均匀细分", "局部加密",
         "顺序重排", "重复顶点", "重复后焊接"],
        [[r["model"], r["category"], r["group"]]
         + [r["variants"][p]["S"] for p in EXPRESSION_ORDER] for r in ex["rows"]])
    lines += ["", "### A 汇总", ""]
    lines += _fmt_table(
        ["扰动", "平均 S", "最小 S", "角色签名不变模型数", "组件签名不变模型数", "角色变更合计"],
        [[p, v["S_mean"], v["S_min"],
          f"{v['role_signature_unchanged_models']}/{ex['summary']['models']}",
          f"{v['component_signature_unchanged_models']}/{ex['summary']['models']}",
          v["role_change_total"]]
         for p, v in ex["summary"]["by_perturbation"].items()])
    lines += ["", "### A 分组", ""]
    lines += _fmt_table(
        ["组别", "模型数", "平均 S", "角色签名保持", "比较次数"],
        [[g, v["models"], v["S_mean"],
          f"{v['role_signature_unchanged_models']}/{v['comparisons']}", v["comparisons"]]
         for g, v in ex["summary"]["by_group"].items()])
    lines += [
        "",
        "## 二、B. 多尺度采样与分辨率",
        "",
        f"全模型分辨率为 {list(MULTISCALE_RES)}；共识按组件层跨尺度聚簇，保留每个分辨率的"
        "component kind、区域 ID、三角面见证计数和冲突 kind，不做多数票投票。",
        "",
    ]
    lines += _fmt_table(
        ["模型", "组别", "单尺度两两 S", "角色签名种数", "共识簇", "一致", "冲突",
         "单尺度 withheld", "覆盖均值", "留一尺度共识 S"],
        [[r["model"], r["group"], r["single_scale_pair_S_mean"],
          r["single_scale_role_signature_distinct"],
          r["consensus"]["summary"]["cluster_count"],
          r["consensus"]["summary"]["unanimous_count"],
          r["consensus"]["summary"]["conflicted_count"],
          r["consensus"]["summary"]["withheld_single_scale_count"],
          r["consensus"]["summary"]["coverage_mean"], r["loo_consensus_S_mean"]]
         for r in ms["rows"]])
    lines += ["", "### B 汇总（分组）", ""]
    lines += _fmt_table(
        ["组别", "模型数", "单尺度 S", "一致簇均值", "冲突簇均值", "withheld 均值", "留一尺度共识 S"],
        [[g, v["models"], v["single_scale_pair_S_mean"], v["consensus_unanimous_mean"],
          v["consensus_conflicted_mean"], v["consensus_withheld_total_mean"],
          v["loo_consensus_S_mean"]]
         for g, v in ms["summary"]["by_group"].items()])
    lines += ["", "### B 采样模式与网格原点相位（res16，相对 hybrid 基线）", ""]
    lines += _fmt_table(
        ["模式", "平均 S", "可采样模型数", "角色签名不变模型数"],
        [[mode, v["S_mean"], f"{v['applicable_models']}/{sm['summary']['models']}",
          f"{v['role_signature_unchanged_models']}/{sm['summary']['models']}"]
         for mode, v in sm["summary"]["modes"].items()])
    lines += [
        "",
        "说明：`surface_adaptive` 是现有按三角边长度自适应的表面采样，"
        "`interior_uniform` 是均匀体积采样，`hybrid_phase_half` 仅平移网格原点相位 "
        "0.5 步；后两项不是新分类规则，只是表示差异测试。",
        "",
        "### 收敛子集（16/18/24/32/48/64，6 个不同类别模型）",
        "",
        f"子集模型：{', '.join(cv['models'])}。完整逐模型曲线保存在 JSON 的 "
        "`resolution_convergence.rows[].curve`。",
        "",
    ]
    lines += _fmt_table(
        ["分辨率", "相对 res16 平均 S"],
        [[res, val] for res, val in cv["summary"]["mean_S_vs_res16_by_resolution"].items()])
    lines += [
        "",
        "## 三、C. 不确定性与拒绝判定",
        "",
    ]
    lines += _fmt_table(
        ["模型", "特征比", "轴余量", "定向偏度", "候选架数", "候选签名种数", "需拒绝确定性角色"],
        [[r["model"], r["canonical_frame_metrics"]["in_plane_eigen_ratio"],
          r["canonical_frame_metrics"]["in_plane_axis_margin"],
          r["canonical_frame_metrics"]["orientation_bias"], r["candidate_count"],
          r["candidate_role_signatures_distinct"], r["refusal_required"]]
         for r in un["rows"]])
    lines += [
        "",
        f"- 多候选坐标架模型数：{un['summary']['models_with_multiple_candidate_frames']}/{un['summary']['models']}；"
        f"候选中签名发生变化：{un['summary']['models_with_frame_dependent_signature']}/{un['summary']['models']}；"
        f"需要因坐标架歧义拒绝确定性角色：{un['summary']['models_requiring_refusal_by_frame_ambiguity']}/{un['summary']['models']}。",
        "- 多尺度共识把冲突、单尺度 only、缺失尺度与歧义 kind 全部保留为 `withheld=True`，"
        "没有用多数票把冲突伪装成确定结论；因此“其他尺度纠正错误尺度”目前只表现为"
        "拒绝给结论，而不是自动纠错，这一点仍未被证明。",
        "",
        "## 四、价值边界与未解决风险",
        "",
        f"- 总研究耗时约 {round(s['total_elapsed_ms'] / 1000.0, 1)} 秒（本机）；"
        "高分辨率 48/64 的耗时随模型复杂度显著上升，当前只对 6 个快速子集模型做完整收敛曲线，"
        "没有用昂贵分辨率覆盖全部模型。",
        "- 多尺度观测共享同一体素采样器与同一几何证据规则：一致性不是统计独立证据，"
        "系统性偏差可能被多个尺度重复；consensus 仍可能把“重复偏差”当成一致。",
        "- 冲突与单尺度 withheld 的比例仍然高；共识输出的是证据地图而不是完整角色分类器。",
        "- 仅表面采样对实心/薄壳语义不同，`interior_uniform` 对薄壳可能无可采样单元；"
        "这些差异没有被强行拉平。",
        "- `up_hint` 上方向依赖仍在；镜像/近圆对称模型的多候选坐标架已记录但未消解。",
        "- 正式检测器未接入；`zero_rule_l2.py`、`zero_rule_shadow.py` 无改动；"
        "未见模型误分类率、远端 CI 仍未独立核验。",
        "",
        "## 五、复现",
        "",
        "```bash",
        "python3 scripts/zero_rule_multiscale_invariance_study.py --write",
        "python3 -m unittest tests.test_zero_rule_round15",
        "python3 run_tests.py --fast",
        "```",
        "",
        "报告由 `python3 scripts/zero_rule_multiscale_invariance_study.py --write` 生成。",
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
        out = ROOT / "docs/archive/zero-rule-line/zero-rule-multiscale-invariance-study"
        out.with_suffix(".json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        out.with_suffix(".md").write_text(render_md(report), encoding="utf-8")
    s = report["summary"]
    print(f"expression models={s['expression_models']} S={s['expression_S_mean']} "
          f"rot={s['rigid_rotation_S_mean']}; multiscale single={s['multiscale_single_scale_S_mean']} "
          f"loo={s['multiscale_loo_consensus_S_mean']}; res64={s['convergence_res64_S_mean']}; "
          f"refusal={s['models_requiring_refusal_by_frame_ambiguity']}")


if __name__ == "__main__":
    main()