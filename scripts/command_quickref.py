#!/usr/bin/env python3
"""Render the one-page command quick reference from engine/command_catalog.py.

The catalog is the single source of truth; the example column is discovered
from courses/<id>/<id>.json at render time, so no shared table needs editing
when a course is added.  Standard library only, no Blender.

Usage:
  python3 scripts/command_quickref.py             # print summary
  python3 scripts/command_quickref.py --write     # refresh docs/COMMAND-QUICKREF.md
  python3 scripts/command_quickref.py --check     # exit 1 if the recorded file is stale
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
import command_catalog as catalog  # noqa: E402
import course_catalog  # noqa: E402

TARGET = "docs/COMMAND-QUICKREF.md"


def course_sources(root=ROOT, extra=()):
    return course_catalog.source_paths(Path(root) / "courses", extra=extra)


def verb_examples(root=ROOT, extra=()):
    """Map verb -> up to two course ids that use it, most frequent first."""
    counts = {}
    for path in course_sources(root, extra):
        cid = path.parent.name
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue
        seen = {}
        for chapter in data.get("chapters", []) if isinstance(data, dict) else []:
            for step in chapter.get("steps", []) if isinstance(chapter, dict) else []:
                if isinstance(step, dict) and isinstance(step.get("cmd"), str):
                    op = step["cmd"].split()[0]
                    seen[op] = seen.get(op, 0) + 1
        for op, count in seen.items():
            counts.setdefault(op, []).append((count, cid))
    examples = {}
    for op, rows in counts.items():
        ranked = sorted(rows, key=lambda item: (-item[0], item[1]))
        examples[op] = ", ".join(cid for _, cid in ranked[:2])
    return examples


def cell(text):
    return str(text).replace("|", "\\|").strip()


def render_markdown(examples=None, root=ROOT, extra=()):
    examples = verb_examples(root, extra) if examples is None else examples
    total = len(catalog.CATALOG)
    lines = [
        "# 命令速查表（写课用）",
        "",
        "[项目首页](../README.md) · [一轮通过的写课要点](FIRST-PASS.md) · [命令参考](COMMANDS.md) · [文档索引](INDEX.md)",
        "",
        "> 当前事实源 · 由统一契约 `python3 scripts/doc_contract.py --write`（底层 `scripts/command_quickref.py`）从 `engine/command_catalog.py` 生成，勿手改。",
        f"> 本页覆盖引擎全部 {total} 个动词；写课前读[写课要点](FIRST-PASS.md)、本页和一门最接近的课程源就够，"
        "字段全表、历史案例与多步示例见 [COMMANDS.md](COMMANDS.md)。",
        "",
        "## 通用口径",
        "",
        "- 每步必需 `cmd` 与 `title`；可选 `object`（命名新物体）、`hints`（条数等于按键行数）、`narration`、`view`（`[方位角,俯角]`，如俯视 `[0,90]`、正视 `[0,0]`）、`expect`（见各命令末列）。",
        "- 选择器 `near` 一律是当前网格局部包围盒归一化坐标 `[-1,1]`（最小 / 居中 / 最大 = -1 / 0 / 1）；`VERT` / `EDGE` / `FACE` 的 `near` 可写多目标数组做 Shift 加选。",
        "- 编辑命令夹在 `TAB` 与 `EXIT` 之间；`G` / `S` / `R` / `TOP` / `FRONT` / `MAT` / `PIVOT` 两种模式都可用；其余模式看下表。",
        "- 顶层可选：`cursor`（初始 3D 游标，默认原点）、`materials`（≤8 个 `{name,color}`）、`colors`、`view`、`hero`、`color`、`material`（`satin` / `glaze` / `fabric`）、`number`（课程编号字符串）、`subtitle` / `closing` / `summary`（片头片尾文字）。",
        "- 章节级 `expect` 以物体名为键校验求值网格：`size`、`center`、`tol`（默认 0.01 m）、`frame`（先投影到局部正交系，用于旋转后的物体）、`symmetric`（默认误差 0.005 m）、`waist`、`notch`、`modifiers`、`rays`、`topology`、`form`（完整字段与样例见 [COMMANDS.md](COMMANDS.md)）。"
        " 旋转 45° 的方块 `size` 会按世界轴包围盒变大，先用 `frame` 或在 `size` 里写包围盒值；`CYL` 的 `vertices` 多边形（如六边形）也按世界轴写 `size`。",
        "- `catalog-entry.json`（`studio.py new` 生成）：`category` 取 `courses/catalog.json` 的类别 id；`status` 取 `formal` / `baseline` / `experiment`；`hidden: true` 表示不在公开站点展示。",
        "",
    ]
    for group, rows in catalog.grouped():
        lines.append(f"## {group}")
        lines.append("")
        lines.append("| 命令 | 模式 | 写法 · 默认 | 要点 | 步骤 expect | 例（课程） |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for row in rows:
            examples_cell = examples.get(row["name"], "—")
            lines.append("| `%s` | %s | `%s`；%s | %s | %s | %s |" % (
                cell(row["name"]), cell(row["mode"]), cell(row["syntax"]),
                cell(row["defaults"]), cell(row["note"]),
                cell(row["expect"] or "—"), cell(examples_cell)))
        lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--write", action="store_true", help=f"refresh {TARGET}")
    parser.add_argument("--check", action="store_true", help=f"fail when {TARGET} differs from the generator")
    parser.add_argument("--extra-course", action="append", default=[], metavar="ID",
                        help="explicitly include an experiment course outside courses/manifest.json (repeatable)")
    args = parser.parse_args()
    markdown = render_markdown(root=ROOT, extra=args.extra_course)
    target = ROOT / TARGET
    if args.write:
        target.write_text(markdown, encoding="utf-8")
        print("wrote", TARGET)
    if args.check and (not target.is_file() or target.read_text(encoding="utf-8") != markdown):
        raise SystemExit(f"{TARGET} is stale; run: python scripts/command_quickref.py --write")
    print(json.dumps({"verbs": len(catalog.CATALOG), "groups": len(catalog.GROUPS),
                      "chars": len(markdown)}, ensure_ascii=False))


if __name__ == "__main__":
    main()