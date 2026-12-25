#!/usr/bin/env python3
"""Cross-course geometry semantics ledger (static, stdlib only).

Answers one question before adding new geometry rules: *which geometric
semantics do the courses actually declare, in which layer, and where is a
semantic only asserted by a single course or not at all?*

The ledger reads declarations that already exist; it adds no schema and does
not run Blender:

* ``lesson``    chapter-level ``expect`` and assembly ``relations`` in
                  ``courses/<id>/<id>.json``
* ``step``      step-level ``expect`` (selection cardinality / ring geometry)
* ``judgment``  declarative probes in ``courses/<id>/judgment.json``
* ``structure`` ``scripts/course_structure_contracts.json``
* ``vessel``    ``CONTRACT`` literals in ``courses/<id>/vessel_evidence.py``
                (parsed with ``ast.literal_eval``, never imported)

Usage:
  python3 tools/semantics_ledger.py                 # print summary
  python3 tools/semantics_ledger.py --write         # refresh docs ledger files
  python3 tools/semantics_ledger.py --json out.json --markdown out.md
"""
import argparse
import ast
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import course_catalog  # noqa: E402

LEDGER_JSON = "docs/semantics-ledger.json"
LEDGER_MD = "docs/SEMANTICS-LEDGER.md"

SEMANTICS = (
    ("envelope", "尺寸包络", "物体/整体包围盒尺寸与上限"),
    ("placement", "中心定位", "包围盒中心与平移位置"),
    ("symmetry", "镜像对称", "指定轴的镜像最近点误差"),
    ("profile", "轮廓比例", "腰比、缺口深度、细梗收腰等轮廓比例"),
    ("modifier_stack", "修改器栈", "按顺序的修改器类型列表"),
    ("ray_section", "射线截面", "沿指定射线的命中距离列表（净空/壁厚/开口）"),
    ("topology", "闭合与流形拓扑", "连通分量、边界环数、Euler、非流形边、亏格/闭合"),
    ("self_intersection", "自相交", "非相邻三角面相交对数"),
    ("opening_loop", "开口环签名", "边界环边数、跨度、中心、朝向法线与面内扭转"),
    ("seam", "焊缝密度", "镜像中线薄带内的顶点密度"),
    ("shell", "薄壳壁厚", "实体化厚度、壳中位厚度、真实最小壁厚与径向壁厚"),
    ("cavity", "空腔容积", "内底位置、封盖后闭环、容积与独立积分交叉校验"),
    ("control_cage", "控制笼与语义环", "修改器前控制环的数量、闭合性、路径邻接与语义环位置"),
    ("contact", "落地接触", "杯脚接触带、落地平坦半径与高度下沉"),
    ("assembly", "装配表面关系", "同章对象表面最小距离：contact 接触 / gap 预期间隙 / clearance 安全间隙"),
    ("selection", "步骤选择意图", "步骤完成时选中的边/点/面数量、环半径/高度与选区跨度比"),
)

SOURCE_LABELS = {
    "lesson": "章节 expect / relations",
    "step": "步骤 expect",
    "judgment": "判断卡探针",
    "structure": "结构契约",
    "vessel": "器皿契约",
}
MARK = {"lesson": "L", "step": "S", "judgment": "J", "structure": "C", "vessel": "V"}

LESSON_KEYS = {
    "size": "envelope",
    "center": "placement",
    "symmetric": "symmetry",
    "waist": "profile",
    "notch": "profile",
    "modifiers": "modifier_stack",
    "rays": "ray_section",
    "topology": "topology",
}
TOPOLOGY_SUBKEYS = {"self_intersections": "self_intersection"}
STEP_KEYS = {"edges", "verts", "faces", "radius", "height", "selection_world_span_ratio"}
JUDGMENT_KEYS = {
    "loops": "opening_loop",
    "waist": "profile",
    "seam": "seam",
    "components": "topology",
    "thickness": "shell",
}
STRUCTURE_KEYS = {
    "topology": "topology",
    "modifier_types": "modifier_stack",
    "symmetric": "symmetry",
    "bbox_size": "envelope",
    "self_intersections": "self_intersection",
    "thin_shell": "shell",
    "shell_median_m": "shell",
}
VESSEL_KEYS = {
    "rays": ("ray_section", "cavity"),
    "wall": ("shell",),
    "cavity": ("cavity",),
    "loops": ("control_cage",),
    "stem_waist": ("profile",),
    "foot": ("contact",),
    "overall": ("envelope",),
}


def _courses(root, extra=()):
    out = []
    for path in course_catalog.source_paths(root / "courses", extra=extra):
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data.get("chapters"), list):
            continue
        out.append((path.parent.name, data, path.parent))
    return out


def _add(declared, course, semantic, source):
    declared.setdefault(course, {}).setdefault(semantic, set()).add(source)


def _lesson_layers(course, data, declared):
    # Procedural chapters use inclusive event ranges, not DSL instructions.
    if data.get("kind") == "procedural":
        return
    for chapter in data.get("chapters", []):
        if chapter.get("relations"):
            _add(declared, course, "assembly", "lesson")
        for name, spec in (chapter.get("expect") or {}).items():
            if not isinstance(spec, dict):
                continue
            for key in spec:
                target = LESSON_KEYS.get(key)
                if target:
                    _add(declared, course, target, "lesson")
            topo = spec.get("topology")
            if isinstance(topo, dict):
                for sub in topo:
                    target = TOPOLOGY_SUBKEYS.get(sub)
                    if target:
                        _add(declared, course, target, "lesson")
        for step in chapter.get("steps", []):
            expect = step.get("expect")
            if not isinstance(expect, dict):
                continue
            if STEP_KEYS.intersection(expect):
                _add(declared, course, "selection", "step")


def _judgment_layers(course_dir, declared):
    path = course_dir / "judgment.json"
    if not path.exists():
        return
    course = course_dir.name
    data = json.loads(path.read_text(encoding="utf-8"))
    for probe in (data.get("probes") or {}).values():
        if not isinstance(probe, dict):
            continue
        for key in probe:
            target = JUDGMENT_KEYS.get(key)
            if target:
                _add(declared, course, target, "judgment")
        for loop_sig in probe.get("loops") or []:
            if isinstance(loop_sig, dict) and ({"normal", "twist"} & set(loop_sig)):
                _add(declared, course, "opening_loop", "judgment")


def _structure_layers(root, declared, course_ids=None):
    path = root / "scripts/course_structure_contracts.json"
    if not path.exists():
        return
    data = json.loads(path.read_text(encoding="utf-8"))
    for course, contract in data.items():
        if course_ids is not None and course not in course_ids:
            continue
        for spec in (contract.get("objects") or {}).values():
            for key in spec:
                target = STRUCTURE_KEYS.get(key)
                if target:
                    _add(declared, course, target, "structure")
            if isinstance(spec.get("pre_solidify"), dict):
                _add(declared, course, "topology", "structure")
                if "boundary_loop_count" in spec["pre_solidify"]:
                    _add(declared, course, "opening_loop", "structure")


def _vessel_contract(course_dir):
    """Read the literal CONTRACT dict without importing course code."""
    path = course_dir / "vessel_evidence.py"
    if not path.exists():
        return None
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except SyntaxError:
        return None
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        if not any(isinstance(t, ast.Name) and t.id == "CONTRACT" for t in node.targets):
            continue
        try:
            value = ast.literal_eval(node.value)
        except (ValueError, SyntaxError):
            return None
        return value if isinstance(value, dict) else None
    return None


def _vessel_layers(root, declared, course_ids=None):
    for course_dir in sorted((root / "courses").iterdir()):
        if not course_dir.is_dir():
            continue
        if course_ids is not None and course_dir.name not in course_ids:
            continue
        contract = _vessel_contract(course_dir)
        if not contract:
            continue
        # validate_vessel() always enforces closedness, single component, orientation,
        # genus-0 and self-intersection before the literal CONTRACT thresholds apply.
        for target in ("topology", "self_intersection"):
            _add(declared, course_dir.name, target, "vessel")
        for key in contract:
            for target in VESSEL_KEYS.get(key, ()):
                _add(declared, course_dir.name, target, "vessel")


def build_ledger(root=ROOT, extra_courses=()):
    courses = _courses(root, extra=extra_courses)
    course_ids = {cid for cid, _, _ in courses}
    declared = {}
    course_meta = {}
    for cid, data, folder in courses:
        procedural = data.get("kind") == "procedural"
        course_meta[cid] = {
            "title": data.get("title", cid),
            "steps": data["source"]["steps"] if procedural else sum(len(ch.get("steps", [])) for ch in data.get("chapters", [])),
            "chapters": len(data.get("chapters", [])),
            **({"kind": "procedural"} if procedural else {}),
        }
        _lesson_layers(cid, data, declared)
        _judgment_layers(folder, declared)
    _structure_layers(root, declared, course_ids)
    _vessel_layers(root, declared, course_ids)

    ids = [item[0] for item in SEMANTICS]
    rows = []
    for cid in sorted(course_meta):
        cells = {sid: sorted(declared.get(cid, {}).get(sid, ())) for sid in ids}
        layers = {name: sorted({sid for sid in ids if name in cells[sid]}) for name in SOURCE_LABELS}
        rows.append({
            "id": cid,
            **course_meta[cid],
            "declared": {sid: cells[sid] for sid in ids if cells[sid]},
            "missing": [sid for sid in ids if not cells[sid]],
            "layers": layers,
        })

    per_semantic = {}
    for sid, label, desc in SEMANTICS:
        users = [row["id"] for row in rows if sid in row["declared"]]
        per_semantic[sid] = {"label": label, "description": desc, "courses": users}
    shared = [sid for sid in ids if len(per_semantic[sid]["courses"]) >= 2]
    single = [sid for sid in ids if len(per_semantic[sid]["courses"]) == 1]
    uncovered = [sid for sid in ids if not per_semantic[sid]["courses"]]
    layer_courses = {
        name: sorted(row["id"] for row in rows if row["layers"][name]) for name in SOURCE_LABELS
    }
    summary = {
        "courses": len(rows),
        "semantics": len(ids),
        "shared_semantics": shared,
        "single_course_semantics": {
            sid: per_semantic[sid]["courses"] for sid in single},
        "uncovered_semantics": uncovered,
        "courses_without_lesson_expect": [
            row["id"] for row in rows if "lesson" not in row["layers"] or not row["layers"]["lesson"]],
        "courses_without_topology_rule": [
            row["id"] for row in rows
            if "topology" not in row["declared"] and "self_intersection" not in row["declared"]],
        "layer_courses": layer_courses,
        "layer_coverage": {name: len(layer_courses[name]) for name in SOURCE_LABELS},
    }
    return {
        "schema": 1,
        "generated_by": "tools/semantics_ledger.py",
        "sources": SOURCE_LABELS,
        "semantics": [
            {"id": sid, "label": label, "description": desc,
             "courses": per_semantic[sid]["courses"]} for sid, label, desc in SEMANTICS],
        "courses": rows,
        "summary": summary,
    }


def render_markdown(ledger):
    rows = ledger["courses"]
    summary = ledger["summary"]
    ids = [item["id"] for item in ledger["semantics"]]
    header = "| 语义 | " + " | ".join(row["id"] for row in rows) + " | 课程数 |"
    sep = "| --- | " + " | ".join(":-:" for _ in rows) + " | ---: |"
    lines = [
        "# 跨课程几何语义台账",
        "",
        "[项目首页](../README.md) · [文档索引](INDEX.md) · [架构边界](ARCHITECTURE.md)",
        "",
        "> **当前事实源（自动生成）**：由统一契约 `python3 scripts/doc_contract.py --write`（底层 `tools/semantics_ledger.py`）从 `courses/manifest.json` 选定课程 JSON、",
        "> `judgment.json`、`scripts/course_structure_contracts.json` 与 `vessel_evidence.py` 的 `CONTRACT`",
        "> 静态汇总；`tests/test_semantics_ledger.py` 校验本文件与生成结果一致。不新增契约 schema，不运行 Blender。",
        "",
        "## 读法",
        "",
        "每格字母表示该课程在哪一层声明了这种语义：",
        "",
        "- `L` 章节级 `expect`（`" + SOURCE_LABELS["lesson"] + "`，由 `engine/check.py` 校验）",
        "- `S` 步骤级 `expect`（`" + SOURCE_LABELS["step"] + "`，选择数量/环几何/选区跨度比）",
        "- `J` 判断卡探针（`" + SOURCE_LABELS["judgment"] + "`，`scripts/loop_probe.py`）",
        "- `C` 结构契约（`" + SOURCE_LABELS["structure"] + "`，`engine/geometry_intent.py`）",
        "- `V` 器皿证据契约（`" + SOURCE_LABELS["vessel"] + "`，`courses/*/vessel_evidence.py`）",
        "",
        "## 语义 × 课程矩阵",
        "",
        header,
        sep,
    ]
    by_course = {row["id"]: row for row in rows}
    for item in ledger["semantics"]:
        sid = item["id"]
        cells = []
        for row in rows:
            marks = "".join(MARK[src] for src in ("lesson", "step", "judgment", "structure", "vessel")
                            if src in row["declared"].get(sid, ()))
            cells.append(marks or "·")
        lines.append(f"| {item['label']} `{sid}` | " + " | ".join(cells) + f" | {len(item['courses'])} |")
    lines += [
        "",
        f"共 {summary['courses']} 门课程、{summary['semantics']} 类语义；"
        f"跨课程共享（≥2 门课程出现同类语义，业务字段与阈值不一定相同）{len(summary['shared_semantics'])} 类，"
        f"单课程语义 {len(summary['single_course_semantics'])} 类，"
        f"未覆盖 {len(summary['uncovered_semantics'])} 类。",
        "",
        "## 分层覆盖",
        "",
        "| 声明层 | 覆盖课程数 | 课程 |",
        "| --- | ---: | --- |",
    ]
    for name, label in SOURCE_LABELS.items():
        users = summary["layer_courses"][name]
        lines.append(f"| {label} `{name}` | {len(users)} | " + ("、".join(users) if users else "—") + " |")
    lines += [
        "",
        "## 共享与缺口",
        "",
        "- **跨课程共享**：" + "、".join(
            f"`{sid}`（{len(next(i for i in ledger['semantics'] if i['id'] == sid)['courses'])} 门）"
            for sid in summary["shared_semantics"]) + "。",
        "- **单课程语义**：" + ("；".join(
            f"`{sid}`（仅 {','.join(courses)}）"
            for sid, courses in summary["single_course_semantics"].items()) or "无") + "。",
        "- **未覆盖**：" + ("、".join(f"`{sid}`" for sid in summary["uncovered_semantics"]) or "无") + "。",
        "- **没有任何章节级 `expect` 的课程**：" +
        ("、".join(summary["courses_without_lesson_expect"]) or "无") + "。",
        "- **没有任何拓扑/自相交规则的课程**：" +
        ("、".join(summary["courses_without_topology_rule"]) or "无") + "。",
        "",
        "## 逐课程各层覆盖的语义数",
        "",
        "| 课程 | 步骤 | 章节 | L 章节契约 | S 步骤契约 | J 判断卡 | C 结构契约 | V 器皿契约 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in rows:
        counts = [len(row["layers"][name]) for name in ("lesson", "step", "judgment", "structure", "vessel")]
        label = row["id"] + ("（程序化事件，非 DSL）" if row.get("kind") == "procedural" else "")
        lines.append(f"| {label} | {row['steps']} | {row['chapters']} | " +
                     " | ".join(str(c) for c in counts) + " |")
    lines.append("")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--json", default="")
    ap.add_argument("--markdown", default="")
    ap.add_argument("--write", action="store_true",
                    help="write the ledger into --out (default build/semantics-ledger, never docs/)")
    ap.add_argument("--out", default="", help="directory for --write; docs/ is refused because the ledger is derived")
    ap.add_argument("--check", action="store_true",
                    help="fail when a stale ledger copy is still committed under docs/")
    ap.add_argument("--extra-course", action="append", default=[], metavar="ID",
                    help="explicitly include an experiment course outside courses/manifest.json (repeatable)")
    args = ap.parse_args()
    ledger = build_ledger(extra_courses=args.extra_course)
    rendered_json = json.dumps(ledger, ensure_ascii=False, indent=2) + "\n"
    rendered_md = render_markdown(ledger)
    if args.write:
        out = Path(args.out) if args.out else ROOT / "build" / "semantics-ledger"
        if str(out.resolve()).startswith(str((ROOT / "docs").resolve())):
            raise SystemExit("refusing to write derived ledger into docs/: it is generated on demand, not committed")
        out.mkdir(parents=True, exist_ok=True)
        (out / "semantics-ledger.json").write_text(rendered_json, encoding="utf-8")
        (out / "SEMANTICS-LEDGER.md").write_text(rendered_md, encoding="utf-8")
        print("wrote", out)
    if args.check:
        stale = []
        for rel in (LEDGER_JSON, LEDGER_MD):
            path = ROOT / rel
            if path.exists():
                stale.append(rel)
        if stale:
            raise SystemExit("derived ledger must not be committed: " + ", ".join(stale) +
                             "; delete it and emit on demand (scripts/doc_contract.py --emit <dir>)")
    if args.json:
        Path(args.json).write_text(json.dumps(ledger, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.markdown:
        Path(args.markdown).write_text(render_markdown(ledger), encoding="utf-8")
    s = ledger["summary"]
    print(json.dumps({
        "courses": s["courses"], "semantics": s["semantics"],
        "shared": len(s["shared_semantics"]),
        "single": s["single_course_semantics"],
        "uncovered": s["uncovered_semantics"],
        "layer_coverage": s["layer_coverage"],
        "without_lesson_expect": s["courses_without_lesson_expect"],
        "without_topology_rule": s["courses_without_topology_rule"],
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()