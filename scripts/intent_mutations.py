#!/usr/bin/env python3
"""Mutation-test the chapter geometry contracts on real Blender exports.

For each formal course (lamp V3, goblet FILL) build semantically wrong geometry
variants, export them with the same engine/export.py as production, and verify
that the course's own engine/check.py geometry contract rejects them.  Controls
run the unmodified course first; a survived mutant is a contract gap.

Usage:
  python3 scripts/intent_mutations.py --json build/topology-report/mutations.json
  python3 scripts/intent_mutations.py --course goblet --mutant goblet-remove-fill
"""
import argparse
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from toolchain import BLENDER_ENV, find_blender  # noqa: E402

COURSES = {
    "lamp": ROOT / "courses/lamp/lamp.json",
    "goblet": ROOT / "courses/goblet/goblet.json",
}

CONTRACT_KEYWORDS = {
    "size": (" size ", "size "),
    "center": (" center ", "center "),
    "modifiers": (" modifiers ",),
    "rays": (" ray ", " hits "),
    "topology": (" topology.", "boundary", "genus", "closed"),
    "symmetry": (" symmetric", "mirror"),
}


def _chapter(lesson, index):
    return lesson["chapters"][index]


def _remove_step(chapter, cmd_prefix):
    steps = chapter["steps"]
    hit = [i for i, s in enumerate(steps) if s.get("cmd", "").startswith(cmd_prefix)]
    if len(hit) != 1:
        raise ValueError(f"expected one step starting {cmd_prefix!r}, found {len(hit)}")
    return steps.pop(hit[0])


def _replace_cmd(chapter, old, new):
    steps = chapter["steps"]
    hit = [i for i, s in enumerate(steps) if s.get("cmd") == old]
    if len(hit) != 1:
        raise ValueError(f"expected one step {old!r}, found {len(hit)}")
    steps[hit[0]]["cmd"] = new


def mutants_for(course):
    """Return ordered mutant definitions: id, description, expected_contract, mutate."""
    out = []
    if course == "lamp":
        def remove_delete_face(lesson):
            _remove_step(_chapter(lesson, 2), "DELETE_FACE")

        def wrong_modifier_order(lesson):
            _remove_step(_chapter(lesson, 2), "MODUP")

        def remove_bevel(lesson):
            _remove_step(_chapter(lesson, 2), "BEVMOD")

        def shift_shade(lesson):
            _replace_cmd(_chapter(lesson, 2), "G Z 1.44", "G Z 1.54")

        def thin_wall(lesson):
            _replace_cmd(_chapter(lesson, 2), "SOLID 0.025 -1", "SOLID 0.002 -1")

        out += [
            ("lamp-close-bottom", "删除 DELETE_FACE，灯罩底部不再开口", "rays", remove_delete_face),
            ("lamp-wrong-modifier-order", "删除 MODUP，修改器顺序变为 SOLIDIFY→SUBSURF", "modifiers", wrong_modifier_order),
            ("lamp-remove-bevelmod", "删除灯罩 BEVEL 修改器", "modifiers", remove_bevel),
            ("lamp-shift-shade", "灯罩整体上移 0.10 m", "center", shift_shade),
            ("lamp-thin-wall", "实体化壁厚 0.025 m 改为 0.002 m", "rays", thin_wall),
        ]
    elif course == "goblet":
        def remove_fill(lesson):
            _remove_step(_chapter(lesson, 3), "FILL")

        def remove_solidify(lesson):
            _remove_step(_chapter(lesson, 4), "SOLID")

        def remove_subsurf(lesson):
            _remove_step(_chapter(lesson, 4), "SUB")

        def move_base_up(lesson):
            _replace_cmd(_chapter(lesson, 0), "G Z 0.02", "G Z 0.12")

        def shrink_rim(lesson):
            _replace_cmd(_chapter(lesson, 2), "S XY 1.036", "S XY 0.80")

        out += [
            ("goblet-remove-fill", "删除 FILL，杯底保持开放", "rays", remove_fill),
            ("goblet-remove-solidify", "删除 SOLID，缺少实体化薄壳", "modifiers", remove_solidify),
            ("goblet-remove-subsurf", "删除 SUB，缺少细分曲面", "modifiers", remove_subsurf),
            ("goblet-move-base-up", "底环从 z=0.02 上移到 z=0.12", "center", move_base_up),
            ("goblet-shrink-rim", "杯口最后一次 S XY 1.036 改为 0.80", "size", shrink_rim),
        ]
    else:
        raise ValueError(f"unknown course {course}")
    return [
        {"id": mid, "course": course, "description": desc,
         "expected_contract": expected, "mutate": fn}
        for mid, desc, expected, fn in out
    ]


def apply_mutant(base_lesson, mutant):
    lesson = copy.deepcopy(base_lesson)
    mutant["mutate"](lesson)
    return lesson


def run_cmd(cmd, timeout=180):
    started = time.time()
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=timeout)
    return r, time.time() - started


def export_and_check(blender, lesson_path, check=True):
    exported, t_export = run_cmd(
        [blender, "-b", "--factory-startup", "-t", "2", "--python-exit-code", "1",
         "--python", str(ROOT / "engine/export.py"), "--", str(lesson_path)])
    out = {"export_rc": exported.returncode, "export_s": t_export,
           "export_output": (exported.stdout + exported.stderr)[-1500:]}
    if exported.returncode != 0:
        return out
    checked, t_check = run_cmd([sys.executable, str(ROOT / "engine/check.py"), str(lesson_path)])
    out.update({"check_rc": checked.returncode, "check_s": t_check,
                "check_output": (checked.stdout + checked.stderr)[-2500:]})
    return out


def contract_matches(expected, text):
    return any(keyword in text for keyword in CONTRACT_KEYWORDS.get(expected, ()))


def actual_contract(text):
    """The first contract layer that rejected the mutant, from the check traceback."""
    for line in reversed(text.splitlines()):
        if line.startswith("ValueError:"):
            padded = " " + line + " "
            for key in ("size", "center", "modifiers", "topology", "symmetry", "ray"):
                if f" {key} " in padded:
                    return "rays" if key == "ray" else key
            return "other"
    return "unknown"


def summarize(records):
    total = len(records)
    rejected = sum(1 for r in records if r["rejected"])
    valid = sum(1 for r in records if not r.get("export_failed"))
    contracts = {}
    actual = {}
    for r in records:
        if r.get("matched_contract"):
            contracts[r["expected_contract"]] = contracts.get(r["expected_contract"], 0) + 1
        if r.get("actual_contract"):
            actual[r["actual_contract"]] = actual.get(r["actual_contract"], 0) + 1
    return {
        "total": total,
        "valid": valid,
        "rejected": rejected,
        "survived": [r["id"] for r in records if not r["rejected"] and not r.get("export_failed")],
        "invalid_export": [r["id"] for r in records if r.get("export_failed")],
        "rejection_rate": (rejected / valid) if valid else 0.0,
        "expected_contract_hits": contracts,
        "actual_contract_hits": actual,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--blender", default=find_blender() or "",
                    help=f"Blender executable (defaults to {BLENDER_ENV} or standard lookup)")
    ap.add_argument("--course", choices=["lamp", "goblet", "all"], default="all")
    ap.add_argument("--mutant", action="append", default=[])
    ap.add_argument("--skip-controls", action="store_true")
    ap.add_argument("--json", default="")
    args = ap.parse_args()
    if not args.blender:
        ap.error(f"Blender not found: pass --blender or set {BLENDER_ENV}")
    courses = ["lamp", "goblet"] if args.course == "all" else [args.course]
    with tempfile.TemporaryDirectory(prefix="intent-mutations-") as tmp:
        tmp = Path(tmp)
        controls = {}
        records = []
        for course in courses:
            base = json.loads(COURSES[course].read_text(encoding="utf-8"))
            if not args.skip_controls:
                folder = tmp / "controls" / course
                folder.mkdir(parents=True)
                path = folder / (course + ".json")
                path.write_text(json.dumps(base, ensure_ascii=False), encoding="utf-8")
                result = export_and_check(args.blender, path)
                accepted = result["export_rc"] == 0 and result["check_rc"] == 0 and "geometry OK" in result["check_output"]
                controls[course] = {"accepted": accepted, "elapsed_s": result["export_s"] + result.get("check_s", 0.0),
                                    "output_tail": result.get("check_output", result["export_output"])[-500:]}
                print(f"control {course}: {'ACCEPTED' if accepted else 'FAILED'}")
            for mutant in mutants_for(course):
                if args.mutant and mutant["id"] not in args.mutant:
                    continue
                lesson = apply_mutant(base, mutant)
                folder = tmp / "mutants" / mutant["id"]
                folder.mkdir(parents=True)
                path = folder / (course + ".json")
                path.write_text(json.dumps(lesson, ensure_ascii=False), encoding="utf-8")
                result = export_and_check(args.blender, path)
                export_failed = result["export_rc"] != 0
                output = result.get("check_output", "")
                rejected = (not export_failed) and result["check_rc"] != 0
                matched = rejected and contract_matches(mutant["expected_contract"], output)
                actual = actual_contract(output) if rejected else ""
                reason = ""
                for line in output.splitlines():
                    if "ValueError:" in line or "ray " in line or "modifiers " in line or " size " in line or " center " in line:
                        reason = line.strip()[:300]
                record = {
                    "id": mutant["id"], "course": course, "description": mutant["description"],
                    "expected_contract": mutant["expected_contract"],
                    "rejected": rejected, "export_failed": export_failed,
                    "matched_contract": matched, "actual_contract": actual, "reason": reason,
                    "elapsed_s": result["export_s"] + result.get("check_s", 0.0),
                }
                records.append(record)
                print(f"mutant {mutant['id']}: {'REJECTED' if rejected else 'SURVIVED'}"
                      f"{'' if matched or not rejected else ' (contract text not matched)'} | {reason[:120]}")
        summary = summarize(records)
        controls_ok = all(c["accepted"] for c in controls.values())
        report = {"schema": 1, "controls": controls, "mutants": records, "summary": summary,
                  "controls_ok": controls_ok}
        print("summary", json.dumps(summary, ensure_ascii=False))
        if args.json:
            out = Path(args.json)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print("wrote", out)
        ok = controls_ok and not summary["invalid_export"] and not summary["survived"]
        raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
