"""Two independent linked-copy groups derived from the current desk lesson."""
import argparse
import copy
import json
from pathlib import Path

SOURCE = Path(__file__).resolve().parent / "legacy_64" / "desk.json"
TARGETS = {
    "中层抽屉": ("D Z 0.22", "三抽共享同一网格，各自拉动位置。"),
    "上层抽屉": ("D Z 0.22", "三抽共享同一网格，各自拉动位置。"),
    "左后桌腿": ("D Y 0.6", "两腿共享另一份网格，不与抽屉联动。"),
}


def linked_route(source):
    lesson = copy.deepcopy(source)
    seen = set()
    for chapter in lesson["chapters"]:
        for step in chapter["steps"]:
            if step["cmd"].split()[0] != "D":
                continue
            name = step.get("object")
            if name not in TARGETS or name in seen or step["cmd"] != TARGETS[name][0]:
                raise ValueError("Desk copy layout has changed; review the linked route")
            seen.add(name)
            step.update(linked=True, title=f"关联复制{name}", narration=TARGETS[name][1])
    if seen != set(TARGETS):
        raise ValueError("Desk copy layout changed; expected two independent linked groups")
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
