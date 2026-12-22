"""Shared direct-dimension cabinet route for the desk and nightstand lessons.

One small generator covers both courses: cabinet shell, derived drawer dimensions,
optional desktop/top panel, optional legs and backboard.  It deliberately does not
try to be a general furniture framework yet; a third furniture family should first
fit these primitives before more abstractions are introduced.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Optional, Sequence


def _fmt(value: float) -> str:
    return f"{value:.8f}".rstrip("0").rstrip(".")


def _cm(value: float) -> str:
    return f"{round(value * 100, 2):g} 厘米"


def drawer_names(count: int) -> tuple[str, ...]:
    if count < 1:
        raise ValueError("drawer_count must be positive")
    if count == 2:
        return ("下层抽屉", "上层抽屉")
    if count == 3:
        return ("下层抽屉", "中层抽屉", "上层抽屉")
    return tuple(f"第{i + 1}层抽屉" for i in range(count))


def _step(cmd: str, title: str, obj: Optional[str] = None, **extra):
    row = {"cmd": cmd, "title": title}
    if obj:
        row["object"] = obj
    row.update(extra)
    return row


@dataclass(frozen=True)
class FurnitureSpec:
    """Desk defaults; nightstand_spec() overrides only the structural differences."""

    top_name: str = "桌面"
    top_w: float = 1.60
    top_d: float = 0.76
    top_t: float = 0.04

    cabinet_name: str = "右侧柜体"
    cabinet_w: float = 0.44
    cabinet_d: float = 0.68
    cabinet_h: float = 0.72
    cabinet_x: float = 0.54
    wall: float = 0.03

    drawer_count: int = 3
    drawer_side_clearance: float = 0.01
    drawer_front_gap: float = 0.01
    drawer_back_gap: float = 0.04
    drawer_gap: float = 0.01
    drawer_bottom_gap: float = 0.005
    drawer_wall: float = 0.02
    drawer_handle_inset: float = 0.08
    drawer_handle_depth: float = 0.045
    drawer_handle_bevel: float = 0.0075
    top_pull: float = 0.28

    bevel_width: float = 0.01
    bevel_segments: int = 3
    handle_bevel_segments: int = 3

    has_legs: bool = True
    leg_size: float = 0.06
    leg_x_margin: float = 0.10
    leg_y_margin: float = 0.08
    leg_names: tuple[str, str] = ("左前桌腿", "左后桌腿")

    has_backboard: bool = True
    backboard_name: str = "后挡板"
    board_height: float = 0.30
    board_thickness: float = 0.03

    subtitle: str = "桌面先行，柜口推导抽屉"
    closing: str = "六个章节完成同一张办公桌"

    # ---- Derived dimensions -------------------------------------------------
    @property
    def cavity_w(self) -> float:
        return self.cabinet_w - 2 * self.wall

    @property
    def cavity_d(self) -> float:
        return self.cabinet_d - self.wall

    @property
    def drawer_w(self) -> float:
        return self.cavity_w - 2 * self.drawer_side_clearance

    @property
    def drawer_d(self) -> float:
        return self.cabinet_d - self.wall - self.drawer_front_gap - self.drawer_back_gap

    @property
    def drawer_h(self) -> float:
        usable = (self.cabinet_h - 2 * self.wall
                  - (self.drawer_count - 1) * self.drawer_gap
                  - 2 * self.drawer_bottom_gap)
        return usable / self.drawer_count

    @property
    def drawer_step(self) -> float:
        return self.drawer_h + self.drawer_gap

    @property
    def drawer_z0(self) -> float:
        return self.wall + self.drawer_bottom_gap + self.drawer_h / 2

    @property
    def drawer_y0(self) -> float:
        # Body front sits just behind the shell's front plane.
        return -self.cabinet_d / 2 + self.drawer_front_gap + self.drawer_d / 2

    @property
    def top_z(self) -> float:
        return self.cabinet_h + self.top_t / 2

    @property
    def leg_y(self) -> float:
        if not self.has_legs:
            return 0.0
        return self.top_d / 2 - self.leg_y_margin

    @property
    def leg_x(self) -> float:
        return -(self.top_w / 2 - self.leg_x_margin)

    @property
    def board(self) -> dict:
        left = self.leg_x + self.leg_size / 2
        right = self.cabinet_x - self.cabinet_w / 2
        return {
            "w": right - left,
            "d": self.board_thickness,
            "h": self.board_height,
            "x": (left + right) / 2,
            "y": self.leg_y,
            "z": self.cabinet_h - self.board_height / 2,
        }

    @property
    def drawer_names(self) -> tuple[str, ...]:
        return drawer_names(self.drawer_count)

    # Read-only compatibility aliases for the first desk experiment's callers.
    @property
    def desktop_w(self) -> float:
        return self.top_w

    @property
    def desktop_d(self) -> float:
        return self.top_d

    @property
    def desktop_t(self) -> float:
        return self.top_t

    @property
    def drawer_height(self) -> float:
        return self.drawer_h

    @property
    def drawer_origin_y(self) -> float:
        return self.drawer_y0

    @property
    def drawer_z(self) -> float:
        return self.drawer_z0

    def drawers(self):
        return [(name, self.cabinet_x, self.drawer_y0,
                 self.drawer_z0 + i * self.drawer_step)
                for i, name in enumerate(self.drawer_names)]

    # ---- Validation ---------------------------------------------------------
    def validate(self) -> None:
        positive = ("top_w", "top_d", "top_t", "cabinet_w", "cabinet_d", "cabinet_h",
                    "wall", "drawer_handle_depth", "drawer_handle_bevel",
                    "drawer_handle_inset", "drawer_wall", "bevel_width")
        for field in positive:
            if getattr(self, field) <= 0:
                raise ValueError(f"{field} must be positive")
        for field in ("drawer_side_clearance", "drawer_front_gap", "drawer_back_gap",
                      "drawer_gap", "drawer_bottom_gap", "top_pull"):
            if getattr(self, field) < 0:
                raise ValueError(f"{field} must be non-negative")
        if self.bevel_segments < 1 or self.handle_bevel_segments < 1:
            raise ValueError("bevel segments must be positive")
        if self.drawer_count < 1:
            raise ValueError("drawer_count must be positive")
        if self.cabinet_w > self.top_w + 1e-9:
            raise ValueError("cabinet_w exceeds top width")
        if self.cabinet_d > self.top_d + 1e-9:
            raise ValueError("cabinet_d exceeds top depth")
        if self.cavity_w <= 0:
            raise ValueError("cabinet_w is too small for its wall thickness")
        if self.cavity_d <= 0:
            raise ValueError("cabinet_d is too small for its back wall")
        if self.drawer_w <= 0:
            raise ValueError("drawer width is not positive after side clearances")
        if self.drawer_d <= 0:
            raise ValueError("drawer depth is not positive after front/back clearances")
        if self.drawer_h <= 0:
            raise ValueError("drawer height is not positive for this cabinet height/count")
        if self.drawer_h <= 2 * self.wall:
            raise ValueError("drawer is too thin for its wall thickness")
        if self.drawer_wall * 2 >= min(self.drawer_w, self.drawer_d) - 1e-9:
            raise ValueError("drawer_wall is too large for the drawer footprint")
        handle_w = self.drawer_w - 2 * self.drawer_handle_inset
        handle_h = self.drawer_h - 2 * self.drawer_handle_inset
        if handle_w <= 0 or handle_h <= 0:
            raise ValueError("drawer_handle_inset leaves no material for the handle")
        if 2 * self.drawer_handle_bevel >= min(handle_w, handle_h) - 1e-9:
            raise ValueError("drawer_handle_bevel is too large for the handle face")
        if self.top_pull >= self.drawer_front_gap + self.drawer_d:
            raise ValueError("top_pull disengages the top drawer completely")
        if self.bevel_width * 2 >= min(self.top_w, self.top_d, self.top_t) - 1e-9:
            raise ValueError("top bevel is too large for the top panel")
        if self.has_legs:
            if self.leg_size <= 0 or self.leg_x_margin <= 0 or self.leg_y_margin <= 0:
                raise ValueError("leg dimensions and margins must be positive")
            if self.leg_size >= self.top_w / 2 or self.leg_size >= self.top_d / 2:
                raise ValueError("leg is too large for the top footprint")
            if self.has_backboard:
                if self.board_height <= 0 or self.board_thickness <= 0:
                    raise ValueError("backboard dimensions must be positive")
                if self.board_height > self.cabinet_h:
                    raise ValueError("backboard is taller than the cabinet")
                if self.board["w"] <= 0:
                    raise ValueError("backboard width is not positive between leg and cabinet")
                if self.board_thickness <= 0:
                    raise ValueError("backboard thickness must be positive")


def desk_spec() -> FurnitureSpec:
    return FurnitureSpec()


def nightstand_spec(**overrides) -> FurnitureSpec:
    base = FurnitureSpec(
        top_name="顶板",
        top_w=0.48,
        top_d=0.44,
        top_t=0.04,
        cabinet_name="柜体",
        cabinet_w=0.44,
        cabinet_d=0.40,
        cabinet_h=0.50,
        cabinet_x=0.0,
        wall=0.03,
        drawer_count=2,
        drawer_side_clearance=0.01,
        drawer_front_gap=0.0,
        drawer_back_gap=0.03,
        drawer_gap=0.01,
        drawer_bottom_gap=0.005,
        drawer_wall=0.02,
        drawer_handle_inset=0.08,
        drawer_handle_depth=0.045,
        drawer_handle_bevel=0.0075,
        top_pull=0.14,
        bevel_width=0.01,
        bevel_segments=3,
        handle_bevel_segments=3,
        has_legs=False,
        has_backboard=False,
        subtitle="顶板先行，柜口推导双抽",
        closing="四个章节完成双抽床头柜",
    )
    return replace(base, **overrides) if overrides else base


def build_route(spec: FurnitureSpec | None = None) -> dict:
    spec = spec or desk_spec()
    spec.validate()
    names = spec.drawer_names
    last_name = names[-1]

    top_scale = (spec.top_w / 2, spec.top_d / 2, spec.top_t / 2)
    cab_scale = (spec.cabinet_w / 2, spec.cabinet_d / 2, spec.cabinet_h / 2)
    drawer_scale = (spec.drawer_w / 2, spec.drawer_d / 2, spec.drawer_h / 2)
    leg_xy_scale = spec.leg_size / 2
    leg_z_scale = spec.cabinet_h / (2 * leg_xy_scale)
    drawer_cavity_depth = spec.drawer_h - spec.drawer_wall

    chapters = []

    chapters.append({
        "title": f"先定{spec.top_name}",
        "prep": "空场景，3D 游标在原点；在编辑模式直接按真实尺寸缩放。",
        "result": f"{spec.top_name} {_fmt(spec.top_w)}×{_fmt(spec.top_d)}×{_fmt(spec.top_t)} 米，厚度方向居中，上沿四边倒角。",
        "steps": [
            _step("ADD", f"添加{spec.top_name}", spec.top_name),
            _step("TAB", "进入编辑模式"),
            _step(f"S X {_fmt(top_scale[0])}", f"长 {_fmt(spec.top_w)} 米"),
            _step(f"S Y {_fmt(top_scale[1])}", f"深 {_cm(spec.top_d)}"),
            _step(f"S Z {_fmt(top_scale[2])}", f"板厚 {_cm(spec.top_t)}"),
            _step("FACE", f"选中{spec.top_name}顶面", normal="+Z"),
            _step("BOUNDARY", "保留顶面四边", near=[0, -1, 1]),
            _step(f"BEVEL {_fmt(spec.bevel_width)} {spec.bevel_segments}", f"修圆{spec.top_name}上沿"),
            _step("CLEAR", "检查三段倒角"),
            _step("EXIT", f"完成{spec.top_name}编辑"),
            _step(f"G Z {_fmt(spec.top_z)}", "把顶面放到支撑高度"),
        ],
        "expect": {spec.top_name: {"size": [spec.top_w, spec.top_d, spec.top_t],
                                   "center": [0, 0, spec.top_z], "tol": .001}},
    })

    cabinet_steps = [
        _step("ADD", f"添加{spec.cabinet_name}", spec.cabinet_name),
        _step("TAB", "进入编辑模式"),
        _step(f"S X {_fmt(cab_scale[0])}", f"柜宽 {_cm(spec.cabinet_w)}"),
        _step(f"S Y {_fmt(cab_scale[1])}", f"柜深 {_cm(spec.cabinet_d)}"),
        _step(f"S Z {_fmt(cab_scale[2])}", f"柜高 {_cm(spec.cabinet_h)}"),
        _step("FACE", "选中柜体正面", normal="-Y"),
        _step(f"I {_fmt(spec.wall)}", f"内插出 {_cm(spec.wall)} 柜框"),
        _step(f"E Y {_fmt(spec.cabinet_d - spec.wall)}", "向内挤出柜腔"),
        _step("EXIT", "检查柜腔深度"),
        _step(f"G Z {_fmt(spec.cabinet_h / 2)}", "让柜底落地"),
    ]
    if abs(spec.cabinet_x) > 1e-12:
        cabinet_steps.append(_step(f"G X {_fmt(spec.cabinet_x)}", "把柜体移到装配位置"))
    ray_y = -(spec.cabinet_d / 2 + 0.16)
    chapters.append({
        "title": f"真实尺寸做{spec.cabinet_name}",
        "prep": "正面朝向负 Y 轴；柜壁和背板一次按真实厚度制作。",
        "result": f"{spec.cabinet_name}宽 {_cm(spec.cabinet_w)}、深 {_cm(spec.cabinet_d)}、高 {_cm(spec.cabinet_h)}。",
        "steps": cabinet_steps,
        "expect": {spec.cabinet_name: {
            "size": [spec.cabinet_w, spec.cabinet_d, spec.cabinet_h],
            "center": [spec.cabinet_x, 0, spec.cabinet_h / 2], "tol": .001,
            "topology": {"components": 1, "boundaries": 0,
                         "nonmanifold_edges": 0, "self_intersections": 0},
            "rays": [{"name": "前口至柜背：内外两面相差板厚",
                      "from": [spec.cabinet_x, ray_y, spec.cabinet_h / 2],
                      "dir": [0, 1, 0],
                      "hits": [0.16 + spec.cabinet_d - spec.wall, 0.16 + spec.cabinet_d]}],
        }},
    })

    if spec.has_legs:
        front_name, back_name = spec.leg_names
        chapters.append({
            "title": f"{_cm(spec.leg_size)}桌腿与边距",
            "prep": f"桌腿按 {_cm(spec.leg_size)} 见方、{_cm(spec.cabinet_h)} 高制作；前后位置由桌面深度和边距推导。",
            "result": f"两条桌腿共享同一份网格，中心距前沿/后沿各 {_cm(spec.leg_y_margin)}。",
            "steps": [
                _step("ADD", "添加方腿坯", front_name),
                _step(f"S {_fmt(leg_xy_scale)}", f"缩成 {_cm(spec.leg_size)} 方块"),
                _step(f"S Z {_fmt(leg_z_scale)}", f"拉长至 {_cm(spec.cabinet_h)}"),
                _step(f"G Z {_fmt(spec.cabinet_h / 2)}", "让桌腿落地"),
                _step(f"G X {_fmt(spec.leg_x)}", "移到桌面左侧"),
                _step(f"G Y {_fmt(-spec.leg_y)}", "放到左前角"),
                _step(f"D Y {_fmt(2 * spec.leg_y)}", "关联复制后侧桌腿", back_name, linked=True),
            ],
            "expect": {
                front_name: {"size": [spec.leg_size, spec.leg_size, spec.cabinet_h],
                             "center": [spec.leg_x, -spec.leg_y, spec.cabinet_h / 2], "tol": .001},
                back_name: {"size": [spec.leg_size, spec.leg_size, spec.cabinet_h],
                            "center": [spec.leg_x, spec.leg_y, spec.cabinet_h / 2], "tol": .001},
            },
        })

    if spec.has_backboard:
        board = spec.board
        chapters.append({
            "title": spec.backboard_name,
            "prep": "挡板两端分别对齐左腿外侧和柜体靠背一侧，高度与柜顶齐平。",
            "result": f"{spec.backboard_name}宽 {_cm(board['w'])}、厚 {_cm(board['d'])}、高 {_cm(board['h'])}。",
            "steps": [
                _step("ADD", f"添加{spec.backboard_name}", spec.backboard_name),
                _step(f"S X {_fmt(board['w'] / 2)}", f"挡板宽 {_cm(board['w'])}"),
                _step(f"S Y {_fmt(board['d'] / 2)}", f"压薄至 {_cm(board['d'])}"),
                _step(f"S Z {_fmt(board['h'] / 2)}", f"挡板高 {_cm(board['h'])}"),
                _step(f"G X {_fmt(board['x'])}", "对齐两侧支撑"),
                _step(f"G Y {_fmt(board['y'])}", "移至桌后"),
                _step(f"G Z {_fmt(board['z'])}", "对齐柜体上沿"),
            ],
            "expect": {spec.backboard_name: {"size": [board["w"], board["d"], board["h"]],
                                             "center": [board["x"], board["y"], board["z"]], "tol": .001}},
        })

    chapters.append({
        "title": "从柜口推导一只抽屉",
        "prep": "抽屉宽、深、高均由柜内空间、板厚、间隙和层数推导；一次编辑完成拉手和内腔。",
        "result": f"抽屉外宽 {_cm(spec.drawer_w)}、体深 {_cm(spec.drawer_d)}、高 {_cm(spec.drawer_h)}；拉手凸出 {_cm(spec.drawer_handle_depth)}。",
        "steps": [
            _step("ADD", "添加抽屉坯", names[0]),
            _step("TAB", "进入编辑模式"),
            _step(f"S X {_fmt(drawer_scale[0])}", f"按柜口推导抽屉宽 {_cm(spec.drawer_w)}"),
            _step(f"S Y {_fmt(drawer_scale[1])}", f"抽屉体深 {_cm(spec.drawer_d)}"),
            _step(f"S Z {_fmt(drawer_scale[2])}", f"抽屉高 {_cm(spec.drawer_h)}"),
            _step("FACE", "选中抽屉正面", normal="-Y"),
            _step(f"I {_fmt(spec.drawer_handle_inset)}", "内插出拉手轮廓"),
            _step(f"E Y -{_fmt(spec.drawer_handle_depth)}", "向外挤出拉手"),
            _step("BOUNDARY", "选中拉手前沿", near=[0, -1, 0.24]),
            _step(f"BEVEL {_fmt(spec.drawer_handle_bevel)} {spec.handle_bevel_segments}", "修圆拉手前沿"),
            _step("CLEAR", "检查拉手倒角"),
            _step("FACE", "改选抽屉顶面", normal="+Z", near=[0, 0, 1]),
            _step(f"I {_fmt(spec.drawer_wall)}", "内插出侧壁和底厚"),
            _step(f"E Z -{_fmt(drawer_cavity_depth)}", "挖出抽屉内腔"),
            _step("EXIT", "检查抽屉开口"),
        ],
        "expect": {names[0]: {
            "size": [spec.drawer_w, spec.drawer_d + spec.drawer_handle_depth, spec.drawer_h],
            "center": [0, -spec.drawer_handle_depth / 2, 0], "tol": .001,
            "topology": {"components": 1, "boundaries": 0,
                         "nonmanifold_edges": 0, "self_intersections": 0},
            # The direct route starts at real dimensions, but still declares the
            # cavity thickness so a wrong inset/extrude cannot silently pass.
            "rays": [
                {"name": f"抽屉底厚 {_cm(spec.drawer_wall)}",
                 "from": [0, 0, spec.drawer_h / 2 + 0.2], "dir": [0, 0, -1],
                 "hits": [spec.drawer_h + 0.2 - spec.drawer_wall,
                          spec.drawer_h + 0.2]},
                {"name": f"两侧壁各 {_cm(spec.drawer_wall)}",
                 "from": [-(spec.drawer_w / 2 + 0.2), 0, 0], "dir": [1, 0, 0],
                 "hits": [0.2, 0.2 + spec.drawer_wall,
                          0.2 + spec.drawer_w - spec.drawer_wall,
                          0.2 + spec.drawer_w]},
            ],
        }},
    })

    install_steps = []
    if abs(spec.cabinet_x) > 1e-12:
        install_steps.append(_step(f"G X {_fmt(spec.cabinet_x)}", "对准柜口中心"))
    install_steps.extend([
        _step(f"G Y {_fmt(spec.drawer_y0)}", "推入柜体"),
        _step(f"G Z {_fmt(spec.drawer_z0)}", "对齐底层高度"),
    ])
    for i in range(1, spec.drawer_count):
        install_steps.append(_step(f"D Z {_fmt(spec.drawer_step)}",
                                   f"关联复制{names[i]}", names[i], linked=True))
    install_steps.append(_step(f"G Y -{_fmt(spec.top_pull)}", "拉开顶层抽屉"))
    chapters.append({
        "title": f"安装{spec.drawer_count}层联动抽屉",
        "prep": f"保留 {spec.drawer_count} 层独立位置；共享同一网格以便一次改形。",
        "result": f"{spec.drawer_count} 只抽屉逐层对齐，顶层拉开 {_cm(spec.top_pull)}。",
        "steps": install_steps,
        "expect": {
            name: {
                "size": [spec.drawer_w, spec.drawer_d + spec.drawer_handle_depth, spec.drawer_h],
                "center": [spec.cabinet_x,
                           spec.drawer_y0 + (-spec.top_pull if name == last_name else 0) - spec.drawer_handle_depth / 2,
                           spec.drawer_z0 + i * spec.drawer_step],
                "tol": .001,
            }
            for i, name in enumerate(names)
        },
    })

    return {
        "chapters": chapters,
        "subtitle": spec.subtitle,
        "closing": spec.closing,
        "summary": f"{len(names) + 1 + (2 if spec.has_legs else 0) + (1 if spec.has_backboard else 0) + 1} 个可独立放置物体；关联抽屉共享网格，编辑一只即可同步。",
        "view": [26, 22],
        "hero": [-37, -14, 17],
        "color": [0.94, 0.68, 0.42],
        "material": "satin",
    }