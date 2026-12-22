"""Derive the rotated desk drawer from the existing real-dimension lesson.

Direct mode demonstrates the nonuniform wall thickness cost. Exact mode
restores the target cavity by editing its existing inner rings. No new DSL.
"""
import argparse
import copy
import json
import math
from pathlib import Path

from direct_route import DeskSpec, direct_route, _s


def _fmt(x):
    return f"{x:.9f}".rstrip("0").rstrip(".") or "0"


def thickness(spec):
    """World X/Y walls and world Z floor after cabinet shell rotation."""
    sx = spec.drawer_w / spec.cabinet_w
    sy = spec.drawer_d / spec.cabinet_h
    sz = spec.drawer_height / spec.cabinet_d
    return tuple(spec.wall * s for s in (sx, sy, sz))


def rotated_route(spec=None, *, exact=False):
    spec = spec or DeskSpec()
    lesson = direct_route(spec)
    desktop, cabinet, legs, board, drawer, assembly = lesson["chapters"]
    # Reorder related operations to avoid a PICK command and model the drawer
    # outside the cabinet before pushing it in. Retain the same eight objects.
    lesson["chapters"] = [desktop, cabinet, drawer, assembly, legs, board]
    handle = copy.deepcopy(drawer["steps"][5:11])
    if handle[0]["cmd"] != "FACE" or handle[3]["cmd"] != "BOUNDARY":
        raise ValueError("Review the drawer handle sequence in the direct lesson")
    # In the retained object rotation, local -Z now points toward world -Y.
    handle[0].update(normal="-Z", title="选择抽屉朝前的外壁")
    handle[3]["near"] = [0, -.24, -1]
    front_y = -math.ceil((max(spec.desktop_d, spec.cabinet_d)/2
                        + math.hypot(spec.cabinet_h, spec.cabinet_d)/2 + .05)*100)/100
    sx, sy, sz = (spec.drawer_w/spec.cabinet_w, spec.drawer_d/spec.cabinet_h,
                  spec.drawer_height/spec.cabinet_d)
    tx, ty, tz = thickness(spec)
    drawer["title"] = "从柜体空腔复用抽屉" + ("（精确壁厚）" if exact else "")
    drawer["prep"] = "柜体空腔已完成，独立复制至柜体前方；绕全局X轴旋转，使开口朝上。"
    drawer["result"] = (f"同样的 {spec.drawer_w:.2f}×{spec.drawer_d:.2f}×{spec.drawer_height:.2f} 米外盒；"
        + (f"各墙及底板均恢复到 {spec.drawer_wall*1000:.1f} mm。" if exact else
           f"非均匀壁厚：侧壁 {tx*1000:.3f}、前后 {ty*1000:.3f}、底板 {tz*1000:.3f} mm，本路线不等同于标准均厚抽屉。"))
    steps = [
        _s(f"D Y {_fmt(front_y)}", "独立复制柜体到柜前", spec.drawers()[0][0]),
        _s("R X -90", "将原柜口转到上方", view=[-19, 38]),
        _s(f"S X {_fmt(sx)}", "依柜口派生抽屉外宽"),
        _s(f"S Y {_fmt(sy)}", "依柜深派生抽屉外深"),
        _s(f"S Z {_fmt(sz)}", "缩至抽屉外高",
           narration=f"非均匀缩放改变壁厚，底板只剩 {tz*1000:.2f} 毫米。"),
        _s("APPLY", "应用尺寸缩放"),
        _s("TAB", "编辑抽屉", view=[-12, 12]),
    ]
    if exact:
        # Local -Y is opening at world +Z. Local Z is world Y.
        x = 1 - 2*spec.wall/spec.cabinet_w
        z = 1 - 2*spec.wall/spec.cabinet_h
        floor_y = 1 - 2*spec.wall/spec.cabinet_d
        inner = [[a, b, c] for b in (-1, floor_y) for a in (-x, x) for c in (-z, z)]
        new_x = 1 - 2*spec.drawer_wall/spec.drawer_w
        new_z = 1 - 2*spec.drawer_wall/spec.drawer_d
        floor = [[a, floor_y, c] for a in (-new_x, new_x) for c in (-new_z, new_z)]
        steps += [
            _s("VERT", "选择内腔八个顶点", near=inner, expect={"verts": 8},
               hints=["切换顶点选择，取消全选", "按 Shift 多选内腔上、下两圈八点，必要时切换视角"]),
            _s(f"S X {_fmt(new_x/x)}", "校正左右壁厚"),
            _s(f"S Y {_fmt(new_z/z)}", "校正前后壁厚"),
            _s("VERT", "选择内底四个顶点", near=floor, expect={"verts": 4},
               hints=["顶点选择，清除其他选点", "按 Shift 选内底四角"]),
            _s(f"G Z {_fmt(spec.drawer_wall-tz)}", "校正底板厚度"),
        ]
    drawer["steps"] = steps + handle + [_s("EXIT", "确认开口与拉手")]
    name = spec.drawers()[0][0]
    drawer["expect"][name]["center"] = [spec.cabinet_x, front_y-spec.drawer_handle_depth/2, spec.cabinet_h/2]
    # These axis-aligned shell rays no longer match once the drawer is rotated;
    # the native oracle checks the rotated wall thickness instead.
    drawer["expect"][name].pop("rays", None)
    assembly["prep"] = "已在柜口正前方，调整高度后沿Y轴推入，再关联复制两只抽屉。"
    assembly["steps"] = [
        _s(f"G Z {_fmt(spec.drawer_z-spec.cabinet_h/2)}", "调整到底层高度"),
        _s(f"G Y {_fmt(spec.drawer_origin_y-front_y)}", "推入柜体"),
    ] + assembly["steps"][3:]
    lesson.update(title="抽屉办公桌 · 柜壳旋转复用",
                  subtitle="复用已完成的空腔，独立控制抽屉位姿",
                  closing="验证旋转复用是否节省重复造型",
                  summary="三抽共享网格，柜体独立；均厚要求应选择准确校正或真实尺寸直建。")
    return lesson


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output", type=Path)
    ap.add_argument("--exact", action="store_true")
    ap.add_argument("--cabinet-width", type=float)
    args = ap.parse_args()
    spec = DeskSpec() if args.cabinet_width is None else DeskSpec(cabinet_w=args.cabinet_width)
    with args.output.open("x", encoding="utf8") as f:
        json.dump(rotated_route(spec, exact=args.exact), f, ensure_ascii=False, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
