#!/usr/bin/env python3
"""Turn a workbench script's box blocking into a draft course and prove it with the engine.

Half of the "script -> tutorial" question is mechanical: every ``C.box(name, size, loc)``
is one ADD (2 m cube) + three per-axis S + APPLY + three G, and the numbers the draft
should promise are exactly the numbers the script already used.  This tool writes that
draft, then re-exports it through ``engine/export.py`` and reports the per-part deviation,
so the conversion is verified by geometry instead of by eye.

What it deliberately does not do: bevels, subdivision, cloth, materials, camera work or
any narration.  Those are not DSL verbs; they stay human work.

Usage:
  # 1) record the blocking (Blender)
  blender -b --factory-startup --python-exit-code 1 -t 4 \
    --python tools/scene_blocking_probe.py -- workbench/bedroom/bed_build.py \
    workbench/bedroom/out/blocking.json
  # 2) draft + verify
  python3 tools/script_to_course_draft.py workbench/bedroom/out/blocking.json \
    --out build/draft/bed-blocking.json --verify
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CUBE = 2.0


def group_of(name):
    """leg_-1_-1 -> leg, slat_00 -> slat: drop trailing index tokens."""
    parts = name.split("_")
    while len(parts) > 1 and re.fullmatch(r"[+-]?\d+", parts[-1]):
        parts.pop()
    return "_".join(parts)


def axis_path(locs, tol=1e-6):
    """Order duplicates so each copy is one single-axis move away from the previous one.

    Greedy nearest-single-axis neighbour: 4 legs on a rectangle come out as a snake
    (−X→+Y→+X→−Y) instead of three diagonal jumps, which is what a person would do with
    Shift+D.  Returns [] when some instance has no single-axis neighbour (diagonal-only
    layouts fall back to a full ADD).
    """
    left = list(range(1, len(locs)))
    order, cur = [0], 0
    while left:
        pick, axis = None, None
        for i in left:
            diff = [round(locs[i][k] - locs[cur][k], 6) for k in range(3)]
            moving = [k for k, d in enumerate(diff) if abs(d) > tol]
            if len(moving) == 1:
                pick, axis = i, moving[0]
                break
        if pick is None:
            return []
        order.append(pick); left.remove(pick); cur = pick
    return order


def dup_step(name, size, prev, loc):
    axis = next(k for k in range(3) if abs(loc[k] - prev[k]) > 1e-9)
    delta = round(loc[axis] - prev[axis], 6)
    return {"cmd": f"D {'XYZ'[axis]} {delta:g}", "title": f"复制出{name}", "object": name}


def steps_for(name, size, loc):
    steps = [{"cmd": "ADD", "title": f"添加{name}", "object": name}]
    scaled = False
    for axis, extent in zip("XYZ", size):
        factor = round(extent / CUBE, 6)
        if abs(factor - 1.0) > 1e-9:
            steps.append({"cmd": f"S {axis} {factor:g}", "title": f"{name} 沿 {axis} 缩到 {extent:g} m"})
            scaled = True
    if scaled:
        steps.append({"cmd": "APPLY", "title": f"应用{name}的缩放"})
    for axis, value in zip("XYZ", loc):
        if abs(value) > 1e-9:
            steps.append({"cmd": f"G {axis} {value:g}", "title": f"{name} 沿 {axis} 移到 {value:g} m"})
    return steps


def finish_steps(part, bevel=None, sub=0):
    """Art steps a taught part gets, mirroring what the script asked bed_common for."""
    fin = part.get("finish") or {}
    width = (bevel[0] if bevel else fin.get("bevel", 0.0)) or 0.0
    segments = int(bevel[1] if bevel else fin.get("segments", 1))
    angle = bevel[2] if bevel else 40.0
    level = sub or int(fin.get("subsurf", 0))
    steps = []
    if width:
        steps.append({"cmd": f"BEVMOD {width:g} {segments:g} {angle:g}",
                      "title": f"倒角 {width * 1000:g} mm / {segments:g} 段（{angle:g}° 以上）"})
    if level:
        steps.append({"cmd": f"SUB {level}", "title": f"细分 {level} 级"})
    return steps


HELPER_RE = re.compile(r"_(section|sec)$")


def coverage_of(blocking, derived=()):
    """How much of the scene the draft actually teaches.

    Without this a draft is silently a fragment: the bed's blocking is 29 objects but the
    mattress and both pillows are bmesh/cloth work the probe cannot see, so "28 parts,
    0.00000 m" would read as a complete course.  ``*_section`` objects are the scripts'
    own diagnostic cross-sections, so they are also reported separately rather than
    pretending to be deliverable geometry.
    """
    cov = blocking.get("coverage")
    if not cov:
        return {"objects": None, "captured_objects": None, "scene_verts": None,
                "captured_verts": None, "fraction": None, "deliverable_fraction": None,
                "uncovered": [], "note": "blocking has no coverage block (old probe output)"}
    buckets = {"helper": [], "box_shaped": [], "procedural": []}
    for u in cov["uncovered"]:
        if u["name"] in set(derived):
            continue
        buckets.setdefault(u.get("kind") or "procedural", []).append(u)
    helpers = buckets["helper"] or [u for u in cov["uncovered"] if HELPER_RE.search(u["name"])]
    helper_v = sum(u["verts"] for u in helpers)
    deliverable = cov["scene_verts"] - helper_v
    derivable = {u["name"]: u for u in cov.get("derivable", [])}
    dv = sum(derivable[n].get("verts", 0) for n in derived if n in derivable)
    return {
        "objects": cov["objects"],
        "captured_objects": cov["captured_objects"],
        "derived": list(derived),
        "derived_vertex_total": dv,
        "captured_objects_with_derived": cov["captured_objects"] + len(derived),
        "scene_verts": cov["scene_verts"],
        "captured_verts": cov["captured_verts"],
        "fraction": round(cov["captured_verts"] / cov["scene_verts"], 4) if cov["scene_verts"] else None,
        "fraction_with_derived": round((cov["captured_verts"] + dv) / cov["scene_verts"], 4)
        if cov["scene_verts"] else None,
        "deliverable_fraction": round(cov["captured_verts"] / deliverable, 4) if deliverable else None,
        "helper_verts": helper_v,
        "uncovered": cov["uncovered"],
        "gap": {k: [f"{u['name']} ({u['verts']} v)" for u in v] for k, v in buckets.items()},
    }


def contract_for(size, loc):
    return {"size": [round(v, 4) for v in size],
            "center": [round(v, 4) for v in loc],
            "tol": 0.001,
            "topology": {"components": 1, "boundaries": 0, "euler": 2, "nonmanifold_edges": 0}}


def draft(blocking, dedupe=True, bevel=None, sub=0, derive=False):
    boxes = [p for p in blocking["parts"] if p["kind"] == "box"]
    derived = []
    if derive:
        have = {p["name"] for p in boxes}
        for d in blocking.get("coverage", {}).get("derivable", []):
            if d["name"] in have:
                continue
            boxes.append({"kind": "box", "name": d["name"], "size": d["size"], "loc": d["loc"],
                          "finish": d.get("finish") or {"bevel": 0.0, "segments": 2, "subsurf": 0},
                          "derived": True})
            derived.append(d["name"])
    skipped = [p["name"] for p in blocking["parts"] if p["kind"] != "box"]
    chapters, order = {}, []
    for part in boxes:
        key = (f"同尺寸 {part['size'][0]:.3f}×{part['size'][1]:.3f}×{part['size'][2]:.3f}"
               if part.get("derived") else group_of(part["name"]))
        if key not in chapters:
            chapters[key] = {"title": f"{key}（块面）", "prep": "空场景，物体模式。",
                             "result": f"{key} 的块面尺寸与位置就位。", "steps": [], "expect": {}}
            order.append(key)
        chapters[key].setdefault("_instances", []).append(part)
    derived_expect = {d["name"]: d.get("verts") for d in
                      (x for x in blocking.get("coverage", {}).get("derivable", []))
                      if d["name"] in set(derived)}
    taught = duplicated = 0
    for key in order:
        chapter = chapters[key]
        by_size = {}
        for part in chapter.pop("_instances"):
            by_size.setdefault(tuple(part["size"]), []).append(part)
        for size, parts in by_size.items():
            path = axis_path([p["loc"] for p in parts]) if dedupe and len(parts) > 1 else []
            if not path:                                   # diagonal-only: teach every copy
                for part in parts:
                    chapter["steps"] += steps_for(part["name"], part["size"], part["loc"])
                    chapter["steps"] += finish_steps(part, bevel, sub)
                    chapter["expect"][part["name"]] = contract_for(part["size"], part["loc"])
                taught += len(parts)
                continue
            first = parts[0]
            chapter["steps"] += steps_for(first["name"], first["size"], first["loc"])
            chapter["steps"] += finish_steps(first, bevel, sub)
            chapter["expect"][first["name"]] = contract_for(first["size"], first["loc"])
            taught += 1
            for pos, i in enumerate(path[1:], start=1):      # Shift+D: one axis per copy
                part, prev = parts[i], parts[path[pos - 1]]
                chapter["steps"].append(dup_step(part["name"], size, prev["loc"], part["loc"]))
                chapter["expect"][part["name"]] = contract_for(part["size"], part["loc"])
                duplicated += 1
    for key in order:
        chapters[key]["title"] = f"{key}（{len(chapters[key]['expect'])} 件块面）"
    course = {
        "title": f"{Path(blocking['script']).stem} 块面草案",
        "number": "D1",
        "subtitle": "由工作台脚本自动生成的几何骨架",
        "closing": "块面草案导出完成",
        "summary": "此草案含 ADD/S/APPLY/G 与按脚本参数复刻的倒角；软体与材质需人工补。",
        "view": [30, 22],
        "color": [0.86, 0.60, 0.36],
        "chapters": [chapters[key] for key in order],
        "coverage": coverage_of(blocking, derived),
        "source": {"script": blocking["script"], "skipped": skipped, "dedupe": dedupe,
                   "finish": {"bevel": bevel, "sub": sub},
                   "taught_parts": taught, "duplicated_parts": duplicated,
                   "derived_verts": {k: v for k, v in derived_expect.items() if v},
                   "generated_by": "tools/script_to_course_draft.py"},
    }
    return course, skipped


def verify(course_path, workdir):
    """Export the draft with the real engine and diff every part's bbox."""
    sys.path.insert(0, str(ROOT / "engine"))
    from toolchain import blender_command  # noqa: E402
    from contract_ledger import evaluated_snap  # noqa: E402

    workdir.mkdir(parents=True, exist_ok=True)
    target = workdir / course_path.name
    shutil.copy2(course_path, target)
    cmd = [blender_command(), "-b", "--factory-startup", "--python-exit-code", "1",
           "-t", "4", "--python", str(ROOT / "engine" / "export.py"), "--", target.name]
    run = subprocess.run(cmd, cwd=workdir, capture_output=True, text=True)
    if run.returncode != 0:
        return {"ok": False, "error": (run.stderr or run.stdout)[-1500:]}
    out = workdir / "output" / target.stem
    wire = json.loads((out / "wire.json").read_text(encoding="utf-8"))
    snaps = json.loads((out / "mesh.json").read_text(encoding="utf-8"))[1][-1]
    measured = evaluated_snap(snaps, wire)
    course = json.loads(course_path.read_text(encoding="utf-8"))
    predicted = course.get("source", {}).get("derived_verts") or {}
    rows, worst, vert_gap = [], 0.0, 0
    for chapter in course["chapters"]:
        for name, want in chapter["expect"].items():
            verts, _tris = measured[name]
            lo, hi = verts.min(0), verts.max(0)
            size = [round(float(v), 4) for v in (hi - lo)]
            center = [round(float(v), 4) for v in ((hi + lo) / 2)]
            err = max(max(abs(a - b) for a, b in zip(size, want["size"])),
                      max(abs(a - b) for a, b in zip(center, want["center"])))
            worst = max(worst, err)
            row = {"name": name, "size": size, "center": center, "error_m": round(err, 5)}
            if name in predicted:
                got = int(len(verts))
                row.update(verts_want=predicted[name], verts_got=got)
                vert_gap = max(vert_gap, abs(got - predicted[name]))
            rows.append(row)
    return {"ok": True, "parts": len(rows), "worst_error_m": round(worst, 5),
            "derived_parts": len(predicted), "worst_verts_gap": vert_gap,
            "pass": worst <= 0.001 and vert_gap == 0, "rows": rows,
            "output": str(out.relative_to(ROOT))}


def record(script, module=None):
    """Run the Blender probe and return the recorded blocking path."""
    sys.path.insert(0, str(ROOT / "engine"))
    from toolchain import blender_command  # noqa: E402

    script_path = ROOT / script if not Path(script).is_absolute() else Path(script)
    dest = ROOT / "build" / "draft" / "blocking" / f"{script_path.stem}.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = [blender_command(), "-b", "--factory-startup", "--python-exit-code", "1", "-t", "4",
           "--python", str(ROOT / "tools" / "scene_blocking_probe.py"), "--",
           str(script_path), str(dest)]
    if module:
        cmd += ["--module", str(ROOT / module)]
    run = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    if run.returncode != 0 or not dest.exists():
        raise SystemExit(f"probe failed:\n{(run.stderr or run.stdout)[-1200:]}")
    return dest


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("blocking", nargs="?", help="scene_blocking_probe.py output")
    ap.add_argument("--from", dest="script",
                    help="run the probe on this workbench script first (one command, no argv traps)")
    ap.add_argument("--module", help="shared module exposing box/plane (default: bedroom bed_common)")
    ap.add_argument("--out", default="build/draft/course.json")
    ap.add_argument("--verify", action="store_true", help="export through engine/export.py and diff")
    ap.add_argument("--bevel", help="art pass: BEVMOD <width_m>/<segments>/<angle_deg> on taught parts")
    ap.add_argument("--sub", type=int, default=0, help="art pass: SUB <level> on taught parts")
    ap.add_argument("--derive-boxes", action="store_true",
                    help="also teach axis-aligned cubes the probe could not record (rebuilt from geometry)")
    ap.add_argument("--no-dedupe", action="store_true",
                    help="give every part its own ADD (one part = 7 steps) instead of Shift+D copies")
    ap.add_argument("--report", help="write the verification report here (JSON)")
    args = ap.parse_args()

    if args.script:
        blocking_path = record(args.script, args.module)
        args.blocking = str(blocking_path)
    if not args.blocking:
        ap.error("give a blocking.json or --from <script.py>")
    blocking = json.loads(Path(args.blocking).read_text(encoding="utf-8"))
    bevel = tuple(float(v) for v in args.bevel.split("/")) if args.bevel else None
    course, skipped = draft(blocking, dedupe=not args.no_dedupe, bevel=bevel, sub=args.sub,
                            derive=args.derive_boxes)
    out = Path(args.out)
    if not out.is_absolute():
        out = ROOT / out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(course, ensure_ascii=False, indent=1), encoding="utf-8")

    steps = sum(len(c["steps"]) for c in course["chapters"])
    print(json.dumps({"draft": str(out.relative_to(ROOT)), "chapters": len(course["chapters"]),
                      "parts": sum(len(c["expect"]) for c in course["chapters"]),
                      "taught": course["source"]["taught_parts"],
                      "duplicated": course["source"]["duplicated_parts"],
                      "steps": steps, "skipped": skipped}, ensure_ascii=False))
    cov = course["coverage"]
    if cov["fraction"] is not None:
        print(json.dumps({"coverage": f"{cov['captured_objects']}/{cov['objects']} objects, "
                                       f"{cov['captured_verts']}/{cov['scene_verts']} verts "
                                       f"({cov['fraction'] * 100:.1f}%)",
                          "deliverable": f"{cov['deliverable_fraction'] * 100:.1f}%",
                          "with_derived": (f"{cov['fraction_with_derived'] * 100:.1f}% "
                                           f"({len(cov['derived'])} rebuilt)")
                          if cov["derived"] else None,
                          "gap": {k: (v[0] + (f" 等 {len(v)} 件" if len(v) > 1 else "")) if v else v
                                  for k, v in cov["gap"].items() if v}},
                         ensure_ascii=False))

    if args.verify:
        report = verify(out, ROOT / "build" / "draft" / "_verify")
        if args.report:
            (ROOT / args.report).parent.mkdir(parents=True, exist_ok=True)
            (ROOT / args.report).write_text(json.dumps(report, ensure_ascii=False, indent=1),
                                            encoding="utf-8")
        print(json.dumps({k: v for k, v in report.items() if k != "rows"}, ensure_ascii=False))
        if not report.get("ok") or not report.get("pass"):
            sys.exit(1)


if __name__ == "__main__":
    main()