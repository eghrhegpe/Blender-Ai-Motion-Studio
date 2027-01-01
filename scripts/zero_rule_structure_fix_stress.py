#!/usr/bin/env python3
"""Seventh-round zero-rule structural invariance fixes and stress evidence.

Two generic correctness fixes over round-6 baseline bbe9ff7, with unchanged
detector thresholds, zero training, no course ids/names and shadow-only output:

  1. Exact contact graph: support adjacency and bearing clustering use exact
     surface distance instead of AABB-only overlap; nearest-bearing ties are
     resolved deterministically after exact evaluation.
  2. Composite bearing cluster selection: touching horizontal plates are
     grouped first and ranked by summed horizontal area, so split tiles beat
     a larger unrelated single plate.

    python3 scripts/zero_rule_structure_fix_stress.py --base-root /tmp/zero_round4 --write
"""
import argparse
import copy
import hashlib
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "scripts"))
from engine import geometry_math as gm  # noqa: E402
from engine import zero_rule_l1 as zl1  # noqa: E402
from engine import zero_rule_l2 as zl2  # noqa: E402
from zero_rule_experiment import DETECTOR_SOURCES, FORBIDDEN_TOKENS, export_course  # noqa: E402
from zero_rule_geometry_identity_stress import (  # noqa: E402
    VALID_STATES, _by_code, _changes, _split_bearing_tiles, role_signature,
    welded_assembly_experiment, fragment_experiment, posture_experiment)
from zero_rule_shadow import analyze_parts, load_output_parts  # noqa: E402
from zero_rule_stress import _box_part, rot_matrix, transform_parts  # noqa: E402
from zero_rule_topology_stress import structural_fixture  # noqa: E402
from zero_rule_blind_stress import ALL_COURSES  # noqa: E402
from toolchain import find_blender  # noqa: E402

REAL_CASES = ("chair", "desk", "nightstand", "lamp", "shelf")
ROTATIONS = (
    ("rx30", {"rx": 30}), ("rx45", {"rx": 45}), ("rx60", {"rx": 60}),
    ("ry30", {"ry": 30}), ("ry45", {"ry": 45}), ("ry60", {"ry": 60}),
    ("rz45", {"rz": 45}), ("rz90", {"rz": 90}), ("rz135", {"rz": 135}),
)
ROUND6_BASELINE = {
    "commit": "bbe9ff7",
    "co_rotated_preserved": 13, "co_rotated_total": 18,
    "fragments_passed": 13, "fragments_total": 14,
    "segmented_bearing_with_beam": "fail: selected larger single beam",
    "fixed_world_tilt_preserved": 0, "fixed_world_tilt_total": 12,
    "welded_structural_na": 4,
}


def _p95(values):
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(0.95 * (len(ordered) - 1)))]


def _diamond_part(cx, cy, z0, z1, r):
    """45-degree rotated square prism (its AABB overlaps a corner-touching leg)."""
    verts = [(cx + r, cy, z0), (cx, cy + r, z0), (cx - r, cy, z0), (cx, cy - r, z0),
             (cx + r, cy, z1), (cx, cy + r, z1), (cx - r, cy, z1), (cx, cy - r, z1)]
    tris = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7),
            (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5),
            (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]
    return {"name": "diamond", "vertices": verts, "triangles": tris}


def _part_tris(part):
    verts = part["vertices"]
    return [tuple(tuple(float(x) for x in verts[i]) for i in tri)
            for tri in part["triangles"]]


def rotation_sweep_experiment(base_root):
    cases = [("synthetic_table", structural_fixture())]
    for c in REAL_CASES:
        cases.append((c, load_output_parts(base_root / c / "output" / c)))
    rows, elapsed, fixed_elapsed = [], [], []
    co_ok = fixed_ok = 0
    for name, parts in cases:
        base_sig = role_signature(analyze_parts(parts))
        for rot_name, kw in ROTATIONS:
            R = rot_matrix(**{k: math.radians(v) for k, v in kw.items()})
            up = tuple(float(x) for x in (R @ np.array([0.0, 0.0, 1.0])))
            rotated = transform_parts(parts, matrix=R)
            t0 = time.perf_counter()
            co_res = analyze_parts(rotated, up=up)
            co_ms = (time.perf_counter() - t0) * 1000.0
            co_sig = role_signature(co_res)
            t1 = time.perf_counter()
            fixed_res = analyze_parts(rotated, up=(0.0, 0.0, 1.0))
            fixed_ms = (time.perf_counter() - t1) * 1000.0
            fixed_sig = role_signature(fixed_res)
            co_keep = co_sig == base_sig
            fixed_keep = fixed_sig == base_sig
            co_ok += int(co_keep)
            fixed_ok += int(fixed_keep)
            elapsed.append(co_ms)
            fixed_elapsed.append(fixed_ms)
            rows.append({
                "model": name, "rotation": rot_name,
                "co_rotated_role_preserved": bool(co_keep),
                "co_rotated_changes": _changes(base_sig, co_sig),
                "co_rotated_elapsed_ms": round(co_ms, 3),
                "fixed_world_role_preserved": bool(fixed_keep),
                "fixed_world_changes": _changes(base_sig, fixed_sig),
                "fixed_world_elapsed_ms": round(fixed_ms, 3),
            })
    per_model = {}
    for row in rows:
        item = per_model.setdefault(row["model"], {"passed": 0, "total": 0})
        item["total"] += 1
        item["passed"] += int(row["co_rotated_role_preserved"])
    return {
        "rows": rows,
        "co_rotated_preserved": co_ok, "co_rotated_total": len(rows),
        "per_model": per_model,
        "fixed_world_preserved": fixed_ok,
        "fixed_world_total": len(rows),
        "timing_ms": {
            "co_rotated": {"median": round(sorted(elapsed)[len(elapsed) // 2], 3),
                           "p95": round(_p95(elapsed), 3), "max": round(max(elapsed), 3)},
            "fixed_world": {"median": round(sorted(fixed_elapsed)[len(fixed_elapsed) // 2], 3),
                            "p95": round(_p95(fixed_elapsed), 3), "max": round(max(fixed_elapsed), 3)},
        },
    }


def composite_bearing_experiment():
    base = structural_fixture()
    tiles = _split_bearing_tiles(base[0], 2, 2)
    parts = tiles + copy.deepcopy(base[1:])
    res = analyze_parts(parts)
    by = _by_code(res)
    bs = by["bearing_surface"]["evidence"]
    ss = by["support_structure"]["evidence"]
    clusters = bs.get("clusters", [])
    tile_cluster = next((c for c in clusters if set(c["members"]) == {"part_1", "part_2", "part_3", "part_4"}), None)
    beam_cluster = next((c for c in clusters if c["members"] == ["part_7"]), None)
    passed = bool(
        bs.get("selected") == "part_1"
        and ss.get("bearing_group") == ["part_1", "part_2", "part_3", "part_4"]
        and all(_by_code(res)[c]["status"] == "pass"
                for c in ("bearing_surface", "support_structure", "part_connection", "grounding"))
        and len(ss.get("supports", [])) == 1
        and len(ss["supports"][0]["members"]) == 3)
    return {
        "passed": passed,
        "selected": bs.get("selected"),
        "bearing_group": ss.get("bearing_group"),
        "support_groups": ss.get("supports"),
        "clusters": clusters,
        "tile_cluster_total_area": None if tile_cluster is None else tile_cluster["total_horizontal_area"],
        "beam_cluster_total_area": None if beam_cluster is None else beam_cluster["total_horizontal_area"],
        "individual_tile_areas": [c["area"] for c in bs.get("candidates", []) if c["part"] in {"part_1", "part_2", "part_3", "part_4"}],
        "beam_single_area": next((c["area"] for c in bs.get("candidates", []) if c["part"] == "part_7"), None),
        "selection_basis": bs.get("selection_basis"),
        "structural_status": {c: _by_code(res)[c]["status"]
                              for c in ("bearing_surface", "support_structure", "part_connection", "grounding")},
    }


def exact_contact_ablation():
    plate = _box_part("plate", (-1.0, -1.0, 1.0), (1.0, 1.0, 1.2))
    leg = _box_part("leg", (-0.9, -0.9, 0.0), (-0.7, -0.7, 1.0))
    diamond = _diamond_part(-0.5, -0.5, 0.2, 0.4, 0.2)
    parts = [plate, leg, diamond]
    res = analyze_parts(parts)
    by = _by_code(res)
    ss = by["support_structure"]["evidence"]
    metrics = res["metrics"]
    aabb_gap = zl1._metric_box_gap(metrics[1], metrics[2])
    exact = gm.TriangleBVH(_part_tris(leg)).query(gm.TriangleBVH(_part_tris(diamond)))
    exact_gap = float(exact["distance"]) if exact else None
    members = ss["supports"][0]["members"] if ss.get("supports") else []
    passed = bool(aabb_gap <= 1e-12 and exact_gap is not None and exact_gap > 0.01
                  and members == ["part_2"])
    return {
        "passed": passed,
        "aabb_gap_m": round(aabb_gap, 6),
        "exact_surface_gap_m": None if exact_gap is None else round(exact_gap, 6),
        "contact_tolerance_m": by["part_connection"]["evidence"].get("contact_tolerance"),
        "support_members": members,
        "floating_diamond_joined_support": bool("part_3" in members),
        "body": "diamond AABB touches grounded leg AABB; true surfaces are apart beyond contact_tol",
    }


def config_snapshot():
    return {
        "l1": {"PLATE_ASPECT_MAX": zl1.PLATE_ASPECT_MAX,
               "THIN_ASPECT_MIN": zl1.THIN_ASPECT_MIN,
               "HORIZONTAL_PLATE_MAX": zl1.HORIZONTAL_PLATE_MAX,
               "THIN_WALL_RATIO_MIN": zl1.THIN_WALL_RATIO_MIN,
               "COMPOSITE_CONTACT_FRAC": zl1.COMPOSITE_CONTACT_FRAC},
        "l2": {"GROUND_FRAC": zl2.GROUND_FRAC, "CONTACT_FRAC": zl2.CONTACT_FRAC,
               "NEAR_GAP_FACTOR": zl2.NEAR_GAP_FACTOR},
        "mode": "shadow", "blocking": False, "training": "none",
        "thresholds_unchanged_from_round6": True,
        "note": "Only contact/graph verification and composite cluster selection changed; no numeric threshold was tuned.",
    }


def render_markdown(report):
    S = report["summary"]
    L = []
    L += [
        "# 零规则第七轮：旋转不变接触图与复合承载面选择 / Zero-rule round-7 structural invariance fixes",
        "",
        "本轮不新增缺陷规则、不调阈值、不升级阻断。相对第六轮基线 `bbe9ff7`，只修两个通用几何正确性问题：",
        "1. 支撑邻接、承载面分组和最近承载面配对改用精确表面距离与确定性并列消解，避免旋转后 AABB 重叠造成误合并/误选。",
        "2. 水平承载面先按精确接触组成连通簇，再按簇的总水平面积排序，避免分段桌面因单块面积小于横梁而被漏选。",
        "",
        "## 1. 修复前后对照",
        "",
        "| 指标 | 第六轮 `bbe9ff7` | 第七轮当前 | 说明 |",
        "|---|---:|---:|---|",
        f"| 共转 up 姿态保持（round-6 18 例） | {ROUND6_BASELINE['co_rotated_preserved']}/{ROUND6_BASELINE['co_rotated_total']} | **{S['round6_rerun']['co_rotated_preserved']}/{S['round6_rerun']['co_rotated_total']}** | 45° 旋转下不再因 AABB 分组漂移 |",
        f"| 碎片/分段反事实（round-6 14 例） | {ROUND6_BASELINE['fragments_passed']}/{ROUND6_BASELINE['fragments_total']} | **{S['round6_rerun']['fragments_passed']}/{S['round6_rerun']['fragments_total']}** | 4 块分段桌面合成簇胜过单块更大横梁 |",
        f"| 扩展旋转扫描（6 模型 × 9 姿态） | 未测 | **{report['rotation_sweep']['co_rotated_preserved']}/{report['rotation_sweep']['co_rotated_total']}** | 共转 up 角色保持 |",
        f"| AABB 假邻接消融 | AABB 会误连 | **{'PASS' if report['exact_contact_ablation']['passed'] else 'FAIL'}** | 菱形零件 AABB 接触但真实表面分离 > 容差 |",
        f"| 分段承载面合成簇选择 | FAIL（选横梁） | **{'PASS' if report['composite_bearing']['passed'] else 'FAIL'}** | 簇总面积 {report['composite_bearing']['tile_cluster_total_area']} vs 横梁 {report['composite_bearing']['beam_cluster_total_area']} |",
        f"| 焊接单连通网格角色 | FAIL | {S['round6_rerun']['welded_recovered']} | 仍为本轮未解决的边界 |",
        "",
        "## 2. 扩展旋转扫描（共转 up）",
        "",
        "共转 up 表示检验体坐标内的固有结构关系；固定世界 up 表示重力方向上的承载评价。两者不能混为一谈。",
        "",
        "| 模型 | 共转保持 |",
        "|---|---:|",
    ]
    for name, item in report["rotation_sweep"]["per_model"].items():
        L.append(f"| {name} | {item['passed']}/{item['total']} |")
    T = report["rotation_sweep"]["timing_ms"]
    L += [
        "",
        f"耗时（单次运行，仅参照）：共转 up 中位 {T['co_rotated']['median']} ms，P95 {T['co_rotated']['p95']} ms，最大 {T['co_rotated']['max']} ms；"
        f"固定世界 up 中位 {T['fixed_world']['median']} ms，P95 {T['fixed_world']['p95']} ms。未做性能优化。",
        "",
        "## 3. 复合承载面选择",
        "",
        "| 组件 | 面积代理 | 说明 |",
        "|---|---:|---|",
        f"| 单块 tile | {report['composite_bearing']['individual_tile_areas']} | 每块都小于横梁单块 |",
        f"| 横梁单块 | {report['composite_bearing']['beam_single_area']} | 单个零件面积最大，但不是主承载面 |",
        f"| 4 块 tile 合成簇 | **{report['composite_bearing']['tile_cluster_total_area']}** | 精确接触连通后按总水平面积胜出 |",
        "",
        f"- 选中主承载面：`{report['composite_bearing']['selected']}`",
        f"- `bearing_group`：`{report['composite_bearing']['bearing_group']}`",
        f"- 支撑组：`{report['composite_bearing']['support_groups']}`",
        f"- 结构状态：`{report['composite_bearing']['structural_status']}`",
        "",
        "## 4. AABB 假邻接消融",
        "",
        f"- AABB gap = **{report['exact_contact_ablation']['aabb_gap_m']} m**（会误判相邻）",
        f"- 精确表面距离 = **{report['exact_contact_ablation']['exact_surface_gap_m']} m**（大于容差 {report['exact_contact_ablation']['contact_tolerance_m']} m）",
        f"- 实际支撑组成员：`{report['exact_contact_ablation']['support_members']}`；浮空菱形是否被误并入：**{report['exact_contact_ablation']['floating_diamond_joined_support']}**",
        "",
        "## 5. 未改变的内容与剩余边界",
        "",
        f"- 阈值快照：`{report['config_snapshot']['l1']}` / `{report['config_snapshot']['l2']}`",
        "- 仍保持 `mode=shadow, blocking=false`、零训练、无课程 ID/对象名/课程专属规则。",
        "- **焊接/布尔并集单连通网格**：部件级结构角色仍会丢失（4/4 结构检查变成 `not_applicable`），本轮未做焊接网格内部结构分割。",
        "- **固定世界 up 的倾斜姿态**：固有结构与重力承载仍共用单一坐标系；本轮只是证明共转 up 已旋转不变，不等于解决双帧语义。",
        "- **悬挂结构**：仍不在当前下方接地支撑模型内。",
        f"- **禁止词检查**：{len(report['forbidden_token_hits'])} 命中。",
        "",
        "复现：",
        "",
        "```bash",
        f"python3 scripts/zero_rule_structure_fix_stress.py --base-root {report['base_root']} --write",
        "python3 -m unittest tests.test_zero_rule_round7 tests.test_zero_rule_round6 tests.test_zero_rule_round5",
        "python3 run_tests.py --fast",
        "```",
    ]
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-root", default="/tmp/zero_round4")
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    base_root = Path(args.base_root)
    missing = [c for c in ALL_COURSES if not (base_root / c / "output" / c / "mesh.json").exists()]
    if missing:
        print(f"missing exports {missing}; exporting via Blender...", file=sys.stderr)
        blender = find_blender()
        base_root.mkdir(parents=True, exist_ok=True)
        for c in missing:
            export_course(blender, ROOT / "courses" / c / f"{c}.json", base_root)
    hashed = list(DETECTOR_SOURCES) + ["scripts/zero_rule_shadow.py",
                                       "scripts/zero_rule_structure_fix_stress.py"]
    code_hashes = {}
    for rel in hashed:
        fp = ROOT / rel
        if fp.exists():
            code_hashes[rel] = hashlib.sha256(fp.read_bytes()).hexdigest()
    detector_text = "\n".join((ROOT / rel).read_text(encoding="utf-8")
                              for rel in DETECTOR_SOURCES if (ROOT / rel).exists())
    G3 = posture_experiment(base_root)
    G4 = fragment_experiment()
    G1 = welded_assembly_experiment()
    report = {
        "schema": 1,
        "purpose": "zero-rule round-7 rotation-invariant contact graph and composite bearing clusters",
        "training": "none", "mode": "shadow", "blocking": False,
        "base_root": str(base_root),
        "round6_baseline": ROUND6_BASELINE,
        "tested_code_sha256": code_hashes,
        "forbidden_token_hits": [t for t in FORBIDDEN_TOKENS if t in detector_text],
        "valid_states": list(VALID_STATES),
        "config_snapshot": config_snapshot(),
        "rotation_sweep": rotation_sweep_experiment(base_root),
        "composite_bearing": composite_bearing_experiment(),
        "exact_contact_ablation": exact_contact_ablation(),
        "summary": {
            "round6_rerun": {
                "co_rotated_preserved": G3["co_rotated_passed"],
                "co_rotated_total": G3["co_rotated_total"],
                "fragments_passed": G4["passed"], "fragments_total": G4["total"],
                "welded_recovered": G1["welded_structure_identity_recovered"],
            }
        },
    }
    if args.write:
        (ROOT / "docs/archive/zero-rule-line/zero-rule-structure-fix-stress.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        (ROOT / "docs/archive/zero-rule-line/zero-rule-structure-fix-stress.md").write_text(
            render_markdown(report), encoding="utf-8")
    print(f"rotation sweep {report['rotation_sweep']['co_rotated_preserved']}/{report['rotation_sweep']['co_rotated_total']}; "
          f"composite {report['composite_bearing']['passed']}; ablation {report['exact_contact_ablation']['passed']}; "
          f"round6 co {G3['co_rotated_passed']}/{G3['co_rotated_total']}; fragments {G4['passed']}/{G4['total']}; "
          f"forbidden {len(report['forbidden_token_hits'])}")


if __name__ == "__main__":
    main()
