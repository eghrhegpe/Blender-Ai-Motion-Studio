#!/usr/bin/env python3
"""F2 repair experiments: A adjust parts / B add connector / C measured parameters.

Writes experiment-only course JSON to a temp directory (never edits formal
courses), runs real Blender exports and measures the final evaluated meshes
through engine.assembly_contract.  Chapter ``expect`` blocks are stripped from
experimental copies so only assembly relations and mesh statistics are compared.

Usage:
  python3 tools/f2_repair_experiment.py --out docs/evidence/assembly-repair/route-comparison.json
"""
import argparse
import copy
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from assembly_contract import measure_relations  # noqa: E402
from contract_ledger import evaluated_snap  # noqa: E402
from toolchain import blender_command  # noqa: E402

BLENDER = blender_command()
ASSETS = {
    "folding-stand": {
        "pairs": ["Hinge", "Base"],
        "diagnostic": [["Hinge", "Base"], ["Hinge", "Panel"]],
    },
    "spiral-stair": {
        "pairs": ["中柱", "台阶"],
        "diagnostic": [["中柱", "台阶"]],
    },
    "fan-radial-array": {
        "pairs": ["轮毂", "扇叶"],
        "diagnostic": [["轮毂", "扇叶"]],
    },
    "fan-shared-edit": {
        "pairs": ["轮毂", "扇叶"],
        "diagnostic": [["轮毂", "扇叶"], ["轮毂", "扇叶04"]],
    },
}


def load_course(cid):
    # Repaired courses are already in courses/; experiments must start from the
    # preserved pre-repair models so A/B/C remain reproducible after landing.
    before = ROOT / "docs/evidence/assembly-repair/before" / f"{cid}.json"
    path = before if before.exists() else ROOT / "courses" / cid / f"{cid}.json"
    return json.loads(path.read_text(encoding="utf8"))


def strip_expect(course):
    for chapter in course.get("chapters", []):
        chapter.pop("expect", None)
    return course


def set_relation(course, relations):
    course["chapters"][-1]["relations"] = relations


def contact(a, b, tol=0.001):
    return {"objects": [a, b], "type": "contact", "tol": tol}


def folding_variant(route, baseline_metrics):
    course = strip_expect(load_course("folding-stand"))
    if route == "baseline":
        set_relation(course, [contact("Hinge", "Base")])
        return course, [contact("Hinge", "Base")]
    if route == "A":
        for step in course["chapters"][0]["steps"]:
            if step["cmd"] == "S Z 0.018":
                step["cmd"] = "S Z 0.026"
            elif step["cmd"] == "G Z -0.042":
                step["cmd"] = "G Z -0.034"
        set_relation(course, [contact("Hinge", "Base"), contact("Hinge", "Panel")])
        return course, [contact("Hinge", "Base"), contact("Hinge", "Panel")]
    # B hand-tuned axle block; C derives height/depth/z from baseline exported geometry.
    if route == "B":
        half_x, half_y, half_z, center_z = 0.08, 0.020, 0.008, 0.044
    else:
        base_top = baseline_metrics["support_metrics"]["base_top"]
        hinge_bottom = baseline_metrics["support_metrics"]["hinge_bottom"]
        hinge_depth = baseline_metrics["support_metrics"]["hinge_y_extent"]
        gap = hinge_bottom - base_top
        center_z = (base_top + hinge_bottom) / 2
        half_x = 0.06
        half_y = hinge_depth / 2
        half_z = gap / 2
    cursor_z = 0.06
    steps = course["chapters"][1]["steps"]
    steps.extend([
        {"cmd": "ADD", "title": "添加轴座", "object": "轴座"},
        {"cmd": f"S X {half_x:g}", "title": "轴座宽"},
        {"cmd": f"S Y {half_y:g}", "title": "轴座深"},
        {"cmd": f"S Z {half_z:g}", "title": "轴座厚"},
        {"cmd": f"G Z {center_z - cursor_z:.6g}", "title": "轴座位于底座与轴之间"},
    ])
    relations = [contact("Base", "轴座"), contact("轴座", "Hinge"), contact("Hinge", "Panel")]
    set_relation(course, relations)
    return course, relations


def spiral_variant(route, baseline_metrics):
    course = strip_expect(load_course("spiral-stair"))
    if route == "baseline":
        rels = [contact("中柱", "台阶")]
        set_relation(course, rels)
        return course, rels
    if route in ("A", "C"):
        if route == "A":
            half_len, center_x = 0.525, 0.595  # extend 50 mm inward, keep outer 1.12
        else:
            column_r = baseline_metrics["support_metrics"]["column_radius"]
            inner = baseline_metrics["support_metrics"]["step_inner_x"]
            outer = baseline_metrics["support_metrics"]["step_outer_x"]
            overlap = 0.01
            new_inner = column_r - overlap
            length = outer - new_inner
            half_len, center_x = length / 2, new_inner + length / 2
        for step in course["chapters"][0]["steps"]:
            if step["cmd"] == "S X 0.5":
                step["cmd"] = f"S X {half_len:.6g}"
            elif step["cmd"] == "G X 0.62":
                step["cmd"] = f"G X {center_x:.6g}"
        rels = [contact("中柱", "台阶")]
        set_relation(course, rels)
        return course, rels
    # B: add a taller sleeve touching the unchanged step inner edge.
    course["chapters"][0]["steps"].extend([
        {"cmd": "CYL", "title": "添加轴套", "object": "轴套"},
        {"cmd": "S XY 0.13", "title": "轴套半径"},
        {"cmd": "S Z 1.25", "title": "轴套高度"},
        {"cmd": "APPLY", "title": "应用缩放"},
        {"cmd": "G Z 1.25", "title": "轴套居中"},
        {"cmd": "SMOOTH", "title": "平滑轴套"},
    ])
    rels = [contact("中柱", "轴套"), contact("轴套", "台阶")]
    set_relation(course, rels)
    return course, rels


def fan_variant(cid, route, baseline_metrics):
    course = strip_expect(load_course(cid))
    if route == "baseline":
        rels = [contact("轮毂", "扇叶")] + ([contact("轮毂", "扇叶04")] if cid == "fan-shared-edit" else [])
        set_relation(course, rels)
        return course, rels
    if route in ("A", "C"):
        # Extending wide blade roots inward made adjacent blades overlap; instead
        # grow the hub to the blade root while keeping the six-blade spacing.
        if route == "A":
            hub_r = 0.18
        else:
            blade_inner = baseline_metrics["support_metrics"]["blade_inner_x"]
            overlap = 0.01
            hub_r = blade_inner + overlap
        for step in course["chapters"][0]["steps"]:
            if step["cmd"] == "S XY 0.09":
                step["cmd"] = f"S XY {hub_r:.6g}"
        rels = [contact("轮毂", "扇叶")] + ([contact("轮毂", "扇叶04")] if cid == "fan-shared-edit" else [])
        set_relation(course, rels)
        return course, rels
    # B: add one flange disk covering all blade roots.
    course["chapters"][0]["steps"].extend([
        {"cmd": "CYL", "title": "添加法兰盘", "object": "法兰盘"},
        {"cmd": "S XY 0.18", "title": "法兰盘半径"},
        {"cmd": "S Z 0.01", "title": "法兰盘厚度"},
        {"cmd": "APPLY", "title": "应用缩放"},
        {"cmd": "SMOOTH", "title": "平滑法兰盘"},
    ])
    rels = [contact("轮毂", "法兰盘"), contact("法兰盘", "扇叶")]
    if cid == "fan-shared-edit":
        rels.append(contact("法兰盘", "扇叶04"))
    set_relation(course, rels)
    return course, rels


def support_metrics(cid, objects):
    def bbox(name):
        v = objects[name][0]
        return v.min(0), v.max(0)
    if cid == "folding-stand":
        _, base_hi = bbox("Base")
        hinge_lo, hinge_hi = bbox("Hinge")
        return {"base_top": float(base_hi[2]), "hinge_bottom": float(hinge_lo[2]),
                "hinge_y_extent": float(hinge_hi[1] - hinge_lo[1])}
    if cid == "spiral-stair":
        step_lo, step_hi = bbox("台阶")
        col_lo, col_hi = bbox("中柱")
        return {"step_inner_x": float(step_lo[0]), "step_outer_x": float(step_hi[0]),
                "column_radius": float(col_hi[0] - col_lo[0]) / 2}
    blade_lo, blade_hi = bbox("扇叶")
    hub_lo, hub_hi = bbox("轮毂")
    return {"blade_inner_x": float(blade_lo[0]), "blade_outer_x": float(blade_hi[0]),
            "hub_radius": float(hub_hi[0] - hub_lo[0]) / 2}


def export_and_measure(root, cid, label, course, relations, diagnostics):
    folder = root / f"{cid}-{label}"
    folder.mkdir(parents=True)
    path = folder / f"{cid}.json"
    path.write_text(json.dumps(course, ensure_ascii=False), encoding="utf8")
    done = subprocess.run(
        [BLENDER, "-b", "--factory-startup", "-t", "2", "--python-exit-code", "1",
         "--python", str(ROOT / "engine/export.py"), "--", str(path)],
        cwd=ROOT, capture_output=True, text=True, encoding="utf8", errors="replace", timeout=120)
    if done.returncode:
        raise RuntimeError(f"export failed {cid}/{label}:\n{done.stdout}\n{done.stderr}")
    outdir = folder / "output" / f"{cid}"
    checked = subprocess.run([sys.executable, str(ROOT / "engine/check.py"), str(path)],
                             cwd=ROOT, capture_output=True, text=True, encoding="utf8", errors="replace", timeout=60)
    wire = json.loads((outdir / "wire.json").read_text(encoding="utf8"))
    snaps = json.loads((outdir / "mesh.json").read_text(encoding="utf8"))[1]
    objects = evaluated_snap(snaps[-1], wire)
    first_after = sum(len(ch["steps"]) for ch in course["chapters"][:1])
    objects_first = evaluated_snap(snaps[first_after], wire)
    rows = measure_relations(relations, objects, chapter=len(course["chapters"]))
    diag = {f"{a}<->{b}": measure_relations(
        [{"objects": [a, b], "type": "clearance", "min": 0.000001}], objects)[0]["distance"]
        for a, b in diagnostics}
    vertices = sum(len(v) for v, _ in objects.values())
    triangles = sum(len(t) for _, t in objects.values())
    allv = [v for v, _ in objects.values()]
    lo = [float(min(v[:, i].min() for v in allv)) for i in range(3)]
    hi = [float(max(v[:, i].max() for v in allv)) for i in range(3)]
    connectors = {}
    for name in ("轴座", "轴套", "法兰盘"):
        if name in objects:
            v = objects[name][0]
            c_lo, c_hi = v.min(0), v.max(0)
            connectors[name] = {
                "size": [round(float(c_hi[i] - c_lo[i]), 6) for i in range(3)],
                "center": [round(float((c_hi[i] + c_lo[i]) / 2), 6) for i in range(3)],
            }
    return {
        "label": label,
        "steps": sum(len(ch["steps"]) for ch in course["chapters"]),
        "objects": len(objects),
        "vertices": vertices,
        "triangles": triangles,
        "bbox_min": [round(x, 6) for x in lo],
        "bbox_max": [round(x, 6) for x in hi],
        "bbox_size": [round(hi[i] - lo[i], 6) for i in range(3)],
        "relations": rows,
        "all_relations_ok": all(r["ok"] for r in rows),
        "check_returncode": checked.returncode,
        "check_message": (checked.stdout + checked.stderr).strip().splitlines()[-1] if checked.stdout + checked.stderr else "",
        "diagnostic_surface_distance_mm": {k: round(v * 1000, 3) for k, v in diag.items()},
        "support_metrics": support_metrics(cid, objects if cid == "folding-stand" else objects_first),
        "connectors": connectors,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    results = {}
    with tempfile.TemporaryDirectory(prefix="f2-repair-") as tmp:
        root = Path(tmp)
        for cid, spec in ASSETS.items():
            # Baseline first so route C can derive its parameters from real geometry.
            base_course, base_rels = (folding_variant("baseline", {}) if cid == "folding-stand" else
                                      spiral_variant("baseline", {}) if cid == "spiral-stair" else
                                      fan_variant(cid, "baseline", {}))
            base = export_and_measure(root, cid, "baseline", base_course, base_rels, spec["diagnostic"])
            baseline = base
            routes = {}
            for route in ("A", "B", "C"):
                if cid == "folding-stand":
                    course, rels = folding_variant(route, baseline)
                elif cid == "spiral-stair":
                    course, rels = spiral_variant(route, baseline)
                else:
                    course, rels = fan_variant(cid, route, baseline)
                routes[route] = export_and_measure(root, cid, route, course, rels, spec["diagnostic"])
            results[cid] = {"baseline": baseline, "routes": routes}
            for label, row in [("baseline", base), *routes.items()]:
                print(f"{cid:18s} {label:9s} steps={row['steps']:2d} objs={row['objects']} "
                      f"verts={row['vertices']:3d} rel_ok={row['all_relations_ok']} check={row['check_returncode']} "
                      f"diag={row['diagnostic_surface_distance_mm']}")
        repaired = {}
        for cid in (*ASSETS, "fan-linked"):
            formal = json.loads((ROOT / "courses" / cid / f"{cid}.json").read_text(encoding="utf8"))
            rels = [r for ch in formal["chapters"] for r in (ch.get("relations") or [])]
            diagnostics = ASSETS.get(cid, {}).get("diagnostic", [["轮毂", "扇叶"], ["轮毂", "扇叶04"]])
            repaired[cid] = export_and_measure(root, cid, "formal", formal, rels, diagnostics)
            print(f"formal {cid:18s} steps={repaired[cid]['steps']:2d} objs={repaired[cid]['objects']} "
                  f"rel_ok={repaired[cid]['all_relations_ok']} check={repaired[cid]['check_returncode']}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({"schema": 1, "feature": "F2 assembly repair route comparison",
                                    "note": "Experiment copies omit chapter expect; only assembly relations measured. "
                                            "repaired_formal runs real check.py with full expects + relations.",
                                    "assets": results, "repaired_formal": repaired},
                                   ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
