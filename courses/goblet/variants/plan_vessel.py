"""Plan a FILL-route goblet lesson from a declarative ring profile.

The target JSON describes *what* the vessel should be, never *how* to type it:

  * a lathe profile: base ring radius / floor height, then one control ring per
    (radius, z) pair, grouped into teaching chapters
  * one FILL chapter that closes the bottom boundary loop and one finish
    chapter (subdivision level, solidify thickness / offset)
  * probe rays (name / from / dir) whose hit distances were measured once in
    real Blender and frozen in ``vessel_contracts.json``

Derived by this planner:
  * every command string: ``S``, ``G Z``, ``E Z``, ``S XY`` scale factors
    (rounded to 3 decimals like the formal lesson), ``SUB``, ``SOLID``
  * the bottom boundary ``LOOP`` anchor, normalised from the segment count
  * control-mesh chapter contracts (size / centre / symmetry) from the realised
    ring chain, so hand-tuned scale factors cannot silently drift
  * prose numbers: target text may use ``{r0:.2f}`` / ``{z2:.2f}`` / ``{foot_h:.2f}``
    placeholders fed from the realised ring chain, and the final lesson prose is
    audited by ``engine.teaching_numbers`` against the same numbers.  A lesson
    cannot pass geometry contracts while teaching stale dimensions.

Segments are intentionally pinned to 32: ``engine/export.py`` creates ``CIRC``
with ``vertices=32``, so accepting another segment count here would let the
planned anchor and edge counts diverge from the executed mesh.  Extend the
executor first if a real lesson needs another resolution.
"""
import argparse
import copy
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from engine import teaching_numbers as tn  # noqa: E402

TARGET = HERE / "vessel_target.json"
CONTRACTS = HERE / "vessel_contracts.json"
LESSON = HERE / "goblet_parametric.json"
SEGMENTS = 32

FORBIDDEN_KEYS = {"cmd", "steps", "near", "expect"}


def two(x):
    """Two-decimal command number: 0.50, 0.02, 1.30 (teaching-friendly widths)."""
    return f"{round(float(x), 2):.2f}"


def factor_text(x):
    """Scale factor: three decimals, keeping at least two (0.945 / 1.30)."""
    s = f"{round(float(x), 3):.3f}"
    if s.endswith("0"):
        s = s[:-1]
    return s


def plain(x):
    """Plain number for solidify offset and subdivision level."""
    return f"{round(float(x), 4):g}"


def audit_target(node, path="target"):
    """Targets declare goals, not operations."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key in FORBIDDEN_KEYS:
                raise ValueError(f"{path}.{key} is an operation field; targets declare goals only")
            audit_target(value, f"{path}.{key}")
    elif isinstance(node, list):
        for i, item in enumerate(node):
            audit_target(item, f"{path}[{i}]")


def profile_expect(object_name, max_r, z0, z_top, tol):
    """Control-mesh envelope derived from the realised ring chain."""
    r = round(2.0 * max_r, 4)
    return {
        object_name: {
            "size": [r, r, round(z_top - z0, 4)],
            "center": [0, 0, round((z0 + z_top) / 2.0, 4)],
            "tol": tol,
            "symmetric": ["X", "Y"],
        }
    }


def _format_text(text, ctx):
    if not isinstance(text, str) or "{" not in text:
        return text
    try:
        return text.format(**ctx)
    except (KeyError, IndexError, ValueError) as exc:
        raise ValueError(f"unresolved prose placeholder in {text!r}: {exc}") from exc


def _format_tree(node, ctx):
    if isinstance(node, str):
        return _format_text(node, ctx)
    if isinstance(node, list):
        return [_format_tree(item, ctx) for item in node]
    if isinstance(node, dict):
        return {key: _format_tree(value, ctx) for key, value in node.items()}
    return node


def plan(target, contracts, check_teaching=True):
    audit_target(target)
    name = target["name"]
    object_name = target["object"]
    segments = int(target.get("segments", SEGMENTS))
    if segments != SEGMENTS:
        raise ValueError(
            f"segments must be {SEGMENTS}: engine/export.py CIRC is fixed at 32 vertices; "
            "extend the executor before enabling other resolutions")
    chapters_decl = target.get("chapters")
    if not isinstance(chapters_decl, list) or not chapters_decl:
        raise ValueError("target needs a non-empty chapters list")
    frozen = contracts.get(name)
    if not frozen:
        raise ValueError(f"no frozen contracts for target {name!r}")

    lesson = copy.deepcopy(target.get("meta", {}))
    if not lesson.get("title"):
        raise ValueError("target.meta.title is required")
    lesson["chapters"] = []

    ring_r = None
    ring_z = None
    z0 = None
    max_r = 0.0
    declared_r = None
    realized_r = None
    realized_radii = []
    realized_zs = []
    thickness = 0.0
    chapter_heights = []
    for ci, ch in enumerate(chapters_decl):
        kind = ch.get("kind")
        titles = ch.get("titles") or {}
        if kind == "profile":
            rings = ch.get("rings")
            if not isinstance(rings, list) or not rings:
                raise ValueError(f"chapter {ci + 1}: profile chapter needs rings")
            steps = []
            chapter_start_z = None
            if ring_r is None:
                first = rings[0]
                ring_r = float(first["radius"])
                ring_z = float(first["z"])
                if ring_r <= 0:
                    raise ValueError("base ring radius must be positive")
                # Commands quantise S / G Z to two decimals; track what is actually built.
                z0 = round(float(two(ring_z)), 4)
                chapter_start_z = z0
                base_realized_r = round(float(two(ring_r)), 4)
                max_r = base_realized_r
                steps.append({"cmd": "CIRC", "title": titles.get("add", "添加圆环起底"),
                              "object": object_name})
                steps.append({"cmd": f"S {two(ring_r)}", "title": first.get("set_title", "杯脚底沿")})
                steps.append({"cmd": "APPLY", "title": titles.get("apply", "应用缩放")})
                steps.append({"cmd": f"G Z {two(ring_z)}", "title": first.get("move_title", "落在底面")})
                steps.append({"cmd": "TAB", "title": titles.get("tab", "进入编辑模式")})
                declared_r = ring_r
                realized_r = base_realized_r
                realized_z = z0
                realized_radii.append(realized_r)
                realized_zs.append(realized_z)
                rings = rings[1:]
            else:
                realized_z = realized_zs[-1]
            for ring in rings:
                r = float(ring["radius"])
                z = float(ring["z"])
                if r <= 0:
                    raise ValueError("ring radius must be positive")
                declared_dz = round(z - ring_z, 4)
                if declared_dz <= 0:
                    raise ValueError(f"ring z must increase: {ring_z} -> {z}")
                dz_text = two(declared_dz)
                dz = round(float(dz_text), 4)
                if dz <= 0:
                    raise ValueError(f"ring z step rounds to zero: {ring_z} -> {z}")
                factor = round(r / declared_r, 3)
                if factor <= 0:
                    raise ValueError("ring scale factor must be positive")
                text = factor_text(factor)
                steps.append({"cmd": f"E Z {dz_text}", "title": ring.get("extrude_title", "沿 Z 挤出")})
                steps.append({"cmd": f"S XY {text}", "title": ring.get("scale_title", "缩放该圈")})
                ring_z = z
                declared_r = r
                realized_r = realized_r * float(text)
                realized_z = round(realized_z + dz, 4)
                realized_radii.append(realized_r)
                realized_zs.append(realized_z)
                max_r = max(max_r, realized_r)
                if chapter_start_z is None:
                    chapter_start_z = realized_z
            chapter_heights.append(round(realized_z - chapter_start_z, 4))
            tol = float(ch.get("tol", 0.005))
            expect = profile_expect(object_name, max_r, z0, realized_z, tol)
            lesson["chapters"].append({
                "title": ch["title"], "prep": ch.get("prep", ""), "result": ch.get("result", ""),
                "steps": steps, "expect": expect,
            })
        elif kind == "fill":
            if ring_r is None:
                raise ValueError("fill chapter needs a preceding profile chapter")
            half = math.pi / segments
            # Normalised click hint is relative to the whole control-mesh bounding box
            # ([-max_r, max_r]); target the bottom-ring edge midpoint, not max_r.
            base_r = realized_radii[0]
            near = [round(base_r * math.cos(half) / max_r, 4),
                    round(base_r * math.sin(half) / max_r, 4), -1]
            loop = {
                "cmd": "LOOP", "title": titles.get("loop", "选中最底部边界环"),
                "boundary": True, "near": near,
                "expect": {"edges": segments},
            }
            if ch.get("loop_view") is not None:
                loop["view"] = ch["loop_view"]
            exit_step = {"cmd": "EXIT", "title": titles.get("exit", "返回物体模式")}
            if ch.get("exit_view") is not None:
                exit_step["view"] = ch["exit_view"]
            steps = [loop, {"cmd": "FILL", "title": titles.get("fill", "F 填面封住杯底")}, exit_step]
            tol = float(ch.get("tol", 0.005))
            expect = profile_expect(object_name, max_r, z0, realized_z, tol)
            spec = expect[object_name]
            spec["modifiers"] = list(frozen.get("fill", {}).get("modifiers", []))
            spec["rays"] = _rays(ch.get("probes", []), frozen.get("fill", {}))
            lesson["chapters"].append({
                "title": ch["title"], "prep": ch.get("prep", ""), "result": ch.get("result", ""),
                "steps": steps, "expect": expect,
            })
        elif kind == "finish":
            if ring_r is None:
                raise ValueError("finish chapter needs a preceding profile chapter")
            sub = int(ch.get("subsurf", 1))
            if sub not in (1, 2, 3):
                raise ValueError("subsurf must be 1, 2 or 3")
            thickness = float(ch.get("thickness", 0.02))
            offset = float(ch.get("offset", -1))
            if thickness <= 0:
                raise ValueError("solidify thickness must be positive")
            steps = [
                {"cmd": f"SUB {sub}", "title": titles.get("sub", f"添加 {sub} 级细分曲面")},
                {"cmd": f"SOLID {two(thickness)} {plain(offset)}", "title": titles.get("solid", "实体化生成内壁")},
                {"cmd": "SMOOTH", "title": titles.get("smooth", "平滑着色")},
            ]
            finish = frozen.get("finish")
            if not isinstance(finish, dict):
                raise ValueError(f"target {name!r} needs frozen finish contract")
            spec = {
                "size": list(finish["size"]), "center": list(finish["center"]),
                "tol": finish.get("tol", 0.008), "symmetric": list(finish.get("symmetric", ["X", "Y"])),
                "modifiers": list(finish.get("modifiers", [])),
                "rays": _rays(ch.get("probes", []), finish),
            }
            lesson["chapters"].append({
                "title": ch["title"], "prep": ch.get("prep", ""), "result": ch.get("result", ""),
                "steps": steps, "expect": {object_name: spec},
            })
        else:
            raise ValueError(f"chapter {ci + 1}: unknown kind {kind!r}")

    # Optional narration belongs to the target, not to a second hand-edited
    # lesson. Require complete, unambiguous title coverage when supplied.
    for ci, (source, generated) in enumerate(zip(target["chapters"], lesson["chapters"]), 1):
        if "narration" not in source:
            continue
        narration = source["narration"]
        titles = [step["title"] for step in generated["steps"]]
        if (not isinstance(narration, dict) or len(set(titles)) != len(titles)
                or set(narration) != set(titles)
                or any(not isinstance(text, str) or not text.strip() for text in narration.values())):
            raise ValueError(f"chapter {ci}: narration must cover each unique step title")
        for step in generated["steps"]:
            step["narration"] = narration[step["title"]]

    # Prose placeholders resolve against the realised ring chain, not the declared
    # targets, so what the lesson says matches what Blender actually builds.
    ctx = {"segments": segments, "rings": len(realized_radii), "wall": thickness}
    ctx.update({f"r{i}": r for i, r in enumerate(realized_radii)})
    ctx.update({f"z{i}": z for i, z in enumerate(realized_zs)})
    ctx.update({f"h{i}": h for i, h in enumerate(chapter_heights)})
    if chapter_heights:
        ctx["foot_h"] = chapter_heights[0]
    if realized_zs:
        ctx["top"] = realized_zs[-1]
    lesson = _format_tree(lesson, ctx)
    if check_teaching:
        items = list(tn.lesson_text_items(lesson))
        violations = tn.check_items(items, tn.profile_payload(
            realized_radii, realized_zs, thickness, segments))
        if violations:
            raise tn.raises(violations)
    return lesson


def _rays(probes, frozen):
    """Attach measured hit distances to declarative probe rays."""
    hits = frozen.get("rays")
    if not isinstance(probes, list) or not isinstance(hits, list) or len(probes) != len(hits):
        raise ValueError("frozen ray hits must match the declared probes one-to-one")
    rays = []
    for probe, measured in zip(probes, hits):
        ray = {"name": probe["name"], "from": list(probe["from"]), "dir": list(probe["dir"]),
               "hits": [round(float(h), 4) for h in measured],
               "tol": float(probe.get("tol", 0.01))}
        rays.append(ray)
    return rays


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", default=str(TARGET))
    parser.add_argument("--contracts", default=str(CONTRACTS))
    parser.add_argument("--out", default=str(LESSON))
    args = parser.parse_args(argv)
    target = json.loads(Path(args.target).read_text(encoding="utf-8"))
    contracts = json.loads(Path(args.contracts).read_text(encoding="utf-8"))
    lesson = plan(target, contracts)
    Path(args.out).write_text(json.dumps(lesson, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    steps = sum(len(ch["steps"]) for ch in lesson["chapters"])
    print(f"{args.out}: {steps} steps")


if __name__ == "__main__":
    main()