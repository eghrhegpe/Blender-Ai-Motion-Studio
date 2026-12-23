"""Declarative export of chapter ``expect`` contracts for the browser workbench.

The Blender build remains the authority (``engine/check.py``).  This module only
serializes the authored expectations into one JSON shape shared by build gates,
the viewer and tests, and marks which checks the browser can evaluate directly
from baked world-space snapshots.  Unsupported checks are reported as delegated
to the Blender/build verifier, never silently passed.
"""
from assembly_contract import validate_relations

SCHEMA = 1
BROWSER_TYPES = ("size", "center", "symmetric")

_RELATION_LABELS = {
    "contact": "接触关系",
    "gap": "预留间隙",
    "clearance": "安全间隙",
}

_LABELS = {
    "size": "整体尺寸",
    "center": "中心位置",
    "symmetric": "对称性",
    "topology": "拓扑",
    "modifiers": "修改器",
    "rays": "结构射线",
    "form": "曲面质量",
    "waist": "收腰比例",
    "notch": "缺口深度",
}
_TOPOLOGY_LABELS = {
    "components": "连通分量",
    "boundaries": "开放边界",
    "nonmanifold_edges": "非流形边",
    "euler": "欧拉数",
    "degenerate_faces": "退化面",
    "orientation_conflicts": "朝向冲突",
    "self_intersections": "自相交",
}


def _browser_ok(kind, frame):
    return frame is None and kind in BROWSER_TYPES


def _relation_label(relation):
    a, b = relation.get("objects", ["?", "?"])
    kind = relation.get("type", "relation")
    return f"{_RELATION_LABELS.get(kind, kind)} · {a} ↔ {b}"


def _relation_checks(relations):
    if not relations:
        return []
    validate_relations(relations)
    checks = []
    for relation in relations:
        item = {
            "type": relation["type"],
            "label": _relation_label(relation),
            "support": "build",
            "objects": list(relation["objects"]),
        }
        for key in ("tol", "min", "max"):
            if key in relation:
                item[key] = float(relation[key])
        checks.append(item)
    return checks


def _target_checks(spec):
    """Flatten one object's authored expect spec into labelled declarative checks."""
    if not isinstance(spec, dict):
        return []
    frame = spec.get("frame")
    tol = float(spec.get("tol", 0.01))
    checks = []

    def add(kind, label, support, **extra):
        item = {"type": kind, "label": label, "support": support}
        item.update(extra)
        checks.append(item)

    if "size" in spec:
        add("size", _LABELS["size"], "browser" if _browser_ok("size", frame) else "build",
            expected=[float(v) for v in spec["size"]], tol=tol)
    if "center" in spec:
        add("center", _LABELS["center"], "browser" if _browser_ok("center", frame) else "build",
            expected=[float(v) for v in spec["center"]], tol=tol)
    if "symmetric" in spec:
        add("symmetric", _LABELS["symmetric"], "browser" if _browser_ok("symmetric", frame) else "build",
            axes=[str(axis).upper() for axis in spec["symmetric"]],
            about=[float(v) for v in spec.get("about", [0, 0, 0])],
            tol=0.005)
    for key, expected in (spec.get("topology") or {}).items():
        add("topology", _LABELS["topology"] + " · " + _TOPOLOGY_LABELS.get(key, key), "build",
            key=key, expected=expected)
    if "modifiers" in spec:
        add("modifiers", _LABELS["modifiers"], "build", expected=spec["modifiers"])
    if "rays" in spec:
        add("rays", _LABELS["rays"], "build", expected=spec["rays"], tol=tol)
    if "form" in spec:
        add("form", _LABELS["form"], "build", expected=spec["form"])
    if "waist" in spec:
        add("waist", _LABELS["waist"], "build", expected=spec["waist"])
    if "notch" in spec:
        add("notch", _LABELS["notch"], "build", expected=spec["notch"])
    known = {"size", "center", "symmetric", "topology", "modifiers", "rays", "form",
             "waist", "notch", "frame", "tol", "about", "topology_fields"}
    for key, expected in spec.items():
        if key not in known:
            add(str(key), str(key), "build", expected=expected)
    return checks


def export_contract(chapters):
    """Return the shared declarative contract for a course chapter list."""
    out, step_cursor = [], 0
    for index, chapter in enumerate(chapters or []):
        if not isinstance(chapter, dict):
            step_cursor += 0
            continue
        count = len(chapter.get("steps") or [])
        first, last = step_cursor, step_cursor + max(count, 1) - 1
        step_cursor += count
        expect = chapter.get("expect")
        relations = chapter.get("relations")
        if (not isinstance(expect, dict) or not expect) and not relations:
            continue
        targets = []
        if isinstance(expect, dict):
            for name, spec in expect.items():
                if not isinstance(spec, dict):
                    continue
                targets.append({
                    "object": str(name),
                    "frame": spec.get("frame"),
                    "checks": _target_checks(spec),
                })
        relation_checks = _relation_checks(relations)
        if targets or relation_checks:
            item = {
                "chapter": index,
                "title": str(chapter.get("title", "")),
                "firstStep": first,
                "lastStep": last,
                "targets": targets,
            }
            if relation_checks:
                item["relations"] = relation_checks
            out.append(item)
    return {
        "schema": SCHEMA,
        "supportedTypes": list(BROWSER_TYPES),
        "chapters": out,
    }
