"""Learner-facing inputs from a bound native archive recipe, not a GUI route.

Only used once the existing archive_replay_context has linked the recipe
literal, event and checkpoint. Describes requested parameters: measured
geometry is a separate projection of the original replay report.
"""
from __future__ import annotations

import ast
import math
import re

# These are the same operation names used by the archive-prefix film. The
# renderer may add topology-derived refinements that cannot be inferred here.
NAMES = {
    "addPrimitive": "添加基础形体", "vertexPatch": "调整顶点",
    "loft": "截面放样", "retopology": "构造网格",
    "duplicateObjects": "复制部件", "autoBevel": "自动倒角",
    "vertexBevel": "顶点倒角", "weightedNormals": "加权法线",
    "assignMaterial": "设置材质", "inset": "内插", "extrude": "挤出",
    "deleteElements": "删除元素", "solidify": "实体化",
    "subdivideEdges": "细分边", "bridgeEdges": "桥接边",
    "extrudeEdges": "边挤出", "triangulateFaces": "选面三角化",
}
SHAPES = {"cube": "立方体", "cylinder": "圆柱体", "sphere": "UV 球体",
          "cone": "圆锥体", "torus": "圆环", "plane": "平面"}


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def fmt(value):
    return f"{value:.5g}"


def vec_mm(value):
    if isinstance(value, list) and len(value) == 3 and all(number(x) for x in value):
        return " / ".join(fmt(x*1000) for x in value) + " mm"
    return None


def recipe_parameter_card(op):
    kind = op.get("type")
    if kind not in NAMES:
        return None
    title = NAMES[kind]
    cues = []
    def integer_count(label, value, suffix=""):
        if type(value) is int and value >= 0:
            cues.append(f"{label} {value}{suffix}")
    def count(label, value):
        if isinstance(value, list):
            integer_count(label, len(value))
    def scalar(label, value, suffix=""):
        if number(value):
            cues.append(f"{label} {fmt(value)}{suffix}")
    if kind == "addPrimitive":
        shape = op.get("shape")
        if isinstance(shape, str):
            cues.append(SHAPES.get(shape, shape))
        if shape in {"cylinder", "sphere", "cone", "torus"}:
            integer_count("分段", op.get("segments"))
        scalar("输入 scale", op.get("scale"))
    elif kind == "vertexPatch":
        count("顶点位置记录", op.get("moves"))
    elif kind == "loft":
        count("截面", op.get("sections"))
        integer_count("分段", op.get("segments"))
        scalar("输入 twist", op.get("twist"))
    elif kind == "retopology":
        count("顶点记录", op.get("points"))
        count("四边面", op.get("quads"))
    elif kind == "duplicateObjects":
        count("源件", op.get("nodes"))
        values = op.get("offset")
        offset = vec_mm(values)
        if offset:
            title = "原位复制" if all(x == 0 for x in values) else "复制并移动"
            cues.append("配方偏移 X/Y/Z " + offset)
    elif kind in {"autoBevel", "vertexBevel"}:
        scalar("宽度请求", op.get("mm"), " mm")
        integer_count("请求分段", op.get("segments"))
    elif kind in {"extrude", "inset"}:
        scalar("输入量", op.get("mm"), " mm")
        count("选区三角记录", op.get("triangles"))
    elif kind == "solidify":
        scalar("厚度请求", op.get("mm"), " mm")
        direction = {"in": "向内", "out": "向外", "both": "双向"}.get(op.get("direction"))
        if direction:
            cues.append(direction)
        if type(op.get("rim")) is bool:
            cues.append("封边" if op["rim"] else "不封边")
    elif kind == "assignMaterial":
        material = op.get("name")
        if isinstance(material, str) and material:
            cues.append(("复用 " if op.get("mode") == "existing" else "材质 ") + material)
        color = op.get("color")
        if isinstance(color, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            cues.append(color.upper())
    elif kind in {"deleteElements", "triangulateFaces", "subdivideEdges", "bridgeEdges", "extrudeEdges"}:
        parts = op.get("parts")
        if isinstance(parts, list) and all(isinstance(x, dict) and isinstance(x.get("selected"), list) for x in parts):
            integer_count("原生选区索引记录", sum(len(x["selected"]) for x in parts))
        if kind == "subdivideEdges":
            integer_count("每边切分", op.get("count"))
        elif kind == "bridgeEdges":
            integer_count("分段", op.get("segments"))
        elif kind == "extrudeEdges":
            offset = vec_mm(op.get("offset"))
            if offset:
                cues.append("配方偏移 X/Y/Z " + offset)
    return {"operation": title, "parameters": cues,
            "basis": "bound-archive-recipe-input-v1"}


def archive_recipe_cards(bound, checked, *, native_ops=None):
    if native_ops is not None:
        # The caller must first verify the registered archive and bound events.
        try:
            events = bound["events"]
            if (bound["course"]["source"].get("entry") != "make" or not events
                    or not isinstance(native_ops, dict)
                    or any(type(k) is not int for k in native_ops)
                    or set(native_ops) != set(range(len(events)))):
                return {}
            cards = {}
            for i, event in enumerate(events):
                op = native_ops[i]
                if (type(event["index"]) is not int or event["index"] != i
                        or any(type(event[k]) is not int or event[k] != i+1
                               for k in ("nativeRevision", "nativeStateIndex"))
                        or not isinstance(op, dict) or op.get("type") != event["nativeType"]
                        or any(not isinstance(event.get(k), str) or re.fullmatch(r"[0-9a-f]{64}",event[k]) is None
                               for k in ("checkpointSha256", "requestSha256", "receiptSha256"))):
                    return {}
                card = recipe_parameter_card(op)
                if card is None:
                    continue
                if op["type"] == "loft" and type(op.get("cap")) is bool:
                    card["parameters"].append("封盖请求" if op["cap"] else "不封盖请求")
                if op["type"] == "assignMaterial" and isinstance(op.get("parts"),list) and op["parts"] and all(isinstance(p,dict) and isinstance(p.get("selected"),list) for p in op["parts"]):
                    card["operation"] = "局部赋材"
                    card["parameters"].append("原生选区索引记录 "+str(sum(len(p["selected"]) for p in op["parts"])))
                cards[i] = card
            return cards
        except (ValueError,TypeError,KeyError,IndexError,AttributeError):
            return {}
    if not checked:
        return {}
    try:
        events = bound["events"]
        tree = ast.parse(bound["script"])
        literals = tree.body[0].body[0].value.elts
        if len(literals) != len(events):
            return {}
        cards = {}
        for event, literal in zip(events, literals, strict=True):
            rev = checked.get(event["index"])
            op = ast.literal_eval(literal)
            if (not rev or rev["checkpointSha256"] != event["checkpointSha256"]
                    or rev["nativeRevision"] != event["nativeRevision"]
                    or literal.lineno != event["line"] or op.get("type") != event["nativeType"]):
                return {}
            card = recipe_parameter_card(op)
            if card:
                cards[event["index"]] = card
        return cards
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, SyntaxError):
        return {}
