#!/usr/bin/env python3
"""Expert-layer gate: run every negative fixture declared by a judgment card.

The method-selection block answers *which method*; ``courses/<id>/judgment.json``
answers *what to check before acting, which signal proves it worked, and how to
diagnose the failure*. Each failure row names one negative mutant. This script
builds those mutants from the real lesson source, exports them with the normal
Blender pipeline and requires each one to be caught by:

  * the lesson's own geometry contract (``engine/check.py``), and/or
  * a declared probe (``scripts/loop_probe.py``: boundary-loop signatures,
    connected components, seam density, waist ratio, shell thickness).

Three verdicts are kept strictly apart, because a quality gate must not turn
"the experiment could not finish" into a pass:

  caught        the contract or a probe rejected a finished experiment
  survived      a finished experiment slipped past both layers (blind spot)
  inconclusive  the experiment itself failed to build / export / check

Only ``caught`` counts as detection. ``detection_rate`` divides by finished
experiments (caught + survived); ``ok`` requires zero survived AND zero
inconclusive.

Beyond single mutations this script also runs *combined* fixtures (two faults at
once, checking that they cannot mask each other) and a ``--survey`` census of
candidates that are not claimed by any card. The census is ``ok`` only when
every candidate finished and was caught; a candidate that cannot be built is
reported as inconclusive, never as a detection.

Usage:
  python3 scripts/judgment_gate.py --course tshirt-d \
      --json courses/tshirt-d/evidence/judgment_gate.json
  python3 scripts/judgment_gate.py --course goblet \
      --json courses/goblet/evidence/judgment_gate.json
  python3 scripts/judgment_gate.py --course tshirt-d --survey \
      --json courses/tshirt-d/evidence/negative_survey.json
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

COURSES = ("tshirt-d", "goblet")
LESSONS = {cid: ROOT / "courses" / cid / f"{cid}.json" for cid in COURSES}


# ---------------------------------------------------------------- mutations

def _insert_after(chapter, after_cmd, new_step):
    steps = chapter["steps"]
    hit = [i for i, s in enumerate(steps) if s.get("cmd") == after_cmd]
    if len(hit) != 1:
        raise ValueError(f"expected one step {after_cmd!r}, found {len(hit)}")
    steps.insert(hit[0] + 1, new_step)


def _half_sleeve(lesson):
    step = lesson["chapters"][3]["steps"][0]
    near = step.get("near")
    if step.get("cmd") != "FACE" or not isinstance(near, list) or len(near) != 2:
        raise ValueError("tshirt-half-sleeve expects a FACE step with two near targets")
    # near is both the face selector and the click point; keeping one target
    # selects one shoulder face instead of the two adjacent faces.
    step["near"] = near[:1]


def _tshirt_mutants():
    def cuff_closed(lesson):
        im._remove_step(lesson["chapters"][3], "DEL")

    def no_sleeve_taper(lesson):
        im._remove_step(lesson["chapters"][3], "S Z 0.70")

    def cuff_twist(lesson):
        _insert_after(lesson["chapters"][3], "S YZ 0.96", {"cmd": "R X 90", "title": "x"})

    def cuff_inverted(lesson):
        _insert_after(lesson["chapters"][3], "S YZ 0.96", {"cmd": "R Y 180", "title": "x"})

    def cuff_tilt(lesson):
        _insert_after(lesson["chapters"][3], "S YZ 0.96", {"cmd": "R Y 8", "title": "x"})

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
        {"id": "tshirt-half-sleeve", "course": "tshirt-d", "mutate": _half_sleeve,
         "description": "第 4 章肩侧 FACE 只保留一个 near 目标：漏选一块面，袖筒只有半幅"},
        {"id": "tshirt-no-sleeve-taper", "course": "tshirt-d", "mutate": no_sleeve_taper,
         "description": "删除第 4 章 S Z 0.70：袖筒不收窄，成直筒宽管"},
        {"id": "tshirt-cuff-twist", "course": "tshirt-d", "mutate": cuff_twist,
         "description": "第 4 章 S YZ 0.96 后插入 R X 90：袖口绕袖筒轴扭转 90°，边数/跨度/旧契约全过，仅面内主轴变化"},
        {"id": "tshirt-cuff-inverted", "course": "tshirt-d", "mutate": cuff_inverted,
         "description": "第 4 章 S YZ 0.96 后插入 R Y 180：袖口端面翻转 180°，有向环法线反号，边数/跨度/旧契约全过"},
        {"id": "tshirt-cuff-tilt", "course": "tshirt-d", "mutate": cuff_tilt,
         "description": "第 4 章 S YZ 0.96 后插入 R Y 8：袖口平面倾斜 8°，有向环法线 Z 分量由 -0.095 变 +0.045，旧契约与跨度仍过"},
        {"id": "tshirt-mirror-unwelded", "course": "tshirt-d", "mutate": mirror_unwelded,
         "description": "第 5 章 MIRROR 0.001 改为 MIRROR：镜像不合并，中线不焊"},
        {"id": "tshirt-mirror-missing", "course": "tshirt-d", "mutate": mirror_missing,
         "description": "删除第 5 章 MIRROR 0.001：只有右半身，没有镜像"},
        {"id": "tshirt-thin-shell", "course": "tshirt-d", "mutate": thin_shell,
         "description": "第 6 章 SOLIDIFY 0.003 改为 0.001：布料薄到 1 毫米"},
        {"id": "tshirt-thick-shell", "course": "tshirt-d", "mutate": thick_shell,
         "description": "第 6 章 SOLIDIFY 0.003 改为 0.008：布料鼓到 8 毫米"},
    ]


def _goblet_mutants():
    def neck_not_pinched(lesson):
        im._replace_cmd(lesson["chapters"][2], "S XY 0.898", "S XY 0.98")

    def mouth_not_flared(lesson):
        im._replace_cmd(lesson["chapters"][2], "S XY 1.036", "S XY 1.0")

    return [
        {"id": "goblet-neck-not-pinched", "course": "goblet", "mutate": neck_not_pinched,
         "description": "第 3 章收颈 S XY 0.898 改为 0.98：杯颈没有收紧，杯口被抬宽"},
        {"id": "goblet-mouth-not-flared", "course": "goblet", "mutate": mouth_not_flared,
         "description": "第 3 章杯口外翻 S XY 1.036 改为 1.0：杯口没有外翻"},
    ]


def _tshirt_combined():
    """Two faults at once: neither may mask the other (diagnosis must still fire)."""
    def half_sleeve_no_taper(lesson):
        _half_sleeve(lesson)
        im._remove_step(lesson["chapters"][3], "S Z 0.70")

    def wide_flat_collar(lesson):
        im._replace_cmd(lesson["chapters"][2], "S XY 0.36", "S XY 0.45")
        im._remove_step(lesson["chapters"][2], "G Z -0.065")

    def unwelded_no_waist(lesson):
        im._replace_cmd(lesson["chapters"][4], "MIRROR 0.001", "MIRROR")
        im._replace_cmd(lesson["chapters"][2], "S XY 0.93", "S XY 1.0")

    def closed_cuff_no_lift(lesson):
        im._remove_step(lesson["chapters"][3], "DEL")
        im._remove_step(lesson["chapters"][2], "G Z 0.035")

    return [
        {"id": "combo-half-sleeve-no-taper", "mutate": half_sleeve_no_taper,
         "description": "半幅袖 + 袖筒不收窄：尺寸均不变，两错并存",
         "probes": ["openings-after-weld"]},
        {"id": "combo-wide-flat-collar", "mutate": wide_flat_collar,
         "description": "宽领 + 平领：两个领口错误叠加",
         "probes": ["openings-after-weld"]},
        {"id": "combo-unwelded-no-waist", "mutate": unwelded_no_waist,
         "description": "镜像不焊 + 不收腰：焊缝与轮廓两处错误叠加",
         "probes": ["openings-after-weld"]},
        {"id": "combo-closed-cuff-no-lift", "mutate": closed_cuff_no_lift,
         "description": "袖口封闭 + 肩线不抬：开口缺失与袖筒变短叠加",
         "probes": ["openings-after-weld"]},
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


MUTANTS = {"tshirt-d": _tshirt_mutants(), "goblet": _goblet_mutants()}
COMBINED = {"tshirt-d": _tshirt_combined(), "goblet": []}
SURVEY = {"tshirt-d": _tshirt_survey(), "goblet": []}


def mutants_for(course):
    return {m["id"]: m for m in MUTANTS.get(course, [])}


def combined_for(course):
    return {m["id"]: m for m in COMBINED.get(course, [])}


def survey_for(course):
    return {m["id"]: m for m in SURVEY.get(course, [])}


# ---------------------------------------------------------------- reporting

def summarize(lesson, judgment, control, records, registered_ids, combined=(), combined_registered=()):
    """Aggregate coverage and fixture verdicts. Only ``caught`` counts as detection.

    ``ok`` requires: control accepted with every referenced probe passing; zero
    survived AND zero inconclusive among card fixtures and combined fixtures;
    card failures and registry, combined fixtures and registry both aligned.
    """
    coverage = library.judgment_coverage(lesson, judgment)
    caught = [r for r in records if r["verdict"] == "caught"]
    valid = [r for r in records if r["verdict"] in ("caught", "survived")]
    survived = [r["mutant"] for r in records if r["verdict"] == "survived"]
    inconclusive = [r["mutant"] for r in records if r["verdict"] == "inconclusive"]
    declared = {r["mutant"] for r in records}
    combined_caught = [r for r in combined if r["verdict"] == "caught"]
    combined_survived = [r["id"] for r in combined if r["verdict"] == "survived"]
    combined_inconclusive = [r["id"] for r in combined if r["verdict"] == "inconclusive"]
    combined_ids = {r["id"] for r in combined}
    summary = {
        "chapters": coverage["chapters"],
        "cards": coverage["cards"],
        "covered_chapters": coverage["covered"],
        "chapter_coverage": coverage["coverage"],
        "declared_mutants": len(records),
        "valid_mutants": len(valid),
        "verdicts": {"caught": len(caught), "survived": len(survived), "inconclusive": len(inconclusive)},
        "caught": len(caught),
        "caught_by_contract": sum(1 for r in records if r.get("caught_by") == "contract"),
        "caught_by_probe": sum(1 for r in records if r.get("caught_by") == "probe"),
        "probe_failed_total": sum(1 for r in records if r.get("probe_failed")),
        "contract_rejected_total": sum(1 for r in records if r.get("contract_rejected")),
        "survived": survived,
        "inconclusive": inconclusive,
        "detection_rate": round(len(caught) / len(valid), 4) if valid else 0.0,
        "undeclared_mutants": sorted(set(registered_ids) - declared),
        "missing_mutants": sorted(declared - set(registered_ids)),
        "combined_total": len(combined),
        "combined_caught": len(combined_caught),
        "combined_survived": combined_survived,
        "combined_inconclusive": combined_inconclusive,
        "combined_undeclared": sorted(set(combined_registered) - combined_ids),
        "combined_missing": sorted(combined_ids - set(combined_registered)),
    }
    summary["ok"] = bool(
        control.get("accepted") and all(p.get("ok") for p in control.get("probes", []))
        and not survived and not inconclusive
        and not summary["undeclared_mutants"] and not summary["missing_mutants"]
        and not combined_survived and not combined_inconclusive
        and not summary["combined_undeclared"] and not summary["combined_missing"]
    )
    return summary


def summarize_survey(records):
    """``ok`` = every candidate finished AND was caught. Inconclusive is not detection."""
    caught = [r["id"] for r in records if r["verdict"] == "caught"]
    survived = [r["id"] for r in records if r["verdict"] == "survived"]
    inconclusive = [r["id"] for r in records if r["verdict"] == "inconclusive"]
    valid = len(caught) + len(survived)
    return {
        "total": len(records),
        "valid": valid,
        "caught": len(caught),
        "survived_count": len(survived),
        "inconclusive_count": len(inconclusive),
        "survived": survived,
        "inconclusive": inconclusive,
        "detection_rate": round(len(caught) / valid, 4) if valid else 0.0,
        "ok": bool(records) and not survived and not inconclusive,
    }


def contract_reason(output):
    """First ValueError line from engine/check.py or engine/export.py."""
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


def _evaluate_case(blender, course, lesson, folder, probe_ids, probes, mutate):
    """Build one mutated lesson, run export + contract + probes, return a verdict record."""
    mutated = copy.deepcopy(lesson)
    if mutate is not None:
        mutate(mutated)
    result, accepted, folder = _run_case(blender, course, mutated, folder)
    export_failed = result["export_rc"] != 0
    probe_details = []
    if not export_failed:
        try:
            wire, snaps = _load_export(folder, course)
        except (OSError, ValueError, KeyError, IndexError) as exc:
            probe_details.append({"id": "(export)", "ok": False, "message": f"snapshot unreadable: {exc}"})
        else:
            for pid in probe_ids:
                if pid not in probes:
                    probe_details.append({"id": pid, "ok": False, "message": f"unknown probe {pid!r}"})
                    continue
                out = evaluate_probe(wire, snaps, mutated, probes[pid])
                probe_details.append({"id": pid, "ok": out["ok"], "message": out["message"]})
    probe_failed = any(not d["ok"] for d in probe_details)
    if export_failed:
        verdict, caught_by = "inconclusive", None
        reason = contract_reason(result.get("export_output", "")) or "export failed"
    elif result.get("check_rc", 0) != 0:
        verdict, caught_by = "caught", "contract"
        reason = contract_reason(result.get("check_output", "")) or "contract failed"
    elif not accepted:
        verdict, caught_by = "inconclusive", None
        reason = "check exited 0 without reporting geometry OK"
    elif probe_failed:
        verdict, caught_by = "caught", "probe"
        reason = ""
    else:
        verdict, caught_by = "survived", None
        reason = ""
    failed_message = next((d["message"] for d in probe_details if not d["ok"]), "")
    return {
        "verdict": verdict,
        "caught_by": caught_by,
        "export_failed": export_failed,
        "contract_rejected": bool(not export_failed and result.get("check_rc", 0) != 0),
        "probe_failed": probe_failed,
        "probe_ok": all(d["ok"] for d in probe_details) if probe_details else None,
        "reason": reason,
        "probe_message": failed_message,
        "probes": probe_details,
        "elapsed_s": result["export_s"] + result.get("check_s", 0.0),
    }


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
    combined_registry = combined_for(course)
    probes = judgment["probes"]
    referenced = [pid for pid in probes if any(card.get("probe") == pid for card in judgment["cards"])]

    # Control: the untouched lesson must pass the geometry contract and every referenced probe.
    tmp = Path(base_dir)
    result, accepted, folder = _run_case(blender, course, lesson, tmp / "control")
    probe_results = []
    if result["export_rc"] == 0:
        try:
            wire, snaps = _load_export(folder, course)
        except (OSError, ValueError, KeyError, IndexError) as exc:
            probe_results = [{"id": pid, "ok": False, "message": f"snapshot unreadable: {exc}"}
                             for pid in referenced]
        else:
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

    records, seen = [], set()
    for card in judgment["cards"]:
        pid = card.get("probe")
        probe_ids = [pid] if pid else []
        for failure in card["failures"]:
            mid = failure["mutant"]
            if mid in seen:
                continue
            seen.add(mid)
            mutant = registry.get(mid)
            if mutant is None:
                records.append({
                    "mutant": mid, "card": card["id"], "description": "",
                    "probe": pid, "verdict": "inconclusive", "caught_by": None,
                    "export_failed": False, "contract_rejected": False, "probe_failed": False,
                    "probe_ok": None, "reason": "not registered in scripts/judgment_gate.py MUTANTS",
                    "probe_message": "", "probes": [], "elapsed_s": 0.0})
                print(f"mutant {mid}: INCONCLUSIVE | not registered")
                continue
            evaluated = _evaluate_case(blender, course, lesson, tmp / "mutants" / mid,
                                       probe_ids, probes, mutant["mutate"])
            record = {"mutant": mid, "card": card["id"], "description": mutant["description"],
                      "probe": pid, **evaluated}
            records.append(record)
            state = evaluated["verdict"].upper()
            detail = evaluated["reason"] or evaluated["probe_message"]
            both = " +probe" if evaluated["caught_by"] == "contract" and evaluated["probe_failed"] else ""
            print(f"mutant {mid}: {state}{both} via {evaluated['caught_by']} | {detail[:200]}")

    combined_records = []
    for combo in combined_registry.values():
        probe_ids = list(combo.get("probes", []))
        evaluated = _evaluate_case(blender, course, lesson, tmp / "combined" / combo["id"],
                                   probe_ids, probes, combo["mutate"])
        record = {"id": combo["id"], "description": combo["description"],
                  "probes_expected": probe_ids, **evaluated}
        combined_records.append(record)
        state = evaluated["verdict"].upper()
        detail = evaluated["reason"] or evaluated["probe_message"]
        print(f"combined {combo['id']}: {state} via {evaluated['caught_by']} | {detail[:200]}")

    summary = summarize(lesson, judgment, control, records, registry.keys(),
                        combined_records, combined_registry.keys())
    report = {"schema": 3, "course": course, "judgment": f"courses/{course}/judgment.json",
              "cards": [{"id": c["id"], "chapter": c["chapter"], "chapter_title": c["chapter_title"],
                         "probe": c.get("probe")} for c in judgment["cards"]],
              "probes": {pid: _probe_intro(probes[pid]) for pid in probes},
              "control": control, "mutants": records, "combined": combined_records,
              "summary": summary, "ok": summary["ok"]}
    print("summary", json.dumps({k: summary[k] for k in (
        "chapter_coverage", "cards", "declared_mutants", "verdicts", "caught_by_contract",
        "caught_by_probe", "probe_failed_total", "detection_rate", "survived", "inconclusive",
        "combined_total", "combined_caught", "combined_survived", "combined_inconclusive", "ok")},
        ensure_ascii=False))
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
        if result["export_rc"] != 0:
            verdict = "inconclusive"
            reason = contract_reason(result.get("export_output", "")) or "export failed"
        elif result.get("check_rc", 0) != 0:
            verdict = "caught"
            reason = contract_reason(result.get("check_output", "")) or "contract failed"
        elif accepted:
            verdict = "survived"
            reason = ""
        else:
            verdict = "inconclusive"
            reason = "check exited 0 without reporting geometry OK"
        record = {"id": candidate["id"], "chapter": candidate["chapter"],
                  "description": candidate["description"], "verdict": verdict, "reason": reason,
                  "elapsed_s": result["export_s"] + result.get("check_s", 0.0)}
        records.append(record)
        print(f"survey {candidate['id']} [ch{candidate['chapter']}]: {verdict.upper()} | {reason[:180]}")
    summary = summarize_survey(records)
    report = {"schema": 2, "course": course, "candidates": records, "summary": summary,
              "ok": summary["ok"]}
    print("survey summary", json.dumps(summary, ensure_ascii=False))
    return report


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--course", choices=sorted(COURSES), default="tshirt-d")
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