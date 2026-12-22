#!/usr/bin/env python3
"""三路引擎能力实验（A 重复变换 / B 共享网格 / C 结构选择）的定量对照。

只读取课程 JSON 与 `studio.py preview` 产物，不启动 Blender：

    python3 studio.py preview fan-radial-array     # 六门实验课逐门执行
    python3 studio.py preview spiral-stair
    python3 studio.py preview round-railing
    python3 studio.py preview fan-shared-edit
    python3 studio.py preview louver-shared-edit
    python3 studio.py preview umbrella-structural
    python3 courses/umbrella/tools/capability_compare.py
    python3 courses/umbrella/tools/capability_compare.py --json out.json

口径复用 `scripts/course_library.py` 的 `selection_stats`（操作量 = 步数 + 数值输入字符数）。
"""
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
import course_library as library  # noqa: E402

A_COURSES = ["fan-radial-array", "fan-linked", "spiral-stair", "round-railing"]
B_COURSES = ["fan-shared-edit", "louver-shared-edit"]
C_COURSES = ["umbrella", "umbrella-structural"]


def lesson(course_id):
    return json.loads((ROOT / "courses" / course_id / f"{course_id}.json").read_text(encoding="utf-8"))


def stats(course_id):
    return library.selection_stats(lesson(course_id))


def chapter_steps(course_id):
    return [len(ch["steps"]) for ch in lesson(course_id)["chapters"]]


def preview(course_id):
    folder = ROOT / "build" / course_id / "preview" / "output" / course_id
    if not (folder / "mesh.json").exists():
        return None
    meshes, snaps = json.loads((folder / "mesh.json").read_text(encoding="utf-8"))
    wire = json.loads((folder / "wire.json").read_text(encoding="utf-8"))
    stacks = json.loads((folder / "stacks.json").read_text(encoding="utf-8"))
    return {"meshes": meshes, "snaps": snaps, "wire": wire, "stacks": stacks}


def span(points, axis):
    values = [p[axis] for p in points]
    return max(values) - min(values)


def near_number_count(step):
    """统计 near 字段里手写的数字个数（嵌套列表递归展开）。"""
    def count(value):
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return 1
        if isinstance(value, list):
            return sum(count(v) for v in value)
        return 0
    return count(step.get("near"))


def c_metrics(course_id):
    data = lesson(course_id)
    near_numbers = sum(near_number_count(s) for ch in data["chapters"] for s in ch["steps"])
    selectors = [s.get("where") + (f" every:{s['every']}" if s.get("every") else "")
                 for ch in data["chapters"] for s in ch["steps"] if s.get("where")]
    checker = [s.get("cmd") for ch in data["chapters"] for s in ch["steps"] if str(s.get("cmd", "")).startswith("CHECKER")]
    return {"near_numbers": near_numbers, "structural_selectors": selectors, "checker": checker}


def main():
    report = {"A": {}, "B": {}, "C": {}}

    print("## A 通用重复变换（ARRAY + Object Offset）\n")
    print("| 课程 | 总步数 | 数值字符 | 操作量 | 章节步数 | 最终物体/修改器（stacks） |")
    print("| --- | ---: | ---: | ---: | --- | --- |")
    for cid in A_COURSES:
        st, geo = stats(cid), preview(cid)
        stack = "; ".join(f"{n}:{'+'.join(m) or '无'}" for n, m in geo["stacks"][-1]) if geo else "-"
        report["A"][cid] = {"stats": st, "chapter_steps": chapter_steps(cid), "stacks": geo["stacks"][-1] if geo else None}
        print(f"| `{cid}` | {st['steps']} | {st['numeric_chars']} | {st['load']} | {chapter_steps(cid)} | {stack} |")

    fan_new, fan_base = report["A"]["fan-radial-array"]["stats"], report["A"]["fan-linked"]["stats"]
    print(f"\n- 风扇 6 片：`fan-linked`（5 次关联复制 + 游标）{fan_base['steps']} 步 / 操作量 {fan_base['load']} "
          f"→ `fan-radial-array` {fan_new['steps']} 步 / 操作量 {fan_new['load']}，"
          f"步数 −{fan_base['steps'] - fan_new['steps']}（{(fan_base['steps'] - fan_new['steps']) / fan_base['steps'] * 100:.1f}%），"
          f"操作量 −{fan_base['load'] - fan_new['load']}（{(fan_base['load'] - fan_new['load']) / fan_base['load'] * 100:.1f}%）")
    for cid, parts in (("spiral-stair", 12), ("round-railing", 12)):
        st = report["A"][cid]["stats"]
        ch = report["A"][cid]["chapter_steps"]
        copies = parts - 1
        baseline = ch[0] + 1 + copies * 3  # 保守下界：PICK + D + 一次变换；不含轴心/视角切换
        print(f"- `{cid}` {parts} 件：重复章节 2 步（`ARRAY ...`）完成 {copies} 个副本；"
              f"逐件复制保守下界 ≥ {baseline} 步（{ch[0]}+1+{copies}×3），实测 {st['steps']} 步，"
              f"至少省 {baseline - st['steps']} 步（{(baseline - st['steps']) / baseline * 100:.1f}%）")
    print("- 24 件规模外推：逐件复制基线 23 副本 × 3 步 = 69 步；ARRAY 重复章节固定 2 步（−67 步，97.1%）\n")

    print("## B 共享网格状态传播\n")
    print("| 课程 | 副本数 | 编辑章步数 | 编辑前别名数/快照 key 数 | 编辑后别名数/快照 key 数 | 尺寸变化 |")
    print("| --- | ---: | ---: | --- | --- | --- |")
    for cid in B_COURSES:
        data, geo = lesson(cid), preview(cid)
        names = ([row[4] for row in geo["snaps"][-1] if row[4].startswith("扇叶")] if cid == "fan-shared-edit"
                 else [row[4] for row in geo["snaps"][-1] if row[4].startswith(("叶片", "百叶"))])
        edit_steps = len(data["chapters"][-1]["steps"])
        aliases = len(names)
        if geo:
            before_snap, after_snap = geo["snaps"][-5], geo["snaps"][-1]
            before_keys = {row[0] for row in before_snap if row[4] in names}
            after_keys = {row[0] for row in after_snap if row[4] in names}
            axis = 1 if cid == "fan-shared-edit" else 0
            before_width = span(geo["wire"][next(iter(before_keys))][0], axis)
            after_width = span(geo["wire"][next(iter(after_keys))][0], axis)
            geometry = f"{before_width:.4f} → {after_width:.4f} m"
            row = {"aliases": aliases, "edit_steps": edit_steps,
                   "before_keys": len(before_keys), "after_keys": len(after_keys),
                   "before_width": round(before_width, 5), "after_width": round(after_width, 5)}
        else:
            geometry = "preview 缺失"
            row = {"aliases": aliases, "edit_steps": edit_steps}
        report["B"][cid] = row
        print(f"| `{cid}` | {aliases} | {edit_steps} | {aliases}/{row.get('before_keys', '-')} | "
              f"{aliases}/{row.get('after_keys', '-')} | {geometry} |")
    for cid, label in (("fan-shared-edit", "6 片扇叶"), ("louver-shared-edit", "12 片百叶")):
        r = report["B"][cid]
        naive = r["aliases"] * r["edit_steps"]
        print(f"- {label}：一次编辑 {r['edit_steps']} 步同步 {r['aliases']} 个实例；逐件重复同一编辑需 "
              f"{r['aliases']}×{r['edit_steps']}={naive} 步，省 {naive - r['edit_steps']} 步"
              f"（{(naive - r['edit_steps']) / naive * 100:.1f}%）")
    print()

    print("## C 语义/结构选择\n")
    print("| 课程 | 总步数 | 操作量 | 硬编码 near 数字个数 | 结构选择器 | CHECKER |")
    print("| --- | ---: | ---: | ---: | --- | --- |")
    for cid in C_COURSES:
        st, m = stats(cid), c_metrics(cid)
        report["C"][cid] = {"stats": st, **m}
        print(f"| `{cid}` | {st['steps']} | {st['load']} | {m['near_numbers']} | "
              f"{', '.join(m['structural_selectors']) or '无'} | {', '.join(m['checker']) or '无'} |")
    u, s = report["C"]["umbrella"], report["C"]["umbrella-structural"]
    print(f"\n- 选区硬编码数字：{u['near_numbers']} → {s['near_numbers']}（全部改为 3 个拓扑选择器）")
    print(f"- 总步数：{u['stats']['steps']} → {s['stats']['steps']}（−{u['stats']['steps'] - s['stats']['steps']}），"
          f"操作量 {u['stats']['load']} → {s['stats']['load']}")
    print("- 参数变体（tests/test_capability_runtime.py C1/C2a/C2b）：几何与原雨伞课一致（4 对象 Hausdorff < 1e-4）；"
          "半径 1.2 m 与 40 顶点两种变体均通过；同条件 near 版仅 1/2 通过（40 顶点变体在第 51 步 Hidden target）\n")

    if "--json" in sys.argv:
        out = Path(sys.argv[sys.argv.index("--json") + 1])
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"written {out}")


if __name__ == "__main__":
    main()