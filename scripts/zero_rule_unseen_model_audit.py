#!/usr/bin/env python3
"""Eighth-round zero-rule blind audit on unseen course models.

Three structural courses that were never used to design or tune the zero-rule
detector are exported and analyzed without names or course ids:

  cable-tray      single closed thin-shell U channel
  dual-axis-lamp  base plate + stem + rotated lamp head
  folding-stand   base plate + hinge cylinder + upright panel

Round-7 baseline 2437072 reported three structural failures on each model
(support_structure / grounding / part_connection) even though the selected
horizontal plate was itself the scene ground-contact component and no separate
grounded support existed below it.  This round adds an explicit applicability
guard: such cases are not_applicable, not fail.  Thresholds stay unchanged.

    python3 scripts/zero_rule_unseen_model_audit.py --base-root /tmp/zero_round8 --write
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "scripts"))
from engine import zero_rule_l1 as zl1  # noqa: E402
from engine import zero_rule_l2 as zl2  # noqa: E402
from zero_rule_experiment import DETECTOR_SOURCES, FORBIDDEN_TOKENS, export_course  # noqa: E402
from zero_rule_shadow import analyze_output_dir  # noqa: E402
from zero_rule_blind_stress import ALL_COURSES, STRUCTURAL_CODES  # noqa: E402
from toolchain import find_blender  # noqa: E402

BLIND_COURSES = ("cable-tray", "dual-axis-lamp", "folding-stand")
KNOWN_COURSES = ("chair", "desk", "nightstand", "cup", "lamp", "shelf", "bow", "goblet")
STATUS_CODES = ("base_geometry_health", "local_thickness", "local_wall_thickness",
                "bearing_surface", "support_structure", "grounding", "part_connection")
ROUND7_BASELINE = {
    "commit": "2437072",
    "structural_failures_per_model": {"support_structure": "fail", "grounding": "fail",
                                      "part_connection": "fail"},
    "structural_failures_total": 9,
    "cable_tray_wall_thickness": "fail (kept; numeric thin-shell measurement, not suppressed)",
    "note": "The selected horizontal plate was the lowest scene component and no separate grounded support existed below it.",
}


def _ensure_exports(base_root, courses):
    missing = [c for c in courses
               if not (base_root / c / "output" / c / "mesh.json").exists()]
    if not missing:
        return
    print(f"missing exports {missing}; exporting via Blender...", file=sys.stderr)
    blender = find_blender()
    base_root.mkdir(parents=True, exist_ok=True)
    for c in missing:
        export_course(blender, ROOT / "courses" / c / f"{c}.json", base_root)


def summarize_course(result):
    states = {s["code"]: s["status"] for s in result["suggestions"]
              if s["code"] in STATUS_CODES}
    by = {s["code"]: s for s in result["suggestions"]}
    support = by["support_structure"]
    conn = by["part_connection"]
    wall = by["local_wall_thickness"]
    bearing = by["bearing_surface"]
    return {
        "parts": result["parts"], "components": result["components_total"],
        "elapsed_ms": round(float(result["elapsed_ms"]), 3),
        "states": states,
        "structural_status": {c: states[c] for c in STRUCTURAL_CODES},
        "structural_fail_codes": [c for c in STRUCTURAL_CODES if states[c] == "fail"],
        "structural_not_applicable_codes": [c for c in STRUCTURAL_CODES if states[c] == "not_applicable"],
        "structural_pass_codes": [c for c in STRUCTURAL_CODES if states[c] == "pass"],
        "applicability": support["evidence"].get("applicability"),
        "selected_bearing": bearing["evidence"].get("selected"),
        "bearing_group": support["evidence"].get("bearing_group"),
        "supports": support["evidence"].get("supports"),
        "gaps": conn["evidence"].get("gaps"),
        "wall_measurement_status": wall["evidence"].get("measurement_status"),
        "wall_min_ratio": wall["evidence"].get("min_ratio"),
        "wall_coverage": wall["evidence"].get("measurement_coverage"),
        "wall_status": wall["status"],
        "support_uncertainty": support.get("uncertainty", []),
        "non_structural_fail_codes": [c for c in STATUS_CODES
                                      if states.get(c) == "fail" and c not in STRUCTURAL_CODES],
    }


def known_regression(known_root):
    rows = {}
    for c in KNOWN_COURSES:
        res = analyze_output_dir(known_root / c / "output" / c)
        s = summarize_course(res)
        rows[c] = {
            "structural_fail_codes": s["structural_fail_codes"],
            "structural_not_applicable_codes": s["structural_not_applicable_codes"],
            "structural_pass_codes": s["structural_pass_codes"],
            "states": s["states"],
        }
    fails = sum(len(r["structural_fail_codes"]) for r in rows.values())
    return {"rows": rows, "structural_fail_total": fails,
            "models_with_structural_failures": [c for c, r in rows.items() if r["structural_fail_codes"]]}


def render_markdown(report):
    S = report["summary"]
    L = [
        "# 零规则第八轮：未见模型盲测与结构检查适用边界 / Zero-rule round-8 unseen-model audit",
        "",
        "本轮首次在未参与零规则设计与调参的真实课程模型上运行检测器：`cable-tray`（单件封闭薄壳理线槽）、`dual-axis-lamp`（底座+立柱+旋转灯头）、`folding-stand`（底板+铰链圆柱+立板）。仍为零训练、无对象名/课程 ID、无阈值调整、`mode=shadow, blocking=false`。",
        "",
        "## 1. 盲测暴露的问题",
        "",
        f"第六/七轮基线 `{ROUND7_BASELINE['commit']}` 在这 3 个未见模型上各产生 **3 个结构性 fail**（`support_structure` / `grounding` / `part_connection`），合计 **{ROUND7_BASELINE['structural_failures_total']}** 个。",
        "原因不是几何断裂，而是：选中的水平板本身就是场景最低（接地）构件，下面根本没有独立支撑件。原实现把“没有可检查的独立支撑”误判成“支撑结构失败”。",
        "",
        "## 2. 修复后的适用性判定",
        "",
        "当且仅当 `bearing` 非空、`support_groups` 为空，且承载板底面与场景地面高度差在 `ground_tolerance` 内时，三项结构检查显式输出 `not_applicable`，并在 `evidence.applicability` 记录 `bearing_is_ground_contact_without_separate_supports`。有独立支撑但断裂/悬空的模型仍走原有 `fail` 路径。",
        "",
        "| 模型 | 部件数 | 修复前结构性 fail | 修复后 fail | 修复后 not_applicable | 适用性原因 | 其他 fail |",
        "|---|---:|---:|---:|---:|---|---|",
    ]
    for c in BLIND_COURSES:
        r = report["blind"][c]
        L.append(f"| {c} | {r['parts']} | 3 | {len(r['structural_fail_codes'])} | "
                 f"{len(r['structural_not_applicable_codes'])} | `{r['applicability']}` | "
                 f"{', '.join(r['non_structural_fail_codes']) or '-'} |")
    L += [
        "",
        f"- 未见模型结构性 fail 合计：**{S['blind_structural_fail_total']}**（基线 9）",
        f"- 未见模型结构性 not_applicable 合计：**{S['blind_structural_na_total']}**",
        f"- `cable-tray` 壁厚测量仍为 `{report['blind']['cable-tray']['wall_status']}`（min_ratio={report['blind']['cable-tray']['wall_min_ratio']}），这是数值薄壳告警，未通过调阈值消除。",
        "",
        "## 3. 三模型逐项状态",
        "",
        "| 模型 | base | thickness | wall | bearing | support | grounding | connection |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for c in BLIND_COURSES:
        st = report["blind"][c]["states"]
        L.append("| " + c + " | " + " | ".join(st[k] for k in STATUS_CODES) + " |")
    L += [
        "",
        "## 4. 已知 8 门课程回归",
        "",
        f"- 已知课程结构性 fail 合计：**{report['known_regression']['structural_fail_total']}**",
        f"- 出现结构性 fail 的已知模型：`{report['known_regression']['models_with_structural_failures']}`",
        "",
        "| 模型 | 结构性 pass | 结构性 not_applicable | 结构性 fail |",
        "|---|---|---|---|",
    ]
    for c, r in report["known_regression"]["rows"].items():
        L.append(f"| {c} | {','.join(r['structural_pass_codes']) or '-'} | "
                 f"{','.join(r['structural_not_applicable_codes']) or '-'} | "
                 f"{','.join(r['structural_fail_codes']) or '-'} |")
    L += [
        "",
        "## 5. 剩余边界",
        "",
        "- 本轮只处理“承载板自身接地、无独立支撑可查”的适用性误判；没有实现焊接一体网格内部结构分割。",
        "- `bearing_surface` 仍会把接地底板识别为水平承载候选（`pass` + 后续结构检查 `not_applicable`），没有推断“底座/桌面”设计角色。",
        "- 固定世界 up 与体坐标固有结构关系仍未拆成双帧；悬挂结构现在会落入 `not_applicable` 而非被误报为 fail，但仍未被识别为受拉支撑。",
        f"- 阈值快照：L1 `{report['thresholds']['l1']}` / L2 `{report['thresholds']['l2']}`；禁止词命中 {len(report['forbidden_token_hits'])}。",
        "",
        "复现：",
        "",
        "```bash",
        f"python3 scripts/zero_rule_unseen_model_audit.py --base-root {report['base_root']} --known-root {report['known_root']} --write",
        "python3 -m unittest tests.test_zero_rule_round8 tests.test_zero_rule_round6 tests.test_zero_rule_round7",
        "python3 run_tests.py --fast",
        "```",
    ]
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-root", default="/tmp/zero_round8")
    ap.add_argument("--known-root", default="/tmp/zero_round4")
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    base_root, known_root = Path(args.base_root), Path(args.known_root)
    _ensure_exports(base_root, BLIND_COURSES)
    _ensure_exports(known_root, KNOWN_COURSES)
    blind = {}
    for c in BLIND_COURSES:
        blind[c] = summarize_course(analyze_output_dir(base_root / c / "output" / c))
    known = known_regression(known_root)
    hashed = list(DETECTOR_SOURCES) + ["scripts/zero_rule_shadow.py",
                                       "scripts/zero_rule_unseen_model_audit.py"]
    code_hashes = {}
    for rel in hashed:
        fp = ROOT / rel
        if fp.exists():
            code_hashes[rel] = hashlib.sha256(fp.read_bytes()).hexdigest()
    detector_text = "\n".join((ROOT / rel).read_text(encoding="utf-8")
                              for rel in DETECTOR_SOURCES if (ROOT / rel).exists())
    report = {
        "schema": 1,
        "purpose": "zero-rule round-8 unseen-model blind audit and structural applicability guard",
        "training": "none", "mode": "shadow", "blocking": False,
        "base_root": str(base_root), "known_root": str(known_root),
        "round7_baseline": ROUND7_BASELINE,
        "tested_code_sha256": code_hashes,
        "forbidden_token_hits": [t for t in FORBIDDEN_TOKENS if t in detector_text],
        "thresholds": {
            "l1": {"PLATE_ASPECT_MAX": zl1.PLATE_ASPECT_MAX,
                   "THIN_ASPECT_MIN": zl1.THIN_ASPECT_MIN,
                   "HORIZONTAL_PLATE_MAX": zl1.HORIZONTAL_PLATE_MAX,
                   "THIN_WALL_RATIO_MIN": zl1.THIN_WALL_RATIO_MIN,
                   "COMPOSITE_CONTACT_FRAC": zl1.COMPOSITE_CONTACT_FRAC},
            "l2": {"GROUND_FRAC": zl2.GROUND_FRAC, "CONTACT_FRAC": zl2.CONTACT_FRAC,
                   "NEAR_GAP_FACTOR": zl2.NEAR_GAP_FACTOR},
        },
        "blind": blind,
        "known_regression": known,
        "summary": {
            "blind_structural_fail_total": sum(len(v["structural_fail_codes"]) for v in blind.values()),
            "blind_structural_na_total": sum(len(v["structural_not_applicable_codes"]) for v in blind.values()),
        },
    }
    if args.write:
        (ROOT / "docs/archive/zero-rule-line/zero-rule-unseen-model-audit.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        (ROOT / "docs/archive/zero-rule-line/zero-rule-unseen-model-audit.md").write_text(
            render_markdown(report), encoding="utf-8")
    print(f"blind structural fail {report['summary']['blind_structural_fail_total']}/9; "
          f"na {report['summary']['blind_structural_na_total']}; "
          f"known structural fail {known['structural_fail_total']}; "
          f"forbidden {len(report['forbidden_token_hits'])}")


if __name__ == "__main__":
    main()
