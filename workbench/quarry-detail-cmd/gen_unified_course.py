"""One course, four acts: the prototype taught, then the same prototype arrayed.

The point is that nothing is stitched. `exp-quarry-detail` teaches three single
parts, the published quarry film conjures 2,675 parts with a build script, and the
two films share no camera, lighting, background or HUD — which is why 54 s of one
plus 24 s of the other reads as two different videos. Everything here runs through
one build of one course, so the batch act inherits the exact same world.

Only existing verbs are used: ADD / CYL / BEVEL / FACE / I / G / S / ARRAY.

    act 1  prototype   billet -> bevel -> inset -> scale, keys derived by the engine
    act 2  batch       two arrays: 8 along X, then 6 along Y, 48 parts from two keys
    act 3  second part the tower prototype, tapered top by scaling the face
    act 4  ring        12 copies turned about the cursor: 12 keys -> 12 towers

The tower inset is derived from its own top face, not an absolute distance: for a
regular n-gon the inradius is R*cos(pi/n), so `I 0.16` on a 5 cm top would cross
every edge and fold the ring outward. Border width is 32% of the inradius, the same
proportion the 1 m billet uses (0.16 m of a 0.5 m inradius).

  python3 workbench/quarry-detail-cmd/gen_unified_course.py --out courses/exp-quarry-unified
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import inset_rule  # noqa: E402
from inset_rule import tower_inset as tower_inset_rule  # noqa: E402

# rock: the same draws random.Random(11) makes for index 0 in the recorder script
ROCK = dict(sx=0.266396, sy=0.236056, sz=0.191805)
TOWER = dict(radius=0.078643, depth=0.320576, segments=9)
TOWER_BEVEL = 0.008
TOWER_TAPER = 0.72
PITCH = 0.34
COLS, ROWS = 8, 6
RING_RADIUS = 1.55
RING_COUNT = 12


def f(value):
    return f"{value:.6f}".rstrip("0").rstrip(".")


def tower_inset():
    return tower_inset_rule(TOWER["radius"], TOWER["segments"], TOWER_TAPER, TOWER_BEVEL)


def rock_steps():
    return [
        {"cmd": "ADD", "title": "坯体：2 m 立方体", "object": "Rock"},
        {"cmd": "TAB", "title": "进入编辑模式"},
        {"cmd": "ALL", "title": "全选顶点"},
        {"cmd": "S 0.5", "title": "先缩到 1 m，倒角在 1 m 上做"},
        {"cmd": "BEVEL 0.02 2", "title": "十二边一起倒角 0.02 m 两段"},
        {"cmd": "FACE", "title": "选中顶面", "normal": "+Z"},
        {"cmd": "I 0.16", "title": "顶面内插 0.16 m"},
        {"cmd": "G Z -0.05", "title": "内插面下沉 0.05 m，做出浅盘"},
        {"cmd": "ALL", "title": "全选，最后再整体缩放"},
        {"cmd": f"S X {f(ROCK['sx'])}", "title": "X 收到石头宽度"},
        {"cmd": f"S Y {f(ROCK['sy'])}", "title": "Y 收到石头厚度"},
        {"cmd": f"S Z {f(ROCK['sz'])}", "title": "Z 收到石头高度"},
        {"cmd": "EXIT", "title": "一件石头做完了"},
        {"cmd": f"G Z {f(ROCK['sz'] / 2)}", "title": "抬到地面上"},
        {"cmd": f"G X {f(-PITCH * (COLS - 1) / 2)}", "title": "挪到场地一角：阵列从这里往外铺"},
        {"cmd": f"G Y {f(-PITCH * (ROWS - 1) / 2)}", "title": "对齐另一个方向，阵列正好铺满场地"},
    ]


def batch_steps():
    """The prototype taught in act 1 is picked up again and arrayed.

    PICK is the existing verb for making an earlier object active again; without it
    the batch act could only ever array the most recently created object, which
    would force the teaching order to match the creation order.
    """
    return [
        {"cmd": "PICK Rock", "title": "回到石头：批量要作用在它身上"},
        {"cmd": f"ARRAY X {COLS} {f(PITCH)}", "title": f"沿 X 阵列 {COLS} 件：一次按键铺一排"},
        {"cmd": f"ARRAY Y {ROWS} {f(PITCH)}", "title": f"再沿 Y 阵列 {ROWS} 件：两键铺出 {COLS * ROWS} 件"},
    ]


def tower_steps():
    width, sink = tower_inset()
    return [
        {"cmd": "CYL", "title": "塔架坯体：九边柱", "object": "Tower",
         "vertices": TOWER["segments"]},
        {"cmd": "TAB", "title": "进入编辑模式"},
        {"cmd": "ALL", "title": "全选顶点"},
        {"cmd": "PIVOT CURSOR", "title": "轴心切到原点，九边形缩放才不跑偏"},
        {"cmd": f"S X {f(TOWER['radius'])}", "title": "X 收到底半径"},
        {"cmd": f"S Y {f(TOWER['radius'])}", "title": "Y 收到底半径"},
        {"cmd": f"S Z {f(TOWER['depth'] / 2)}", "title": "Z 收到塔架半高"},
        {"cmd": "FACE", "title": "选中顶面", "normal": "+Z"},
        {"cmd": f"S XY {f(TOWER_TAPER)}", "title": "顶面收到 0.72，圆柱变锥台"},
        {"cmd": "ALL", "title": "全选，准备倒角"},
        {"cmd": f"BEVEL {f(TOWER_BEVEL)} 2", "title": "全部边倒角 0.008 m 两段"},
        {"cmd": "FACE", "title": "选中倒角后的顶面", "normal": "+Z"},
        {"cmd": f"I {f(width)}", "title": f"顶面内插 {f(width)} m：顶面内切圆只有 {f(width / inset_rule.INSET_OF_INRADIUS)} m"},
        {"cmd": f"G Z -{f(sink)}", "title": "内插面下沉，做出塔架顶的浅口"},
        {"cmd": "EXIT", "title": "回到物体模式"},
        {"cmd": f"G Z {f(TOWER['depth'] / 2)}", "title": "抬到地面上"},
        {"cmd": f"G X {f(RING_RADIUS)}", "title": "先挪到圈边上，别和石头叠着"},
    ]


def ring_steps():
    return [
        {"cmd": "PICK Tower", "title": "回到塔架，让它围成一圈"},
        {"cmd": f"ARRAY RADIAL Z {RING_COUNT} {f(360 / RING_COUNT)}",
         "title": f"绕原点阵列 {RING_COUNT} 件：一键围成一圈"},
    ]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="courses/exp-quarry-unified")
    ap.add_argument("--id", default="exp-quarry-unified")
    a = ap.parse_args()
    chapters = [
        {"title": "原型：一块石头四步", "prep": "空场景，3D 游标在原点", "steps": rock_steps()},
        {"title": "第二件：锥台塔架", "prep": "石头做好，摆在原点", "steps": tower_steps()},
        {"title": "批量：两键铺开", "prep": "两件原型都在场景里", "steps": batch_steps()},
        {"title": "围成矿坑", "prep": "石头铺成一片", "steps": ring_steps()},
    ]
    course = {
        "title": "矿坑零件 · 一件到一片（统一成片实验）",
        "color": [0.62, 0.42, 0.2],
        "number": "00",
        "subtitle": "同一门课里先讲单件，再用阵列铺开，一支片拍完",
        "closing": "原型讲做法，阵列讲规模，同一套相机和 HUD",
        "summary": "验证批量阶段能不能留在同一个渲染链里，而不是拼两支视频",
        "view": [26, 34],
        "hero": [12, 40, 24],
        "material": "clay",
        "chapters": chapters,
    }
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{a.id}.json").write_text(json.dumps(course, ensure_ascii=False, indent=2) + "\n")
    (out / "catalog-entry.json").write_text(json.dumps(
        {"category": "procedural", "status": "experiment", "hidden": True}, indent=2) + "\n")
    print("wrote", out / f"{a.id}.json",
          "steps", sum(len(c["steps"]) for c in chapters),
          "tower inset", f(tower_inset()[0]))


if __name__ == "__main__":
    main()