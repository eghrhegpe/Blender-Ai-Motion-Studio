"""RenderPlan Phase A: pure-stdlib layout facts, validation and resolution.

This module deliberately knows nothing about Pillow, Blender, browsers or HTML.
It defines the contract shared by every render adapter:

    LayoutSpec (unresolved constraints/facts)
        -> validate_spec()
        -> resolve()
    ResolvedPlan (immutable coordinates ready for an adapter)

Phase A only records the current layouts as ``LayoutSpec`` data. It does not
change any renderer. P0 regions must declare a minimum readable size; a P0
region that cannot fit raises ``LayoutError`` instead of silently shrinking.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Iterable, Mapping, Optional, Tuple
import hashlib
import json

SCHEMA = 1
PRIORITIES = ("P0", "P1", "P2", "P3")
OVERFLOWS = ("clip", "shrink", "wrap", "hide", "forbid")
SPEC_KEYS = {"schema", "id", "surface", "canvas", "safe_area", "theme", "regions", "notes", "metadata", "source"}
REGION_KEYS = {"rect", "priority", "content", "overflow", "min_size", "font_size", "notes", "metadata"}
SAFE_AREA_KEYS = {"top", "right", "bottom", "left"}
_EPS = 1e-6


class LayoutError(ValueError):
    """Invalid layout fact, or a P0 region that no longer fits its minimum."""


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _rect(value: Any, path: str) -> Tuple[float, float, float, float]:
    if isinstance(value, Mapping):
        if set(value) != {"x", "y", "w", "h"}:
            raise LayoutError(f"{path} mapping must contain exactly x, y, w, h")
        value = (value["x"], value["y"], value["w"], value["h"])
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        raise LayoutError(f"{path} must be [x, y, w, h]")
    if not all(_is_number(v) for v in value):
        raise LayoutError(f"{path} must contain numbers")
    x, y, w, h = (float(v) for v in value)
    if w <= 0 or h <= 0:
        raise LayoutError(f"{path} width and height must be positive")
    if x < -_EPS or y < -_EPS:
        raise LayoutError(f"{path} must start inside the canvas")
    return x, y, w, h


def _safe_area(value: Any, path: str = "safe_area") -> Dict[str, float]:
    if value is None:
        return {k: 0.0 for k in ("top", "right", "bottom", "left")}
    if not isinstance(value, Mapping):
        raise LayoutError(f"{path} must be an object")
    unknown = set(value) - SAFE_AREA_KEYS
    if unknown:
        raise LayoutError(f"{path} has unknown field(s): {', '.join(sorted(unknown))}")
    out = {}
    for key in ("top", "right", "bottom", "left"):
        raw = value.get(key, 0)
        if not _is_number(raw) or raw < 0:
            raise LayoutError(f"{path}.{key} must be a non-negative number")
        out[key] = float(raw)
    return out


def validate_spec(spec: Mapping[str, Any]) -> Mapping[str, Any]:
    """Validate a LayoutSpec and return it unchanged.

    Raises ``LayoutError`` with a path-qualified message on the first problem.
    """
    if not isinstance(spec, Mapping):
        raise LayoutError("layout spec must be an object")
    unknown = set(spec) - SPEC_KEYS
    if unknown:
        raise LayoutError(f"layout spec has unknown field(s): {', '.join(sorted(unknown))}")
    for key in ("schema", "id", "surface", "canvas", "regions"):
        if key not in spec:
            raise LayoutError(f"layout spec missing {key}")
    if spec["schema"] != SCHEMA:
        raise LayoutError(f"schema must be {SCHEMA}")
    for key in ("id", "surface"):
        if not isinstance(spec[key], str) or not spec[key].strip():
            raise LayoutError(f"{key} must be a non-empty string")
    canvas = spec["canvas"]
    if not isinstance(canvas, Mapping) or set(canvas) != {"w", "h"}:
        raise LayoutError("canvas must contain exactly w and h")
    cw, ch = canvas["w"], canvas["h"]
    if not _is_number(cw) or not _is_number(ch) or cw <= 0 or ch <= 0:
        raise LayoutError("canvas w and h must be positive numbers")
    if abs(cw - round(cw)) > _EPS or abs(ch - round(ch)) > _EPS:
        raise LayoutError("canvas w and h must be integers")
    cw, ch = float(cw), float(ch)
    safe = _safe_area(spec.get("safe_area"))
    if safe["left"] + safe["right"] >= cw or safe["top"] + safe["bottom"] >= ch:
        raise LayoutError("safe_area leaves no drawable area")
    if "theme" in spec and spec["theme"] is not None and not isinstance(spec["theme"], str):
        raise LayoutError("theme must be a string or null")
    regions = spec["regions"]
    if not isinstance(regions, Mapping) or not regions:
        raise LayoutError("regions must be a non-empty object")
    for name, region in regions.items():
        path = f"regions.{name}"
        if not isinstance(name, str) or not name.strip():
            raise LayoutError("region names must be non-empty strings")
        if not isinstance(region, Mapping):
            raise LayoutError(f"{path} must be an object")
        unknown = set(region) - REGION_KEYS
        if unknown:
            raise LayoutError(f"{path} has unknown field(s): {', '.join(sorted(unknown))}")
        for key in ("rect", "priority", "content"):
            if key not in region:
                raise LayoutError(f"{path} missing {key}")
        priority = region["priority"]
        if priority not in PRIORITIES:
            raise LayoutError(f"{path}.priority must be one of {', '.join(PRIORITIES)}")
        if not isinstance(region["content"], str) or not region["content"].strip():
            raise LayoutError(f"{path}.content must be a non-empty string")
        overflow = region.get("overflow", "clip")
        if overflow not in OVERFLOWS:
            raise LayoutError(f"{path}.overflow must be one of {', '.join(OVERFLOWS)}")
        x, y, w, h = _rect(region["rect"], f"{path}.rect")
        if x + w > cw + _EPS or y + h > ch + _EPS:
            raise LayoutError(f"{path}.rect exceeds canvas {int(cw)}x{int(ch)}")
        if x < safe["left"] - _EPS or y < safe["top"] - _EPS \
                or x + w > cw - safe["right"] + _EPS or y + h > ch - safe["bottom"] + _EPS:
            raise LayoutError(f"{path}.rect exceeds safe_area")
        if "font_size" in region and region["font_size"] is not None:
            if not _is_number(region["font_size"]) or region["font_size"] <= 0:
                raise LayoutError(f"{path}.font_size must be a positive number")
        if "min_size" in region and region["min_size"] is not None:
            mw, mh = _rect([x, y, *region["min_size"]], f"{path}.min_size")[2:]
            if w + _EPS < mw or h + _EPS < mh:
                raise LayoutError(
                    f"{priority} region '{name}' does not fit its minimum size "
                    f"({w:g}x{h:g} < {mw:g}x{mh:g}); layout infeasible"
                )
        elif priority == "P0":
            raise LayoutError(f"P0 region '{name}' must declare min_size")
    return spec


@dataclass(frozen=True)
class ResolvedRegion:
    name: str
    x: float
    y: float
    width: float
    height: float
    priority: str
    content: str
    overflow: str = "clip"
    font_size: Optional[float] = None
    notes: Optional[str] = None

    @property
    def rect(self) -> Tuple[float, float, float, float]:
        return (self.x, self.y, self.width, self.height)

    def to_dict(self) -> Dict[str, Any]:
        out: Dict[str, Any] = {
            "rect": [self.x, self.y, self.width, self.height],
            "priority": self.priority,
            "content": self.content,
            "overflow": self.overflow,
        }
        if self.font_size is not None:
            out["font_size"] = self.font_size
        if self.notes is not None:
            out["notes"] = self.notes
        return out


@dataclass(frozen=True)
class ResolvedPlan:
    schema: int
    id: str
    surface: str
    width: float
    height: float
    theme: Optional[str]
    regions: Tuple[ResolvedRegion, ...]
    safe_area: Tuple[float, float, float, float]  # top, right, bottom, left
    fingerprint: str

    def region(self, name: str) -> ResolvedRegion:
        for item in self.regions:
            if item.name == name:
                return item
        raise KeyError(name)

    def by_priority(self, priority: str) -> Tuple[ResolvedRegion, ...]:
        if priority not in PRIORITIES:
            raise LayoutError(f"unknown priority {priority!r}")
        return tuple(r for r in self.regions if r.priority == priority)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema": self.schema,
            "id": self.id,
            "surface": self.surface,
            "canvas": {"w": int(self.width), "h": int(self.height)},
            "safe_area": dict(zip(("top", "right", "bottom", "left"), self.safe_area)),
            "theme": self.theme,
            "regions": {r.name: r.to_dict() for r in self.regions},
            "fingerprint": self.fingerprint,
        }


def _seed(spec: Mapping[str, Any]) -> str:
    payload = {
        "schema": spec["schema"],
        "id": spec["id"],
        "surface": spec["surface"],
        "canvas": spec["canvas"],
        "safe_area": _safe_area(spec.get("safe_area")),
        "theme": spec.get("theme"),
        "regions": spec["regions"],
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf8")).hexdigest()


def resolve(spec: Mapping[str, Any]) -> ResolvedPlan:
    """Validate a LayoutSpec and compute its deterministic, immutable ResolvedPlan."""
    validate_spec(spec)
    safe = _safe_area(spec.get("safe_area"))
    ordered: Iterable[Tuple[int, str, Mapping[str, Any]]] = sorted(
        ((PRIORITIES.index(r["priority"]), name, r) for name, r in spec["regions"].items()),
        key=lambda item: (item[0], item[1]),
    )
    regions = []
    for _, name, region in ordered:
        x, y, w, h = (float(v) for v in _rect(region["rect"], f"regions.{name}.rect"))
        regions.append(ResolvedRegion(
            name=name, x=x, y=y, width=w, height=h,
            priority=region["priority"], content=region["content"],
            overflow=region.get("overflow", "clip"),
            font_size=(float(region["font_size"]) if region.get("font_size") is not None else None),
            notes=region.get("notes"),
        ))
    return ResolvedPlan(
        schema=spec["schema"], id=spec["id"], surface=spec["surface"],
        width=float(spec["canvas"]["w"]), height=float(spec["canvas"]["h"]),
        theme=spec.get("theme"), regions=tuple(regions),
        safe_area=(safe["top"], safe["right"], safe["bottom"], safe["left"]),
        fingerprint=_seed(spec),
    )


def assert_visible_priority(plan: ResolvedPlan, required: Iterable[str]) -> None:
    """Ensure every semantic area required by an adapter exists and is non-empty."""
    names = {r.name for r in plan.regions if r.width > 0 and r.height > 0}
    missing = sorted(set(required) - names)
    if missing:
        raise LayoutError(f"plan {plan.id!r} missing required region(s): {', '.join(missing)}")


# ============================================================================
# Phase B: concrete layout plans consumed by the three render adapters.
# All functions below stay pure standard-library; adapters inject font metrics
# (``measure``/``pixel_size`` callbacks) so RenderPlan never imports Pillow.
# ============================================================================

MASTER_WIDTH, MASTER_HEIGHT = 1440, 810
MASTER_VIEWPORT_WIDTH = 960
SHARE_GIF_WIDTH = 480
SHARE_VERT_WIDTH, SHARE_VERT_HEIGHT = 1080, 1920
SHARE_SQUARE_WIDTH = SHARE_SQUARE_HEIGHT = 1080
SHARE_SQUARE_STAGE_HEIGHT = 880
SHARE_SQUARE_CROP = (0, 14, 960, 782)  # x, y, w, h from the 960x810 viewport

MASTER_REGIONS = {
    "model_viewport": {
        "rect": [0, 0, 960, 810], "priority": "P0", "overflow": "clip",
        "content": "三维模型舞台（片头 hero 与步骤视角共用 960×810 视口）",
        "min_size": [480, 405],
        "notes": "cut.py:50 canvas.paste(im,(480,0)); cut.py:61 viewport(); hero/步骤复用",
    },
    "lesson_panel": {
        "rect": [960, 0, 480, 810], "priority": "P0", "overflow": "clip",
        "content": "右侧教学面板整体（底色、标题、进度、步骤标题、按键行、提示）",
        "min_size": [320, 540], "font_size": 39,
        "notes": "cut.py:66 box(960,0,480,810,panel)",
    },
    "op_hud": {
        "rect": [22, 64, 268, 88], "priority": "P1", "overflow": "shrink",
        "content": "视口内操作卡（当前键、操作标题、状态提示）", "min_size": [220, 64],
        "font_size": 30,
        "notes": "op_hud.py:35 x,y,w,h=22,64,268,88；_fit 最小 11px",
    },
    "hero_title": {
        "rect": [76, 254, 540, 120], "priority": "P1", "overflow": "shrink",
        "content": "片头课程主标题", "min_size": [320, 64], "font_size": 115,
        "notes": "cut.py:55 tx(76,314+y,title,min(115,540//len(title)))",
    },
    "step_title": {
        "rect": [1000, 170, 400, 62], "priority": "P1", "overflow": "clip",
        "content": "当前步骤标题", "min_size": [280, 48], "font_size": 39,
        "notes": "cut.py:72 tx(1000,201,st['title'],39)；固定 39px，无缩放/换行",
    },
    "key_rows": {
        "rect": [1001, 287, 371, 400], "priority": "P1", "overflow": "shrink",
        "content": "按键行与右侧提示（行距 108，最多按实际按键数扩展）",
        "min_size": [300, 76], "font_size": 34,
        "notes": "cut.py:75-89 y=322+j*108；按键块 151×76，键字号≤34，标签字号≤23；未限制最大行数",
    },
    "panel_header": {
        "rect": [1002, 67, 394, 36], "priority": "P2", "overflow": "shrink",
        "content": "课程/章节名（左）与进度 01/35（右）", "min_size": [260, 24], "font_size": 19,
        "notes": "cut.py:68-69 y=85 字号19；右侧右对齐 x=1396",
    },
    "progress_rule": {
        "rect": [1002, 119, 394, 3], "priority": "P3", "overflow": "clip",
        "content": "进度条底轨与进度填充", "min_size": [100, 3],
        "notes": "cut.py:70-71 box(1002,119,394,3); 进度填充 394×(i+f/FPS/lengths[i])/len(S)",
    },
    "hero_subtitle": {
        "rect": [82, 411, 600, 48], "priority": "P2", "overflow": "shrink",
        "content": "片头副标题 / 片尾结束语", "min_size": [280, 36], "font_size": 38,
        "notes": "cut.py:56 y=435+y 字号38",
    },
    "hero_hint": {
        "rect": [84, 502, 600, 34], "priority": "P3", "overflow": "shrink",
        "content": "片头操作引导 / 片尾总结", "min_size": [200, 24], "font_size": 22,
        "notes": "cut.py:57 y=519 字号22",
    },
    "hero_meta": {
        "rect": [82, 156, 560, 34], "priority": "P3", "overflow": "shrink",
        "content": "片头眉题（BLENDER / 建模练习 / 编号）", "min_size": [200, 24], "font_size": 22,
        "notes": "cut.py:54 y=173 字号22",
    },
    "hero_footer": {
        "rect": [84, 677, 600, 34], "priority": "P3", "overflow": "shrink",
        "content": "步数说明 / 材质说明", "min_size": [200, 24], "font_size": 19,
        "notes": "cut.py:58 y=694 字号19",
    },
    "hero_mark": {
        "rect": [82, 124, 42, 5], "priority": "P3", "overflow": "clip",
        "content": "片头主色短横线装饰", "min_size": [24, 3],
        "notes": "cut.py:53 box(82,124,42,5,aqua)",
    },
    "operator_overlay": {
        "rect": [30, 150, 500, 587], "priority": "P1", "overflow": "clip",
        "content": "操作弹窗（添加菜单/应用/圆环参数/搜索 Checker）",
        "min_size": [220, 96],
        "notes": "cut.py:119-161 五个分支各自硬编码矩形，无统一容器或优先级表",
    },
}


def master_video_spec():
    """Phase A layout facts for the 1440x810 master movie."""
    return {
        "schema": SCHEMA,
        "id": "master-video-1440x810",
        "surface": "master_video",
        "canvas": {"w": MASTER_WIDTH, "h": MASTER_HEIGHT},
        "theme": "lesson.meta.json theme (default studio)",
        "source": "engine/cut.py, engine/op_hud.py",
        "notes": "16:9 主视频；片头/片尾与步骤画面共用同一画布。字体随主题 token 与安全字体回落变化。",
        "regions": MASTER_REGIONS,
    }


def master_shell_plan():
    return resolve(master_video_spec())


@dataclass(frozen=True)
class TextSlot:
    text: str
    x: float
    y: float
    font_size: float
    bold: bool = True
    anchor: str = "lm"
    width: Optional[float] = None


@dataclass(frozen=True)
class KeyCapsule:
    key: str
    state: str
    hint: str
    x: float
    y: float
    width: float
    height: float
    font_size: float
    separator: Optional[TextSlot] = None


@dataclass(frozen=True)
class CompactLayout:
    plan: ResolvedPlan
    width: int
    height: int
    title: TextSlot
    counter: TextSlot
    keys: Tuple[KeyCapsule, ...]
    hint: Optional[TextSlot]
    key_radius_factor: float


@dataclass(frozen=True)
class VerticalLayout:
    plan: ResolvedPlan
    header_title: TextSlot
    counter: TextSlot
    progress_track: Tuple[float, float, float, float]
    progress_fill: Tuple[float, float, float, float]
    title: TextSlot
    keys: Tuple[KeyCapsule, ...]
    hint: Optional[TextSlot]
    footer: TextSlot
    key_radius_factor: float = 1.5


@dataclass(frozen=True)
class SquareLayout:
    plan: ResolvedPlan
    width: int
    height: int
    header_title: TextSlot
    counter: TextSlot
    progress_track: Tuple[float, float, float, float]
    progress_fill: Tuple[float, float, float, float]
    title: TextSlot
    keys: Tuple[KeyCapsule, ...]
    hint: Optional[TextSlot]
    footer: TextSlot
    key_radius_factor: float = 0.55


@dataclass(frozen=True)
class HeroLayout:
    plan: ResolvedPlan
    mark_rect: Tuple[float, float, float, float]
    meta: TextSlot
    title: TextSlot
    subtitle: TextSlot
    hint: TextSlot
    footer: TextSlot
    model_origin: Tuple[float, float] = (480.0, 0.0)
    gradient_rect: Tuple[float, float, float, float] = (480.0, 0.0, 360.0, 810.0)  # x, y, w, h


@dataclass(frozen=True)
class PanelKeyRow:
    index: int
    key: str
    label: str
    active: bool
    past: bool
    y: float
    block_rect: Tuple[float, float, float, float]
    cap_rect: Tuple[float, float, float, float]
    key_center: Tuple[float, float]
    key_font_size: float
    label_pos: Tuple[float, float]
    label_font_size: float
    underline_rect: Optional[Tuple[float, float, float, float]]
    check_points: Tuple[Tuple[float, float], ...]


@dataclass(frozen=True)
class LessonPanelLayout:
    plan: ResolvedPlan
    panel_rect: Tuple[float, float, float, float]
    header_left: TextSlot
    header_right: TextSlot
    rule_rect: Tuple[float, float, float, float]
    progress_fill_rect: Optional[Tuple[float, float, float, float]]
    step_title: TextSlot
    rows: Tuple[PanelKeyRow, ...]


@dataclass(frozen=True)
class OpHudLayout:
    plan: ResolvedPlan
    rect: Tuple[float, float, float, float]
    key_rect: Tuple[float, float, float, float]
    key_label: str
    key_font_size: float
    title: str
    title_pos: Tuple[float, float]
    title_font_size: float
    status: str
    status_pos: Tuple[float, float]
    status_font_size: float
    confirm: bool


def label_of(cue):
    text = cue.text if hasattr(cue, "text") else cue
    return "回车" if text == "Enter" else text


def display_keys(step):
    """Key row exactly as cut.shot / share renders it."""
    keys = (step["keys"].replace("Enter", "回车").replace("单击顶点", "左键")
            .replace("单击边", "左键").replace("单击面", "左键").split(" → "))
    if step["op"] == "BEVEL" and len(keys) > 1:
        keys[1] = "滚轮至 " + keys[1][:-1] + " 段"
    return keys


def key_states(step, local):
    """[(cap text, 'active'|'past'|'next', hint)] for the frame `local` inside the step."""
    keys = display_keys(step)
    raw = step["keys"].split(" → ")
    row, text = -1, ""
    for frame, cue_row, cue_text in step["cues"]:
        if frame > local:
            break
        row, text = cue_row, cue_text
    states = []
    for j, (key, hint) in enumerate(zip(keys, step["hints"])):
        state = "active" if j == row else "past" if j < row else "next"
        if j == row and step["keys"].endswith("Enter") and j == len(keys) - 2:
            key = text
            if text != raw[j]:
                hint = "目标 " + raw[j]
        states.append((key, state, hint))
    return states


def compact_geometry(width=SHARE_GIF_WIDTH):
    """Geometry for a compact forum share card of pixel `width`."""
    k = width / 480
    stage_h = round(width * 810 / 960)
    pad = round(12 * k)
    title_h = round(34 * k)
    gap = round(8 * k)
    cap_h = round(42 * k)
    gap2 = round(6 * k)
    hint_h = round(22 * k)
    bottom = round(8 * k)
    strip_h = pad + title_h + gap + cap_h + gap2 + hint_h + bottom
    return dict(k=k, stage_h=stage_h, strip_h=strip_h, height=stage_h + strip_h, pad=pad,
                title_h=title_h, gap=gap, cap_h=cap_h, gap2=gap2, hint_h=hint_h, bottom=bottom)


def _require_measure(measure):
    if not callable(measure):
        raise LayoutError("a font measure callback is required for text layout")


def _fit_actual_font(text, initial, minimum_px, limit, measure, pixel_size, bold=True, step=1):
    """Replicate Pillow loops that compare the resolved font's ``.size`` and decrement it."""
    size = initial
    while pixel_size(size, bold) > minimum_px and measure(text, size, bold) > limit:
        size = pixel_size(size, bold) - step
    return size


def _fit_raw_font(text, initial, minimum, limit, measure, bold=True):
    """Replicate op_hud._fit(): decrement raw size while size > 11 and width exceeds limit."""
    size = initial
    while size > minimum and measure(text, size, bold) > limit:
        size -= 1
    return size


def _plan_from_regions(spec_id, surface, width, height, regions, notes=""):
    spec = {
        "schema": SCHEMA, "id": spec_id, "surface": surface,
        "canvas": {"w": int(round(width)), "h": int(round(height))},
        "safe_area": {"top": 0, "right": 0, "bottom": 0, "left": 0},
        "theme": None, "regions": regions,
    }
    if notes:
        spec["notes"] = notes
    return resolve(spec)


def _box_region(rect, priority, content, overflow="clip", min_size=None, font_size=None, notes=None):
    item = {"rect": [float(rect[0]), float(rect[1]), float(rect[2]), float(rect[3])],
            "priority": priority, "content": content, "overflow": overflow}
    if min_size is not None:
        item["min_size"] = list(min_size)
    if font_size is not None:
        item["font_size"] = float(font_size)
    if notes is not None:
        item["notes"] = notes
    return item


def compact_layout(step, local, total, width=SHARE_GIF_WIDTH, geo=None,
                   measure=None, pixel_size=None, meta=None):
    """Resolve the compact 480x537 share card layout for one step frame."""
    _require_measure(measure)
    pixel_size = pixel_size or (lambda size, bold=True: size)
    if geo is None:
        geo = compact_geometry(width)
    w = int(width)
    k = geo["k"]
    pad = geo["pad"]
    title_h = geo["title_h"]
    gap = geo["gap"]
    cap_h = geo["cap_h"]
    gap2 = geo["gap2"]
    hint_h = geo["hint_h"]
    stage_h = geo["stage_h"]
    height = geo["height"]
    rule_h = max(1, round(2 * k))
    ty = stage_h + pad + title_h / 2

    states = key_states(step, local)
    title_text = step["title"]
    counter_text = f"{step['index'] + 1:02d} / {total}"
    counter_size = 16 * k
    counter_width = measure(counter_text, counter_size, False)
    avail = w - 2 * pad - counter_width - 12 * k
    title_size = _fit_actual_font(title_text, 22 * k, 8 * k, avail, measure, pixel_size, True, 1)
    title_width = measure(title_text, title_size, True)
    if title_width > avail + 1e-6:
        raise LayoutError(
            f"P1 region 'title_row' does not fit at minimum title size: "
            f"{title_width:g}px > {avail:g}px; layout infeasible")

    cy = stage_h + pad + title_h + gap
    key_size = 18 * k
    sizes = []
    while key_size > 11 * k:
        widths = [max(cap_h * 0.95, measure(key, key_size, True) + 16 * k) for key, _, _ in states]
        if sum(widths) + 12 * k * max(0, len(states) - 1) <= w - 2 * pad:
            break
        key_size -= 1
    widths = [max(cap_h * 0.95, measure(key, key_size, True) + 16 * k) for key, _, _ in states]
    sep_size = 16 * k
    x = pad
    keys = []
    active_hint = None
    for j, ((key, state, hint), cw_key) in enumerate(zip(states, widths)):
        separator = None
        if j:
            separator = TextSlot("›", x + 2 * k, cy + cap_h / 2, sep_size, False, "lm")
            x += 11 * k
        keys.append(KeyCapsule(key, state, hint, x, cy, cw_key, cap_h, key_size, separator))
        if state == "active":
            active_hint = hint
        x += cw_key
    usable = w - 2 * pad
    if x - pad > usable + 0.5:
        raise LayoutError(
            f"P1 region 'key_row' does not fit at minimum key size: "
            f"{x - pad:g}px > {usable:g}px; layout infeasible")

    hy = cy + cap_h + gap2 + hint_h / 2
    hint = None
    if active_hint:
        hint_size = _fit_actual_font(active_hint, 16 * k, 10 * k, w - 2 * pad,
                                     measure, pixel_size, False, 1)
        hint = TextSlot(active_hint, pad, hy, hint_size, False, "lm",
                        measure(active_hint, hint_size, False))
        if hint.width > usable + 1e-6:
            raise LayoutError(
                f"P2 region 'hint_row' does not fit at minimum hint size: "
                f"{hint.width:g}px > {usable:g}px; layout infeasible")

    regions = {
        "stage": _box_region([0, 0, w, stage_h], "P0", "主视频 960×810 视口裁切缩放的模型舞台",
                             min_size=[max(1, w // 2), max(1, stage_h // 2)]),
        "stage_rule": _box_region([0, stage_h, w, rule_h], "P3", "舞台与文字条带分隔线"),
        "title_row": _box_region([pad, stage_h + pad, max(1, w - 2 * pad), title_h], "P1",
                                 "课程标题（左）+ 步骤计数 xx / N（右）", "shrink",
                                 font_size=title_size),
        "key_row": _box_region([pad, cy, max(1, w - 2 * pad), cap_h], "P1",
                               "按键胶囊行（活跃/已完成/下一步状态）", "shrink", font_size=key_size),
        "hint_row": _box_region([pad, hy - hint_h / 2, max(1, w - 2 * pad), hint_h], "P2",
                                "当前活跃按键对应的操作提示（AQUA）", "shrink",
                                font_size=(hint.font_size if hint else 16 * k)),
    }
    plan = _plan_from_regions(f"share-compact-{w}", "share_compact", w, height, regions,
                              notes="Compact share strip computed by render_plan.compact_layout")
    return CompactLayout(
        plan=plan, width=w, height=height,
        title=TextSlot(title_text, pad, ty, title_size, True, "lm", title_width),
        counter=TextSlot(counter_text, w - pad, ty, counter_size, False, "rm", counter_width),
        keys=tuple(keys), hint=hint, key_radius_factor=2 / 3 * k,
    )


def vertical_layout(step, local, total, meta, stage_width=SHARE_VERT_WIDTH,
                    stage_height=round(810 * SHARE_VERT_WIDTH / 960),
                    measure=None, pixel_size=None):
    """Resolve the 1080x1920 vertical share layout for one step frame."""
    _require_measure(measure)
    pixel_size = pixel_size or (lambda size, bold=True: size)
    left, right = 64, 150
    usable = SHARE_VERT_WIDTH - left - right
    chapter = meta["chapters"][step["chapter"]]
    header_text = meta["title"] + "  /  " + chapter
    counter_text = f"{step['index'] + 1:02d} / {total}"
    header_title = TextSlot(header_text, left, 165, 32, True, "lm", measure(header_text, 32, True))
    counter = TextSlot(counter_text, SHARE_VERT_WIDTH - right, 165, 30, False, "rm",
                       measure(counter_text, 30, False))

    bar_w = usable
    frac = (step["index"] + (local + 1) / step["length"]) / total
    fill_w = max(6, round(bar_w * frac))
    progress_track = (left, 200, bar_w, 6)
    progress_fill = (left, 200, fill_w, 6)

    stage_top = 236
    stage_bottom = stage_top + stage_height
    title_y = stage_bottom + 62
    title_text = step["title"]
    title_size = _fit_actual_font(title_text, 68, 40, usable, measure, pixel_size, True, 2)
    title = TextSlot(title_text, left, title_y, title_size, True, "lm",
                     measure(title_text, title_size, True))
    if title.width > usable + 1e-6:
        raise LayoutError(
            f"P1 region 'step_title' does not fit at minimum title size: "
            f"{title.width:g}px > {usable:g}px; layout infeasible")
    keys_start = stage_bottom + 128

    states = key_states(step, local)
    cap_h, gap, row_gap = 96, 18, 18
    key_size = 44
    x, key_y = left, keys_start
    keys = []
    active_hint = None
    for key, state, hint in states:
        cw = max(cap_h * 1.05, measure(key, key_size, True) + 40)
        if cw > usable + 1e-6:
            raise LayoutError(
                f"P1 region 'key_grid' key {key!r} is wider than the usable row: "
                f"{cw:g}px > {usable:g}px; layout infeasible")
        if x > left and x + cw > left + usable:
            x = left
            key_y += cap_h + row_gap
        keys.append(KeyCapsule(key, state, hint, x, key_y, cw, cap_h, key_size))
        if state == "active":
            active_hint = hint
        x += cw + gap
    y = key_y + cap_h + 42

    hint = None
    if active_hint:
        hint_size = _fit_actual_font(active_hint, 46, 28, usable, measure, pixel_size, True, 2)
        hint = TextSlot(active_hint, left, y, hint_size, True, "lm",
                        measure(active_hint, hint_size, True))
        if hint.width > usable + 1e-6:
            raise LayoutError(
                f"P2 region 'active_hint' does not fit at minimum hint size: "
                f"{hint.width:g}px > {usable:g}px; layout infeasible")
    footer = TextSlot("材质为效果预览 · 工程保留白模", left, 1610, 28, False, "lm",
                      measure("材质为效果预览 · 工程保留白模", 28, False))

    key_grid_w = usable
    key_grid_h = max(1, max((kb.y + kb.height for kb in keys), default=keys_start) - keys_start)
    hint_h = 46
    footer_top = 1596
    key_bottom = max((kb.y + kb.height for kb in keys), default=keys_start)
    hint_bottom = (hint.y + hint_h / 2) if hint else 0
    if key_bottom > footer_top + 1e-6:
        raise LayoutError(
            f"P1 region 'key_grid' collides with footer: key bottom {key_bottom:g}px > footer top {footer_top}px")
    if hint_bottom > footer_top + 1e-6:
        raise LayoutError(
            f"P2 region 'active_hint' collides with footer: hint bottom {hint_bottom:g}px > footer top {footer_top}px")
    regions = {
        "stage": _box_region([0, stage_top, stage_width, stage_height], "P0",
                             "主视频裁切舞台（1080×911）",
                             min_size=[max(1, int(stage_width // 2)), max(1, int(stage_height // 2))]),
        "header_title": _box_region([left, 139, usable, 52], "P2",
                                    "课程标题 / 章节名（左）与步骤计数（右）", "shrink", font_size=32),
        "progress_bar": _box_region([left, 200, usable, 6], "P3", "全片进度条"),
        "step_title": _box_region([left, title_y - 34, usable, 68], "P1", "当前步骤标题",
                                  "shrink", font_size=title_size),
        "key_grid": _box_region([left, keys_start, key_grid_w, key_grid_h], "P1",
                                "按键胶囊网格（每行最多 usable=866，超出换行，行高96间距18）",
                                "wrap", font_size=key_size),
        "active_hint": _box_region([left, y - hint_h / 2, usable, hint_h], "P2",
                                   "当前活跃按键提示", "shrink",
                                   font_size=(hint.font_size if hint else 46)),
        "footer": _box_region([left, 1596, usable, 28], "P3",
                              "固定页脚说明：材质为效果预览 · 工程保留白模",
                              font_size=28),
    }
    plan = _plan_from_regions("share-vertical-1080x1920", "share_vertical",
                              SHARE_VERT_WIDTH, SHARE_VERT_HEIGHT, regions,
                              notes="Vertical share layout computed by render_plan.vertical_layout")
    return VerticalLayout(
        plan=plan, header_title=header_title, counter=counter,
        progress_track=progress_track, progress_fill=progress_fill,
        title=title, keys=tuple(keys), hint=hint, footer=footer,
    )


def square_layout(step, local, total, meta, stage_width=SHARE_SQUARE_WIDTH,
                  stage_height=SHARE_SQUARE_STAGE_HEIGHT, measure=None, pixel_size=None):
    """Resolve the 1080x1080 square share layout (independent from compact/vertical)."""
    _require_measure(measure)
    pixel_size = pixel_size or (lambda size, bold=True: size)
    w, h = SHARE_SQUARE_WIDTH, SHARE_SQUARE_HEIGHT
    left = right = 48
    usable = w - left - right
    chapter = meta["chapters"][step["chapter"]]
    header_text = meta["title"] + "  /  " + chapter
    counter_text = f"{step['index'] + 1:02d} / {total}"
    header_title = TextSlot(header_text, left, 910, 22, True, "lm",
                            measure(header_text, 22, True))
    counter = TextSlot(counter_text, w - right, 910, 20, False, "rm",
                       measure(counter_text, 20, False))

    bar_w = usable
    frac = (step["index"] + (local + 1) / step["length"]) / total
    fill_w = max(6, round(bar_w * frac))
    progress_track = (left, 886, bar_w, 4)
    progress_fill = (left, 886, fill_w, 4)

    title_text = step["title"]
    title_avail = usable - counter.width - 18
    title_size = _fit_actual_font(title_text, 38, 24, title_avail,
                                  measure, pixel_size, True, 1)
    title = TextSlot(title_text, left, 948, title_size, True, "lm",
                     measure(title_text, title_size, True))
    if title.width > title_avail + 1e-6:
        raise LayoutError(
            f"P1 region 'title_row' does not fit at minimum title size: "
            f"{title.width:g}px > {title_avail:g}px; layout infeasible")

    states = key_states(step, local)
    cap_h, gap = 56, 16
    key_size = 32
    while key_size > 18:
        widths = [max(cap_h * 0.95, measure(key, key_size, True) + 28) for key, _, _ in states]
        if sum(widths) + gap * max(0, len(states) - 1) <= usable:
            break
        key_size -= 1
    widths = [max(cap_h * 0.95, measure(key, key_size, True) + 28) for key, _, _ in states]
    needed = sum(widths) + gap * max(0, len(states) - 1)
    if needed > usable + 1e-6:
        raise LayoutError(
            f"P1 region 'key_row' does not fit at minimum key size: "
            f"{needed:g}px > {usable:g}px; layout infeasible")
    x = left
    keys = []
    active_hint = None
    for j, ((key, state, hint), cw_key) in enumerate(zip(states, widths)):
        separator = None
        if j:
            separator = TextSlot("›", x + 3, 1000, 26, False, "lm")
            x += gap
        keys.append(KeyCapsule(key, state, hint, x, 972, cw_key, cap_h, key_size, separator))
        if state == "active":
            active_hint = hint
        x += cw_key

    hint = None
    if active_hint:
        hint_size = _fit_actual_font(active_hint, 26, 16, usable,
                                     measure, pixel_size, True, 1)
        hint = TextSlot(active_hint, left, 1042, hint_size, True, "lm",
                        measure(active_hint, hint_size, True))
        if hint.width > usable + 1e-6:
            raise LayoutError(
                f"P2 region 'hint_row' does not fit at minimum hint size: "
                f"{hint.width:g}px > {usable:g}px; layout infeasible")
    footer = TextSlot("材质为效果预览 · 工程保留白模", left, 1068, 18, False, "lm",
                      measure("材质为效果预览 · 工程保留白模", 18, False))

    regions = {
        "stage": _box_region([0, 0, stage_width, stage_height], "P0",
                             "主视频视口中心裁切缩放舞台（960×782 -> 1080×880）",
                             min_size=[540, 440]),
        "stage_rule": _box_region([0, stage_height, w, 2], "P3",
                                  "舞台与文字区之间的分隔线"),
        "progress_bar": _box_region([left, 886, usable, 4], "P3", "全片进度条"),
        "header_row": _box_region([left, 896, usable, 28], "P2",
                                  "课程标题 / 章节名（左）与步骤计数（右）",
                                  "shrink", font_size=22),
        "title_row": _box_region([left, 928, usable, 40], "P1", "当前步骤标题",
                                 "shrink", font_size=title_size),
        "key_row": _box_region([left, 972, usable, cap_h], "P1",
                               "按键胶囊单行（活跃/已完成/下一步状态）", "shrink",
                               font_size=key_size),
        "hint_row": _box_region([left, 1028, usable, 28], "P2", "当前活跃按键提示",
                                "shrink", font_size=(hint.font_size if hint else 26)),
        "footer": _box_region([left, 1058, usable, 22], "P3",
                              "固定页脚说明：材质为效果预览 · 工程保留白模",
                              font_size=18),
    }
    plan = _plan_from_regions("share-square-1080x1080", "share_square", w, h, regions,
                              notes="Square share layout computed by render_plan.square_layout")
    return SquareLayout(
        plan=plan, width=w, height=h, header_title=header_title, counter=counter,
        progress_track=progress_track, progress_fill=progress_fill,
        title=title, keys=tuple(keys), hint=hint, footer=footer,
    )


def opening_subtitle(first_step, primitives, override=None):
    """Use actual compiled first-step primitive; explicit course subtitle wins.

    The caller supplies scene.primitives, the existing source of action names.
    Unknown steps use a neutral truthful opening rather than guessing a cube.
    """
    if override is not None:
        return override
    primitive = primitives.get((first_step or {}).get("op"))
    return f"从{primitive}开始建模" if primitive else "从首个建模操作开始"


def hero_layout(*, title, number="01", subtitle=None, closing=None, summary=None, step_count,
                title_offset=0, ending=False, plan=None, intro_hint=None):
    """Resolve the master-movie hero/outro text slots from the shared shell plan."""
    plan = plan or master_shell_plan()
    mark = plan.region("hero_mark").rect
    meta_rect = plan.region("hero_meta").rect
    title_rect = plan.region("hero_title").rect
    subtitle_rect = plan.region("hero_subtitle").rect
    hint_rect = plan.region("hero_hint").rect
    footer_rect = plan.region("hero_footer").rect
    meta_text = "BLENDER    /    建模练习     " + str(number)
    title_size = min(115, 540 // max(1, len(title)))
    if ending:
        subtitle_text = closing if closing is not None else "建模完成"
        hint_text = summary if summary is not None else "按 Tab 查看模型网格"
    else:
        subtitle_text = subtitle if subtitle is not None else "从基础几何体开始"
        hint_text = intro_hint if intro_hint is not None else "跟着亮起的按键操作"
    footer_text = "材质为效果预览，工程保留白模" if ending else f"{step_count} 步     ·     从空场景开始"
    dy = float(title_offset)
    return HeroLayout(
        plan=plan, mark_rect=tuple(mark),
        meta=TextSlot(meta_text, meta_rect[0], meta_rect[1] + meta_rect[3] / 2, 22, True, "lm"),
        title=TextSlot(title, title_rect[0], title_rect[1] + title_rect[3] / 2 + dy,
                       title_size, True, "lm"),
        subtitle=TextSlot(subtitle_text, subtitle_rect[0],
                          subtitle_rect[1] + subtitle_rect[3] / 2 + dy, 38, True, "lm"),
        hint=TextSlot(hint_text, hint_rect[0], hint_rect[1] + hint_rect[3] / 2, 22, False, "lm"),
        footer=TextSlot(footer_text, footer_rect[0], footer_rect[1] + footer_rect[3] / 2,
                        19, False, "lm"),
    )


def lesson_panel_layout(*, lesson_title, chapter_title, step, index, total, active,
                        value="", progress=None, measure=None, plan=None):
    """Resolve the right-hand master-video lesson panel, including fitted key rows."""
    _require_measure(measure)
    plan = plan or master_shell_plan()
    panel = plan.region("lesson_panel").rect
    header_rect = plan.region("panel_header").rect
    rule = plan.region("progress_rule").rect
    title_rect = plan.region("step_title").rect
    counter_text = f"{index + 1:02d}  /  {total}"
    header_text = f"{lesson_title}    /    {chapter_title}"
    # 章节页眉与步骤标题都只有一行：超宽时逐像素缩小字号，避免在面板右缘被裁掉（页眉还不能压住右侧计数）
    header_size = _fit_actual_font(header_text, 19, 13,
                                   header_rect[2] - measure(counter_text, 19, True) - 12,
                                   measure, lambda size, bold=True: size, True, 1)
    header_left = TextSlot(header_text,
                           header_rect[0], header_rect[1] + header_rect[3] / 2, header_size, True, "lm",
                           measure(header_text, header_size, True))
    header_right = TextSlot(counter_text,
                            header_rect[0] + header_rect[2],
                            header_rect[1] + header_rect[3] / 2, 19, True, "rm")
    progress_fill = None
    if progress is not None:
        progress_fill = (rule[0], rule[1], progress, rule[3])
    title_size = _fit_actual_font(step["title"], 39, 22, title_rect[2],
                                  measure, lambda size, bold=True: size, True, 1)
    step_title = TextSlot(step["title"], title_rect[0],
                          title_rect[1] + title_rect[3] / 2, title_size, True, "lm",
                          measure(step["title"], title_size, True))

    keys = (step["keys"].replace("Enter", "回车").replace("单击顶点", "左键")
            .replace("单击边", "左键").replace("单击面", "左键").split(" → "))
    raw_parts = step["keys"].split(" → ")
    hints = step.get("hints", [])
    rows = []
    # The six control rows of the native Array UI exceed the old fixed
    # spacing. Preserve all existing <=5-row layouts exactly.
    row_gap = min(108, (panel[1] + panel[3] - 56 - 322) / max(1, len(keys) - 1))
    for j, (key, label) in enumerate(zip(keys, hints)):
        row_y = 322 + round(j * row_gap)
        if step.get("op") == "BEVEL" and j == 1:
            key = "滚轮至 " + key[:-1] + " 段"
        lit = j == active
        past = j < active
        if lit and step["keys"].endswith("Enter") and j == len(keys) - 2:
            key = value
            if key != raw_parts[j]:
                label = "目标  " + raw_parts[j]
        w30 = measure(key, 30, True)
        key_font = min(34, int(131 * 30 / w30))
        w23 = measure(label, 23, True)
        label_font = min(23, int(231 * 23 / w23))
        underline = None
        if lit and step["keys"].endswith("Enter") and j == len(keys) - 2:
            kw = measure(key, 34, True)
            last_w = measure(key[-1], 34, True)
            right = 1077 + kw / 2
            underline = (right - last_w, row_y + 23, last_w, 3)
        rows.append(PanelKeyRow(
            index=j, key=key, label=label, active=lit, past=past, y=row_y,
            block_rect=(1001, row_y - 35, 151, 76),
            cap_rect=(1001, row_y - 36, 151, 71),
            key_center=(1077, row_y), key_font_size=key_font,
            label_pos=(1174, row_y), label_font_size=label_font,
            underline_rect=underline,
            check_points=((978, row_y), (984, row_y + 6), (994, row_y - 6)),
        ))
    return LessonPanelLayout(
        plan=plan, panel_rect=tuple(panel),
        header_left=header_left, header_right=header_right,
        rule_rect=tuple(rule),
        progress_fill_rect=progress_fill, step_title=step_title, rows=tuple(rows),
    )


def op_hud_layout(step, cue, measure, plan=None):
    """Resolve the viewport operator HUD slots, or None when the HUD should stay hidden."""
    _require_measure(measure)
    keys = step["keys"].split(" → ")
    if not keys or keys[-1] != "Enter" or cue is None:
        return None
    plan = plan or master_shell_plan()
    rect = plan.region("op_hud").rect
    x, y, w, h = rect
    bx, by, bw, bh = x + 13, y + 15, 76, 58
    tx = bx + bw + 12
    limit = x + w - tx - 10
    hints = step.get("hints", [])
    row = max(0, min(cue.row, len(keys) - 1))
    confirm = cue.text == "Enter"
    if confirm:
        status = hints[-1] if hints else "确认"
    elif row == 0:
        status = hints[-2] if len(hints) > 1 else ""
    else:
        status = hints[row] if row < len(hints) else ""
    title = hints[0] if hints else step["title"]
    key = label_of(cue)
    key_start = 30 if len(key) == 1 else 25 if len(key) <= 2 else 21
    return OpHudLayout(
        plan=plan, rect=tuple(rect), key_rect=(bx, by, bw, bh),
        key_label=key,
        key_font_size=_fit_raw_font(key, key_start, 11, bw - 16, measure, True),
        title=title, title_pos=(tx, y + 27),
        title_font_size=_fit_raw_font(title, 17, 11, limit, measure, True),
        status=status, status_pos=(tx, y + 57),
        status_font_size=_fit_raw_font(status, 15, 11, limit, measure, False),
        confirm=confirm,
    )

# ============================================================================
# Phase C: web player layout contract (CSS variables + static fallback regions).
# The page keeps its DOM/CSS/JS interaction; page.py injects the CSS variables
# produced here and viewer.css consumes them via var(--layout-*).
# ============================================================================

WEB_LAYOUT_FACTS = {
    "id": "web-player-responsive",
    "reference_width": 1440,
    "reference_height": 1000,
    "max_page_width": 1900,
    "page_padding_x": "3vw",
    "base_font_px": 15,
    "breakpoints": {"stack": 950, "compact": 550},
    "header_height": 82,
    "header_compact_height": 60,
    "header_gap": 24,
    "header_mobile_gap": 6,
    "pair_gap": 16,
    "section_radius": 13,
    "bar_min_height": 50,
    "bar_padding_x": 16,
    "bar_padding_x_compact": 9,
    "bar_padding_y": 6,
    "controls_gap": 10,
    "controls_gap_compact": 5,
    "button_padding": "10px 14px",
    "button_padding_compact": "7px",
    "stage_aspect": "16/9",
    "scrub_margin": "17px 0",
    "aside_gap": 9,
    "aside_margin": "22px 0 12px",
}


def web_layout_facts():
    """Return a copy of the responsive web layout tokens (pure data)."""
    facts = dict(WEB_LAYOUT_FACTS)
    facts["breakpoints"] = dict(WEB_LAYOUT_FACTS["breakpoints"])
    return facts


def web_player_fallback_regions():
    """Static fallback facts for the web player at the 1440px reference width.

    The collector may overlay real measured boxes; these fallbacks let the
    contract and tests validate without launching a browser.
    """
    return {
        "header": {
            "rect": [43.2, 0, 1353.6, 82], "priority": "P2",
            "overflow": "wrap", "content": "站点标题、课程标题、播放设置、步骤跳转、总进度",
            "min_size": [320, 44], "font_size": 22.05,
            "notes": "viewer.css: header{height:var(--layout-header-h);gap:var(--layout-header-gap)}; ≤950px 变 60px 并隐藏英文眉题",
        },
        "demo_video": {
            "rect": [44.2, 133, 666.8, 375.1], "priority": "P0",
            "overflow": "clip", "content": "操作演示视频（共享时间轴驱动）",
            "min_size": [240, 135],
            "notes": "viewer.css: .pair{grid-template-columns:1fr 1fr;gap:var(--layout-pair-gap)}; video aspect-ratio:var(--layout-stage-aspect)",
        },
        "model_stage": {
            "rect": [729, 133, 666.8, 375.1], "priority": "P0",
            "overflow": "clip", "content": "三维跟练视口（Canvas / Three.js）",
            "min_size": [240, 135],
            "notes": "viewer.css: .stage{aspect-ratio:var(--layout-stage-aspect)}; ≤950px 两列 stack 为单列",
        },
        "operation_bar": {
            "rect": [43.2, 82, 668.8, 51], "priority": "P2",
            "overflow": "wrap", "content": "左：操作演示/时钟；右：自动聚焦/前/后/单独看/线框/复位",
            "min_size": [220, 36], "font_size": 15,
            "notes": "viewer.css: .bar{min-height:var(--layout-bar-min-h);padding:var(--layout-bar-pad-y) var(--layout-bar-pad-x)}; 按钮 flex-wrap",
        },
        "timeline_scrub": {
            "rect": [43.2, 526.1, 1353.6, 16], "priority": "P1",
            "overflow": "clip", "content": "共享时间轴（拖动/逐帧）", "min_size": [240, 16],
            "notes": "viewer.css: #scrub{width:100%;margin:var(--layout-scrub-margin)}",
        },
        "transport_controls": {
            "rect": [43.2, 559.1, 1353.6, 42], "priority": "P1",
            "overflow": "wrap", "content": "播放控制、速度、当前步骤、按键序列", "min_size": [320, 36],
            "font_size": 15,
            "notes": "viewer.css: .controls{display:flex;flex-wrap:wrap;gap:var(--layout-controls-gap)}",
        },
        "step_catalog": {
            "rect": [43.2, 623.1, 1353.6, 78], "priority": "P2",
            "overflow": "wrap", "content": "章节与步骤目录（横向滚动）", "min_size": [320, 60],
            "notes": "viewer.css: aside{display:flex;gap:var(--layout-aside-gap);overflow:auto;margin:var(--layout-aside-margin)}",
        },
        "footer": {
            "rect": [43.2, 713.1, 1353.6, 26], "priority": "P3",
            "overflow": "wrap", "content": "操作提示与免责声明", "min_size": [240, 24], "font_size": 15,
            "notes": "viewer.css: footer{line-height:2;margin-bottom:18px}",
        },
        "played_settings_panel": {
            "rect": [43.2, 185, 1353.6, 168], "priority": "P2", "overflow": "wrap",
            "content": "播放设置弹层（显示字号/高对比/隐藏提示/速度），默认 hidden",
            "min_size": [320, 120], "font_size": 15,
            "notes": "viewer.css: .settings grid auto-fit minmax(190px,1fr); 测量时不占布局高度",
        },
    }


def web_layout_spec():
    """Static responsive-web LayoutSpec (fallback reference geometry)."""
    facts = web_layout_facts()
    return {
        "schema": SCHEMA,
        "id": facts["id"],
        "surface": "web_player",
        "canvas": {"w": facts["reference_width"], "h": facts["reference_height"]},
        "theme": "lesson.meta.json theme (CSS variables)",
        "source": "engine/page.py, engine/viewer.css, engine/presentation.py",
        "notes": "Web 布局由 CSS grid/flex + 950/550px 媒体查询解析；CSS 变量由 render_plan.web_layout_css() 生成。",
        "metadata": {
            "breakpoints": facts["breakpoints"],
            "tokens": {k: facts[k] for k in (
                "max_page_width", "page_padding_x", "base_font_px", "header_height",
                "header_compact_height", "header_gap", "header_mobile_gap", "pair_gap",
                "section_radius", "bar_min_height", "bar_padding_x", "bar_padding_x_compact",
                "bar_padding_y", "controls_gap", "controls_gap_compact", "button_padding",
                "button_padding_compact", "stage_aspect", "scrub_margin", "aside_gap",
                "aside_margin")},
        },
        "regions": web_player_fallback_regions(),
    }


def web_layout_plan():
    return resolve(web_layout_spec())


def web_layout_css(facts=None):
    """Render the web layout tokens as :root CSS variables + breakpoint overrides."""
    f = facts or WEB_LAYOUT_FACTS
    px = lambda value: f"{value:g}px" if isinstance(value, (int, float)) else str(value)
    bp = f["breakpoints"]

    def rule(items):
        return "".join(f"{name}:{value};" for name, value in items)

    base = [
        ("--layout-page-max", px(f["max_page_width"])),
        ("--layout-page-pad-x", f["page_padding_x"]),
        ("--layout-header-h", px(f["header_height"])),
        ("--layout-header-gap", px(f["header_gap"])),
        ("--layout-pair-gap", px(f["pair_gap"])),
        ("--layout-section-radius", px(f["section_radius"])),
        ("--layout-bar-min-h", px(f["bar_min_height"])),
        ("--layout-bar-pad-x", px(f["bar_padding_x"])),
        ("--layout-bar-pad-y", px(f["bar_padding_y"])),
        ("--layout-controls-gap", px(f["controls_gap"])),
        ("--layout-button-pad", f["button_padding"]),
        ("--layout-stage-aspect", f["stage_aspect"]),
        ("--layout-scrub-margin", f["scrub_margin"]),
        ("--layout-aside-gap", px(f["aside_gap"])),
        ("--layout-aside-margin", f["aside_margin"]),
    ]
    tablet = [
        ("--layout-header-h", px(f["header_compact_height"])),
        ("--layout-bar-pad-x", px(f["bar_padding_x_compact"])),
        ("--layout-controls-gap", px(f["controls_gap_compact"])),
        ("--layout-button-pad", f["button_padding_compact"]),
    ]
    mobile = [("--layout-header-gap", px(f["header_mobile_gap"]))]
    return (
        f":root{{{rule(base)}}}"
        f"@media(max-width:{px(bp['stack'])}){{:root{{{rule(tablet)}}}}}"
        f"@media(max-width:{px(bp['compact'])}){{:root{{{rule(mobile)}}}}}"
    )
