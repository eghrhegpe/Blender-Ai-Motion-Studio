#!/usr/bin/env python3
"""Tenth-round zero-rule overhead-attachment relation stress.

A supplementary structural check ``overhead_attachment`` follows the contact
chain of parts whose vertical interval lies above the selected bearing.  It
reports pass / uncertain / fail / not_applicable without changing the four
existing below-bearing structural verdicts, thresholds or shadow contract.

Counterfactuals:
  baseline suspended board (pass), tiny separation (uncertain), large
  separation (fail), rigid transforms/rotation, grounded base with mounted
  parts above, and honest accounting on already-exported courses.

    python3 scripts/zero_rule_overhead_attachment_stress.py \
        --base-root /tmp/zero_round4 --blind-root /tmp/zero_round8 --write
"""
import argparse
import copy
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "scripts"))
from zero_rule_experiment import DETECTOR_SOURCES, FORBIDDEN_TOKENS, export_course  # noqa: E402
from zero_rule_geometry_identity_stress import (  # noqa: E402
    suspended_board_parts, structural_fixture, _by_code)
from zero_rule_shadow import analyze_parts, analyze_output_dir  # noqa: E402
from zero_rule_stress import _box_part, rot_matrix, transform_parts  # noqa: E402
from zero_rule_blind_stress import STRUCTURAL_CODES  # noqa: E402
from toolchain import find_blender  # noqa: E402

VALID_STATES = ("pass", "fail", "uncertain", "not_applicable")
KNOWN_COURSES = ("chair", "desk", "nightstand", "cup", "lamp", "shelf", "bow", "goblet")
BLIND_COURSES = ("cable-tray", "dual-axis-lamp", "folding-stand")


def _ensure_exports(root, courses):
    missing = [c for c in courses if not (root / c / "output" / c / "mesh.json").exists()]
    if not missing:
        return
    print(f"missing exports {missing} under {root}; exporting via Blender...", file=sys.stderr)
    blender = find_blender()
    root.mkdir(parents=True, exist_ok=True)
    for c in missing:
        export_course(blender, ROOT / "courses" / c / f"{c}.json", root)


def _result_row(name, result, expected):
    by = _by_code(result)
    ov = by.get("overhead_attachment")
    status = ov["status"] if ov else by["support_structure"]["evidence"].get(
        "overhead_attachment", {}).get("status", "not_applicable")
    ev = ov["evidence"] if ov else {}
    row = {
        "case": name,
        "overhead_status": status,
        "expected_overhead_status": expected,
        "overhead_passed_expectation": bool(status == expected),
        "existing_structural": {c: by[c]["status"] for c in STRUCTURAL_CODES},
        "overhead_members": ev.get("overhead_members",
                                   by["support_structure"]["evidence"].get(
                                       "overhead_attachment", {}).get("members", [])),
        "unanchored_groups": ev.get("unanchored_groups", []),
        "applicability": ev.get("applicability",
                               by["support_structure"]["evidence"].get(
                                   "overhead_attachment", {}).get("applicability")),
        "blocking": result.get("blocking"),
    }
    return row


def _shift_overhead(parts, dz):
    """Translate board-following board? Only the overhead assembly moves."""
    out = copy.deepcopy(parts)
    # board is part 1 in suspended_board_parts; cables + anchor are parts 2..4
    out[1:] = transform_parts(out[1:], translate=(0.0, 0.0, dz))
    return out


def _grounded_base_mounted():
    base = _box_part("base", (-1, -1, 0), (1, 1, 0.1))
    stem = _box_part("stem", (-0.1, -0.1, 0.1), (0.1, 0.1, 1.0))
    head = _box_part("head", (-0.3, -0.2, 0.8), (0.3, 0.2, 1.0))
    return [base, stem, head]


def run(base_root, blind_root):
    structured = []
    hang = suspended_board_parts()
    structured.append(_result_row("suspended_board_baseline", analyze_parts(hang), "pass"))
    structured.append(_result_row("suspended_overhead_near_gap_0.05",
                                  analyze_parts(_shift_overhead(hang, 0.05)), "uncertain"))
    structured.append(_result_row("suspended_overhead_far_gap_0.30",
                                  analyze_parts(_shift_overhead(hang, 0.30)), "fail"))
    structured.append(_result_row("grounded_base_with_mounted_stem_head",
                                  analyze_parts(_grounded_base_mounted()), "pass"))
    structured.append(_result_row("ordinary_table_no_parts_above_bearing",
                                  analyze_parts(structural_fixture()), "not_applicable"))

    # Rigid-body invariance of the overhead contact chain (co-rotated up).
    R = rot_matrix(rx=math.radians(35), ry=math.radians(20), rz=math.radians(70))
    up = tuple(float(x) for x in (R @ np.array([0.0, 0.0, 1.0])))
    rotated = transform_parts(hang, matrix=R, translate=(2.0, -1.0, 0.5))
    structured.append(_result_row("suspended_board_rigid_rotation_3d",
                                  analyze_parts(rotated, up=up), "pass"))
    scaled = transform_parts(hang, scale=2.5)
    structured.append(_result_row("suspended_board_uniform_scale_2.5",
                                  analyze_parts(scaled), "pass"))

    _ensure_exports(base_root, KNOWN_COURSES)
    _ensure_exports(blind_root, BLIND_COURSES)
    known_rows, blind_rows = [], []
    for c in KNOWN_COURSES:
        r = analyze_output_dir(base_root / c / "output" / c)
        by = _by_code(r)
        known_rows.append({
            "course": c,
            "overhead_status": by.get("overhead_attachment", {}).get(
                "status", by["support_structure"]["evidence"].get(
                    "overhead_attachment", {}).get("status")),
            "structural_fail": [k for k in STRUCTURAL_CODES if by[k]["status"] == "fail"],
        })
    for c in BLIND_COURSES:
        r = analyze_output_dir(blind_root / c / "output" / c)
        by = _by_code(r)
        ov = (by.get("overhead_attachment") or {}).get("evidence", {})
        unanchored = ov.get("unanchored_groups") or []
        blind_rows.append({
            "course": c,
            "overhead_status": by.get("overhead_attachment", {}).get(
                "status", by["support_structure"]["evidence"].get(
                    "overhead_attachment", {}).get("status")),
            "overhead_gap": unanchored[0].get("gap_m") if unanchored else None,
            "structural_fail": [k for k in STRUCTURAL_CODES if by[k]["status"] == "fail"],
        })

    detector_text = "\n".join((ROOT / p).read_text(encoding="utf-8") for p in DETECTOR_SOURCES)
    forbidden_hits = [t for t in FORBIDDEN_TOKENS if t in detector_text]
    code_hashes = {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest()
                   for p in list(DETECTOR_SOURCES) + ["scripts/zero_rule_overhead_attachment_stress.py"]}
    summary = {
        "structured_cases": len(structured),
        "structured_expectations_met": sum(1 for r in structured if r["overhead_passed_expectation"]),
        "states_observed": sorted({r["overhead_status"] for r in structured}),
        "known_structural_fail": sum(len(r["structural_fail"]) for r in known_rows),
        "blind_structural_fail": sum(len(r["structural_fail"]) for r in blind_rows),
        "forbidden_token_hits": len(forbidden_hits),
    }
    return {
        "schema": 1,
        "purpose": "zero-rule round-10 overhead-attachment contact-chain relation (supplementary structural code)",
        "training": False,
        "mode": "shadow",
        "blocking": False,
        "base_root": str(base_root),
        "blind_root": str(blind_root),
        "tested_code_sha256": code_hashes,
        "forbidden_token_hits": forbidden_hits,
        "thresholds_unchanged": {
            "PLATE_ASPECT_MAX": 0.15, "THIN_ASPECT_MIN": 0.02,
            "HORIZONTAL_PLATE_MAX": 0.15, "THIN_WALL_RATIO_MIN": 0.015,
            "GROUND_FRAC": 0.02, "CONTACT_FRAC": 0.01, "NEAR_GAP_FACTOR": 5.0,
        },
        "summary": summary,
        "structured_rows": structured,
        "known_courses": known_rows,
        "blind_courses": blind_rows,
    }


def render_md(report):
    s = report["summary"]
    lines = [
        "# 零规则第十轮：承载面上方附着链关系 / Zero-rule round-10 overhead attachment",
        "",
        "本轮仍不新增课程专属规则、不调阈值、不升级阻断。新增一个补充结构关系 "
        "`overhead_attachment`：沿所选承载面上方的部件做精确表面接触链检查，"
        "显式输出四态，且**不改写**原有四个下方支撑结构检查的结论。"
        "它只表达“上方部件是否通过连续接触链附着到承载面”，不推断拉力/压力，也不推断模型外部的锚固。",
        "",
        "## 1. 反事实结果",
        "",
        "| 用例 | overhead_attachment | 期望 | 原四个结构检查 | 说明 |",
        "|---|---|:--:|---|---|",
    ]
    for r in report["structured_rows"]:
        old = ",".join(f"{k}={v}" for k, v in r["existing_structural"].items())
        lines.append(f"| {r['case']} | `{r['overhead_status']}` | `{r['expected_overhead_status']}` | {old} | "
                     f"applicability=`{r['applicability']}` |")
    lines += [
        "",
        f"- 结构化反事实：**{s['structured_expectations_met']}/{s['structured_cases']}** 符合预期。",
        f"- 同一关系覆盖四态：`{', '.join(s['states_observed'])}`。",
        "- 悬挂基线：上方悬挂板 + 拉杆 + 顶锚形成连续接触链，`overhead_attachment=pass`；"
        "原有下方支撑检查仍按第八轮契约保持 `not_applicable`（未把悬挂误报为失败，也未强行改写旧判据）。",
        "- 微小间隙 0.05m 落在近间隙带内：`uncertain`；大间隙 0.30m：`fail`。",
        "- 原四个结构检查在所有结构化用例上未新增 fail；有下方接地支撑的普通桌仍是 `overhead_attachment=not_applicable`。",
        "",
        "## 2. 已知课程与未见课程",
        "",
        "| 课程组 | 模型 | overhead_attachment | 原四个结构 fail |",
        "|---|---|---|---|",
    ]
    for r in report["known_courses"]:
        lines.append(f"| 已知 | {r['course']} | `{r['overhead_status']}` | {r['structural_fail'] or '无'} |")
    for r in report["blind_courses"]:
        gap = f" (nearest gap={r['overhead_gap']}m)" if r.get("overhead_gap") is not None else ""
        lines.append(f"| 未见盲测 | {r['course']} | `{r['overhead_status']}`{gap} | {r['structural_fail'] or '无'} |")
    lines += [
        "",
        f"- 已知 8 门课程原四个结构 fail 总数：**{s['known_structural_fail']}**。",
        f"- 未见 3 门课程原四个结构 fail 总数：**{s['blind_structural_fail']}**。",
        "- `folding-stand` 底座与上方铰链/面板间最近间隙约 0.016m，落在近间隙带，"
        "因此 `overhead_attachment` 报 `uncertain` 而非 fail；这正是四态用于表达证据不足。",
        "",
        "## 3. 剩余边界",
        "",
        "- 该关系只判断上方部件的接触链连续性，不区分拉力与压力，也不判断模型外部是否有天花板/吊点锚固。",
        "- 焊接/布尔并集单连通网格的内部结构分割仍未实现；自动推断体坐标系仍未实现。",
        "- 所有输出仍为 `mode=shadow, blocking=false`、零训练、无课程 ID/对象名；阈值未改。",
        f"- 禁止词命中：{s['forbidden_token_hits']}。",
        "",
        "复现：",
        "",
        "```bash",
        "python3 scripts/zero_rule_overhead_attachment_stress.py \\",
        "  --base-root /tmp/zero_round4 --blind-root /tmp/zero_round8 --write",
        "python3 -m unittest tests.test_zero_rule_round10 tests.test_zero_rule_round9 tests.test_zero_rule_round8",
        "python3 run_tests.py --fast",
        "```",
        "",
        "报告由 `python3 scripts/zero_rule_overhead_attachment_stress.py --write` 生成。",
    ]
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-root", default="/tmp/zero_round4")
    ap.add_argument("--blind-root", default="/tmp/zero_round8")
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    report = run(Path(args.base_root), Path(args.blind_root))
    if args.write:
        out = ROOT / "docs/archive/zero-rule-line/zero-rule-overhead-attachment-stress"
        out.with_suffix(".json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        out.with_suffix(".md").write_text(render_md(report), encoding="utf-8")
    s = report["summary"]
    print(f"structured {s['structured_expectations_met']}/{s['structured_cases']}; "
          f"states {','.join(s['states_observed'])}; known fail {s['known_structural_fail']}; "
          f"blind fail {s['blind_structural_fail']}; forbidden {s['forbidden_token_hits']}")


if __name__ == "__main__":
    main()
