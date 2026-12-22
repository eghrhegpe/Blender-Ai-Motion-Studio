"""Direct-dimension desk route: five mesh datablocks for eight independently placeable objects.

The formal desk lesson is left untouched.  This variant rebuilds the same desk without
working at twice size and without keeping non-unit scale on the cabinet or drawers.
Drawer dimensions are derived from the cabinet shell instead of being copied as literal
numbers, so a parameter change propagates through the whole route.
"""
from __future__ import annotations

from dataclasses import dataclass
import copy
import json

SOURCE = __import__("pathlib").Path(__file__).resolve().parents[1] / "desk.json"


@dataclass(frozen=True)
class DeskSpec:
    desktop_w: float = 1.6
    desktop_d: float = 0.76
    desktop_t: float = 0.04
    cabinet_w: float = 0.44
    cabinet_d: float = 0.68
    cabinet_h: float = 0.72
    cabinet_x: float = 0.54
    wall: float = 0.03
    drawer_side_clearance: float = 0.01
    drawer_front_gap: float = 0.01
    drawer_back_gap: float = 0.04
    drawer_height: float = 0.21
    drawer_gap: float = 0.01
    drawer_bottom_gap: float = 0.005
    drawer_count: int = 3
    drawer_handle_inset: float = 0.08
    drawer_handle_depth: float = 0.045
    drawer_handle_bevel: float = 0.0075
    drawer_wall: float = 0.02
    top_pull: float = 0.28
    leg_size: float = 0.06
    leg_left_x: float = -0.7
    leg_front_y: float = -0.3
    board_height: float = 0.3
    board_thickness: float = 0.03
    bevel_width: float = 0.01
    bevel_segments: int = 3

    @property
    def desktop_z(self):
        return self.cabinet_h + self.desktop_t / 2

    @property
    def cavity_w(self):
        return self.cabinet_w - 2 * self.wall

    @property
    def drawer_w(self):
        return self.cavity_w - 2 * self.drawer_side_clearance

    @property
    def drawer_d(self):
        # Open at the front; the only back wall is one shell thickness.
        return self.cabinet_d - self.wall - self.drawer_front_gap - self.drawer_back_gap

    @property
    def drawer_origin_y(self):
        # Body front sits just behind the shell's front plane.
        return -self.cabinet_d / 2 + self.drawer_front_gap + self.drawer_d / 2

    @property
    def drawer_z(self):
        return self.wall + self.drawer_bottom_gap + self.drawer_height / 2

    def drawers(self):
        if self.drawer_count < 1:
            raise ValueError("drawer_count must be positive")
        result = []
        for i in range(self.drawer_count):
            name = {0: "下层抽屉", 1: "中层抽屉"}.get(i, f"第{i + 1}层抽屉")
            if self.drawer_count == 3 and i == 2:
                name = "上层抽屉"
            result.append((name, self.cabinet_x, self.drawer_origin_y, self.drawer_z + i * (self.drawer_height + self.drawer_gap)))
        return result

    def board(self):
        left = self.leg_left_x + self.leg_size / 2
        right = self.cabinet_x - self.cabinet_w / 2
        return {
            "w": right - left,
            "d": self.board_thickness,
            "h": self.board_height,
            "x": (left + right) / 2,
            "y": self.leg_front_y + (0.3 - self.leg_front_y),
            "z": self.cabinet_h - self.board_height / 2,
        }


def _s(cmd, title, obj=None, **extra):
    row = {"cmd": cmd, "title": title}
    if obj:
        row["object"] = obj
    row.update(extra)
    return row


def _fmt(x):
    return f"{x:.6f}".rstrip("0").rstrip(".")


def direct_route(spec: DeskSpec | None = None):
    spec = spec or DeskSpec()
    if spec.drawer_count != 3:
        # The published desk contract names exactly three drawers; other counts belong
        # to future nightstand/cabinet generators with their own naming contract.
        raise ValueError("this route keeps the desk's three-drawer object contract")
    dnames = [x[0] for x in spec.drawers()]
    board = spec.board()
    desktop_scale = (spec.desktop_w / 2, spec.desktop_d / 2, spec.desktop_t / 2)
    cab_scale = (spec.cabinet_w / 2, spec.cabinet_d / 2, spec.cabinet_h / 2)
    drawer_scale = (spec.drawer_w / 2, spec.drawer_d / 2, spec.drawer_height / 2)
    leg_xy_scale = spec.leg_size / 2
    leg_z_scale = spec.cabinet_h / (2 * leg_xy_scale)
    drawer_inset = spec.drawer_wall
    drawer_depth_edit = spec.drawer_height - spec.drawer_wall
    top_drawer_y = spec.drawer_origin_y - spec.top_pull

    chapters = [
        {
            "title": "先定桌面",
            "prep": "空场景，3D 游标在原点；在编辑模式直接按真实尺寸缩放。",
            "result": "桌板 1.6×0.76×0.04 米，厚度方向居中，上沿四边倒角。",
            "steps": [
                _s("ADD", "添加桌面", "桌面"),
                _s("TAB", "进入编辑模式"),
                _s(f"S X {_fmt(desktop_scale[0])}", "桌长 1.6 米"),
                _s(f"S Y {_fmt(desktop_scale[1])}", "桌深 76 厘米"),
                _s(f"S Z {_fmt(desktop_scale[2])}", "桌板厚 4 厘米"),
                _s("FACE", "选中桌板顶面", normal="+Z"),
                _s("BOUNDARY", "保留顶面四边", near=[0, -1, 1]),
                _s(f"BEVEL {_fmt(spec.bevel_width)} {spec.bevel_segments}", "修圆桌面上沿"),
                _s("CLEAR", "检查三段倒角"),
                _s("EXIT", "完成桌板编辑"),
                _s(f"G Z {_fmt(spec.desktop_z)}", "把桌板放到支撑高度"),
            ],
            "expect": {"桌面": {"size": [spec.desktop_w, spec.desktop_d, spec.desktop_t],
                                 "center": [0, 0, spec.desktop_z], "tol": .001}},
        },
        {
            "title": "真实尺寸做柜体",
            "prep": "正面朝向负 Y 轴；柜壁和背板一次按 3 厘米制作。",
            "result": "右侧柜体宽 44 厘米、深 68 厘米、高 72 厘米，内部深 65 厘米。",
            "steps": [
                _s("ADD", "添加柜体", "右侧柜体"),
                _s("TAB", "进入编辑模式"),
                _s(f"S X {_fmt(cab_scale[0])}", "柜宽 44 厘米"),
                _s(f"S Y {_fmt(cab_scale[1])}", "柜深 68 厘米"),
                _s(f"S Z {_fmt(cab_scale[2])}", "柜高 72 厘米"),
                _s("FACE", "选中柜体正面", normal="-Y"),
                _s(f"I {_fmt(spec.wall)}", "内插出 3 厘米柜框"),
                _s(f"E Y {_fmt(spec.cabinet_d - spec.wall)}", "向内挤出柜腔"),
                _s("EXIT", "检查柜腔深度"),
                _s(f"G Z {_fmt(spec.cabinet_h / 2)}", "让柜底落地"),
                _s(f"G X {_fmt(spec.cabinet_x)}", "把柜体移到右侧"),
            ],
            "expect": {"右侧柜体": {"size": [spec.cabinet_w, spec.cabinet_d, spec.cabinet_h],
                                     "center": [spec.cabinet_x, 0, spec.cabinet_h / 2], "tol": .001,
                                     "topology": {"components": 1, "boundaries": 0,
                                                  "nonmanifold_edges": 0, "self_intersections": 0},
                                     "rays": [{"name": "前口至柜背：内外两面相差30mm",
                                               "from": [spec.cabinet_x, -0.5, spec.cabinet_h / 2],
                                               "dir": [0, 1, 0],
                                               "hits": [0.81, 0.84]}]}},
        },
        {
            "title": "左侧两条桌腿",
            "prep": "桌腿直接按 6 厘米见方、72 厘米高制作。",
            "result": "两条左腿共享同一份网格，只保留各自位置与比例。",
            "steps": [
                _s("ADD", "添加方腿坯", "左前桌腿"),
                _s(f"S {_fmt(leg_xy_scale)}", "缩成 6 厘米方块"),
                _s(f"S Z {_fmt(leg_z_scale)}", "拉长至 72 厘米"),
                _s(f"G Z {_fmt(spec.cabinet_h / 2)}", "让桌腿落地"),
                _s(f"G X {_fmt(spec.leg_left_x)}", "移到桌面左侧"),
                _s(f"G Y {_fmt(spec.leg_front_y)}", "放到左前角"),
                _s(f"D Y {_fmt(0.3 - spec.leg_front_y)}", "关联复制后侧桌腿", "左后桌腿", linked=True),
            ],
            "expect": {
                "左前桌腿": {"size": [spec.leg_size, spec.leg_size, spec.cabinet_h],
                            "center": [spec.leg_left_x, spec.leg_front_y, spec.cabinet_h / 2], "tol": .001},
                "左后桌腿": {"size": [spec.leg_size, spec.leg_size, spec.cabinet_h],
                            "center": [spec.leg_left_x, 0.3, spec.cabinet_h / 2], "tol": .001},
            },
        },
        {
            "title": "后挡板",
            "prep": "挡板两端分别对齐左腿外侧和柜体左侧。",
            "result": "后挡板宽 99 厘米、厚 3 厘米、高 30 厘米。",
            "steps": [
                _s("ADD", "添加后挡板", "后挡板"),
                _s(f"S X {_fmt(board['w'] / 2)}", "挡板宽 99 厘米"),
                _s(f"S Y {_fmt(board['d'] / 2)}", "压薄至 3 厘米"),
                _s(f"S Z {_fmt(board['h'] / 2)}", "挡板高 30 厘米"),
                _s(f"G X {_fmt(board['x'])}", "对齐两侧支撑"),
                _s(f"G Y {_fmt(board['y'])}", "移至桌后"),
                _s(f"G Z {_fmt(board['z'])}", "对齐柜体上沿"),
            ],
            "expect": {"后挡板": {"size": [board["w"], board["d"], board["h"]],
                                 "center": [board["x"], board["y"], board["z"]], "tol": .001}},
        },
        {
            "title": "从柜口推导一只抽屉",
            "prep": "抽屉宽 = 柜内宽 − 两侧各 1 厘米间隙；深 = 柜深 − 背板 − 前后间隙。",
            "result": f"抽屉外宽 {spec.drawer_w:.2f} 米、体深 {spec.drawer_d:.2f} 米、高 {spec.drawer_height:.2f} 米；一次编辑完成拉手和内腔。",
            "steps": [
                _s("ADD", "添加抽屉坯", dnames[0]),
                _s("TAB", "进入编辑模式"),
                _s(f"S X {_fmt(drawer_scale[0])}", "按柜口推导抽屉宽"),
                _s(f"S Y {_fmt(drawer_scale[1])}", "抽屉体深 60 厘米"),
                _s(f"S Z {_fmt(drawer_scale[2])}", "抽屉高 21 厘米"),
                _s("FACE", "选中抽屉正面", normal="-Y"),
                _s(f"I {_fmt(spec.drawer_handle_inset)}", "内插出拉手轮廓"),
                _s(f"E Y -{_fmt(spec.drawer_handle_depth)}", "向外挤出拉手"),
                _s("BOUNDARY", "选中拉手前沿", near=[0, -1, 0.24]),
                _s(f"BEVEL {_fmt(spec.drawer_handle_bevel)} {spec.bevel_segments}", "修圆拉手前沿"),
                _s("CLEAR", "检查拉手倒角"),
                _s("FACE", "改选抽屉顶面", normal="+Z", near=[0, 0, 1]),
                _s(f"I {_fmt(drawer_inset)}", "内插出侧壁和底厚"),
                _s(f"E Z -{_fmt(drawer_depth_edit)}", "挖出抽屉内腔"),
                _s("EXIT", "检查抽屉开口"),
            ],
            "expect": {dnames[0]: {"size": [spec.drawer_w, spec.drawer_d + spec.drawer_handle_depth, spec.drawer_height],
                                    "center": [0, -spec.drawer_handle_depth / 2, 0], "tol": .001,
                                    "topology": {"components": 1, "boundaries": 0,
                                                 "nonmanifold_edges": 0, "self_intersections": 0}}},
        },
        {
            "title": "安装三层联动抽屉",
            "prep": "保留三层独立位置，三只共享同一网格以便一次改形。",
            "result": "三只抽屉逐层对齐，顶层拉开 28 厘米。",
            "steps": [
                _s(f"G X {_fmt(spec.cabinet_x)}", "对准柜口中心"),
                _s(f"G Y {_fmt(spec.drawer_origin_y)}", "推入柜体"),
                _s(f"G Z {_fmt(spec.drawer_z)}", "对齐底层高度"),
                _s(f"D Z {_fmt(spec.drawer_height + spec.drawer_gap)}", "关联复制中层抽屉", "中层抽屉", linked=True),
                _s(f"D Z {_fmt(spec.drawer_height + spec.drawer_gap)}", "关联复制上层抽屉", "上层抽屉", linked=True),
                _s(f"G Y -{_fmt(spec.top_pull)}", "拉开顶层抽屉"),
            ],
            "expect": {name: {"size": [spec.drawer_w, spec.drawer_d + spec.drawer_handle_depth, spec.drawer_height],
                              "center": [spec.cabinet_x, y + (-spec.top_pull if name == "上层抽屉" else 0) - spec.drawer_handle_depth / 2, z], "tol": .001}
                       for name, _, y, z in spec.drawers()},
        },
    ]
    return {
        "title": "抽屉办公桌 · 真实尺寸直建",
        "number": "03",
        "subtitle": "桌面先行，柜口推导抽屉",
        "closing": "六个章节完成同一张办公桌",
        "summary": "五份独立网格、八个可独立放置物体；修改一只抽屉网格，三层联动。",
        "view": [26, 22],
        "hero": [-37, -14, 17],
        "color": [0.94, 0.68, 0.42],
        "material": "satin",
        "chapters": chapters,
    }


def main():
    import argparse
    from pathlib import Path
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output", type=Path)
    ap.add_argument("--cabinet-width", type=float, default=None,
                    help="optional structural variant; drawer width is derived automatically")
    args = ap.parse_args()
    source = json.loads(SOURCE.read_text(encoding="utf-8"))
    spec = DeskSpec() if args.cabinet_width is None else DeskSpec(cabinet_w=args.cabinet_width)
    lesson = direct_route(spec)
    # Keep the public title/number/material metadata of the formal desk course.
    for key in ("title", "number", "subtitle", "closing", "summary", "view", "hero", "color", "material"):
        if key not in ("title", "subtitle", "closing", "summary"):
            lesson[key] = copy.deepcopy(source[key])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(lesson, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()