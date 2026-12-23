"""Derive an experimental mirror route from the existing chair, not a new course."""
import argparse
import copy
import json
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "chair.json"
LEG = "椅腿组"


def step(cmd, title=None, **kwargs):
    return dict(cmd=cmd, title=title or cmd, **kwargs)


def independent_route(source):
    """Reconstruct the historical four-object control; retain shared seat/back.

    Legacy leg-section source is frozen with its Git commit. A redesign of the
    formal linked/mirror route needs explicit review before recomparing it.
    """
    course = copy.deepcopy(source)
    # Historical control drops the current four-name leg layout; F1 assembly
    # relations describe 椅腿前排/后排 and do not apply to this variant.
    for chapter in course['chapters']:
        chapter.pop('relations', None)
    chapters = course['chapters']
    legacy = json.loads(Path(__file__).with_name('legacy_legs.json').read_text(encoding='utf-8'))['chapters']
    def cmds(rows):
        return [[s['cmd'] for s in c['steps']] for c in rows]
    if cmds(chapters[2:4]) == cmds(legacy):
        return course
    if cmds(chapters[2:6]) != [
            ['ADD', 'TAB', 'S 0.1', 'S Z 5', 'G Z 0.5', 'G X 0.8', 'EXIT'],
            ['MIRROR X'], ['G Y 0.8'], ['D Y -1.6']]:
        raise ValueError('chair leg baseline changed; review alternate route')
    if chapters[5]['steps'][0].get('linked') is not True:
        raise ValueError('chair linked route changed; review alternate route')
    chapters[2:6] = legacy
    return course


def mirror_route(source):
    course = independent_route(source)
    # Fail rather than silently changing a newly redesigned course.
    chapters = course["chapters"]
    if ([s["cmd"] for s in chapters[2]["steps"]] !=
            ["ADD", "S 0.1", "S Z 5", "G Z 0.5", "G X 0.8", "G Y 0.8"]
            or [s["cmd"] for s in chapters[3]["steps"]] !=
            ["D X -1.6", "D Y -1.6", "D X 1.6"]):
        raise ValueError("chair leg baseline changed; review alternate route")
    course["subtitle"] = "同一把椅子的非破坏性镜像路线"
    chapters[2] = dict(title="制作单侧源腿", prep="物体原点留在世界原点；进入编辑模式后才移动网格。",
        result="右后侧一条 0.2 × 0.2 × 1 m 的源腿，中心位于 (0.8, 0.8, 0.5)。",
        steps=[
            step("ADD","添加腿部立方体",object=LEG),
            step("TAB","编辑源腿",view=[34,22],hints=["新建网格默认全选；若未全选按 A"]),
            step("S 0.1","整体缩小"),
            step("S Z 5","拉长椅腿"),
            step("G Z 0.5","腿底落地"),
            step("G X 0.8","网格移至右侧"),
            step("G Y 0.8","网格移至后侧"),
            step("EXIT","保留原点在椅子中心")],
        expect={LEG:dict(size=[.2,.2,1],center=[.8,.8,.5],tol=.00006)})
    chapters[3] = dict(title="两轴镜像得到四腿",
        prep="X/Y 两个局部镜像轴；源腿不碰镜像平面，不需要合并。",
        result="四条腿同形、同高，仍只编辑右后源腿。",
        steps=[step("MIRROR XY","打开 X、Y 镜像")],
        expect={LEG:dict(size=[1.8,1.8,1],center=[0,0,.5],tol=.00006,
            modifiers=["MIRROR"],topology=dict(components=4,boundaries=0,euler=8,
                nonmanifold_edges=0,degenerate_faces=0,self_intersections=0))})
    return course


def edit_demo(source):
    course = mirror_route(source)
    course["chapters"].append(dict(title="对照：修改一条，四条同步",steps=[
        step("PICK "+LEG,"选中腿部镜像组",view=[34,22]),
        step("TAB","只编辑右后源腿"),
        step("ALL","全选源腿顶点"),
        step("S XY 1.2","腿宽统一增加 20%"),
        step("EXIT","四条椅腿同步变宽")]))
    return course


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new alternate JSON path")
    parser.add_argument("--demo",action="store_true",help="append a source-edit demonstration")
    args = parser.parse_args()
    factory=edit_demo if args.demo else mirror_route
    data = factory(json.loads(SOURCE.read_text(encoding="utf-8")))
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
