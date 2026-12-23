#!/usr/bin/env python3
"""F1 assembly-contract evidence: ledger, distances, BVH cost and timing.

Reads real Blender exports produced by ``python3 studio.py preview <id>`` under
``build/<id>/preview/``; does not start Blender and does not modify courses.
Optional ``--baseline-root`` points at an origin/master worktree so the same
exported JSON can be timed through the old check path (which ignores
``relations``) for a before/after comparison.

Usage:
  python3 tools/assembly_evidence.py --out docs/evidence/assembly-contract/f1-evidence.json \
      --baseline-root /tmp/motion-base
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from assembly_contract import measure_relations  # noqa: E402
from contract_ledger import evaluate_contracts, evaluated_snap, snapshot_after_chapter, summarize_ledger  # noqa: E402

COURSES = ("nightstand", "chair", "desk", "lamp", "umbrella-structural", "folding-stand")


def load_course(root, cid):
    folder = root / "build" / cid / "preview"
    course_path = folder / f"{cid}.json"
    outdir = folder / "output" / cid
    if not outdir.is_dir():
        raise SystemExit(f"missing {outdir}; run: python3 studio.py preview {cid}")
    return json.loads(course_path.read_text(encoding="utf8")), outdir


def timed_check(root, course_path):
    start = time.perf_counter()
    proc = subprocess.run([sys.executable, str(root / "engine/check.py"), str(course_path)],
                          cwd=root, capture_output=True, text=True, encoding="utf8", errors="replace", timeout=60)
    return {"seconds": round(time.perf_counter() - start, 4), "returncode": proc.returncode}


def measure_course(lesson, outdir):
    wire = json.loads((outdir / "wire.json").read_text(encoding="utf8"))
    snaps = json.loads((outdir / "mesh.json").read_text(encoding="utf8"))[1]
    rows = []
    start = time.perf_counter()
    for c, chapter in enumerate(lesson.get("chapters", [])):
        relations = chapter.get("relations") or []
        if not relations:
            continue
        objects = evaluated_snap(snaps[snapshot_after_chapter(lesson, c)], wire)
        rows.extend(measure_relations(relations, objects, chapter=c + 1))
    elapsed = time.perf_counter() - start
    return {
        "relation_count": len(rows),
        "passed": sum(1 for r in rows if r["ok"]),
        "failed": sum(1 for r in rows if not r["ok"]),
        "measure_seconds": round(elapsed, 5),
        "candidates_total": sum(r["candidates"] for r in rows),
        "raw_tri_pairs_total": sum(r["raw_tri_pairs"] for r in rows),
        "bvh_nodes_per_object_max": max((max(r["bvh_nodes"]) for r in rows), default=0),
        "rows": rows,
    }


def negative_controls(root):
    controls = {}
    # 1) folding-stand: adding the intended hinge/base contact exposes the 16 mm float.
    lesson, outdir = load_course(root, "folding-stand")
    wire = json.loads((outdir / "wire.json").read_text(encoding="utf8"))
    snaps = json.loads((outdir / "mesh.json").read_text(encoding="utf8"))[1]
    lesson["chapters"][-1]["relations"] = [{"objects": ["Hinge", "Base"], "type": "contact", "tol": 0.001}]
    objects = evaluated_snap(snaps[-1], wire)
    row = measure_relations(lesson["chapters"][-1]["relations"], objects, chapter=len(lesson["chapters"]))[0]
    controls["folding_stand_hinge_base"] = row
    # 2) chair: shift a real exported front leg down 16 mm; one contact must fail.
    lesson, outdir = load_course(root, "chair")
    wire = json.loads((outdir / "wire.json").read_text(encoding="utf8"))
    snaps = json.loads((outdir / "mesh.json").read_text(encoding="utf8"))[1]
    relations = lesson["chapters"][-1]["relations"]
    objects = evaluated_snap(snaps[snapshot_after_chapter(lesson, len(lesson["chapters"]) - 1)], wire)
    verts, tris = objects["椅腿前排"]
    objects["椅腿前排"] = (verts - [0.0, 0.0, 0.016], tris)
    rows = measure_relations(relations, objects, chapter=len(lesson["chapters"]))
    controls["chair_leg_shifted_16mm"] = {
        "relations": rows,
        "failed": sum(1 for r in rows if not r["ok"]),
        "intercepted": any((not r["ok"]) and "16.00 mm" in r["message"] for r in rows),
    }
    return controls


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--baseline-root", type=Path)
    args = parser.parse_args()
    courses = {}
    for cid in COURSES:
        lesson, outdir = load_course(ROOT, cid)
        ledger = evaluate_contracts(lesson, outdir)
        entry = {
            "declared_relations": sum(len(c.get("relations") or []) for c in lesson["chapters"]),
            "measured": measure_course(lesson, outdir),
            "contract_ledger": summarize_ledger(ledger),
            "check_new": timed_check(ROOT, ROOT / "build" / cid / "preview" / f"{cid}.json"),
        }
        if args.baseline_root and (args.baseline_root / "engine/check.py").exists():
            entry["check_baseline_ignores_relations"] = timed_check(
                args.baseline_root, ROOT / "build" / cid / "preview" / f"{cid}.json")
        courses[cid] = entry
    evidence = {
        "schema": 1,
        "feature": "F1 chapter assembly relations (surface distance: contact / gap / clearance)",
        "metric": "surface_distance; no solid-penetration or load-bearing claim",
        "courses": courses,
        "negative_controls": negative_controls(ROOT),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    print(f"wrote {args.out}")
    for cid, entry in courses.items():
        m = entry["measured"]
        print(f"{cid:20s} relations={m['relation_count']} pass={m['passed']} fail={m['failed']} "
              f"measure={m['measure_seconds']}s candidates={m['candidates_total']} "
              f"new_check={entry['check_new']['seconds']}s")


if __name__ == "__main__":
    main()