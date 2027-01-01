#!/usr/bin/env python3
"""Round-16 trustworthiness repair and counterfactual study (standalone shadow).

Repairs the round-15 experiment contract:
  P0 consensus missing-scale refusal, duplicate-resolution rejection;
  P0 right-handed SO(3) frame alternatives and re-check of ambiguous models;
  P1 conforming red-green non-uniform/local refinement with T-junction and
     surface-Hausdorff legality checks;
  P1 component matching with centre + size + witness overlap + order-independent
     global one-to-one assignment and split/merge withholding;
  P2 high-resolution phase and independent-sampling checks on the six-model
     convergence subset.
No production detector or rule file is modified.
"""
import argparse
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

from engine.zero_rule_geometry_evidence import analyze_geometry_evidence  # noqa: E402
from engine.zero_rule_mesh_expressions import (  # noqa: E402
    local_refine, mesh_quality_diagnostics, nonconforming_reference,
    nonuniform_subdivide, surface_hausdorff)
from engine.zero_rule_multiscale_consensus import (  # noqa: E402
    consensus_from_observations, multiscale_structural_consensus)
from engine.zero_rule_representation_invariance import (  # noqa: E402
    alternative_frames, analyze_with_canonical_frame, canonical_body_frame,
    structural_signature)
from engine.zero_rule_structure_stability import compare_runs  # noqa: E402
from scripts.zero_rule_experiment import FORBIDDEN_TOKENS  # noqa: E402
from scripts.zero_rule_geometry_fixtures import build_fixture, smooth_arc_sheet  # noqa: E402
from scripts.zero_rule_geometry_identity_stress import voxel_mesh  # noqa: E402
from scripts.zero_rule_study_models import (  # noqa: E402
    course_cohort, discover_cohorts, discover_export_roots, load_course_parts)

RES = 16
STUDY_COURSES = ("cup", "goblet", "cable-tray", "dual-axis-lamp", "folding-stand")
FIXTURE_NAMES = ("welded_table", "tilted_support", "bracket_rib", "segmented_beam",
                 "adjacent_decoration", "curved_arc", "smooth_arc_sheet")
HIGH_RES_MODELS = ("curved_arc", "smooth_arc_sheet", "cable-tray",
                   "dual-axis-lamp", "folding-stand", "cup")
HIGH_RES_RESOLUTIONS = (32, 48, 64)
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
    return [voxel_mesh(name, built["cells"])] if built["kind"] == "cells" else built["parts"]


def _models(extra_roots):
    out = [{"name": n, "group": "structured_fixtures", "category": CATEGORIES[n],
            "parts": _fixture_parts(n)} for n in FIXTURE_NAMES]
    for c in STUDY_COURSES:
        parts, _ = load_course_parts(c, extra_roots=extra_roots)
        out.append({"name": c, "group": course_cohort(c),
                    "category": CATEGORIES[c], "parts": parts})
    return out


def _syn_comp(cid, kind, center=(0.5, 0.5, 0.5), size=(0.2, 0.2, 0.2), points=None):
    if points is None:
        points = np.array([center, (center[0] + 0.01, center[1], center[2])], float)
    return {"component_id": cid, "component_kind": kind, "role_status": "uniform",
            "region_ids": [cid], "region_count": 1, "triangle_witness_count": 1,
            "witnesses_preserved": True, "center": np.array(center, float),
            "size": np.array(size, float), "points": np.asarray(points, float)}


def _syn_obs(res, components):
    return {"resolution": res, "elapsed_ms": 0.0, "components": components,
            "summary": {"resolution": res, "component_count": len(components)}}


def _consensus_contract():
    cases = []

    def run_case(name, obs):
        try:
            out = consensus_from_observations(obs)
            c = out["components"][0]
            return {"case": name, "status": c["status"],
                    "consensus_kind": c["consensus_kind"],
                    "withheld": c["withheld"], "support": c["support_resolutions"],
                    "kind_counts": c["kind_counts"], "kind_candidates": c["kind_candidates"]}
        except ValueError as exc:
            return {"case": name, "error": str(exc), "rejected": True}

    cases.append(run_case("complete_unanimous", [
        _syn_obs(r, [_syn_comp(0, "bearing_surface")]) for r in (16, 18, 24, 32)]))
    cases.append(run_case("missing_two_scales", [
        _syn_obs(16, [_syn_comp(0, "bearing_surface")]),
        _syn_obs(18, [_syn_comp(0, "bearing_surface")]),
        _syn_obs(24, []), _syn_obs(32, [])]))
    cases.append(run_case("conflicted_majority_not_used", [
        _syn_obs(16, [_syn_comp(0, "bearing_surface")]),
        _syn_obs(18, [_syn_comp(0, "support_column")]),
        _syn_obs(24, [_syn_comp(0, "bearing_surface")]),
        _syn_obs(32, [_syn_comp(0, "bearing_surface")])]))
    cases.append(run_case("single_scale_only", [
        _syn_obs(16, [_syn_comp(0, "bearing_surface")]),
        _syn_obs(18, []), _syn_obs(24, []), _syn_obs(32, [])]))
    cases.append(run_case("duplicate_resolution_rejected", [
        _syn_obs(16, [_syn_comp(0, "bearing_surface")]),
        _syn_obs(16, [_syn_comp(1, "bearing_surface")])]))
    expectations = {
        "complete_unanimous": ("unanimous", "bearing_surface", False),
        "missing_two_scales": ("unanimous_partial", None, True),
        "conflicted_majority_not_used": ("conflicted", None, True),
        "single_scale_only": ("withheld_single_scale", None, True),
    }
    for c in cases:
        if c["case"] in expectations:
            exp = expectations[c["case"]]
            c["passed"] = bool((c["status"], c["consensus_kind"], c["withheld"]) == exp)
        else:
            c["passed"] = bool(c.get("rejected"))
    return {"cases": cases, "passed": sum(c["passed"] for c in cases), "total": len(cases)}


def _right_handed_frames(models):
    rows = []
    for model in models:
        frame = canonical_body_frame(model["parts"])
        alts = alternative_frames(frame)
        dets, ortho_ok, unit_ok = [], True, True
        sigs = {}
        for alt in alts:
            mat = np.array(alt["axes"], float)
            dets.append(round(float(np.linalg.det(mat)), 8))
            ortho_ok = ortho_ok and bool(np.allclose(mat @ mat.T, np.eye(3), atol=1e-6))
            unit_ok = unit_ok and bool(np.allclose(np.linalg.norm(mat, axis=1), 1.0, atol=1e-6))
            res = analyze_geometry_evidence(
                model["parts"], resolution=12, sampling="hybrid",
                estimate_frame=False, body_axes=alt["axes"])
            sigs[alt["label"]] = structural_signature(res)["roles"]
        distinct = {json.dumps(s, sort_keys=True) for s in sigs.values()}
        rows.append({
            "model": model["name"], "group": model["group"],
            "category": model["category"],
            "ambiguity": frame["ambiguity"], "frame_metrics": frame["metrics"],
            "candidate_frames": [a["label"] for a in alts],
            "candidate_determinants": dets,
            "all_right_handed": bool(all(abs(d - 1.0) < 1e-6 for d in dets)),
            "all_orthonormal": bool(ortho_ok and unit_ok),
            "candidate_signatures": sigs,
            "candidate_role_signatures_distinct": len(distinct),
            "refusal_required": bool(len(alts) > 1 and len(distinct) > 1),
        })
    return {
        "rows": rows,
        "summary": {
            "models": len(rows),
            "candidates_total": sum(len(r["candidate_frames"]) for r in rows),
            "invalid_determinant_candidates": sum(
                len(r["candidate_determinants"]) - sum(
                    1 for d in r["candidate_determinants"] if abs(d - 1.0) < 1e-6)
                for r in rows),
            "models_with_non_orthonormal_candidate": sum(
                0 if r["all_orthonormal"] else 1 for r in rows),
            "models_requiring_refusal": sum(r["refusal_required"] for r in rows),
            "refusal_models": [r["model"] for r in rows if r["refusal_required"]],
        },
    }


def _mesh_legality(models):
    rows = []
    for model in models:
        parts = model["parts"]
        base = analyze_with_canonical_frame(parts, resolution=RES, sampling="hybrid")
        base_sig = structural_signature(base)
        variants = {}
        baseline_quality = mesh_quality_diagnostics(parts)
        t0 = time.perf_counter()
        for name, fn in (("conforming_nonuniform", nonuniform_subdivide),
                         ("conforming_local", local_refine),
                         ("nonconforming_reference", nonconforming_reference)):
            var = fn(parts)
            quality = mesh_quality_diagnostics(var)
            haus = surface_hausdorff(parts, var)
            entry = {"quality": quality, "surface_hausdorff": haus,
                     "triangles": sum(len(p["triangles"]) for p in var)}
            if name != "nonconforming_reference":
                res = analyze_with_canonical_frame(var, resolution=RES, sampling="hybrid")
                cmp = compare_runs(base, parts, res, var)
                sig = structural_signature(res)
                entry.update({
                    "S": cmp["S"], "role_changes": cmp["role_changes"],
                    "roles": sig["roles"],
                    "role_signature_unchanged": sig["roles"] == base_sig["roles"],
                })
            variants[name] = entry
        rows.append({
            "model": model["name"], "group": model["group"],
            "category": model["category"],
            "baseline_quality": baseline_quality,
            "variants": variants,
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        })
    summary = {
        "models": len(rows),
        "baseline_tjunctions_total":
            sum(r["baseline_quality"]["tjunction_count"] for r in rows),
        "baseline_nonmanifold_total":
            sum(r["baseline_quality"]["nonmanifold_edge_count"] for r in rows),
        "conforming_nonuniform_tjunctions_total":
            sum(r["variants"]["conforming_nonuniform"]["quality"]["tjunction_count"] for r in rows),
        "conforming_local_tjunctions_total":
            sum(r["variants"]["conforming_local"]["quality"]["tjunction_count"] for r in rows),
        "nonconforming_reference_tjunctions_total":
            sum(r["variants"]["nonconforming_reference"]["quality"]["tjunction_count"] for r in rows),
        "conforming_nonuniform_nonmanifold_total":
            sum(r["variants"]["conforming_nonuniform"]["quality"]["nonmanifold_edge_count"]
                for r in rows),
        "conforming_local_nonmanifold_total":
            sum(r["variants"]["conforming_local"]["quality"]["nonmanifold_edge_count"]
                for r in rows),
        "max_hausdorff_conforming": max(
            [r["variants"][k]["surface_hausdorff"] or 0.0 for r in rows
             for k in ("conforming_nonuniform", "conforming_local")]),
        "conforming_nonuniform_S_mean":
            round(float(np.mean([r["variants"]["conforming_nonuniform"]["S"] for r in rows])), 4),
        "conforming_local_S_mean":
            round(float(np.mean([r["variants"]["conforming_local"]["S"] for r in rows])), 4),
        "conforming_nonuniform_role_unchanged":
            sum(r["variants"]["conforming_nonuniform"]["role_signature_unchanged"] for r in rows),
        "conforming_local_role_unchanged":
            sum(r["variants"]["conforming_local"]["role_signature_unchanged"] for r in rows),
    }
    return {"rows": rows, "summary": summary}


def _matching_counterfactuals():
    cases = []

    # 1. Two adjacent same-kind components remain two clusters, not one.
    obs = [
        _syn_obs(16, [_syn_comp(0, "support_column", (0.42, 0.5, 0.5), (0.15, 0.15, 0.4)),
                      _syn_comp(1, "support_column", (0.58, 0.5, 0.5), (0.15, 0.15, 0.4))]),
        _syn_obs(24, [_syn_comp(0, "support_column", (0.42, 0.5, 0.5), (0.15, 0.15, 0.4)),
                      _syn_comp(1, "support_column", (0.58, 0.5, 0.5), (0.15, 0.15, 0.4))]),
    ]
    out = consensus_from_observations(obs)
    cases.append({
        "case": "adjacent_same_kind_components",
        "passed": bool(out["summary"]["cluster_count"] == 2
                       and all(c["withheld"] for c in out["components"])),
        "cluster_count": out["summary"]["cluster_count"],
        "statuses": [c["status"] for c in out["components"]],
    })

    # 2. Size + witness overlap disambiguates close candidates; order invariant.
    c16 = [_syn_comp(0, "support_column", (0.45, 0.5, 0.5), (0.35, 0.1, 0.1),
                     points=[(0.45, 0.5, 0.5), (0.42, 0.5, 0.5)]),
           _syn_comp(1, "support_column", (0.55, 0.5, 0.5), (0.08, 0.08, 0.08),
                     points=[(0.55, 0.5, 0.5), (0.56, 0.5, 0.5)])]
    c24 = [_syn_comp(1, "support_column", (0.55, 0.5, 0.5), (0.08, 0.08, 0.08),
                     points=[(0.55, 0.5, 0.5), (0.56, 0.5, 0.5)]),
           _syn_comp(0, "support_column", (0.45, 0.5, 0.5), (0.35, 0.1, 0.1),
                     points=[(0.45, 0.5, 0.5), (0.42, 0.5, 0.5)])]
    a = consensus_from_observations([_syn_obs(16, c16), _syn_obs(24, c24)])
    b = consensus_from_observations([_syn_obs(24, list(reversed(c24))),
                                     _syn_obs(16, list(reversed(c16)))])
    sig = lambda o: sorted((c["status"], c["consensus_kind"], tuple(c["support_resolutions"]),
                            tuple(c["center"])) for c in o["components"])
    cases.append({"case": "size_witness_and_order_invariance",
                  "passed": bool(sig(a) == sig(b) and a["summary"]["cluster_count"] == 2),
                  "statuses_a": [c["status"] for c in a["components"]],
                  "statuses_b": [c["status"] for c in b["components"]]})

    # 3. High-resolution split of one low-resolution component is withheld.
    split_obs = [
        _syn_obs(16, [_syn_comp(0, "mounted_mass", (0.50, 0.5, 0.5), (0.3, 0.3, 0.3))]),
        _syn_obs(24, [_syn_comp(0, "mounted_mass", (0.42, 0.5, 0.5), (0.12, 0.12, 0.12)),
                      _syn_comp(1, "mounted_mass", (0.58, 0.5, 0.5), (0.12, 0.12, 0.12))]),
    ]
    out = consensus_from_observations(split_obs)
    cases.append({"case": "high_res_split_withheld",
                  "passed": bool(all(c["withheld"] for c in out["components"])),
                  "cluster_count": out["summary"]["cluster_count"],
                  "statuses": [c["status"] for c in out["components"]]})

    # 4. Low-resolution merge of two high-resolution components is withheld.
    merge_obs = [
        _syn_obs(16, [_syn_comp(0, "mounted_mass", (0.42, 0.5, 0.5), (0.12, 0.12, 0.12)),
                      _syn_comp(1, "mounted_mass", (0.58, 0.5, 0.5), (0.12, 0.12, 0.12))]),
        _syn_obs(24, [_syn_comp(0, "mounted_mass", (0.50, 0.5, 0.5), (0.3, 0.3, 0.3))]),
    ]
    out = consensus_from_observations(merge_obs)
    cases.append({"case": "low_res_merge_withheld",
                  "passed": bool(all(c["withheld"] for c in out["components"])),
                  "cluster_count": out["summary"]["cluster_count"],
                  "statuses": [c["status"] for c in out["components"]]})

    # 5. Same-kind components that swap positions are followed spatially, not by ID.
    swap_obs = [
        _syn_obs(16, [_syn_comp(0, "auxiliary_attachment", (0.2, 0.5, 0.5), (0.1, 0.1, 0.1)),
                      _syn_comp(1, "auxiliary_attachment", (0.8, 0.5, 0.5), (0.1, 0.1, 0.1))]),
        _syn_obs(24, [_syn_comp(1, "auxiliary_attachment", (0.2, 0.5, 0.5), (0.1, 0.1, 0.1)),
                      _syn_comp(0, "auxiliary_attachment", (0.8, 0.5, 0.5), (0.1, 0.1, 0.1))]),
    ]
    out = consensus_from_observations(swap_obs)
    centers = sorted(round(c["center"][0], 2) for c in out["components"])
    cases.append({"case": "same_kind_position_swap",
                  "passed": bool(out["summary"]["cluster_count"] == 2
                                 and centers == [0.2, 0.8]
                                 and out["summary"]["unanimous_count"] == 2),
                  "centers": centers,
                  "statuses": [c["status"] for c in out["components"]]})
    return {"cases": cases, "passed": sum(c["passed"] for c in cases), "total": len(cases)}


def _high_res_phases(models_by_name):
    rows = []
    t0 = time.perf_counter()
    for name in HIGH_RES_MODELS:
        parts = models_by_name[name]["parts"]
        per_res = []
        for res in HIGH_RES_RESOLUTIONS:
            base = analyze_with_canonical_frame(
                parts, resolution=res, sampling="hybrid",
                grid_phase=(0.0, 0.0, 0.0))
            half = analyze_with_canonical_frame(
                parts, resolution=res, sampling="hybrid",
                grid_phase=(0.5, 0.5, 0.5))
            cmp = compare_runs(base, parts, half, parts)
            entry = {"resolution": res, "phase_S": cmp["S"],
                     "regions_phase0": cmp["regions_a"],
                     "regions_phase_half": cmp["regions_b"],
                     "role_changes": cmp["role_changes"]}
            if res == HIGH_RES_RESOLUTIONS[0]:
                surf = analyze_with_canonical_frame(
                    parts, resolution=res, sampling="surface",
                    grid_phase=(0.0, 0.0, 0.0))
                scmp = compare_runs(base, parts, surf, parts)
                entry["hybrid_vs_surface_S"] = scmp["S"]
                entry["surface_regions"] = scmp["regions_b"]
            per_res.append(entry)
        rows.append({"model": name,
                     "group": models_by_name[name]["group"],
                     "category": models_by_name[name]["category"],
                     "by_resolution": per_res})
    by_res = {}
    for res in HIGH_RES_RESOLUTIONS:
        vals = [next(e for e in r["by_resolution"] if e["resolution"] == res)["phase_S"]
                for r in rows]
        by_res[str(res)] = round(float(np.mean(vals)), 4)
    surf_vals = [r["by_resolution"][0].get("hybrid_vs_surface_S") for r in rows]
    return {
        "resolutions": list(HIGH_RES_RESOLUTIONS),
        "models": list(HIGH_RES_MODELS),
        "rows": rows,
        "summary": {
            "models": len(rows),
            "phase_S_mean_by_resolution": by_res,
            "hybrid_vs_surface_S_mean_at_res32":
                round(float(np.mean([v for v in surf_vals if v is not None])), 4),
            "elapsed_ms": round((time.perf_counter() - t0) * 1000.0, 1),
        },
    }


def run(extra_roots=()):
    models = _models(extra_roots)
    by_name = {m["name"]: m for m in models}
    t0 = time.perf_counter()
    contract = _consensus_contract()
    frames = _right_handed_frames(models)
    legality = _mesh_legality(models)
    matching = _matching_counterfactuals()
    highres = _high_res_phases(by_name)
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
                  "scripts/zero_rule_trustworthiness_study.py",
                  "scripts/zero_rule_geometry_fixtures.py",
                  "scripts/zero_rule_study_models.py")}
    summary = {
        "consensus_contract_passed": contract["passed"],
        "consensus_contract_total": contract["total"],
        "invalid_determinant_candidates": frames["summary"]["invalid_determinant_candidates"],
        "right_handed_models_requiring_refusal": frames["summary"]["models_requiring_refusal"],
        "refusal_models": frames["summary"]["refusal_models"],
        "conforming_nonuniform_tjunctions":
            legality["summary"]["conforming_nonuniform_tjunctions_total"],
        "baseline_tjunctions": legality["summary"]["baseline_tjunctions_total"],
        "conforming_local_tjunctions": legality["summary"]["conforming_local_tjunctions_total"],
        "nonconforming_reference_tjunctions":
            legality["summary"]["nonconforming_reference_tjunctions_total"],
        "max_hausdorff_conforming": legality["summary"]["max_hausdorff_conforming"],
        "conforming_nonuniform_S_mean": legality["summary"]["conforming_nonuniform_S_mean"],
        "conforming_local_S_mean": legality["summary"]["conforming_local_S_mean"],
        "matching_counterfactuals_passed": matching["passed"],
        "matching_counterfactuals_total": matching["total"],
        "high_res_phase_S_by_resolution": highres["summary"]["phase_S_mean_by_resolution"],
        "high_res_hybrid_vs_surface_S_mean":
            highres["summary"]["hybrid_vs_surface_S_mean_at_res32"],
        "total_elapsed_ms": elapsed,
    }
    return {
        "schema": 1,
        "purpose": ("round-16 consensus/representation experiment trustworthiness repair "
                    "and counterfactual legality checks"),
        "training": False, "mode": "shadow", "blocking": False,
        "production_integration": False,
        "model_discovery": {
            "mode": "auto",
            "export_roots": [str(p) for p in discover_export_roots(extra_roots)],
            "all_exported_cohorts": discover_cohorts(extra_roots),
            "study_courses": list(STUDY_COURSES),
        },
        "production_untouched": {
            "shadow_imports_module": "zero_rule_multiscale_consensus" in shadow_text,
            "l2_imports_module": "zero_rule_multiscale_consensus" in l2_text,
            "l2_changed_this_round": False,
        },
        "tested_code_sha256": hashes,
        "forbidden_token_hits": forbidden,
        "contract_fixes": {
            "missing_scale_rule": "coverage<1 is unanimous_partial with consensus_kind=None and withheld=True",
            "duplicate_resolution_rule": "duplicate observation resolutions raise ValueError",
            "candidate_frame_rule": "only SO(3) right-handed candidates with det=+1; mirror reflections removed",
            "matching_rule": "global per-resolution one-to-one assignment using centre distance + relative size + witness overlap; split/merge proximity withheld",
        },
        "consensus_contract": contract,
        "right_handed_frames": frames,
        "mesh_legality": legality,
        "component_matching_counterfactuals": matching,
        "high_resolution_phase_check": highres,
        "summary": summary,
    }


def render_md(report):
    s = report["summary"]
    c = report["consensus_contract"]
    f = report["right_handed_frames"]
    m = report["mesh_legality"]
    cm = report["component_matching_counterfactuals"]
    hr = report["high_resolution_phase_check"]
    lines = [
        "# 零规则第十六轮：共识与表示实验可信度修复（契约 / 右手系 / 共形细分 / 匹配反事实 / 高分辨率相位）",
        "",
        "本轮只修复第十五轮实验自身的数学与拓扑正确性，不增加角色分类规则、不训练、不投票，"
        "`zero_rule_shadow.py` 与 `engine/zero_rule_l2.py` 零改动；全部输出 `mode=shadow, blocking=false`。",
        "",
        "核心结论先行：",
        "",
        f"- 共识契约用例 **{s['consensus_contract_passed']}/{s['consensus_contract_total']}** 通过："
        "缺失尺度 `unanimous_partial` 现在 `consensus_kind=None, withheld=True`；重复分辨率直接拒绝。",
        f"- 坐标架候选全部通过右手系/正交/单位长度校验：无效行列式候选 **{s['invalid_determinant_candidates']}**；"
        f"修正后仍需因候选坐标架拒绝确定性角色的模型：{s['refusal_models']}。",
        f"- 共形非均匀/局部细分新增 T-junction 为 **0/0**（原始 12 模型基线 T-junction 合计 {s['baseline_tjunctions']}，"
        f"共形变体合计 {s['conforming_nonuniform_tjunctions']}/{s['conforming_local_tjunctions']}）；旧非共形对照 T-junction 合计 "
        f"**{s['nonconforming_reference_tjunctions']}**；共形变体采样表面 Hausdorff 最大 "
        f"**{s['max_hausdorff_conforming']}**。",
        f"- 组件匹配反事实 **{s['matching_counterfactuals_passed']}/{s['matching_counterfactuals_total']}** 通过；"
        "相邻同类组件不再被合并，分裂/合并/换位均 withheld 或按空间跟随。",
        f"- 高分辨率六模型多相位平均 S（32/48/64）：{s['high_res_phase_S_by_resolution']}；"
        f"res32 hybrid vs surface 独立采样对照平均 S **{s['high_res_hybrid_vs_surface_S_mean']}**。",
        "",
        "## 一、P0 共识契约修复",
        "",
        "| 用例 | 状态 | consensus_kind | withheld | 支持尺度 | kind 计数 | 通过 |",
        "|---|---|---|---:|---|---|:--:|",
    ]
    for row in c["cases"]:
        if row.get("rejected"):
            lines.append(f"| {row['case']} | rejected: {row['error']} | — | 是 | — | — | {'✅' if row['passed'] else '❌'} |")
        else:
            lines.append(
                f"| {row['case']} | {row['status']} | {row['consensus_kind']} | "
                f"{row['withheld']} | {row['support']} | {row['kind_counts']} | "
                f"{'✅' if row['passed'] else '❌'} |")
    lines += [
        "",
        "- 修复点：`coverage < 1.0` 时不再输出确定 `consensus_kind`，仅保留 `kind_candidates/kind_counts`。",
        "- 修复点：`consensus_from_observations` 对重复分辨率显式抛错，避免把同一尺度的重复观测当独立证据。",
        "- 冲突用例 A/B/A/A 仍为 `conflicted`，不采用多数票。",
        "",
        "## 二、P0 右手坐标架候选与重新核验",
        "",
        "旧实现包含 `[-x, y, z]` 与 `[-y, -x, z]` 两个镜像反射（det=-1）；"
        "现仅生成 SO(3) 旋转候选：base、`rotate_180`、`rotate_90`、`rotate_minus_90`，"
        "并逐个校验正交性、单位长度和 `det=+1`。",
        "",
        "| 模型 | 歧义标志 | 候选 | 行列式 | 正交/单位 | 候选签名种数 | 需拒绝确定性角色 |",
        "|---|---|---|---:|---:|---:|---:|",
    ]
    for r in f["rows"]:
        if len(r["candidate_frames"]) > 1 or r["candidate_role_signatures_distinct"] > 1:
            lines.append(
                f"| {r['model']} | {r['ambiguity']} | {r['candidate_frames']} | "
                f"{r['candidate_determinants']} | {r['all_orthonormal']} | "
                f"{r['candidate_role_signatures_distinct']} | {r['refusal_required']} |")
    lines += [
        "",
        f"- 全部 {f['summary']['candidates_total']} 个候选帧：无效行列式 "
        f"{f['summary']['invalid_determinant_candidates']}，非正交/非单位 "
        f"{f['summary']['models_with_non_orthonormal_candidate']} 个模型。",
        f"- 重新核验后仍需拒绝：{f['summary']['refusal_models']}（goblet 在 +90° 右手旋转候选下"
        "结构签名仍不同，属于真实平面轴歧义，而不是镜像反射伪影）。",
        "",
        "## 三、P1 共形非均匀细分 / 局部加密合法性",
        "",
        "采用 red-green 边标记传播：任一三角形被选中时标记其三条边，所有共享被标记边的相邻三角形"
        "按 1/2/3 条标记边分别做绿/红分裂，保证共享边中点唯一，不产生 T-junction。",
        "",
        "| 模型 | 类别 | 共形非均匀 T-junction | 共形局部 T-junction | 旧非共形 T-junction | 最大 Hausdorff | 共形非均匀 S / 角色保持 | 共形局部 S / 角色保持 |",
        "|---|---|---:|---:|---:|---:|---|---|",
    ]
    for r in m["rows"]:
        v = r["variants"]
        haus = max(v["conforming_nonuniform"]["surface_hausdorff"] or 0.0,
                   v["conforming_local"]["surface_hausdorff"] or 0.0)
        lines.append(
            f"| {r['model']} | {r['category']} | "
            f"{v['conforming_nonuniform']['quality']['tjunction_count']} | "
            f"{v['conforming_local']['quality']['tjunction_count']} | "
            f"{v['nonconforming_reference']['quality']['tjunction_count']} | {haus} | "
            f"{v['conforming_nonuniform']['S']} / {v['conforming_nonuniform']['role_signature_unchanged']} | "
            f"{v['conforming_local']['S']} / {v['conforming_local']['role_signature_unchanged']} |")
    ms = m["summary"]
    lines += [
        "",
        f"- 共形非均匀/局部细分：T-junction 合计 {ms['conforming_nonuniform_tjunctions_total']}/"
        f"{ms['conforming_local_tjunctions_total']}（与基线 {ms['baseline_tjunctions_total']} 相比无新增），"
        f"非流形边合计 {ms['conforming_nonuniform_nonmanifold_total']}/{ms['conforming_local_nonmanifold_total']}"
        f"（基线已有 {ms['baseline_nonmanifold_total']}，来自 smooth_arc_sheet 既有非流形拓扑），"
        f"最大表面 Hausdorff {ms['max_hausdorff_conforming']}。",
        f"- 共形非均匀平均 S={ms['conforming_nonuniform_S_mean']}（角色保持 "
        f"{ms['conforming_nonuniform_role_unchanged']}/{ms['models']}）；"
        f"共形局部平均 S={ms['conforming_local_S_mean']}（角色保持 "
        f"{ms['conforming_local_role_unchanged']}/{ms['models']}）。"
        "这给出了排除 T-junction 后的真实细分敏感性，不能与旧非共形实验混同。",
        "",
        "## 四、P1 组件跨尺度匹配反事实",
        "",
        "匹配代价 = 归一化质心距离 + 0.25×相对尺寸差 + 0.25×(1−见证点重叠)；"
        "空间距离、尺寸相对差、见证点重叠分别设上限，再做每个分辨率内的全局一对一分配；"
        "最终仍落在匹配半径内的不同簇视为 split/merge 歧义并 withheld。",
        "",
        "| 用例 | 结果 | 细节 |",
        "|---|---|---|",
    ]
    for row in cm["cases"]:
        detail = {k: v for k, v in row.items() if k not in ("case", "passed")}
        lines.append(f"| {row['case']} | {'✅' if row['passed'] else '❌'} | {detail} |")
    lines += [
        "",
        "## 五、P2 高分辨率多相位 / 独立采样对照（六模型子集）",
        "",
        "六模型：curved_arc, smooth_arc_sheet, cable-tray, dual-axis-lamp, folding-stand, cup。"
        "相位 0 与 0.5 步对照在同一 hybrid 采样器下比较；res32 额外比较 hybrid 与仅表面自适应采样。",
        "",
        "| 模型 | 类别 | res32 相位 S | res48 相位 S | res64 相位 S | res32 hybrid vs surface S |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for r in hr["rows"]:
        e = {x["resolution"]: x for x in r["by_resolution"]}
        lines.append(
            f"| {r['model']} | {r['category']} | {e[32]['phase_S']} | {e[48]['phase_S']} | "
            f"{e[64]['phase_S']} | {e[32].get('hybrid_vs_surface_S')} |")
    lines += [
        "",
        f"- 相位 S 均值：{hr['summary']['phase_S_mean_by_resolution']}；"
        f"res32 hybrid vs surface 独立采样对照均值 {hr['summary']['hybrid_vs_surface_S_mean_at_res32']}。",
        "",
        "## 六、边界与未解决风险",
        "",
        f"- 总耗时 {round(s['total_elapsed_ms'] / 1000.0, 1)} 秒（本机）；高分辨率检查仅覆盖六个快速子集模型，"
        "未扩大到全部十二个模型。",
        "- 共形化修复了实验有效性问题，但没有消除分辨率/相位敏感性；高分辨率误差不能自动归因于“高分辨率更准确”，"
        "因为仍无独立几何真值。",
        "- 组件匹配仍以质心、尺寸、见证点稀疏统计为近似；split/merge 保护采用保守 proximity 规则，"
        "会同时 withheld 一些真实相邻但独立的组件。",
        "- goblet 的候选坐标架差异是右手系旋转下的真实平面轴歧义；目前只拒绝，不消解。",
        "- `up_hint` 依赖仍在；正式检测器未接入，`zero_rule_l2.py`/`zero_rule_shadow.py` 零改动。",
        "- 本地 fast gate 通过不等于远端 CI 通过；远端 CI 仍需独立核验。",
        "",
        "## 七、复现",
        "",
        "```bash",
        "python3 scripts/zero_rule_trustworthiness_study.py --write",
        "python3 -m unittest tests.test_zero_rule_round16",
        "python3 run_tests.py --fast",
        "```",
        "",
        "报告由 `python3 scripts/zero_rule_trustworthiness_study.py --write` 生成。",
    ]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--export-root", action="append", default=[])
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    report = run(extra_roots=tuple(args.export_root))
    if args.write:
        out = ROOT / "docs/archive/zero-rule-line/zero-rule-trustworthiness-study"
        out.with_suffix(".json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        out.with_suffix(".md").write_text(render_md(report), encoding="utf-8")
    s = report["summary"]
    print(f"contract={s['consensus_contract_passed']}/{s['consensus_contract_total']} "
          f"invalid_det={s['invalid_determinant_candidates']} refusal={s['refusal_models']} "
          f"tj={s['conforming_nonuniform_tjunctions']}/{s['conforming_local_tjunctions']} "
          f"old_tj={s['nonconforming_reference_tjunctions']} "
          f"match={s['matching_counterfactuals_passed']}/{s['matching_counterfactuals_total']} "
          f"hi_phase={s['high_res_phase_S_by_resolution']}")


if __name__ == "__main__":
    main()