"""Derive the evenly spaced shelf alternative from its existing V1 course."""
import argparse
import copy
import json
from pathlib import Path

SOURCE=Path(__file__).resolve().parents[1]/"shelf.json"
BOARD="底层层板"


def step(cmd,title=None,**kw):
    return dict(cmd=cmd,title=title or cmd,**kw)


def array_route(source):
    course=copy.deepcopy(source)
    ch=course["chapters"]
    if ([s["cmd"] for s in ch[2]["steps"]] !=
        ["ADD","S X 0.38","S Y 0.14","S Z 0.01","APPLY","G Z 0.11"] or
        [s["cmd"] for s in ch[3]["steps"]] !=
        ["TAB","FACE","BOUNDARY","BEVEL 0.004 2","CLEAR","EXIT"] or
        [s["cmd"] for s in ch[4]["steps"]] != ["D Z 0.49","D Z 0.49"]):
        raise ValueError("Shelf baseline changed; review the alternate route")
    course["subtitle"]="一块源层板与等距阵列"
    course["summary"]="侧板、背板独立；一块源层板派生三层"
    ch[3]["prep"]="正面朝向负 Y。先精修源板，阵列会保留每一层的倒角。"
    ch[4]=dict(title="定距阵列三层",
        prep="层板已应用缩放；关闭相对偏移，设局部 Z 恒定偏移 0.49 米，厚度改变不会改变中心间距。",
        result="三层中心高 0.11 / 0.60 / 1.09 米。只编辑底层源板。",
        expect={BOARD:dict(size=[.76,.28,1.],center=[0,0,.60],tol=.00006,
            modifiers=["ARRAY"],topology=dict(components=3,boundaries=0,euler=6,nonmanifold_edges=0,
            degenerate_faces=0,self_intersections=0))},
        steps=[step("ARRAY Z 3 0.49","恒定间距阵列 3 层",view=[22,18])])
    return course


def edit_demo(source):
    course=array_route(source)
    course["chapters"].append(dict(title="对照：改板厚，不改间距",
        prep="只缩放源网格 Z，固定偏移仍是 49 厘米。",
        result="三块层板同步变厚到 2.4 厘米，中心位置不动。",
        steps=[step("PICK "+BOARD,"选中阵列层板",view=[-24,18]),
            step("TAB","只编辑底层源板"),step("ALL","全选源网格"),
            step("S Z 1.2","板厚增加 20%"),step("EXIT","三层同步变厚")]))
    return course


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output",type=Path)
    ap.add_argument("--demo",action="store_true")
    a=ap.parse_args()
    factory=edit_demo if a.demo else array_route
    with a.output.open("x",encoding="utf-8") as f:
        json.dump(factory(json.loads(SOURCE.read_text(encoding="utf-8"))),
                  f,ensure_ascii=False,indent=2)
        f.write("\n")


if __name__=="__main__":
    main()
