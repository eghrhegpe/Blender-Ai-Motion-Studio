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
