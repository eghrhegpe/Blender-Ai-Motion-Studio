#!/usr/bin/env python3
"""Render the three-layer command knowledge pages from engine/command_catalog.py.

Layer 1 (docs/FIRST-PASS.md) is a small hand-written entry layer.
Layer 2 (docs/COMMAND-QUICKREF.md + docs/commands/<category>.md) is generated here.
Layer 3 is an on-demand single-verb contract printed by ``--show VERB``; it never
needs to be loaded to author an unrelated course.  The catalog is the single
source of truth, and course examples are discovered from courses/<id>/<id>.json.

Usage:
  python3 scripts/command_quickref.py --list          # six topics + verb names
  python3 scripts/command_quickref.py --group materials
  python3 scripts/command_quickref.py --show MATPROP
  python3 scripts/command_quickref.py                 # print summary
  python3 scripts/command_quickref.py --write         # refresh layer-2 docs
  python3 scripts/command_quickref.py --check         # fail when stale
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "scripts"))
import command_catalog as catalog  # noqa: E402
import course_catalog  # noqa: E402

TARGET = "docs/COMMAND-QUICKREF.md"
GROUP_DIR = "docs/commands"


def course_sources(root=ROOT, extra=()):
    return course_catalog.source_paths(Path(root) / "courses", extra=extra)


def _course_steps(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return
    if not isinstance(data, dict):
        return
    for chapter in data.get("chapters", []) if isinstance(data.get("chapters"), list) else []:
        if not isinstance(chapter, dict):
            continue
        for step in chapter.get("steps", []) if isinstance(chapter.get("steps"), list) else []:
            if isinstance(step, dict) and isinstance(step.get("cmd"), str):
                yield step


def verb_examples(root=ROOT, extra=()):
    """Map verb -> up to two course ids that use it, most frequent first."""
    counts = {}
    for path in course_sources(root, extra):
        cid = path.parent.name
        seen = {}
        for step in _course_steps(path):
            op = step["cmd"].split()[0]
            seen[op] = seen.get(op, 0) + 1
        for op, count in seen.items():
            counts.setdefault(op, []).append((count, cid))
    examples = {}
    for op, rows in counts.items():
        ranked = sorted(rows, key=lambda item: (-item[0], item[1]))
        examples[op] = ", ".join(cid for _, cid in ranked[:2])
    return examples


def verb_step_examples(root=ROOT, extra=()):
    """Map verb -> first concrete authored step (id, cmd, title) discovered in courses."""
    found = {}
    for path in course_sources(root, extra):
        cid = path.parent.name
        for step in _course_steps(path):
            op = step["cmd"].split()[0]
            if op not in found:
                found[op] = (cid, step["cmd"], step.get("title", ""))
    return found


def cell(text):
    return str(text).replace("|", "\\|").strip()


def group_path(category_id):
    return f"{GROUP_DIR}/{category_id}.md"


OUTPUTS = (TARGET,) + tuple(group_path(item["id"]) for item in catalog.CATEGORIES)


def render_markdown(examples=None, root=ROOT, extra=()):
    """Layer-2 index: topic map + shared conventions, intentionally small."""
    examples = verb_examples(root, extra) if examples is None else examples
    total = len(catalog.CATALOG)
    lines = [
        "# 命令速查 · 按需入口",
        "",
        "[项目首页](../README.md) · [写课入口](FIRST-PASS.md) · [详细手册](COMMANDS.md) · [文档索引](INDEX.md)",
        "",
        "> 由统一契约 `python3 scripts/doc_contract.py --write` 从 `engine/command_catalog.py` 生成，勿手改。",
        f"> 引擎共 {total} 个命令，按 6 个主题按需查询：**写课只读 [FIRST-PASS.md](FIRST-PASS.md)**；需要某类能力再读对应分组页；精确契约用 `python3 scripts/command_quickref.py --show <命令>`。",
        "",
        "## 查询方式",
        "",
        "- `python3 scripts/command_quickref.py --list`：列 6 个主题与命令名。",
        "- `python3 scripts/command_quickref.py --group materials`：打印一个主题分组（或直接打开下表文档）。",
        "- `python3 scripts/command_quickref.py --show MATPROP`：只打印单个命令的精确契约与课程示例。",
        "",
        "## 通用口径",
        "",
        "- 每步必需 `cmd`、`title`；可选 `object`、`hints`、`narration`、`view`、`near`、`expect`。",
        "- `near` 是局部包围盒归一化 `[-1,1]`；`VERT`/`EDGE`/`FACE` 可写数组做 Shift 加选。",
        "- 编辑命令夹在 `TAB`/`EXIT` 间；模式列写明物体/编辑/两用。",
        "- 顶层可选：`cursor`、`materials`（≤8×`{name,color,roughness?,metallic?}`）、`colors`、`view`、`hero`、`color`、`material`、`number`、`subtitle`/`closing`/`summary`。",
        "",
        "## 主题分组",
        "",
        "| 主题 | 命令数 | 什么时候读 | 文档 |",
        "| --- | --- | --- | --- |",
    ]
    for item in catalog.CATEGORIES:
        rows = catalog.category_rows(item["id"])
        lines.append("| %s | %d | %s | [%s.md](commands/%s.md) |" % (
            item["title"], len(rows), cell(item["when"]), item["id"], item["id"]))
    lines.append("")
    return "\n".join(lines)


def render_group(category_id, examples=None, root=ROOT, extra=()):
    """Layer-2 topic page: all verbs of one topic with syntax, pitfalls, expect, examples."""
    spec = next((item for item in catalog.CATEGORIES if item["id"] == category_id), None)
    if spec is None:
        raise KeyError(category_id)
    examples = verb_examples(root, extra) if examples is None else examples
    rows = catalog.category_rows(category_id)
    lines = [
        f"# 命令分组 · {spec['title']}",
        "",
        "[项目首页](../../README.md) · [命令入口](../COMMAND-QUICKREF.md) · [写课入口](../FIRST-PASS.md)",
        "",
        f"> 当前事实源 · 从 `engine/command_catalog.py` 生成，勿手改。适用：{spec['when']}。",
        f"> 需要完整契约与示例可运行 `python3 scripts/command_quickref.py --show <命令>`；共 {len(rows)} 个命令。",
        "",
        "| 命令 | 模式 | 写法 · 默认 | 要点 | 步骤 expect | 例（课程） |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in rows:
        lines.append("| `%s` | %s | `%s`；%s | %s | %s | %s |" % (
            cell(row["name"]), cell(row["mode"]), cell(row["syntax"]),
            cell(row["defaults"]), cell(row["note"]),
            cell(row["expect"] or "—"), examples.get(row["name"], "—")))
    lines.append("")
    return "\n".join(lines)


def render_command(verb, examples=None, concrete=None, root=ROOT, extra=()):
    """Layer-3 on-demand contract for exactly one verb."""
    name = str(verb).strip().upper()
    row = catalog.BY_NAME.get(name)
    if row is None:
        return f"未知命令：{verb}\n先运行 `python3 scripts/command_quickref.py --list` 查看全部命令。\n"
    examples = verb_examples(root, extra) if examples is None else examples
    concrete = verb_step_examples(root, extra) if concrete is None else concrete
    spec = catalog.category_of(name)
    lines = [
        f"## {name}",
        "",
        f"- 主题：{spec['title'] if spec else row['group']}（{row['group']}）",
        f"- 适用模式：{row['mode']}",
        f"- 写法：`{row['syntax']}`",
        f"- 默认：{row['defaults']}",
        f"- 要点：{row['note']}",
        f"- 步骤 expect：{row['expect'] or '—'}",
        f"- 示例课程：{examples.get(name, '—')}",
        f"- 同组查询：`python3 scripts/command_quickref.py --group {spec['id'] if spec else ''}`",
    ]
    sample = concrete.get(name)
    if sample:
        cid, cmd, title = sample
        payload = {"cmd": cmd, "title": title}
        lines += [
            "",
            f"课程示例（`courses/{cid}/{cid}.json`）：",
            "",
            "```json",
            json.dumps(payload, ensure_ascii=False),
            "```",
        ]
    lines.append("")
    return "\n".join(lines)


def render_artifacts(examples=None, root=ROOT, extra=()):
    examples = verb_examples(root, extra) if examples is None else examples
    out = {TARGET: render_markdown(examples=examples, root=root, extra=extra)}
    for item in catalog.CATEGORIES:
        out[group_path(item["id"])] = render_group(item["id"], examples=examples, root=root, extra=extra)
    return out


def _render_list():
    lines = []
    for item in catalog.CATEGORIES:
        names = " ".join(row["name"] for row in catalog.category_rows(item["id"]))
        lines.append(f"{item['id']:>10}  {item['title']}（{len(catalog.category_rows(item['id']))}）：{names}")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--write", action="store_true", help=f"refresh {TARGET} and {GROUP_DIR}/*.md")
    parser.add_argument("--check", action="store_true", help="fail when generated files differ from the generator")
    parser.add_argument("--list", action="store_true", help="list six topics and their verb names")
    parser.add_argument("--group", metavar="ID", help="print one topic group (see --list for ids)")
    parser.add_argument("--show", metavar="VERB", help="print one verb's exact contract and course example")
    parser.add_argument("--extra-course", action="append", default=[], metavar="ID",
                        help="explicitly include an experiment course outside courses/manifest.json (repeatable)")
    args = parser.parse_args()
    if args.list:
        print(_render_list(), end="")
        return
    if args.group:
        ids = [item["id"] for item in catalog.CATEGORIES]
        if args.group not in ids:
            parser.error("unknown group: %r (choose from %s)" % (args.group, ", ".join(ids)))
        print(render_group(args.group, root=ROOT, extra=args.extra_course), end="")
        return
    if args.show:
        print(render_command(args.show, root=ROOT, extra=args.extra_course), end="")
        return
    artifacts = render_artifacts(root=ROOT, extra=args.extra_course)
    if args.write:
        for rel, markdown in artifacts.items():
            path = ROOT / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(markdown, encoding="utf-8")
            print("wrote", rel)
    if args.check:
        stale = [rel for rel, markdown in artifacts.items()
                 if not (ROOT / rel).is_file() or (ROOT / rel).read_text(encoding="utf-8") != markdown]
        if stale:
            raise SystemExit("stale command docs: " + ", ".join(stale) +
                             "; run: python3 scripts/command_quickref.py --write")
    print(json.dumps({"verbs": len(catalog.CATALOG), "groups": len(catalog.CATEGORIES),
                      "chars": len(artifacts[TARGET])}, ensure_ascii=False))


if __name__ == "__main__":
    main()