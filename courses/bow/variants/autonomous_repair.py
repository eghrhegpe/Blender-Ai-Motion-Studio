#!/usr/bin/env python3
"""Autonomous repair loop over real Blender exports and geometry contracts.

Research experiment owned by the bow course.  It lives beside the bow planner
it drives so generic production scripts never import course-local Python.

Loop shape (no fault labels, no gold lesson visible to the agent):

    target -> initial plan -> Blender export -> check + full contract ledger
           -> diagnostic report -> evidence-guided strategy -> modify plan
           -> Blender rerun -> full regression gate -> accept or continue
           -> bounded stop (max rounds) when no strategy makes progress

The offline agent here is deterministic: it reads the structured diagnostic
(failed chapter/object/field, observed vs expected, earlier-chapter pass state,
local-vs-global failure pattern) and selects a *planning strategy* for the
implicated block (rigid placement, support-ring/thickness block, or ribbon
block).  It never sees the injected fault name or the frozen gold lesson.  The
`RepairAgent` interface is deliberately small so an LLM controller can later
replace `BowRepairAgent` without changing the loop or the guardrails.

What is measured by the experiment harness:
  repair success, regression-free acceptance, unrelated step edits, new defects
  introduced per repair, average repair rounds, correct bounded stop on
  unsatisfiable targets.
"""
import copy
import difflib
import importlib.util
import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
VARIANTS = Path(__file__).resolve().parent
if str(ROOT / "engine") not in sys.path:
    sys.path.insert(0, str(ROOT / "engine"))
from contract_ledger import evaluate_contracts, summarize_ledger  # noqa: E402


def load_planner():
    spec = importlib.util.spec_from_file_location("bow_plan_composite_repair", VARIANTS / "plan_composite.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PLANNER = load_planner()


def canonical_step(step):
    return json.dumps(step, ensure_ascii=False, sort_keys=True)


def changed_step_count(before, after):
    """Number of inserted/deleted/replaced steps across matching chapters."""
    total = 0
    chapters_a = before.get("chapters", [])
    chapters_b = after.get("chapters", [])
    for ca, cb in zip(chapters_a, chapters_b):
        seq_a = [canonical_step(s) for s in ca.get("steps", [])]
        seq_b = [canonical_step(s) for s in cb.get("steps", [])]
        matcher = difflib.SequenceMatcher(a=seq_a, b=seq_b, autojunk=False)
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag == "equal":
                continue
            total += max(i2 - i1, j2 - j1) if tag == "replace" else (i2 - i1) + (j2 - j1)
    for ca, cb in zip(chapters_a[len(chapters_b):], []):
        total += len(ca.get("steps", []))
    for ca, cb in zip(chapters_b[len(chapters_a):], []):
        total += len(cb.get("steps", []))
    return total


def parse_check_error(output):
    """Turn the first ValueError line from engine/check.py into structured fields."""
    line = ""
    for raw in (output or "").splitlines():
        if raw.startswith("ValueError:"):
            line = raw.strip()
            break
    if not line:
        lines = [x.strip() for x in (output or "").splitlines() if x.strip()]
        line = lines[-1][:300] if lines else ""
    message = line[len("ValueError:"):].strip() if line.startswith("ValueError:") else line
    result = {"line": line, "message": message, "kind": "unknown"}
    if not message:
        return result
    m = re.match(r"Chapter (\d+) expect: missing object (.+)", message)
    if m:
        result.update(kind="chapter", chapter=int(m.group(1)), object=m.group(2), field="missing_object")
        return result
    m = re.match(r"Chapter (\d+) (.+?) not symmetric about ([XYZ])=.*", message)
    if m:
        result.update(kind="chapter", chapter=int(m.group(1)), object=m.group(2), field="symmetric", axis=m.group(3))
        return result
    m = re.match(r"Chapter (\d+) (.+?) ray (.+?) hits .*", message)
    if m:
        result.update(kind="chapter", chapter=int(m.group(1)), object=m.group(2), field="rays", ray_name=m.group(3))
        return result
    m = re.match(r"Chapter (\d+) (.+?) (size|center|waist ratio|notch depth|modifiers) .*", message)
    if m:
        field = {"waist ratio": "waist", "notch depth": "notch"}.get(m.group(3), m.group(3))
        result.update(kind="chapter", chapter=int(m.group(1)), object=m.group(2), field=field)
        return result
    m = re.match(r"Step (\d+) (CUT|LOOP|VERT|EDGE|RING|FACE) (expected .*)", message)
    if m:
        result.update(kind="step", step=int(m.group(1)), op=m.group(2), field="selection", detail=m.group(3))
        return result
    m = re.match(r"Step (\d+) .*", message)
    if m:
        result.update(kind="step", step=int(m.group(1)), field="step")
        return result
    return result


def contract_key(record):
    suffix = record.get("ray_name") or record.get("axis") or ""
    return f"ch{record['chapter']}/{record['object']}/{record['field']}/{suffix}"


def evaluate_lesson(lesson, case_dir, stem, blender):
    """Real Blender export + engine/check.py + complete contract ledger."""
    case_dir = Path(case_dir)
    case_dir.mkdir(parents=True, exist_ok=True)
    path = case_dir / f"{stem}.json"
    path.write_text(json.dumps(lesson, ensure_ascii=False), encoding="utf-8")
    out_dir = case_dir / "output" / stem
    started = time.perf_counter()
    exp = subprocess.run(
        [str(blender), "-b", "--factory-startup", "-t", "2", "--python-exit-code", "1",
         "--python", str(ROOT / "engine/export.py"), "--", str(path)],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    export_ok = exp.returncode == 0 and (out_dir / "mesh.json").exists()
    check_ok = False
    check_rc = None
    check_output = ""
    error = None
    ledger = []
    summary = {"total": 0, "passed": 0, "failed": 0, "ok": False, "failed_contracts": []}
    if export_ok:
        chk = subprocess.run([sys.executable, str(ROOT / "engine/check.py"), str(path)],
                             cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                             errors="replace", timeout=300)
        check_rc = chk.returncode
        check_output = (chk.stdout or "") + (chk.stderr or "")
        check_ok = chk.returncode == 0 and "geometry OK" in (chk.stdout or "")
        if not check_ok:
            error = parse_check_error(check_output)
        ledger = evaluate_contracts(lesson, out_dir)
        summary = summarize_ledger(ledger)
    else:
        error = {"kind": "export", "message": (exp.stdout + exp.stderr)[-500:], "line": "export failed"}
    return {
        "lesson_path": str(path),
        "output_dir": str(out_dir),
        "export_ok": export_ok,
        "check_ok": check_ok,
        "check_rc": check_rc,
        "check_output": check_output[-800:],
        "error": error,
        "ledger": ledger,
        "summary": summary,
        "elapsed_s": round(time.perf_counter() - started, 2),
    }


def _placement_start(lesson):
    """Index in chapter 5 where the rigid placement suffix begins."""
    steps = lesson["chapters"][4]["steps"]
    for i, step in enumerate(steps):
        if step.get("cmd", "").startswith(("PIVOT ", "PICK ")):
            return i
    return len(steps)


def _step_chapter(lesson, step_number):
    seen = 0
    for idx, chapter in enumerate(lesson["chapters"]):
        seen += len(chapter.get("steps", []))
        if step_number <= seen:
            return idx + 1
    return None


def build_diagnostic(evaluation, lesson, target):
    """Structured report the agent is allowed to read (no fault labels, no gold)."""
    ledger = evaluation.get("ledger", [])
    summary = evaluation.get("summary", {})
    failed = summary.get("failed_contracts", [])
    error = evaluation.get("error")
    if error and error.get("kind") == "step" and error.get("step"):
        error = dict(error)
        error["chapter"] = _step_chapter(lesson, error["step"])

    # Geometric evidence patterns computed from the ledger observations.
    size_failures = []
    y_only = False
    for rec in ledger:
        if rec["field"] == "size" and not rec["ok"]:
            size_failures.append({"chapter": rec["chapter"], "object": rec["object"],
                                  "observed": rec["observed"], "expected": rec["expected"]})
            if len(rec["observed"]) == 3 and len(rec["expected"]) == 3:
                dx = abs(rec["observed"][0] - rec["expected"][0])
                dy = abs(rec["observed"][1] - rec["expected"][1])
                dz = abs(rec["observed"][2] - rec["expected"][2])
                if dx <= 0.01 and dz <= 0.01 and dy > 0.01:
                    y_only = True
    failed_chapters = sorted({r["chapter"] for r in failed})
    earlier_pass = True
    if failed_chapters:
        first = failed_chapters[0]
        earlier_pass = all(r["ok"] for r in ledger if r["chapter"] < first)
    placement_steps = lesson["chapters"][4]["steps"][_placement_start(lesson):]
    cursor_pivot_before_rotation = False
    for step in placement_steps:
        if step.get("cmd") == "PIVOT CURSOR":
            cursor_pivot_before_rotation = True
            break
        if step.get("cmd", "").startswith("R "):
            break
    return {
        "check_ok": evaluation.get("check_ok", False),
        "export_ok": evaluation.get("export_ok", False),
        "error": error,
        "contracts_total": summary.get("total", 0),
        "contracts_passed": summary.get("passed", 0),
        "contracts_failed": summary.get("failed", 0),
        "failed_contracts": failed,
        "ledger": [
            {k: r[k] for k in ("chapter", "object", "field", "ok", "observed", "expected") if k in r}
            | ({"ray_name": r["ray_name"]} if "ray_name" in r else {})
            for r in ledger
        ],
        "evidence": {
            "failed_chapters": failed_chapters,
            "earlier_chapters_pass": earlier_pass,
            "y_only_thickness_deviation": y_only,
            "size_failures": size_failures,
            "pivot_cursor_present_before_rotation": cursor_pivot_before_rotation,
            "ledger_complete": len(ledger) == summary.get("total", 0) and len(ledger) > 0,
        },
    }


def _passed_keys(evaluation):
    return {contract_key(r) for r in evaluation.get("ledger", []) if r.get("ok")}


def accepted(evaluation, diagnostic=None):
    return (evaluation.get("export_ok") and evaluation.get("check_ok")
            and diagnostic is not None and diagnostic.get("contracts_total", 0) > 0
            and diagnostic.get("contracts_failed", 1) == 0)


class BowRepairAgent:
    """Evidence-driven offline strategy selector for the composite bow target.

    It receives only: the frozen target, the current lesson, and the structured
    diagnostic report.  It never sees the fault name, the injected diff, or the
    committed gold lesson.  Strategy names map to structural plan edits, not to
    fault identifiers.
    """

    def __init__(self, target):
        self.target = copy.deepcopy(target)

    def _wanted_scale(self):
        scales = []
        for side in ("left", "right"):
            for ring in self.target["wing"][side].get("static_rings", []):
                value = ring.get("thickness_scale")
                if value is not None and abs(float(value) - 1.0) > 1e-9:
                    scales.append(float(value))
        return scales[0] if scales else None

    def _current_scales(self, lesson):
        return [float(step["cmd"].split()[2]) for step in lesson["chapters"][1]["steps"]
                if step.get("cmd", "").startswith("S Y ")]

    def _strategy_candidates(self, diagnostic, lesson):
        failed = diagnostic["failed_contracts"]
        error = diagnostic.get("error") or {}
        evidence = diagnostic.get("evidence", {})
        candidates = []
        ribbon_names = {entry["name"] for entry in self.target["ribbons"]}

        # 1) Ring / local thickness: failures in ring or fold chapters, or a
        #    Y-only bbox deviation, or a local ray failure while global checks pass.
        ring_related = any(
            r["chapter"] in (2, 3) and r["object"] == "蝴蝶结"
            and r["field"] in ("size", "waist", "symmetric")
            for r in failed
        )
        local_ray_only = (
            bool(failed)
            and all(r["object"] == "蝴蝶结" and r["field"] == "rays" for r in failed)
            and evidence.get("earlier_chapters_pass", False)
        )
        step_ring_hint = (
            error.get("kind") == "step"
            and error.get("op") in ("CUT", "LOOP", "VERT", "EDGE")
            and error.get("chapter") in (2, 3)
        )
        if ring_related or step_ring_hint or local_ray_only:
            wanted = self._wanted_scale()
            scales = self._current_scales(lesson)
            if evidence.get("y_only_thickness_deviation") and wanted is not None and scales \
                    and any(abs(s - wanted) > 1e-9 for s in scales):
                candidates.append("retune_local_thickness")
            candidates.append("rebuild_ring_plan")

        # 2) Rigid placement: final-frame size/center failures on the bow or band.
        placement_failed = any(
            r["chapter"] == 5 and r["object"] in {"蝴蝶结", "束带"}
            and r["field"] in ("size", "center")
            for r in failed
        )
        if placement_failed:
            if not evidence.get("pivot_cursor_present_before_rotation", True):
                candidates.append("restore_cursor_pivot")
            candidates.append("recompute_placement")

        # 3) Ribbon-local failures (notch / ribbon geometry while placement holds).
        ribbon_failed = any(r["object"] in ribbon_names and r["field"] in ("size", "center", "notch")
                            for r in failed)
        notch_failed = any(r["object"] in ribbon_names and r["field"] == "notch" for r in failed)
        if ribbon_failed and (notch_failed or not placement_failed):
            candidates.append("rebuild_ribbon_plan")

        # 4) Fallbacks derived from the failing chapter only.
        if not candidates:
            chapters = set(evidence.get("failed_chapters", []))
            if 5 in chapters:
                candidates.extend(["recompute_placement", "rebuild_ribbon_plan", "rebuild_ring_plan"])
            if 2 in chapters or 3 in chapters:
                candidates.append("rebuild_ring_plan")
            if 1 in chapters:
                candidates.append("recompute_placement")
        if error.get("kind") == "step" and not candidates:
            candidates.append("rebuild_ring_plan")
        return candidates

    def propose(self, diagnostic, lesson, tried):
        for name in self._strategy_candidates(diagnostic, lesson):
            if name not in tried:
                return name
        return None

    def apply(self, strategy, lesson, target):
        out = copy.deepcopy(lesson)
        if strategy == "recompute_placement":
            pivot = [float(x) for x in target["placement"]["rotate"].get("pivot", [0, 0, 0])]
            out["cursor"] = pivot
            steps = out["chapters"][4]["steps"]
            start = _placement_start(out)
            names = []
            for step in steps[start:]:
                if step.get("cmd", "").startswith("PICK "):
                    names.append(step["cmd"].split(" ", 1)[1])
            if not names:
                names = None
            out["chapters"][4]["steps"] = steps[:start] + PLANNER.placement_chapter(target, names)
            return out
        if strategy == "restore_cursor_pivot":
            steps = out["chapters"][4]["steps"]
            start = _placement_start(out)
            for i in range(start, len(steps)):
                cmd = steps[i].get("cmd", "")
                if cmd.startswith("PIVOT "):
                    steps[i] = {"cmd": "PIVOT CURSOR", "title": "变换轴心切到非原点 3D 游标"}
                    break
                if cmd.startswith("R "):
                    break
            return out
        if strategy == "retune_local_thickness":
            wanted = self._wanted_scale()
            if wanted is None:
                return out
            for step in out["chapters"][1]["steps"]:
                if step.get("cmd", "").startswith("S Y "):
                    step["cmd"] = f"S Y {PLANNER.f(wanted)}"
                    break
            return out
        if strategy == "rebuild_ring_plan":
            ch1, _columns, _waist_top = PLANNER.ring_chapter(target)
            out["chapters"][1]["steps"] = ch1
            return out
        if strategy == "rebuild_ribbon_plan":
            steps = out["chapters"][4]["steps"]
            start = _placement_start(out)
            out["chapters"][4]["steps"] = PLANNER.ribbon_chapter(target) + steps[start:]
            return out
        raise ValueError(f"unknown repair strategy: {strategy}")


def _diagnostic_brief(diagnostic):
    return {
        "check_ok": diagnostic.get("check_ok"),
        "contracts_total": diagnostic.get("contracts_total"),
        "contracts_passed": diagnostic.get("contracts_passed"),
        "contracts_failed": diagnostic.get("contracts_failed"),
        "error": diagnostic.get("error"),
        "failed_contracts": diagnostic.get("failed_contracts"),
        "evidence": diagnostic.get("evidence"),
    }


def repair_lesson(lesson, target, agent, max_rounds=3, evaluate=None, work_root=None,
                  stem_prefix="repair"):
    """Run the bounded repair loop; returns a self-contained trace."""
    evaluate = evaluate or evaluate_lesson
    work_root = Path(work_root) if work_root else Path("/tmp/motion-repair")
    tried = []
    attempts = []
    strategies = []
    current = copy.deepcopy(lesson)
    initial_eval = evaluate(current, work_root / "round00", f"{stem_prefix}-round00")
    initial_diag = build_diagnostic(initial_eval, current, target)
    previous_passes = _passed_keys(initial_eval)
    history_diag = initial_diag
    if accepted(initial_eval, initial_diag):
        return {
            "status": "clean", "accepted": True, "rounds": 0, "strategies": [],
            "attempts": [], "initial": _diagnostic_brief(initial_diag),
            "final": _diagnostic_brief(initial_diag), "lesson": current,
            "reason": "plan already accepted",
        }
    reason = "max_rounds_reached"
    for round_no in range(1, max_rounds + 1):
        strategy = agent.propose(history_diag, current, tried)
        if strategy is None:
            reason = "no_remaining_strategy"
            break
        tried.append(strategy)
        strategies.append(strategy)
        candidate = agent.apply(strategy, current, target)
        if candidate == current:
            attempts.append({"round": round_no, "strategy": strategy, "changed_steps": 0,
                             "no_change": True, "accepted": False})
            continue
        changed_steps = changed_step_count(current, candidate)
        ev = evaluate(candidate, work_root / f"round{round_no:02d}",
                      f"{stem_prefix}-round{round_no:02d}")
        diag = build_diagnostic(ev, candidate, target)
        passes_after = _passed_keys(ev)
        new_defects = len(previous_passes - passes_after)
        attempt = {
            "round": round_no,
            "strategy": strategy,
            "changed_steps": changed_steps,
            "accepted": accepted(ev, diag),
            "contracts_passed": diag["contracts_passed"],
            "contracts_failed": diag["contracts_failed"],
            "new_defects": new_defects,
            "error": diag.get("error"),
            "failed_contracts": diag.get("failed_contracts"),
            "diagnostic": diag,
            "lesson": candidate,
            "evaluation": ev,
        }
        attempts.append(attempt)
        if attempt["accepted"]:
            return {
                "status": "repaired", "accepted": True, "rounds": round_no,
                "strategies": strategies, "attempts": [_strip_attempt(a) for a in attempts],
                "initial": _diagnostic_brief(initial_diag),
                "final": _diagnostic_brief(diag), "lesson": candidate,
                "reason": "all contracts and checker accepted",
            }
        previous_passes = passes_after
        current = candidate
        history_diag = diag
    else:
        reason = "max_rounds_reached"
    return {
        "status": "unresolved", "accepted": False, "rounds": len(attempts),
        "strategies": strategies, "attempts": [_strip_attempt(a) for a in attempts],
        "initial": _diagnostic_brief(initial_diag),
        "final": _diagnostic_brief(history_diag), "lesson": current,
        "reason": reason,
    }


def _strip_attempt(attempt):
    return {k: v for k, v in attempt.items() if k not in ("diagnostic", "lesson", "evaluation")}


def plan_and_repair(target, contracts, agent=None, max_rounds=3, blender=None,
                    work_root=None, stem_prefix="repair"):
    """Planner stage + repair loop; planner rejection is an immediate bounded stop."""
    try:
        lesson = PLANNER.plan(target, contracts)
    except ValueError as exc:
        return {
            "status": "unsolvable", "accepted": False, "rounds": 0,
            "strategies": [], "attempts": [], "initial": None, "final": None,
            "reason": f"planner rejected target: {exc}", "lesson": None,
        }
    if blender is None:
        from toolchain import blender_command
        blender = blender_command()

    def evaluate(les, case_dir, stem):
        return evaluate_lesson(les, case_dir, stem, blender)

    return repair_lesson(lesson, target, agent or BowRepairAgent(target),
                         max_rounds=max_rounds, evaluate=evaluate,
                         work_root=work_root, stem_prefix=stem_prefix)


def metrics(repair_records, unsat_records):
    """Six acceptance metrics requested by the upgrade brief."""
    total = len(repair_records)
    repaired = [r for r in repair_records if r["accepted"]]
    regression_ok = [
        r for r in repaired
        if r.get("total_contracts", 0) > 0 and r.get("final_failed", 1) == 0
    ]
    total_changed = sum(r.get("changed_steps", 0) for r in repaired)
    unrelated = sum(r.get("unrelated_step_edits", 0) for r in repaired)
    new_defects = sum(r.get("new_defects", 0) for r in repaired)
    rounds = sum(r["rounds"] for r in repaired)
    unsat_ok = [
        r for r in unsat_records
        if r["accepted"] is False and r["status"] in ("unsolvable", "unresolved")
        and r["rounds"] <= 3
    ]
    return {
        "repair_success_rate": round(len(repaired) / total, 4) if total else 0.0,
        "regression_pass_rate": round(len(regression_ok) / len(repaired), 4) if repaired else 0.0,
        "unrelated_step_modification_rate": round(unrelated / total_changed, 4) if total_changed else 0.0,
        "new_defects_per_repair": round(new_defects / len(repaired), 4) if repaired else 0.0,
        "average_repair_rounds": round(rounds / len(repaired), 4) if repaired else 0.0,
        "unsolvable_correct_stop_rate": round(len(unsat_ok) / len(unsat_records), 4) if unsat_records else 0.0,
        "repairs_attempted": total,
        "repairs_successful": len(repaired),
        "unsolvable_attempted": len(unsat_records),
        "unsolvable_stopped": len(unsat_ok),
    }