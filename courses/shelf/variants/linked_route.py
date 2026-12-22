"""Shelf reuse route: linked side panels plus a tunable fixed-offset shelf array.

Derived from the formal V1 shelf; the formal lesson is untouched.  The source
shelf is built once, then the array count/pitch are parameters rather than two
hand-copied shelves.
"""
from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from array_route import BOARD, SOURCE, array_route


def linked_array_route(source, layers=3, pitch=0.49):
    if not (2 <= layers <= 128):
        raise ValueError("layers must be in 2..128")
    if pitch <= 0:
        raise ValueError("pitch must be positive")
    top = 0.11 + (layers - 1) * pitch + 0.01
    if top > 1.2 + 1e-9:
        raise ValueError("shelf stack exceeds the 1.2 m frame")
    course = array_route(copy.deepcopy(source))
    chapters = course["chapters"]
    copy_step = chapters[1]["steps"]
    if len(copy_step) != 1 or copy_step[0]["cmd"] != "D X 0.78" or copy_step[0].get("object") != "右侧板":
        raise ValueError("shelf side-panel copy layout changed")
    copy_step[0].update(linked=True, title="关联复制右侧板",
                        narration="左右侧板共享网格，位置独立；编辑一侧板厚，两侧同步。")
    chapters[1]["result"] = "左右侧板共享同一网格；移动仍各自独立。"
    chapters[4]["title"] = f"定距阵列 {layers} 层"
    chapters[4]["prep"] = f"层板已应用缩放；局部 Z 恒定偏移 {pitch} 米，数量 {layers}（含源板）。"
    chapters[4]["result"] = f"{layers} 层中心高 {', '.join(f'{.11 + i * pitch:.2f}' for i in range(layers))} 米。"
    chapters[4]["steps"][0] = dict(cmd=f"ARRAY Z {layers} {pitch}", title=f"恒定间距阵列 {layers} 层", view=[22, 18])
    chapters[4]["expect"] = {BOARD: {
        "size": [.76, .28, .02 + (layers - 1) * pitch],
        "center": [0, 0, .11 + (layers - 1) * pitch / 2],
        "tol": 0.00006,
        "modifiers": ["ARRAY"],
        "topology": {"components": layers, "boundaries": 0, "euler": 2 * layers,
                     "nonmanifold_edges": 0, "degenerate_faces": 0, "self_intersections": 0},
    }}
    return course


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output", type=Path)
    ap.add_argument("--layers", type=int, default=3)
    ap.add_argument("--pitch", type=float, default=0.49)
    args = ap.parse_args()
    source = json.loads(SOURCE.read_text(encoding="utf-8"))
    lesson = linked_array_route(source, args.layers, args.pitch)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(lesson, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()