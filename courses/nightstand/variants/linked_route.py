"""Derive the common-mesh drawer lesson without changing the published source."""
import argparse
import copy
import json
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "nightstand.json"


def linked_route(source):
    lesson = copy.deepcopy(source)
    copies = [(chapter, index) for chapter in lesson["chapters"]
              for index, step in enumerate(chapter["steps"])
              if step["cmd"].split()[0] == "D"]
    if len(copies) != 1:
        raise ValueError("Expected one drawer copy; review the linked route")
    chapter, index = copies[0]
    steps = chapter["steps"]
    copy_step = steps[index]
    if (copy_step["cmd"] != "D Z 0.22" or copy_step.get("object") != "上层抽屉"
            or index + 1 >= len(steps) or steps[index + 1]["cmd"] != "G Y -0.14"):
        raise ValueError("Drawer assembly changed; review the linked route")
    copy_step.update(linked=True, title="关联复制顶层抽屉",
                     narration="两抽共享同一网格，物体位置仍可独立调整。")
    chapter["prep"] += " 两抽形状相同，用关联复制共享网格；上抽仍单独移动。"
    chapter["result"] += " 修改任一抽屉的编辑模式网格，可同步另一只。"
    return lesson


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    lesson = linked_route(json.loads(SOURCE.read_text(encoding="utf-8")))
    with args.output.open("x", encoding="utf-8") as f:
        json.dump(lesson, f, ensure_ascii=False, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
