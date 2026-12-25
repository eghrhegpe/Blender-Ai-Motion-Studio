"""Generate the cmd course that must reproduce the three quarry prototypes exactly.

Order matters and is the point of the experiment:

    ADD -> TAB -> ALL -> S 0.5            base 1 m cube, same as create_cube(size=1.0)
    BEVEL 0.02 2                          beveled at 1 m, like the recorder
    FACE +Z -> I 0.16 -> G Z -0.05        inset with depth, like inset_region(depth=-0.05)
    ALL -> S X/Y/Z <size>                 scaled last, so the bevel goes anisotropic

Doing it the other way (object S -> APPLY -> BEVEL) bevels a 0.27 m block with an
absolute 0.02 m width, which is a different shape.

  python3 workbench/quarry-detail-cmd/gen_course.py --out /tmp/w5/courses/exp-quarry-detail
"""
import argparse
import json
import math
import random
from pathlib import Path

SPREAD = 12.0
PARTS = 3


def height(x, y):
    return (0.34 * math.sin(x * 0.55) * math.cos(y * 0.47)
            + 0.15 * math.sin(x * 1.7 + 1.1)
            + 0.11 * math.cos(y * 2.1 + 0.4))


def part_params():
    """The same draws the course script makes for the first part of each kind."""
    rng = random.Random(11)
    out = []
    for index in range(PARTS):
        angle = rng.random()
        radius = math.sqrt(rng.random())
        x = radius * math.cos(angle) * SPREAD * 0.46
        y = radius * math.sin(angle) * SPREAD * 0.46
        z = height(x, y)
        if index == 0:
            size = 0.10 + rng.random() * 0.18
            sy = rng.uniform(0.7, 1.1)
            rot = (rng.uniform(-0.2, 0.2), rng.uniform(-0.2, 0.2), rng.random() * 1.6)
            out.append(dict(kind="rock", x=x, y=y, z=z, sx=size, sy=size * sy,
                            sz=size * 0.72, rot=rot, lift=0.6, loc_z=z + size * 0.34))
        elif index == 1:
            r = 0.035 + rng.random() * 0.055
            depth = 0.25 + rng.random() * 0.75
            segments = 8 + int(rng.random() * 6)
            rot = (0.0, 0.0, rng.random() * 3.0)
            out.append(dict(kind="tower", x=x, y=y, z=z, radius=r, depth=depth,
                            segments=segments, rot=rot, lift=0.6,
                            loc_z=z + depth * 0.5))
        else:
            sx = rng.uniform(0.16, 0.42)
            sy = rng.uniform(0.10, 0.26)
            rot = (0.0, 0.0, rng.random() * 1.6)
            out.append(dict(kind="slab", x=x, y=y, z=z, sx=sx, sy=sy, sz=0.024,
                            rot=rot, lift=0.6, loc_z=z + 0.012))
    return out


def f(value):
    return f"{value:.6f}".rstrip("0").rstrip(".")


def steps_for(part):
    steps = []
    if part["kind"] == "tower":
        steps.append({"cmd": "CYL", "title": "塔架坯体：九边柱", "object": "Tower",
                      "vertices": part["segments"]})
        steps.append({"cmd": "TAB", "title": "进入编辑模式"})
        steps.append({"cmd": "ALL", "title": "全选顶点"})
        # 编辑模式的 S 默认绕「中点」= 选中范围的外框中心，九边形在 Y 上不对称，
        # 会把件整体挪偏；轴心切到 3D 游标（原点）才是绕原点缩放。
        steps.append({"cmd": "PIVOT CURSOR", "title": "轴心切到原点，缩放不跑偏"})
        steps.append({"cmd": f"S X {f(part['radius'])}", "title": "X 收到半径"})
        steps.append({"cmd": f"S Y {f(part['radius'])}", "title": "Y 收到半径"})
        steps.append({"cmd": f"S Z {f(part['depth'] / 2)}", "title": "Z 收到高度"})
        steps.append({"cmd": "FACE", "title": "选中顶面", "normal": "+Z"})
        steps.append({"cmd": "S XY 0.72", "title": "顶面收到 0.72，得到锥台"})
        steps.append({"cmd": "ALL", "title": "全选，准备倒角"})
        steps.append({"cmd": "BEVEL 0.008 2", "title": "全部边倒角 0.008 m 两段"})
        steps.append({"cmd": "FACE", "title": "选中顶面", "normal": "+Z"})
        steps.append({"cmd": "I 0.16", "title": "顶面内插 0.16 m"})
        steps.append({"cmd": "G Z -0.05", "title": "内插面下沉 0.05 m"})
        steps.append({"cmd": "EXIT", "title": "回到物体模式"})
    else:
        steps.append({"cmd": "ADD", "title": "坯体：2 m 立方体",
                      "object": "Rock" if part["kind"] == "rock" else "Slab"})
        steps.append({"cmd": "TAB", "title": "进入编辑模式"})
        steps.append({"cmd": "ALL", "title": "全选顶点"})
        steps.append({"cmd": "S 0.5", "title": "先缩到 1 m 坯体，倒角在 1 m 上做"})
        steps.append({"cmd": "BEVEL 0.02 2", "title": "全部边倒角 0.02 m 两段"})
        steps.append({"cmd": "FACE", "title": "选中顶面", "normal": "+Z"})
        steps.append({"cmd": "I 0.16", "title": "顶面内插 0.16 m"})
        steps.append({"cmd": "G Z -0.05", "title": "内插面下沉 0.05 m"})
        steps.append({"cmd": "ALL", "title": "全选，最后再做整体缩放"})
        steps.append({"cmd": f"S X {f(part['sx'])}", "title": "X 缩到目标宽度"})
        steps.append({"cmd": f"S Y {f(part['sy'])}", "title": "Y 缩到目标厚度"})
        steps.append({"cmd": f"S Z {f(part['sz'])}", "title": "Z 缩到目标高度"})
        steps.append({"cmd": "EXIT", "title": "回到物体模式"})
    rot = part["rot"]
    if any(abs(a) > 1e-6 for a in rot):
        for axis, rad in zip("XYZ", rot):
            if abs(rad) > 1e-6:
                steps.append({"cmd": f"R {axis} {f(math.degrees(rad))}", "title": f"绕 {axis} 摆到生成记录的角度"})
    # 三件摆开，不互相遮挡（几何对账用的是局部坐标，平移不影响比较）
    place = {"rock": (0.0, 0.0), "tower": (0.55, 0.0), "slab": (-0.55, 0.0)}[part["kind"]]
    if place[0]:
        steps.append({"cmd": f"G X {f(place[0])}", "title": "移到旁边，别和别的件叠着"})
    if place[1]:
        steps.append({"cmd": f"G Y {f(place[1])}", "title": "移到旁边"})
    return steps


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="courses/exp-quarry-detail")
    ap.add_argument("--id", default="exp-quarry-detail")
    a = ap.parse_args()
    parts = part_params()
    chapters = []
    names = {"rock": "岩石：坯体到内插", "tower": "塔架：锥台靠顶面收口", "slab": "板材：坯体到内插"}
    for part in parts:
        chapters.append({"title": names[part["kind"]], "prep": "空场景，3D 游标在原点",
                         "steps": steps_for(part)})
    course = {
        "title": "矿坑零件 · 单件四步（cmd 实验）",
        "color": [0.62, 0.42, 0.2],
        "number": "00",
        "subtitle": "把 recorder 的坯体/倒角/内插/落位写成课程命令",
        "closing": "三个单件各四步，按键由引擎推导",
        "summary": "只为验证 DSL 能否表达矿坑前 5 秒那三个单件",
        "view": [24, 34],
        "hero": [10, 20, 28],
        "material": "clay",
        "chapters": chapters,
    }
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{a.id}.json").write_text(json.dumps(course, ensure_ascii=False, indent=2) + "\n")
    (out / "catalog-entry.json").write_text(json.dumps(
        {"category": "procedural", "status": "experiment", "hidden": True}, indent=2) + "\n")
    print("wrote", out / f"{a.id}.json", "steps", sum(len(c["steps"]) for c in chapters))


main()