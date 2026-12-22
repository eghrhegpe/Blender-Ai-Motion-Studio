#!/usr/bin/env python3
"""Expert-layer gate: run every negative fixture declared by a judgment card.

The method-selection block answers *which method*; ``courses/<id>/judgment.json``
answers *what to check before acting, which signal proves it worked, and how to
diagnose the failure*. Each failure row names one negative mutant. This script
builds those mutants from the real lesson source, exports them with the normal
Blender pipeline and requires each one to be caught by:

  * the lesson's own geometry contract (``engine/check.py``), or
  * a declared boundary-loop probe on the exported snapshots (closing contract
    gaps such as the half-width sleeve that the size/topology fields let pass).

It also checks the untouched lesson (control) passes both layers, so a probe can
never be satisfied by a broken baseline. Besides the per-build report it prints
the expert-layer coverage: how many chapters carry a judgment card.

Usage:
  python3 scripts/judgment_gate.py --course tshirt-d \
      --json courses/tshirt-d/evidence/judgment_gate.json
  python3 scripts/judgment_gate.py --course tshirt-d --blender /path/to/blender
"""
import argparse
import copy
import json
import math
from pathlib import Path
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "engine"))
import course_library as library  # noqa: E402
import intent_mutations as im  # noqa: E402
from toolchain import BLENDER_ENV, find_blender  # noqa: E402

LESSONS = {"tshirt-d": ROOT / "courses/tshirt-d/tshirt-d.json"}


def _tshirt_mutants():
    def cuff_closed(lesson):
        im._remove_step(lesson["chapters"][3], "DEL")

    def half_sleeve(lesson):
        step = lesson["chapters"][3]["steps"][0]
        near = step.get("near")
        if step.get("cmd") != "FACE" or not isinstance(near, list) or len(near) != 2:
            raise ValueError("tshirt-half-sleeve expects a FACE step with two near targets")
        # near is both the face selector and the click point; keeping one target
        # selects one shoulder face instead of the two adjacent faces.
        step["near"] = near[:1]

    def mirror_unwelded(lesson):
        im._replace_cmd(lesson["chapters"][4], "MIRROR 0.001", "MIRROR")

    return [
        {"id": "tshirt-cuff-closed", "course": "tshirt-d", "mutate": cuff_closed,
         "description": "删除第 4 章最后的 DEL：袖口端面没删，袖口被封死"},
        {"id": "tshirt-half-sleeve", "course": "tshirt-d", "mutate": half_sleeve,
         "description": "第 4 章肩侧 FACE 只保留一个 near 目标：漏选一块面，袖筒只有半幅"},
        {"id": "tshirt-mirror-unwelded", "course": "tshirt-d", "mutate": mirror_unwelded,
         "description": "第 5 章 MIRROR 0.001 改为 MIRROR：镜像不合并，中线不焊"},
    ]


MUTANTS = {"tshirt-d": _tshirt_mutants()}


# ---------------------------------------------------------------- pure helpers

def mutants_for(course):
    return {m["id"]: m for m in MUTANTS.get(course, [])}


def snapshot_index_after_chapter(lesson, chapter):
    """Snapshot index (steps executed) after a 1-based chapter number."""
    chapters = lesson["chapters"]
    if isinstance(chapter, bool) or not isinstance(chapter, int) or not 1 <= chapter <= len(chapters):
        raise ValueError(f"chapter {chapter!r} is outside 1..{len(chapters)}")
    return sum(len(c.get("steps", [])) for c in chapters[:chapter])


def _rot(euler):
    """Blender default XYZ euler -> 3x3 rotation matrix (Rz @ Ry @ Rx)."""
    cx, sx = math.cos(euler[0]), math.sin(euler[0])
    cy, sy = math.cos(euler[1]), math.sin(euler[1])
    cz, sz = math.cos(euler[2]), math.sin(euler[2])
    def mul(a, b):
        return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
    rx = [[1, 0, 0], [0, cx, -sx], [0, sx, cx]]
    ry = [[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]
    rz = [[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]
    return mul(rz, mul(ry, rx))


def world_points(entry, wire):
    """World-space vertices for one snapshot entry [key, loc, rot, scale, name]."""
    key, loc, rot, scale, _name = entry
    r = _rot(rot)
    points = []
    for v in wire[key][0]:
        scaled = [v[i] * scale[i] for i in range(3)]
        points.append([sum(r[i][k] * scaled[k] for k in range(3)) + loc[i] for i in range(3)])
    return points


def boundary_loops(points, tris):
    """Closed boundary loops of a triangle mesh, with per-axis world spans.

    Uses the same triangle-edge incidence rule as engine/check.py's topology_stats
    (a boundary edge is used by exactly one triangle), so loop counts here agree
    with the lesson contract's topology.boundaries.
    """
    incidence = {}
    for tri in tris:
        a, b, c = tri[0], tri[1], tri[2]
        for edge in ((a, b), (b, c), (c, a)):
            edge = (edge[0], edge[1]) if edge[0] < edge[1] else (edge[1], edge[0])
            incidence[edge] = incidence.get(edge, 0) + 1
    boundary = [edge for edge, count in incidence.items() if count == 1]
    adjacency = {}
    for edge in boundary:
        adjacency.setdefault(edge[0], []).append(edge)
        adjacency.setdefault(edge[1], []).append(edge)
    if any(len(edges) != 2 for edges in adjacency.values()):
        raise ValueError("boundary is not a set of closed loops")
    seen, loops = set(), []
    for edge in boundary:
        if edge in seen:
            continue
        stack, edges = [edge], []
        seen.add(edge)
        while stack:
            cur = stack.pop()
            edges.append(cur)
            for vertex in cur:
                for nxt in adjacency[vertex]:
                    if nxt not in seen:
                        seen.add(nxt)
                        stack.append(nxt)
        vertices = sorted({v for e in edges for v in e})
        spans = {}
        for axis, name in enumerate("XYZ"):
            values = [points[v][axis] for v in vertices]
            spans[name] = max(values) - min(values)
        loops.append({"edges": len(edges), "verts": len(vertices), "span": spans})
    return sorted(loops, key=lambda loop: (loop["edges"], loop["span"]["X"]))


def evaluate_boundary_probe(wire, snaps, lesson, probe):
    """Check one boundary-loop probe against the exported snapshots.

    The declared ``boundary_loop.edges`` must match exactly one loop after the
    probed chapter, and that loop's span along ``span_axis`` must be within tol.
    """
    index = snapshot_index_after_chapter(lesson, probe["after_chapter"])
    entry = next((e for e in snaps[index] if e[4] == probe["object"]), None)
    if entry is None:
        return {"ok": False, "snapshot": index, "loops": [], "matched": 0,
                "message": f"object {probe['object']!r} missing at snapshot {index}"}
    try:
        loops = boundary_loops(world_points(entry, wire), wire[entry[0]][2])
    except (ValueError, KeyError, IndexError) as exc:
        return {"ok": False, "snapshot": index, "loops": [], "matched": 0,
                "message": f"boundary loops unavailable: {exc}"}
    want = probe["boundary_loop"]
    matched = [loop for loop in loops if loop["edges"] == want["edges"]]
    signature = [loop["edges"] for loop in loops]
    detail = {"ok": False, "snapshot": index, "loops": loops, "matched": len(matched),
              "observed_span": round(matched[0]["span"][want["span_axis"]], 4) if len(matched) == 1 else None}
    if len(matched) != 1:
        detail["message"] = (f"expected exactly one {want['edges']}-edge boundary loop, "
                             f"found {len(matched)} (loop edge counts {signature})")
        return detail
    span = matched[0]["span"][want["span_axis"]]
    if abs(span - want["span"]) > want["tol"]:
        detail["message"] = (f"{want['edges']}-edge loop {want['span_axis']} span {span:.4f} m "
                             f"!= expected {want['span']} +/- {want['tol']} (loop edge counts {signature})")
        return detail
    detail["ok"] = True
    detail["message"] = (f"{want['edges']}-edge loop {want['span_axis']} span {span:.4f} m "
                         f"within {want['span']} +/- {want['tol']}")
    return detail


def summarize(lesson, judgment, control, records, registered_ids):
    """Aggregate coverage and negative-fixture detection for one gate run."""
    coverage = library.judgment_coverage(lesson, judgment)
    valid = [r for r in records if not r.get("export_failed")]
    caught = [r for r in records if r.get("caught_by") in ("contract", "probe")]
    declared = {r["mutant"] for r in records}
    summary = {
        "chapters": coverage["chapters"],
        "cards": coverage["cards"],
        "covered_chapters": coverage["covered"],
        "chapter_coverage": coverage["coverage"],
        "declared_mutants": len(records),
        "valid_mutants": len(valid),
        "caught": len(caught),
        "caught_by_contract": sum(1 for r in records if r.get("caught_by") == "contract"),
        "caught_by_probe": sum(1 for r in records if r.get("caught_by") == "probe"),
        "survived": [r["mutant"] for r in records if r.get("caught_by") == "survived"],
        "export_failed": [r["mutant"] for r in records if r.get("export_failed")],
        "detection_rate": round(len(caught) / len(valid), 4) if valid else 0.0,
        "undeclared_mutants": sorted(set(registered_ids) - declared),
        "missing_mutants": sorted(declared - set(registered_ids)),
    }
    summary["ok"] = bool(
        control.get("accepted") and all(p.get("ok") for p in control.get("probes", []))
        and not summary["survived"] and not summary["export_failed"]
        and not summary["undeclared_mutants"] and not summary["missing_mutants"]
    )
    return summary


def contract_reason(output):
    """First ValueError line from engine/check.py (the contract layer that rejected)."""
    for line in output.splitlines():
        if line.startswith("ValueError:"):
            return line.strip()[:300]
    return output.strip().splitlines()[-1][:300] if output.strip() else ""


def _load_export(folder, course):
    out = folder / "output" / course
    wire = json.loads((out / "wire.json").read_text(encoding="utf-8"))
    _meshes, snaps = json.loads((out / "mesh.json").read_text(encoding="utf-8"))
    return wire, snaps


def _run_case(blender, course, lesson, folder):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (course + ".json")
    path.write_text(json.dumps(lesson, ensure_ascii=False), encoding="utf-8")
    result = im.export_and_check(blender, path)
    accepted = (result["export_rc"] == 0 and result.get("check_rc") == 0
                and "geometry OK" in result.get("check_output", ""))
    return result, accepted, folder


def run(course, blender, base_dir):
    lesson = json.loads(LESSONS[course].read_text(encoding="utf-8"))
    judgment = library.load_judgment(ROOT / "courses", course)
    if judgment is None:
        raise SystemExit(f"{course}: courses/{course}/judgment.json is missing")
    registry = mutants_for(course)
    probed_cards = [card for card in judgment["cards"] if card.get("probe")]

    # Control: the untouched lesson must pass the geometry contract and every probe.
    tmp = Path(base_dir)
    result, accepted, folder = _run_case(blender, course, lesson, tmp / "control")
    probes = []
    export_ok = result["export_rc"] == 0
    if export_ok:
        wire, snaps = _load_export(folder, course)
        for card in probed_cards:
            probe = evaluate_boundary_probe(wire, snaps, lesson, card["probe"])
            probe["card"] = card["id"]
            probes.append(probe)
    control = {"accepted": accepted, "probes": probes,
               "elapsed_s": result["export_s"] + result.get("check_s", 0.0),
               "output_tail": result.get("check_output", result["export_output"])[-500:]}
    print(f"control {course}: {'ACCEPTED' if accepted else 'FAILED'}"
          f" | probes {sum(p['ok'] for p in probes)}/{len(probes)}"
          f" ({control['elapsed_s']:.1f}s)")
    for probe in probes:
        print(f"  probe {probe['card']}: {'OK' if probe['ok'] else 'FAIL'} | {probe['message']}")

    records = []
    seen = set()
    for card in judgment["cards"]:
        card_probes = [card["probe"]] if card.get("probe") else []
        for failure in card["failures"]:
            mid = failure["mutant"]
            if mid in seen:
                continue
            seen.add(mid)
            mutant = registry.get(mid)
            if mutant is None:
                records.append({"mutant": mid, "card": card["id"], "description": "",
                                "export_failed": False, "contract_rejected": False,
                                "probe_failed": False, "caught_by": "survived",
                                "reason": "not registered in scripts/judgment_gate.py MUTANTS",
                                "probe_message": "", "elapsed_s": 0.0})
                print(f"mutant {mid}: NOT REGISTERED")
                continue
            mutated = copy.deepcopy(lesson)
            mutant["mutate"](mutated)
            result, _accepted, folder = _run_case(blender, course, mutated, tmp / "mutants" / mid)
            export_failed = result["export_rc"] != 0
            output = result.get("check_output", result.get("export_output", ""))
            contract_rejected = (not export_failed) and result.get("check_rc", 0) != 0
            reason = contract_reason(output) if contract_rejected else ""
            probe_failed, probe_message = False, ""
            if not export_failed and card_probes:
                try:
                    wire, snaps = _load_export(folder, course)
                    probe = evaluate_boundary_probe(wire, snaps, mutated, card_probes[0])
                    probe_failed = not probe["ok"]
                    probe_message = probe["message"]
                except (OSError, ValueError, KeyError, IndexError) as exc:
                    probe_failed, probe_message = True, f"probe error: {exc}"
            caught_by = "export" if export_failed else "contract" if contract_rejected \
                else "probe" if probe_failed else "survived"
            record = {"mutant": mid, "card": card["id"], "description": mutant["description"],
                      "export_failed": export_failed, "contract_rejected": contract_rejected,
                      "probe_failed": probe_failed, "caught_by": caught_by, "reason": reason,
                      "probe_message": probe_message,
                      "elapsed_s": result["export_s"] + result.get("check_s", 0.0)}
            records.append(record)
            state = "CAUGHT" if caught_by in ("contract", "probe") else caught_by.upper()
            print(f"mutant {mid}: {state} by {caught_by} | {reason or probe_message}")

    summary = summarize(lesson, judgment, control, records, registry.keys())
    report = {"schema": 1, "course": course, "judgment": f"courses/{course}/judgment.json",
              "cards": [{"id": c["id"], "chapter": c["chapter"], "chapter_title": c["chapter_title"]}
                        for c in judgment["cards"]],
              "control": control, "mutants": records, "summary": summary, "ok": summary["ok"]}
    print("summary", json.dumps({k: summary[k] for k in (
        "chapter_coverage", "cards", "declared_mutants", "caught", "caught_by_contract",
        "caught_by_probe", "detection_rate", "survived", "export_failed", "ok")}, ensure_ascii=False))
    return report


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--course", choices=sorted(MUTANTS), default="tshirt-d")
    ap.add_argument("--blender", default=find_blender() or "",
                    help=f"Blender executable (defaults to {BLENDER_ENV} or standard lookup)")
    ap.add_argument("--json", default="", help="write the full report JSON here")
    args = ap.parse_args()
    if not args.blender:
        ap.error(f"Blender not found: pass --blender or set {BLENDER_ENV}")
    started = time.time()
    with tempfile.TemporaryDirectory(prefix="judgment-gate-") as tmp:
        report = run(args.course, args.blender, tmp)
    report["elapsed_s"] = round(time.time() - started, 1)
    if args.json:
        out = Path(args.json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("wrote", out)
    raise SystemExit(0 if report["ok"] else 1)


if __name__ == "__main__":
    main()