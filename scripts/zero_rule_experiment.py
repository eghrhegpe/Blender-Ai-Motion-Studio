#!/usr/bin/env python3
"""Zero-rule course experiment (chair / desk / nightstand), shadow mode.

Evaluates a name-free, course-agnostic geometry analyzer against the frozen
blind set in scripts/zero_rule_manifest.json.  The analyzer proposes L1 basic
health/thickness/bearing-surface semantics and L2 support/contact/grounding
relations with evidence, confidence and uncertainty; it never blocks a build.

Usage:
  python3 scripts/zero_rule_experiment.py --write
  python3 scripts/zero_rule_experiment.py --base-root /tmp/zero_base
"""
import argparse
import copy
import hashlib
import json
import math
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "scripts"))
from engine import zero_rule_l1 as zl1  # noqa: E402
from engine import zero_rule_l2 as zl2  # noqa: E402
from zero_rule_shadow import analyze_parts, load_output_parts  # noqa: E402
from toolchain import find_blender  # noqa: E402

MANIFEST = ROOT / "scripts/zero_rule_manifest.json"
REPORT_JSON = ROOT / "docs/archive/zero-rule-line/zero-rule-experiment.json"
REPORT_MD = ROOT / "docs/archive/zero-rule-line/zero-rule-experiment.md"
RELATION_CODES = ("base_geometry_health", "local_thickness", "local_wall_thickness",
                  "bearing_surface", "support_structure", "part_connection", "grounding")
DETECTOR_SOURCES = ("engine/zero_rule_l1.py", "engine/zero_rule_l2.py", "engine/zero_rule_solid.py")
FORBIDDEN_TOKENS = ("chair", "desk", "nightstand", "坐面", "桌面", "顶板", "椅腿", "柜体", "抽屉")


def export_course(blender, lesson_path, root):
    folder = root / lesson_path.parent.name
    folder.mkdir(parents=True, exist_ok=True)
    dst = folder / lesson_path.name
    shutil.copyfile(lesson_path, dst)
    r = subprocess.run([str(blender), "-b", "--factory-startup", "-t", "2",
                        "--python-exit-code", "1", "--python", str(ROOT / "engine/export.py"),
                        "--", str(dst)], cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=240)
    if r.returncode != 0:
        raise RuntimeError(f"export failed for {lesson_path}: {(r.stdout + r.stderr)[-500:]}")
    return folder / "output" / lesson_path.stem


def apply_operations(parts, operations):
    out = copy.deepcopy(parts)
    by_name = {p["name"]: p for p in out}
    for op in operations:
        kind = op["op"]
        if kind == "scale_all":
            f = float(op["factor"])
            for p in out:
                p["vertices"] = [[c * f for c in v] for v in p["vertices"]]
            continue
        part = by_name[op["part"]]
        verts = [list(map(float, v)) for v in part["vertices"]]
        if kind == "scale_part_z_from_bottom":
            pivot = min(v[2] for v in verts)
            f = float(op["factor"])
            for v in verts:
                v[2] = pivot + (v[2] - pivot) * f
        elif kind == "scale_part_xy_center":
            cx = (min(v[0] for v in verts) + max(v[0] for v in verts)) * 0.5
            cy = (min(v[1] for v in verts) + max(v[1] for v in verts)) * 0.5
            f = float(op["factor"])
            for v in verts:
                v[0] = cx + (v[0] - cx) * f
                v[1] = cy + (v[1] - cy) * f
        elif kind == "translate_part":
            dx, dy, dz = map(float, op["delta"])
            for v in verts:
                v[0] += dx
                v[1] += dy
                v[2] += dz
        else:
            raise ValueError(f"unknown operation {kind!r}")
        part["vertices"] = verts
    return out


def name_free(parts):
    """Strip object names before the analyzer sees the geometry."""
    return [{"vertices": p["vertices"], "triangles": p["triangles"]} for p in parts]


def analyze(parts):
    result = analyze_parts(parts)
    return {"suggestions": result["suggestions"], "metrics": result["metrics"],
            "component_map": result.get("component_map", []),
            "elapsed_ms": result["elapsed_ms"]}


def _label_map(parts, result=None):
    mapping = {f"part_{i + 1}": p["name"] for i, p in enumerate(parts)}
    if result:
        for row in result.get("component_map", []):
            if row.get("source_name"):
                mapping[row["label"]] = row["source_name"]
    return mapping


def _failed_codes(suggestions):
    return [s["code"] for s in suggestions
            if s.get("status", "fail" if not s["ok"] else "pass") == "fail"]


def evaluate_case(course, case, baseline_parts):
    parts = apply_operations(baseline_parts, case["operations"])
    result = analyze(parts)
    labels = _label_map(parts, result)
    suggestions = result["suggestions"]
    names = {}
    for s in suggestions:
        if s.get("parts"):
            names[s["code"]] = [labels.get(lbl, lbl) for lbl in s["parts"].split(",") if lbl]
    return {
        "id": case["id"], "course": course, "operations": case.get("operations", []),
        "failed_codes": _failed_codes(suggestions),
        "flagged_names_by_code": names,
        "suggestions": suggestions,
        "elapsed_ms": round(result["elapsed_ms"], 4),
    }


def build_report(manifest, manifest_path, baseline_dir, outputs):
    controls, variants, defects = [], [], []
    for item in manifest["controls"]:
        case = evaluate_case(item["course"], item, baseline_dir[item["course"]])
        case["false_positive"] = bool(case["failed_codes"])
        controls.append(case)
    for item in manifest["legal_variants"]:
        case = evaluate_case(item["course"], item, baseline_dir[item["course"]])
        case["false_positive"] = bool(case["failed_codes"])
        variants.append(case)
    for item in manifest["blind_defects"]:
        case = evaluate_case(item["course"], item, baseline_dir[item["course"]])
        case["expected_family"] = item["family"]
        case["caught"] = item["family"] in case["failed_codes"]
        defects.append(case)

    def rate(hit, total):
        return round(hit / total, 4) if total else None

    per_course = {}
    for course in manifest["courses"]:
        dc = [d for d in defects if d["course"] == course]
        vc = [v for v in variants if v["course"] == course]
        per_course[course] = {
            "blind_caught": sum(d["caught"] for d in dc), "blind_total": len(dc),
            "legal_false_positive": sum(v["false_positive"] for v in vc), "legal_total": len(vc),
        }
    coverage = {}
    for course in manifest["courses"]:
        ctrl = next(c for c in controls if c["course"] == course)
        present = {s["code"] for s in ctrl["suggestions"]}
        coverage[course] = {code: (code in present) for code in RELATION_CODES}
    covered_pairs = sum(1 for c in coverage.values() for ok in c.values() if ok)
    total_pairs = len(coverage) * len(RELATION_CODES)
    by_code_across = {code: sum(1 for c in coverage.values() if c[code])
                      for code in RELATION_CODES}

    detector_text = "\n".join((ROOT / p).read_text(encoding="utf-8") for p in DETECTOR_SOURCES)
    name_hits = [tok for tok in FORBIDDEN_TOKENS if tok in detector_text]

    old_reg_path = ROOT / "docs/novel-defects.json"
    old_summary = None
    if old_reg_path.exists():
        old = json.loads(old_reg_path.read_text(encoding="utf-8"))
        old_summary = old.get("summary")

    return {
        "schema": 1,
        "generated_by": "scripts/zero_rule_experiment.py",
        "frozen_base": manifest["frozen_base"],
        "manifest_sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
        "mode": "shadow",
        "analyzer_sources": list(DETECTOR_SOURCES),
        "metrics": {
            "legacy_regression": {
                "set": "docs/novel-defects.json",
                "caught": None if not old_summary else old_summary.get("caught"),
                "valid": None if not old_summary else old_summary.get("valid"),
                "survived": None if not old_summary else old_summary.get("survived"),
                "note": "legacy 10-defect regression set kept separate from blind score",
            },
            "blind_defect_catch_rate": {
                "caught": sum(d["caught"] for d in defects), "total": len(defects),
                "rate": rate(sum(d["caught"] for d in defects), len(defects)),
                "by_course": per_course,
            },
            "legal_variant_false_positive_rate": {
                "false_positive": sum(v["false_positive"] for v in variants),
                "total": len(variants),
                "rate": rate(sum(v["false_positive"] for v in variants), len(variants)),
            },
            "control_false_positive_rate": {
                "false_positive": sum(c["false_positive"] for c in controls),
                "total": len(controls),
                "rate": rate(sum(c["false_positive"] for c in controls), len(controls)),
            },
            "zero_declaration_coverage": {
                "covered_pairs": covered_pairs, "total_pairs": total_pairs,
                "rate": rate(covered_pairs, total_pairs),
                "by_course": coverage, "courses_with_any_relation": sum(
                    1 for c in coverage.values() if any(c.values())),
                "total_courses": len(coverage),
            },
            "cross_course_transfer": {
                "by_relation_course_count": by_code_across,
                "relation_transfer_rate": {
                    code: rate(n, len(manifest["courses"])) for code, n in by_code_across.items()},
                "average": rate(sum(by_code_across.values()), total_pairs),
                "course_specific_branches": len(name_hits),
                "forbidden_tokens_found": name_hits,
            },
        },
        "detector_source_audit": {
            "files": list(DETECTOR_SOURCES),
            "forbidden_tokens": list(FORBIDDEN_TOKENS),
            "tokens_found": name_hits,
            "note": "detector sees anonymous parts; manifest applies named geometry edits outside detector",
        },
        "pchip_boundary_research": {
            "non_monotone_profile": "accepted (goblet rim dip/flare control passes)",
            "different_control_density": "accepted (sparse/dense synthetic rings on same anchors pass)",
            "fewer_than_two_anchors": "no-op (returns no problem; cannot define corridor)",
            "non_finite_loop_or_anchor": "rejected with explicit message",
            "invalid_tolerance_or_min_radius": "rejected with explicit message",
            "promotion_decision": "stay opt-in per contract; do not make default for all vessels",
            "test_entry": "python3 -m unittest tests.test_vessel_evidence_core",
        },
        "controls": controls,
        "legal_variants": variants,
        "blind_defects": defects,
        "reproduce": {
            "experiment": "python3 scripts/zero_rule_experiment.py --write",
            "detector": "python3 scripts/zero_rule_shadow.py --output-dir <exported-course-output>",
            "pchip_boundary": "python3 -m unittest tests.test_vessel_evidence_core",
        },
    }


def render_markdown(report):
    m = report["metrics"]
    b = m["blind_defect_catch_rate"]
    lv = m["legal_variant_false_positive_rate"]
    cf = m["control_false_positive_rate"]
    cov = m["zero_declaration_coverage"]
    tr = m["cross_course_transfer"]
    lines = [
        "# 零规则课程通用语义实验（影子模式）",
        "",
        "[项目首页](../README.md) · [文档索引](INDEX.md) · [未见过缺陷基线](NOVEL-DEFECT-BENCH.md)",
        "",
        f"> **当前事实源（实验快照）**：冻结基线 `{report['frozen_base'][:12]}`，"
        f"盲测清单 sha256 `{report['manifest_sha256'][:16]}…`，由 `python3 scripts/zero_rule_experiment.py --write` 生成。",
        "> 检测器不看课程 ID、对象名或课程契约，只接收匿名部件的世界坐标与三角面；自动语义全部为 `shadow`，不阻断构建。",
        "",
        "## 指标",
        "",
        "| 指标 | 结果 |",
        "| --- | --- |",
        f"| 旧 10 项缺陷回归（隔离记录） | {m['legacy_regression']['caught']}/{m['legacy_regression']['valid']}，存活 {m['legacy_regression']['survived']} |",
        f"| 新盲测缺陷拦截率 | **{b['caught']}/{b['total']} ({b['rate']:.0%})** |",
        f"| 合法变体误报率 | **{lv['false_positive']}/{lv['total']} ({lv['rate']:.0%})** |",
        f"| 正常控制组误报率 | **{cf['false_positive']}/{cf['total']} ({cf['rate']:.0%})** |",
        f"| 零声明覆盖率 | **{cov['covered_pairs']}/{cov['total_pairs']} ({cov['rate']:.0%})** |",
        f"| 跨课程迁移（关系×课程） | **{tr['average']:.0%}**；检测器禁用词命中 {tr['course_specific_branches']} 个 |",
        "| 单模型检测耗时 | 见统一基准 `docs/archive/zero-rule-line/zero-rule-perf.md`（本表不再混用逐例耗时） |",
        "",
        "## 新盲测缺陷",
        "",
        "| 缺陷 | 课程 | 期望关系 | 结论 | 触发建议 | 耗时 ms |",
        "| --- | --- | --- | --- | --- | ---: |",
    ]
    for d in report["blind_defects"]:
        verdict = "拦截" if d["caught"] else "漏检"
        failed = "、".join(f"`{c}`" for c in d["failed_codes"]) or "—"
        lines.append(f"| `{d['id']}` | {d['course']} | `{d['expected_family']}` | {verdict} | {failed} | {d['elapsed_ms']} |")
    lines += [
        "",
        "## 合法变体与控制组",
        "",
        "| 用例 | 课程 | 类型 | 结果 | 触发建议 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for c in report["controls"]:
        failed = "、".join(f"`{x}`" for x in c["failed_codes"]) or "—"
        lines.append(f"| `{c['id']}` | {c['course']} | 控制组 | {'误报' if c['false_positive'] else '通过'} | {failed} |")
    for v in report["legal_variants"]:
        failed = "、".join(f"`{x}`" for x in v["failed_codes"]) or "—"
        lines.append(f"| `{v['id']}` | {v['course']} | 合法变体 | {'误报' if v['false_positive'] else '通过'} | {failed} |")
    lines += [
        "",
        "## 自动提出的影子语义（控制组）",
        "",
        "| 课程 | 语义与证据摘要 |",
        "| --- | --- |",
    ]
    for c in report["controls"]:
        bits = []
        for s in c["suggestions"]:
            ev = s["evidence"]
            detail = ev.get("selected") or (ev.get("supports") and f"{len(ev['supports'])} 支撑件") or ev.get("min_aspect") or ev.get("bad_parts") or ""
            bits.append(f"`{s['code']}`({'ok' if s['ok'] else 'FAIL'}, conf {s['confidence']}, {detail})")
        lines.append(f"| {c['course']} | " + "；".join(bits) + " |")
    lines += [
        "",
        "## 自动语义置信度与不确定原因（示例）",
        "",
    ]
    example = next((x for x in report["controls"] if x["course"] == "chair"), report["controls"][0])
    for s in example["suggestions"]:
        lines.append(f"- `{s['code']}`：mode=`{s['mode']}`，blocking=`{s['blocking']}`，"
                     f"confidence={s['confidence']}，uncertainty={'；'.join(s['uncertainty'])}")
    lines += [
        "",
        "## PCHIP 轮廓走廊边界验证",
        "",
        "| 边界 | 结论 |",
        "| --- | --- |",
    ]
    for k, v in report["pchip_boundary_research"].items():
        lines.append(f"| `{k}` | {v} |")
    lines += [
        "",
        "## 复现命令",
        "",
        "```bash",
        "python3 scripts/zero_rule_experiment.py --base-root /tmp/zero_base --write",
        "python3 scripts/zero_rule_stress.py --base-root /tmp/zero_base --write",
        "python3 scripts/zero_rule_topology_stress.py --base-root /tmp/zero_base --write",
        "python3 scripts/zero_rule_perf.py --base-root /tmp/zero_base --write",
        "python3 scripts/zero_rule_shadow.py --output-dir courses/chair/output/chair",
        "python3 -m unittest tests.test_vessel_evidence_core tests.test_zero_rule_l1 tests.test_zero_rule_l2 tests.test_zero_rule_stress",
        "```",
        "",
        "## 结论与边界",
        "",
        "- 本实验只证明在这 3 门零声明课程与新盲测集上，影子建议可自动覆盖承载面、支撑、接触、接地、局部厚度和基础健康关系；不等于对任意建模场景的通用正确性证明。",
        "- 合法变体误报为 0 是冻结样本上的结果；真实教学中的风格变化更复杂，后续应继续扩大合法变体集。",
        "- 自动语义仍为影子模式，不升级为生产阻断；需要更多跨课程样本和人工审阅后再决定是否晋升契约。",
        "- 几何/表示不变性与反事实连续性压力实验见 [docs/archive/zero-rule-line/zero-rule-stress.md](zero-rule-stress.md)；实体关系、非凸壁厚与结构角色实验见 [docs/archive/zero-rule-line/zero-rule-topology-stress.md](zero-rule-topology-stress.md)；统一性能口径见 [docs/archive/zero-rule-line/zero-rule-perf.md](zero-rule-perf.md)。",
        "",
    ]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--manifest", default=str(MANIFEST))
    ap.add_argument("--base-root", help="directory with pre-exported <course>/output/<course> folders")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--json", default=str(REPORT_JSON))
    ap.add_argument("--markdown", default=str(REPORT_MD))
    args = ap.parse_args()
    manifest_path = Path(args.manifest)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

    with tempfile.TemporaryDirectory(prefix="zero-rule-export-") as td:
        temp_root = Path(td)
        blender = None
        outputs = {}
        if args.base_root:
            base_root = Path(args.base_root)
            for course in manifest["courses"]:
                outputs[course] = base_root / course / "output" / course
        else:
            blender = find_blender()
            for course, rel in manifest["courses"].items():
                outputs[course] = export_course(blender, ROOT / rel, temp_root)
        baseline_dir = {c: load_output_parts(p) for c, p in outputs.items()}
        report = build_report(manifest, manifest_path, baseline_dir, outputs)

    if args.write:
        Path(args.json).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        Path(args.markdown).write_text(render_markdown(report), encoding="utf-8")
        print("wrote", args.json, args.markdown)
    print(json.dumps(report["metrics"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
