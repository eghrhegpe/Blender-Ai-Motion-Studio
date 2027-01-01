#!/usr/bin/env python3
"""Ninth-round zero-rule dual-frame semantics stress.

Separates two questions that a single up-vector conflates:

  * intrinsic structure: geometric roles evaluated along a supplied body /
    structure up direction;
  * gravity load support: support / grounding evaluated along physical gravity.

No body frame is guessed.  When no structure_up is supplied the intrinsic
frame is explicitly absent.  No detection thresholds, training or blocking
behavior are changed.

    python3 scripts/zero_rule_dual_frame_stress.py --base-root /tmp/zero_round4 --write
"""
import argparse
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
from engine import zero_rule_l1 as zl1  # noqa: E402
from engine import zero_rule_l2 as zl2  # noqa: E402
from zero_rule_experiment import DETECTOR_SOURCES, FORBIDDEN_TOKENS, export_course  # noqa: E402
from zero_rule_shadow import analyze_frames, analyze_parts, load_output_parts  # noqa: E402
from zero_rule_stress import rot_matrix, transform_parts  # noqa: E402
from zero_rule_topology_stress import structural_fixture  # noqa: E402
from zero_rule_geometry_identity_stress import role_signature  # noqa: E402
from zero_rule_blind_stress import ALL_COURSES  # noqa: E402
from toolchain import find_blender  # noqa: E402

REAL_CASES = ("chair", "desk", "nightstand", "lamp", "shelf")
ROTATIONS = (("rx45", {"rx": 45}), ("ry45", {"ry": 45}), ("rz90", {"rz": 90}))
STRUCTURAL = ("bearing_surface", "support_structure", "grounding", "part_connection")


def _states(result):
    return {s["code"]: s["status"] for s in result["suggestions"] if s["code"] in STRUCTURAL}


def dual_frame_experiment(base_root):
    cases = [("synthetic_table", structural_fixture())]
    for c in REAL_CASES:
        cases.append((c, load_output_parts(base_root / c / "output" / c)))
    rows = []
    elapsed = []
    for name, parts in cases:
        base_sig = role_signature(analyze_parts(parts))
        for rot_name, kw in ROTATIONS:
            R = rot_matrix(**{k: math.radians(v) for k, v in kw.items()})
            body_up = tuple(float(x) for x in (R @ np.array([0.0, 0.0, 1.0])))
            rotated = transform_parts(parts, matrix=R)
            t0 = time.perf_counter()
            framed = analyze_frames(rotated, gravity_up=(0.0, 0.0, 1.0), structure_up=body_up)
            ms = (time.perf_counter() - t0) * 1000.0
            elapsed.append(ms)
            fr = framed["frames"]
            intr, grav = fr["intrinsic"], fr["gravity"]
            intr_sig, grav_sig = role_signature(intr), role_signature(grav)
            cmp = fr["comparison"]
            rows.append({
                "model": name, "rotation": rot_name,
                "frame_split": fr["frame_split"],
                "intrinsic_role_preserved": bool(intr_sig == base_sig),
                "gravity_role_preserved": bool(grav_sig == base_sig),
                "intrinsic_structural": _states(intr),
                "gravity_structural": _states(grav),
                "divergent_codes": cmp["divergent_codes"],
                "divergent_role_keys": cmp["divergent_role_keys"],
                "intrinsic_bearing": cmp["intrinsic_roles"]["bearing"],
                "gravity_bearing": cmp["gravity_roles"]["bearing"],
                "roles_equal": cmp["structural_roles_equal"],
                "elapsed_ms": round(ms, 3),
                "blocking": bool(framed["blocking"] or intr["blocking"] or grav["blocking"]),
            })
    tilt = [r for r in rows if r["rotation"] in ("rx45", "ry45")]
    yaw = [r for r in rows if r["rotation"] == "rz90"]
    per_model = {}
    for r in rows:
        item = per_model.setdefault(r["model"], {"intrinsic": 0, "gravity": 0, "total": 0})
        item["total"] += 1
        item["intrinsic"] += int(r["intrinsic_role_preserved"])
        item["gravity"] += int(r["gravity_role_preserved"])
    # Contract: without a supplied structure frame, no intrinsic verdict is guessed.
    no_frame = analyze_frames(structural_fixture(), gravity_up=(0.0, 0.0, 1.0))
    no_frame_comparison = no_frame["frames"]["comparison"]
    return {
        "rows": rows,
        "per_model": per_model,
        "intrinsic_preserved": sum(int(r["intrinsic_role_preserved"]) for r in rows),
        "intrinsic_total": len(rows),
        "gravity_preserved": sum(int(r["gravity_role_preserved"]) for r in rows),
        "gravity_total": len(rows),
        "split_rows": sum(int(r["frame_split"]) for r in rows),
        "tilt_rows": len(tilt),
        "tilt_intrinsic_preserved": sum(int(r["intrinsic_role_preserved"]) for r in tilt),
        "tilt_gravity_preserved": sum(int(r["gravity_role_preserved"]) for r in tilt),
        "tilt_divergent_rows": sum(int(bool(r["divergent_role_keys"])) for r in tilt),
        "tilt_status_divergent_rows": sum(int(bool(r["divergent_codes"])) for r in tilt),
        "yaw_rows": len(yaw),
        "yaw_roles_equal": sum(int(r["roles_equal"]) for r in yaw),
        "timing_ms": {
            "median": round(sorted(elapsed)[len(elapsed) // 2], 3),
            "p95": round(sorted(elapsed)[min(len(elapsed) - 1, int(0.95 * (len(elapsed) - 1)))], 3),
            "max": round(max(elapsed), 3),
        },
        "no_structure_frame_contract": {
            "structure_frame_supplied": no_frame["frames"]["structure_frame_supplied"],
            "intrinsic_is_none": no_frame["frames"]["intrinsic"] is None,
            "structural_roles_equal": no_frame_comparison["structural_roles_equal"],
            "blocking": no_frame["blocking"],
        },
    }


def render_markdown(report):
    D = report["dual_frame"]
    L = [
        "# 零规则第九轮：体坐标固有结构与重力承载双帧语义 / Zero-rule round-9 dual-frame semantics",
        "",
        "本轮不新增缺陷规则、不调阈值、不升级阻断。目标是把两个此前共用一组 `up` 向量的问题显式拆开：",
        "1. **固有结构（intrinsic）**：沿调用方提供的体/结构 up 评估几何结构角色；",
        "2. **重力承载（gravity）**：沿物理重力 up 评估支撑与接地。",
        "",
        "检测器不猜测体坐标系：未提供 `structure_up` 时 `frames.intrinsic = None`，并显式记录 `structure_frame_supplied=false`。",
        "",
        "## 1. 双帧分离结果（6 模型 × 3 姿态）",
        "",
        "| 模型 | 固有结构角色保持 | 重力帧角色保持（含 yaw） |",
        "|---|---:|---:|",
    ]
    for name, item in D["per_model"].items():
        L.append(f"| {name} | {item['intrinsic']}/{item['total']} | {item['gravity']}/{item['total']} |")
    L += [
        "",
        f"- 固有结构角色保持：**{D['intrinsic_preserved']}/{D['intrinsic_total']}**",
        f"- 实际发生双帧拆分（结构 up 与重力 up 不同）：**{D['split_rows']}/{D['intrinsic_total']}**（全部为倾斜姿态；`rz90` 不改变 up，故不拆分）",
        f"- 倾斜姿态 {D['tilt_rows']} 例：固有结构保持 **{D['tilt_intrinsic_preserved']}/{D['tilt_rows']}**；重力帧角色保持 **{D['tilt_gravity_preserved']}/{D['tilt_rows']}**；两帧结构角色存在差异 **{D['tilt_divergent_rows']}/{D['tilt_rows']}**，其中状态码层面直接分歧 **{D['tilt_status_divergent_rows']}/{D['tilt_rows']}**。",
        f"- 水平 yaw 控制 {D['yaw_rows']} 例：两帧结构角色一致 **{D['yaw_roles_equal']}/{D['yaw_rows']}**。",
        f"- 双帧分析耗时（单次，仅参照）：中位 {D['timing_ms']['median']} ms，P95 {D['timing_ms']['p95']} ms，最大 {D['timing_ms']['max']} ms；未做性能优化。",
        "",
        "## 2. 倾斜姿态逐项证据",
        "",
        "| 模型 | 旋转 | 固有保持 | 重力保持 | 固有承载面 | 重力承载面 | 状态分歧 | 角色差异键 |",
        "|---|---|:--:|:--:|---|---|---|---|",
    ]
    for r in D["rows"]:
        if r["rotation"] == "rz90":
            continue
        L.append(f"| {r['model']} | {r['rotation']} | {r['intrinsic_role_preserved']} | "
                 f"{r['gravity_role_preserved']} | {r['intrinsic_bearing']} | {r['gravity_bearing']} | "
                 f"{','.join(r['divergent_codes']) or '-'} | {','.join(r['divergent_role_keys']) or '-'} |")
    L += [
        "",
        "典型例子：`synthetic_table rx45` 的重力帧结构性状态表面上仍全 `pass`，但它把承载面从桌面 `part_1` 错认成横梁 `part_4`，支撑/关系也跟着改变；固有结构帧仍在 `part_1` 上保持。只看状态码会漏掉这种角色错认，所以双帧对照同时比较承载面、承载组、支撑组与接触关系。",
        "",
        "## 3. 未提供结构 up 时的契约",
        "",
        f"- `structure_frame_supplied` = `{D['no_structure_frame_contract']['structure_frame_supplied']}`",
        f"- `frames.intrinsic is None` = `{D['no_structure_frame_contract']['intrinsic_is_none']}`",
        f"- `structural_roles_equal` = `{D['no_structure_frame_contract']['structural_roles_equal']}`",
        f"- `blocking` = `{D['no_structure_frame_contract']['blocking']}`",
        "",
        "## 4. 剩余边界",
        "",
        "- 本轮解决的是“两个坐标系分开报告”，不是自动推断模型设计朝向；调用方仍须提供体/结构 up。",
        "- 焊接/布尔并集单连通网格的内部结构分割仍未实现；悬挂受拉构件仍未识别（无独立下方支撑时 `not_applicable`）。",
        "- 仍为 `mode=shadow, blocking=false`、零训练、无课程 ID/对象名、无课程专属阈值；阈值保持 `PLATE_ASPECT_MAX=0.15 / THIN_ASPECT_MIN=0.02 / GROUND_FRAC=0.02 / CONTACT_FRAC=0.01 / NEAR_GAP_FACTOR=5.0`。",
        f"- 禁止词命中：{len(report['forbidden_token_hits'])}。",
        "",
        "复现：",
        "",
        "```bash",
        f"python3 scripts/zero_rule_dual_frame_stress.py --base-root {report['base_root']} --write",
        "python3 -m unittest tests.test_zero_rule_round9 tests.test_zero_rule_round8 tests.test_zero_rule_round7",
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
                                       "scripts/zero_rule_dual_frame_stress.py"]
    code_hashes = {}
    for rel in hashed:
        fp = ROOT / rel
        if fp.exists():
            code_hashes[rel] = hashlib.sha256(fp.read_bytes()).hexdigest()
    detector_text = "\n".join((ROOT / rel).read_text(encoding="utf-8")
                              for rel in DETECTOR_SOURCES if (ROOT / rel).exists())
    report = {
        "schema": 1,
        "purpose": "zero-rule round-9 dual-frame intrinsic-structure vs gravity-support semantics",
        "training": "none", "mode": "shadow", "blocking": False,
        "base_root": str(base_root),
        "tested_code_sha256": code_hashes,
        "forbidden_token_hits": [t for t in FORBIDDEN_TOKENS if t in detector_text],
        "thresholds": {
            "PLATE_ASPECT_MAX": zl1.PLATE_ASPECT_MAX,
            "THIN_ASPECT_MIN": zl1.THIN_ASPECT_MIN,
            "HORIZONTAL_PLATE_MAX": zl1.HORIZONTAL_PLATE_MAX,
            "THIN_WALL_RATIO_MIN": zl1.THIN_WALL_RATIO_MIN,
            "GROUND_FRAC": zl2.GROUND_FRAC,
            "CONTACT_FRAC": zl2.CONTACT_FRAC,
            "NEAR_GAP_FACTOR": zl2.NEAR_GAP_FACTOR,
        },
        "dual_frame": dual_frame_experiment(base_root),
    }
    if args.write:
        (ROOT / "docs/archive/zero-rule-line/zero-rule-dual-frame-stress.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        (ROOT / "docs/archive/zero-rule-line/zero-rule-dual-frame-stress.md").write_text(
            render_markdown(report), encoding="utf-8")
    D = report["dual_frame"]
    print(f"intrinsic {D['intrinsic_preserved']}/{D['intrinsic_total']}; "
          f"tilt gravity {D['tilt_gravity_preserved']}/{D['tilt_rows']}; "
          f"tilt divergence {D['tilt_divergent_rows']}/{D['tilt_rows']}; "
          f"yaw equal {D['yaw_roles_equal']}/{D['yaw_rows']}; "
          f"split {D['split_rows']}; forbidden {len(report['forbidden_token_hits'])}")


if __name__ == "__main__":
    main()
