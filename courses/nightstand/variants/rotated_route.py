"""Derive the independent-copy/rotate hollow-body drawer trial.

Direct mode has nonuniform walls; exact mode corrects only the existing
inner cavity rings. No source course or engine operation changes.
"""
import argparse
import copy
import json
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "nightstand.json"

# A changed source may invalidate scale ratios, local face directions and the
# placement calculation. Require review instead of generating a stale trial.
SOURCE_COMMANDS = (
    ("ADD", "S X 0.44", "S Y 0.4", "S Z 0.5", "APPLY"),
    ("TAB", "FACE", "I 0.06", "E Y 0.74", "EXIT", "S 0.5", "G Z 0.25"),
    ("ADD", "G X -0.75", "S X 0.36", "S Y 0.34", "S Z 0.21", "APPLY"),
    ("TAB", "FACE", "I 0.16", "E Y -0.09", "BOUNDARY", "BEVEL 0.015 3", "CLEAR"),
    ("FACE", "I 0.04", "E Z -0.38", "EXIT", "S 0.5"),
    ("G Z 0.14", "G Y -0.6", "G X 0.75", "G Y 0.57", "D Z 0.22", "G Y -0.14"),
    ("ADD", "S X 0.24", "S Y 0.22", "S Z 0.02", "G Z 0.52", "APPLY",
     "TAB", "FACE", "BOUNDARY", "BEVEL 0.01 3", "CLEAR", "EXIT"),
)


def step(cmd, title, **fields):
    return dict(cmd=cmd, title=title, **fields)


def rotated_route(source, *, exact=False):
    lesson = copy.deepcopy(source)
    chapters = lesson["chapters"]
    if tuple(tuple(s["cmd"] for s in c["steps"]) for c in chapters) != SOURCE_COMMANDS:
        raise ValueError("Nightstand dimensions or steps changed; review the rotated route")
    if (
        chapters[0]["steps"][0].get("object") != "柜体"
        or chapters[1]["steps"][1].get("normal") != "-Y"
        or chapters[2]["steps"][0].get("object") != "下层抽屉"
        or chapters[3]["steps"][1].get("normal") != "-Y"
        or chapters[4]["steps"][0].get("normal") != "+Z"
        or chapters[5]["steps"][4].get("object") != "上层抽屉"
    ):
        raise ValueError("Nightstand orientation or names changed; review the rotated route")

    lesson["subtitle"] = "独立复制柜壳后旋转做抽屉，再关联复制装配"
    chapters[2] = {
        "title": "复用柜壳制作抽屉",
        "prep": "柜壳朝前开放；先独立复制到柜体前方，再旋转成朝上开口。",
        "result": "抽屉盒宽36厘米、深34厘米、高21厘米；由柜壳非等比缩放得到非均匀壁厚。",
        "steps": [
            step("D Y -0.6", "独立复制到柜前", object="下层抽屉",
                 narration="柜体与抽屉尺寸不同，先用独立复制，避免后续网格编辑波及柜体。"),
            step("R X -90", "把柜口旋转朝上", view=[-19, 38]),
            step("S X 0.818181818", "宽度缩至36厘米"),
            step("S Y 0.68", "深度缩至34厘米"),
            step("S Z 0.525", "高度缩至21厘米",
                 narration="左右壁约2.45厘米，前后壁约2.04厘米，底板约1.575厘米；本试验不是原课均匀2厘米壁厚。"),
            step("APPLY", "应用抽屉缩放"),
            step("TAB", "进入编辑模式", view=[-12, 12]),
        ],
    }
    if exact:
        # Local coordinates are normalized to the rotated object mesh bounds.
        # Local -Y is world +Z; local Z is world Y. Pick existing rings, not
        # vertex IDs. The dimensions were guarded against the formal lesson.
        inner = [[x, y, z] for y in (-1, .85)
                 for x in (-.863636364, .863636364) for z in (-.88, .88)]
        floor = [[x, .85, z] for x in (-.863636364, .863636364)
                 for z in (-.88, .88)]
        ch = chapters[2]
        ch["result"] = "抽屉盒宽36厘米、深34厘米、高21厘米，侧壁与底板均校正为2厘米。"
        ch["steps"][4]["narration"] = "非等比缩放会改变厚度；下一步只校正内腔，保留外形。"
        ch["steps"].extend([
            step("VERT", "选中内腔上下两圈八个顶点", near=inner, expect={"verts": 8},
                 hints=["切换顶点选择，清除原选择", "按住 Shift 多选内腔上、下两圈共8点，必要时转动视角"],
                 narration="透视选中两圈内侧顶点，不选外壳。"),
            step("S X 1.029239766", "内腔宽修正为32厘米"),
            step("S Y 1.002673797", "内腔深修正为30厘米"),
            step("VERT", "仅选内底四顶点", near=floor, expect={"verts": 4},
                 hints=["顶点选择，先取消全选", "按住 Shift 多选内底四个角"]),
            step("G Z 0.00425", "底板厚度修正为2厘米"),
        ])
    chapters[3] = {
        "title": "一体式拉手",
        "prep": "顶开抽屉已成形；在朝前的外壁上制作拉手。物体仍有90度旋转，下面使用局部面法线和世界轴向位移。",
        "result": "拉手宽20厘米、高5厘米、突出4.5厘米。",
        "steps": [
            step("FACE", "选中抽屉外前壁", normal="-Z",
                 hints=["主键盘 · 面选择", "点击新的朝前外壁中心"]),
            step("I 0.08", "内插出拉手轮廓"),
            step("E Y -0.045", "向外挤出拉手"),
            step("BOUNDARY", "选中拉手前沿", near=[0, -0.24, -1]),
            step("BEVEL 0.0075 3", "修圆拉手前沿"),
            step("CLEAR", "检查拉手倒角"),
            step("EXIT", "检查抽屉成品", view=[-26, 32]),
        ],
    }
    del chapters[4]
    assembly = chapters[4]
    moves = assembly["steps"]
    copy_step = moves[4]
    copy_step.update(linked=True, title="关联复制顶层抽屉",
                     narration="已经造好的两个抽屉形状相同，此次使用关联复制，共享网格但位置仍独立。")
    assembly["prep"] = "抽屉已在柜体正前方，只需调整高度并推入，再沿Z轴关联复制。"
    assembly["steps"] = [
        step("G Z -0.11", "对齐底层高度"),
        moves[3],
        copy_step,
        moves[5],
    ]
    return lesson


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--exact", action="store_true", help="correct the inner cavity to uniform 20 mm wall thickness")
    args = parser.parse_args()
    lesson = rotated_route(json.loads(SOURCE.read_text(encoding="utf-8")), exact=args.exact)
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(lesson, output, ensure_ascii=False, indent=2)
        output.write("\n")


if __name__ == "__main__":
    main()
