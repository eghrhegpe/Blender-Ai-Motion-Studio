#!/usr/bin/env python3
"""Expert-layer gate: run every negative fixture declared by a judgment card.

The method-selection block answers *which method*; ``courses/<id>/judgment.json``
answers *what to check before acting, which signal proves it worked, and how to
diagnose the failure*. Each failure row names one negative mutant. This script
builds those mutants from the real lesson source, exports them with the normal
Blender pipeline and requires each one to be caught by:

  * the lesson's own geometry contract (``engine/check.py``), and/or
  * the probe its card points at (``scripts/loop_probe.py``: boundary-loop
    signatures, connected components, seam density, waist ratio, shell thickness).

The untouched lesson (control) must pass both layers, so a probe can never be
satisfied by a broken baseline. Besides the per-build report it prints the
expert-layer coverage: how many chapters carry a judgment card.

``--survey`` runs the candidate census instead: negative fixtures that are not
(yet) claimed by a card. Chapters whose candidates are all caught by the
existing contract or step assertions do not get a card; survivors are the
candidates that justify one.

Usage:
  python3 scripts/judgment_gate.py --course tshirt-d \
      --json courses/tshirt-d/evidence/judgment_gate.json
  python3 scripts/judgment_gate.py --course tshirt-d --survey \
      --json courses/tshirt-d/evidence/negative_survey.json
  python3 scripts/judgment_gate.py --course tshirt-d --blender /path/to/blender
"""
import argparse
import copy
import json
from pathlib import Path
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "engine"))
import course_library as library  # noqa: E402
import intent_mutations as im  # noqa: E402
from loop_probe import evaluate_probe  # noqa: E402
from toolchain import BLENDER_ENV, find_blender  # noqa: E402

LESSONS = {"tshirt-d": ROOT / "courses/tshirt-d/tshirt-d.json"}


# ---------------------------------------------------------------- mutations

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

    def no_sleeve_taper(lesson):
        im._remove_step(lesson["chapters"][3], "S Z 0.70")

    def wide_collar(lesson):
        im._replace_cmd(lesson["chapters"][2], "S XY 0.36", "S XY 0.45")

    def flat_collar(lesson):
        im._remove_step(lesson["chapters"][2], "G Z -0.065")

    def narrow_hem(lesson):
        im._replace_cmd(lesson["chapters"][2], "S XY 0.98", "S XY 0.85")

    def no_waist(lesson):
        im._replace_cmd(lesson["chapters"][2], "S XY 0.93", "S XY 1.0")

    def no_shoulder_lift(lesson):
        im._remove_step(lesson["chapters"][2], "G Z 0.035")

    def mirror_unwelded(lesson):
        im._replace_cmd(lesson["chapters"][4], "MIRROR 0.001", "MIRROR")

    def mirror_missing(lesson):
        im._remove_step(lesson["chapters"][4], "MIRROR 0.001")

    def thin_shell(lesson):
        im._replace_cmd(lesson["chapters"][5], "SOLIDIFY 0.003", "SOLIDIFY 0.001")

    def thick_shell(lesson):
        im._replace_cmd(lesson["chapters"][5], "SOLIDIFY 0.003", "SOLIDIFY 0.008")

    return [
        {"id": "tshirt-wide-collar", "course": "tshirt-d", "mutate": wide_collar,
         "description": "第 3 章领围 S XY 0.36 改为 0.45：领口收得不够宽领"},
        {"id": "tshirt-flat-collar", "course": "tshirt-d", "mutate": flat_collar,
         "description": "删除第 3 章 G Z -0.065：前领不下移，前低后高圆领变平领"},
        {"id": "tshirt-narrow-hem", "course": "tshirt-d", "mutate": narrow_hem,
         "description": "第 3 章下摆 S XY 0.98 改为 0.85：下摆被误收窄"},
        {"id": "tshirt-no-waist", "course": "tshirt-d", "mutate": no_waist,
         "description": "第 3 章腰线 S XY 0.93 改为 1.0：腰部不收，衣身变直筒"},
        {"id": "tshirt-no-shoulder-lift", "course": "tshirt-d", "mutate": no_shoulder_lift,
         "description": "删除第 3 章 G Z 0.035：肩线不抬高，袖筒变短"},
        {"id": "tshirt-cuff-closed", "course": "tshirt-d", "mutate": cuff_closed,
         "description": "删除第 4 章最后的 DEL：袖口端面没删，袖口被封死"},
        {"id": "tshirt-half-sleeve", "course": "tshirt-d", "mutate": half_sleeve,
         "description": "第 4 章肩侧 FACE 只保留一个 near 目标：漏选一块面，袖筒只有半幅"},
        {"id": "tshirt-no-sleeve-taper", "course": "tshirt-d", "mutate": no_sleeve_taper,
         "description": "删除第 4 章 S Z 0.70：袖筒不收窄，成直筒宽管"},
        {"id": "tshirt-mirror-unwelded", "course": "tshirt-d", "mutate": mirror_unwelded,
         "description": "第 5 章 MIRROR 0.001 改为 MIRROR：镜像不合并，中线不焊"},
        {"id": "tshirt-mirror-missing", "course": "tshirt-d", "mutate": mirror_missing,
         "description": "删除第 5 章 MIRROR 0.001：只有右半身，没有镜像"},
        {"id": "tshirt-thin-shell", "course": "tshirt-d", "mutate": thin_shell,
         "description": "第 6 章 SOLIDIFY 0.003 改为 0.001：布料薄到 1 毫米"},
        {"id": "tshirt-thick-shell", "course": "tshirt-d", "mutate": thick_shell,
         "description": "第 6 章 SOLIDIFY 0.003 改为 0.008：布料鼓到 8 毫米"},
    ]


def _tshirt_survey():
    """Candidates for chapters without a judgment card (census, not card-bound)."""
    def short_plane(lesson):
        im._replace_cmd(lesson["chapters"][0], "S X 0.4398", "S X 0.30")

    def fewer_arc_cuts(lesson):
        im._replace_cmd(lesson["chapters"][0], "CUT 5", "CUT 3")

    def fewer_row_cuts(lesson):
        im._replace_cmd(lesson["chapters"][0], "CUT 4", "CUT 2")

    def misaligned_edge(lesson):
        im._replace_cmd(lesson["chapters"][0], "G X 0.4398", "G X 0.30")

    def wrong_depth(lesson):
        im._replace_cmd(lesson["chapters"][1], "S Y 0.571", "S Y 0.75")

    def off_center(lesson):
        im._replace_cmd(lesson["chapters"][1], "G Y -0.16", "G Y -0.08")

    def bend_150(lesson):
        im._replace_cmd(lesson["chapters"][1], "BEND Z 180", "BEND Z 150")

    def no_bend_apply(lesson):
        im._remove_step(lesson["chapters"][1], "MODAPPLY")

    return [
        {"id": "ch1-short-plane", "course": "tshirt-d", "chapter": 1, "mutate": short_plane,
         "description": "第 1 章起始平面宽度 S X 0.4398 改为 0.30（基础比例错误）"},
        {"id": "ch1-fewer-arc-cuts", "course": "tshirt-d", "chapter": 1, "mutate": fewer_arc_cuts,
         "description": "第 1 章沿弧长 CUT 5 改为 CUT 3（控制网格列数不足）"},
        {"id": "ch1-fewer-row-cuts", "course": "tshirt-d", "chapter": 1, "mutate": fewer_row_cuts,
         "description": "第 1 章纵向 CUT 4 改为 CUT 2（控制网格排数不足）"},
        {"id": "ch1-misaligned-edge", "course": "tshirt-d", "chapter": 1, "mutate": misaligned_edge,
         "description": "第 1 章左边缘 G X 0.4398 改为 0.30（没对齐弯曲轴）"},
        {"id": "ch2-wrong-depth", "course": "tshirt-d", "chapter": 2, "mutate": wrong_depth,
         "description": "第 2 章椭圆纵深 S Y 0.571 改为 0.75（纵深过深）"},
        {"id": "ch2-off-center", "course": "tshirt-d", "chapter": 2, "mutate": off_center,
         "description": "第 2 章对中 G Y -0.16 改为 -0.08（衣身前后偏心）"},
        {"id": "ch2-bend-150", "course": "tshirt-d", "chapter": 2, "mutate": bend_150,
         "description": "第 2 章 BEND Z 180 改为 BEND Z 150（弯曲角度不足）"},
        {"id": "ch2-no-bend-apply", "course": "tshirt-d", "chapter": 2, "mutate": no_bend_apply,
         "description": "删除第 2 章 MODAPPLY（弯曲修改器没应用成真实网格）"},
    ]


MUTANTS = {"tshirt-d": _tshirt_mutants()}
SURVEY = {"tshirt-d": _tshirt_survey()}


def mutants_for(course):
    return {m["id"]: m for m in MUTANTS.get(course, [])}


def survey_for(course):
    return {m["id"]: m for m in SURVEY.get(course, [])}


# ---------------------------------------------------------------- reporting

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
        "probe_failed_total": sum(1 for r in records if r.get("probe_failed")),
        "contract_rejected_total": sum(1 for r in records if r.get("contract_rejected")),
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


def summarize_survey(records):
    survivors = [r["id"] for r in records if r["verdict"] == "survived"]
    return {
        "total": len(records),
        "caught": sum(1 for r in records if r["verdict"] == "caught"),
        "export_failed": sum(1 for r in records if r["verdict"] == "export_failed"),
        "survived": survivors,
        "ok": bool(records) and not survivors,
    }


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


def _probe_intro(probe):
    kinds = [k for k in ("components", "seam", "loops", "waist", "thickness") if k in probe]
    return f"after chapter {probe['after_chapter']}: " + ", ".join(kinds)


# ---------------------------------------------------------------- gate run

def run(course, blender, base_dir):
    lesson = json.loads(LESSONS[course].read_text(encoding="utf-8"))
    judgment = library.load_judgment(ROOT / "courses", course)
    if judgment is None:
        raise SystemExit(f"{course}: courses/{course}/judgment.json is missing")
    registry = mutants_for(course)
    probes = judgment["probes"]
    referenced = [pid for pid in probes if any(card.get("probe") == pid for card in judgment["cards"])]

    # Control: the untouched lesson must pass the geometry contract and every referenced probe.
    tmp = Path(base_dir)
    result, accepted, folder = _run_case(blender, course, lesson, tmp / "control")
    probe_results = []
    if result["export_rc"] == 0:
        wire, snaps = _load_export(folder, course)
        for pid in referenced:
            probe = evaluate_probe(wire, snaps, lesson, probes[pid])
            probe["id"] = pid
            probe_results.append(probe)
    control = {"accepted": accepted, "probes": probe_results,
               "elapsed_s": result["export_s"] + result.get("check_s", 0.0),
               "output_tail": result.get("check_output", result["export_output"])[-500:]}
    print(f"control {course}: {'ACCEPTED' if accepted else 'FAILED'}"
          f" | probes {sum(p['ok'] for p in probe_results)}/{len(probe_results)}"
          f" ({control['elapsed_s']:.1f}s)")
    for probe in probe_results:
        print(f"  probe {probe['id']}: {'OK' if probe['ok'] else 'FAIL'} | {probe['message']}")

    records = []
    seen = set()
    for card in judgment["cards"]:
        pid = card.get("probe")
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
                                "probe_message": "", "probe": pid, "elapsed_s": 0.0})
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
            if not export_failed and pid is not None:
                try:
                    wire, snaps = _load_export(folder, course)
                    probe = evaluate_probe(wire, snaps, mutated, probes[pid])
                    probe_failed = not probe["ok"]
                    probe_message = probe["message"]
                except (OSError, ValueError, KeyError, IndexError) as exc:
                    probe_failed, probe_message = True, f"probe error: {exc}"
            caught_by = "export" if export_failed else "contract" if contract_rejected \
                else "probe" if probe_failed else "survived"
            record = {"mutant": mid, "card": card["id"], "description": mutant["description"],
                      "export_failed": export_failed, "contract_rejected": contract_rejected,
                      "probe_failed": probe_failed, "caught_by": caught_by, "reason": reason,
                      "probe_message": probe_message, "probe": pid,
                      "elapsed_s": result["export_s"] + result.get("check_s", 0.0)}
            records.append(record)
            state = "CAUGHT" if caught_by in ("contract", "probe") else caught_by.upper()
            detail = reason or probe_message
            both = " +probe" if (caught_by == "contract" and probe_failed) else ""
            print(f"mutant {mid}: {state}{both} by {caught_by} | {detail[:200]}")

    summary = summarize(lesson, judgment, control, records, registry.keys())
    report = {"schema": 2, "course": course, "judgment": f"courses/{course}/judgment.json",
              "cards": [{"id": c["id"], "chapter": c["chapter"], "chapter_title": c["chapter_title"],
                         "probe": c.get("probe")} for c in judgment["cards"]],
              "probes": {pid: _probe_intro(probes[pid]) for pid in probes},
              "control": control, "mutants": records, "summary": summary, "ok": summary["ok"]}
    print("summary", json.dumps({k: summary[k] for k in (
        "chapter_coverage", "cards", "declared_mutants", "caught", "caught_by_contract",
        "caught_by_probe", "probe_failed_total", "detection_rate", "survived",
        "export_failed", "ok")}, ensure_ascii=False))
    return report


# ---------------------------------------------------------------- survey run

def run_survey(course, blender, base_dir):
    lesson = json.loads(LESSONS[course].read_text(encoding="utf-8"))
    candidates = SURVEY.get(course, [])
    if not candidates:
        raise SystemExit(f"{course}: no survey candidates registered")
    tmp = Path(base_dir)
    records = []
    for candidate in candidates:
        mutated = copy.deepcopy(lesson)
        candidate["mutate"](mutated)
        result, accepted, _folder = _run_case(blender, course, mutated, tmp / candidate["id"])
        output = result.get("check_output", result.get("export_output", ""))
        if result["export_rc"] != 0:
            verdict, reason = "export_failed", contract_reason(output)
        elif result.get("check_rc", 0) != 0:
            verdict, reason = "caught", contract_reason(output)
        elif accepted:
            verdict, reason = "survived", ""
        else:
            verdict, reason = "caught", contract_reason(output)
        record = {"id": candidate["id"], "chapter": candidate["chapter"],
                  "description": candidate["description"], "verdict": verdict, "reason": reason,
                  "elapsed_s": result["export_s"] + result.get("check_s", 0.0)}
        records.append(record)
        print(f"survey {candidate['id']} [ch{candidate['chapter']}]: {verdict.upper()} | {reason[:180]}")
    summary = summarize_survey(records)
    report = {"schema": 1, "course": course, "candidates": records, "summary": summary,
              "ok": summary["ok"]}
    print("survey summary", json.dumps(summary, ensure_ascii=False))
    return report


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--course", choices=sorted(MUTANTS), default="tshirt-d")
    ap.add_argument("--blender", default=find_blender() or "",
                    help=f"Blender executable (defaults to {BLENDER_ENV} or standard lookup)")
    ap.add_argument("--survey", action="store_true",
                    help="run the candidate census (chapters without a judgment card) instead of the card gate")
    ap.add_argument("--json", default="", help="write the full report JSON here")
    args = ap.parse_args()
    if not args.blender:
        ap.error(f"Blender not found: pass --blender or set {BLENDER_ENV}")
    started = time.time()
    with tempfile.TemporaryDirectory(prefix="judgment-gate-") as tmp:
        report = run_survey(args.course, args.blender, tmp) if args.survey \
            else run(args.course, args.blender, tmp)
    report["elapsed_s"] = round(time.time() - started, 1)
    if args.json:
        out = Path(args.json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("wrote", out)
    raise SystemExit(0 if report["ok"] else 1)


if __name__ == "__main__":
    main()