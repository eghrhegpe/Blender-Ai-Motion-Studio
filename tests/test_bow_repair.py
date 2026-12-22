# test-suite: opt-in research order=4
"""End-to-end autonomous repair loop experiment on the composite bow.

The harness injects semantic faults into a valid composite lesson, then hands
only the frozen target, the faulty lesson and a structured diagnostic report to
an evidence-driven repair agent.  Neither the agent nor the loop sees the fault
name or the committed gold lesson.  Every candidate is exported with real
Blender, checked by engine/check.py and re-evaluated against the full contract
ledger; acceptance requires zero failing contracts and no checker errors.

Faults (6):
  * combined_pose      pivot mode + rotation axis + offset all wrong (2 rounds)
  * wrong_axis         only rotation axis wrong
  * missing_ring       one static support ring cut/loop removed
  * insufficient_ridge local thickness scale too small
  * ridge_side         local thickness moved to the wrong wing
  * wrong_notch        right ribbon swallowtail depth wrong

Unsatisfiable targets (2):
  * non-dyadic support ring fraction rejected at planning time
  * target/contract conflict that no allowed strategy can satisfy (bounded stop)

Plus a pure-Python guard test: a stub agent that keeps changing the plan while
every evaluation fails must stop at max_rounds and report unresolved.
"""
import copy
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "courses/bow/variants"))
sys.path.insert(0, str(ROOT / "engine"))
import autonomous_repair as ar  # noqa: E402
from toolchain import blender_command  # noqa: E402
from contract_ledger import evaluate_contracts, summarize_ledger  # noqa: E402

VARIANTS = ROOT / "courses/bow/variants"
GOLD_PATH = VARIANTS / "bow_composite.json"
TARGET_PATH = VARIANTS / "composite_target.json"
CONTRACTS_PATH = VARIANTS / "composite_contracts.json"


def find_step(lesson, chapter, predicate):
    hits = [s for s in lesson["chapters"][chapter]["steps"] if predicate(s)]
    assert len(hits) == 1, (chapter, len(hits), hits[:3])
    return hits[0]


def _placement_start(lesson):
    steps = lesson["chapters"][4]["steps"]
    return next(i for i, s in enumerate(steps)
                if s.get("cmd", "").startswith(("PIVOT ", "PICK ")))


def mutate_combined_pose(lesson):
    steps = lesson["chapters"][4]["steps"]
    start = _placement_start(lesson)
    pivot = steps[start]
    assert pivot["cmd"] == "PIVOT CURSOR", pivot
    pivot["cmd"] = "PIVOT MEDIAN"
    for s in steps[start:]:
        if s["cmd"] == "R Y 22":
            s["cmd"] = "R X 22"
    offset = next(s for s in steps[start:] if s["cmd"] == "G X 0.35")
    offset["cmd"] = "G X 0.15"


def mutate_wrong_axis(lesson):
    for step in lesson["chapters"][4]["steps"]:
        if step["cmd"] == "R Y 22":
            step["cmd"] = "R X 22"


def mutate_missing_ring(lesson):
    steps = lesson["chapters"][1]["steps"]
    lesson["chapters"][1]["steps"] = [
        s for s in steps if s.get("title") not in ("左翼静止支撑环", "选中左翼静止支撑环")]


def mutate_insufficient_ridge(lesson):
    step = find_step(lesson, 1, lambda s: s["cmd"] == "S Y 1.6")
    step["cmd"] = "S Y 1.15"


def mutate_ridge_side(lesson):
    steps = lesson["chapters"][1]["steps"]
    scale = next(s for s in steps if s["cmd"] == "S Y 1.6")
    steps.remove(scale)
    j = next(i for i, s in enumerate(steps) if s.get("title") == "选中右翼静止支撑环")
    steps.insert(j + 1, {"cmd": "S Y 1.6", "title": "右翼错误增厚"})


def mutate_wrong_notch(lesson):
    step = find_step(lesson, 4, lambda s: s["cmd"] == "G Z 0.08")
    step["cmd"] = "G Z 0.16"


FAULTS = (
    ("combined_pose", mutate_combined_pose),
    ("wrong_axis", mutate_wrong_axis),
    ("missing_ring", mutate_missing_ring),
    ("insufficient_ridge", mutate_insufficient_ridge),
    ("ridge_side", mutate_ridge_side),
    ("wrong_notch", mutate_wrong_notch),
)


class StubLoopAgent:
    """Always proposes a new harmless plan edit; used only for the bound guard."""

    def propose(self, diagnostic, lesson, tried):
        for i in range(1, 5):
            name = f"change-{i}"
            if name not in tried:
                return name
        return None

    def apply(self, strategy, lesson, target):
        out = copy.deepcopy(lesson)
        out["title"] = out.get("title", "") + "!" + strategy
        return out


def stub_failing_eval(lesson, case_dir, stem):
    ledger = [{
        "chapter": 5, "object": "蝴蝶结", "field": "size", "ok": False,
        "observed": [0.0, 0.0, 0.0], "expected": [1.0, 1.0, 1.0],
        "message": "synthetic unresolved failure",
    }]
    return {
        "lesson_path": str(Path(case_dir) / f"{stem}.json"),
        "output_dir": str(Path(case_dir) / "output" / stem),
        "export_ok": True, "check_ok": False, "check_rc": 1,
        "check_output": "ValueError: synthetic unresolved failure",
        "error": {"kind": "chapter", "chapter": 5, "object": "蝴蝶结", "field": "size",
                  "message": "synthetic unresolved failure", "line": "ValueError: synthetic unresolved failure"},
        "ledger": ledger, "summary": summarize_ledger(ledger), "elapsed_s": 0.0,
    }


def main():
    started = time.perf_counter()
    blender = blender_command()
    for flag in ("--blender", "--blender-path"):
        if flag in sys.argv:
            blender = sys.argv[sys.argv.index(flag) + 1]
    planner = ar.PLANNER
    target = json.loads(TARGET_PATH.read_text(encoding="utf-8"))
    contracts = json.loads(CONTRACTS_PATH.read_text(encoding="utf-8"))
    gold = json.loads(GOLD_PATH.read_text(encoding="utf-8"))
    assert planner.plan(target, contracts) == gold, "committed gold lesson is stale"

    report = {"control": {}, "repairs": [], "unsolvable": [], "bound_guard": {}}
    with tempfile.TemporaryDirectory(prefix="bow-repair-") as tmp:
        root = Path(tmp)

        # 0) Control: gold lesson passes checker and full contract ledger.
        control = ar.evaluate_lesson(gold, root / "control", "gold", blender)
        control_diag = ar.build_diagnostic(control, gold, target)
        assert ar.accepted(control, control_diag), control_diag
        assert control_diag["contracts_failed"] == 0 and control_diag["contracts_total"] >= 30
        report["control"] = {
            "check_ok": control["check_ok"],
            "contracts_total": control_diag["contracts_total"],
            "contracts_passed": control_diag["contracts_passed"],
            "export_s": control["elapsed_s"],
        }
        print(json.dumps({"control": report["control"]}, ensure_ascii=False))

        # 1) Repairable faults: agent sees target + faulty lesson + diagnostic only.
        for fid, mutate in FAULTS:
            faulted = copy.deepcopy(gold)
            mutate(faulted)
            case_root = root / f"fault-{fid}"
            result = ar.repair_lesson(
                faulted, target, ar.BowRepairAgent(target), max_rounds=3,
                evaluate=lambda les, cdir, stem: ar.evaluate_lesson(les, cdir, stem, blender),
                work_root=case_root, stem_prefix=fid)
            initial = result["initial"]
            final = result["final"]
            unrelated = ar.changed_step_count(result["lesson"], gold)
            total_changed = ar.changed_step_count(faulted, result["lesson"])
            new_defects = sum(a.get("new_defects", 0) for a in result["attempts"])
            record = {
                "fault": fid,
                "accepted": result["accepted"],
                "status": result["status"],
                "rounds": result["rounds"],
                "strategies": result["strategies"],
                "initial_error": (initial or {}).get("error"),
                "initial_failed": (initial or {}).get("contracts_failed"),
                "final_failed": (final or {}).get("contracts_failed"),
                "final_passed": (final or {}).get("contracts_passed"),
                "total_contracts": (final or {}).get("contracts_total"),
                "changed_steps": total_changed,
                "unrelated_step_edits": unrelated,
                "new_defects": new_defects,
                "plan_matches_gold": result["lesson"] == gold,
            }
            report["repairs"].append(record)
            print(json.dumps(record, ensure_ascii=False))
            assert result["accepted"] is True, (fid, result["status"], result["reason"], record)
            assert result["status"] == "repaired", (fid, result["status"])
            assert final["contracts_failed"] == 0 and final["contracts_total"] == control_diag["contracts_total"]
            assert unrelated == 0 and record["plan_matches_gold"], (fid, unrelated)
            assert 1 <= result["rounds"] <= 3
            assert initial["contracts_failed"] > 0 or (initial.get("error") or {}).get("kind") != "unknown"

        # 2a) Unsolvable target rejected at planning time (0 Blender rounds).
        bad_ring_target = copy.deepcopy(target)
        bad_ring_target["wing"]["left"]["static_rings"][0]["frac"] = 0.3
        u1 = ar.plan_and_repair(
            bad_ring_target, contracts, agent=None, max_rounds=3, blender=blender,
            work_root=root / "unsat-ring", stem_prefix="unsat-ring")
        report["unsolvable"].append({
            "case": "non_dyadic_ring", "status": u1["status"], "accepted": u1["accepted"],
            "rounds": u1["rounds"], "reason": u1["reason"],
        })
        print(json.dumps(report["unsolvable"][-1], ensure_ascii=False))
        assert u1["status"] == "unsolvable" and not u1["accepted"] and u1["rounds"] == 0
        assert "not reachable by midpoint loop cuts" in u1["reason"]

        # 2b) Target/contract conflict: plan exists and exports, but frozen contracts
        #     cannot be met by any allowed strategy; loop stops bounded with unresolved.
        conflict_target = copy.deepcopy(target)
        conflict_target["wing"]["left"]["span"] = 1.6
        u2 = ar.plan_and_repair(
            conflict_target, contracts, agent=None, max_rounds=3, blender=blender,
            work_root=root / "unsat-conflict", stem_prefix="unsat-conflict")
        report["unsolvable"].append({
            "case": "target_contract_conflict", "status": u2["status"], "accepted": u2["accepted"],
            "rounds": u2["rounds"], "reason": u2["reason"],
            "strategies": u2["strategies"],
        })
        print(json.dumps(report["unsolvable"][-1], ensure_ascii=False))
        assert u2["status"] in ("unresolved", "unsolvable") and not u2["accepted"]
        assert u2["rounds"] <= 3 and u2["reason"]

        # 3) Pure-Python bound guard: an agent that keeps changing the plan while
        #    every evaluation fails must stop at max_rounds, never loop forever.
        calls = []

        def fake_eval(les, cdir, stem):
            calls.append(stem)
            return stub_failing_eval(les, cdir, stem)

        guard = ar.repair_lesson(
            copy.deepcopy(gold), target, StubLoopAgent(), max_rounds=2,
            evaluate=fake_eval, work_root=root / "guard", stem_prefix="guard")
        report["bound_guard"] = {
            "status": guard["status"], "accepted": guard["accepted"], "rounds": guard["rounds"],
            "reason": guard["reason"], "evaluation_calls": len(calls),
            "attempts": len(guard["attempts"]),
        }
        print(json.dumps({"bound_guard": report["bound_guard"]}, ensure_ascii=False))
        assert guard["status"] == "unresolved" and not guard["accepted"]
        assert guard["rounds"] == 2 and len(calls) == 3
        assert guard["reason"] == "max_rounds_reached"

        # Frozen inputs must remain untouched by the repair loop.
        assert target == json.loads(TARGET_PATH.read_text(encoding="utf-8"))
        assert contracts == json.loads(CONTRACTS_PATH.read_text(encoding="utf-8"))

        # 4) Metrics (6 requested dimensions).
        metric = ar.metrics(report["repairs"], report["unsolvable"])
        report["metrics"] = metric
        report["elapsed_s"] = round(time.perf_counter() - started, 2)
        assert metric["repair_success_rate"] == 1.0
        assert metric["regression_pass_rate"] == 1.0
        assert metric["unrelated_step_modification_rate"] == 0.0
        assert metric["unsolvable_correct_stop_rate"] == 1.0
        assert metric["average_repair_rounds"] <= 3.0
        print(json.dumps({"metrics": metric}, ensure_ascii=False))
        if "--json" in sys.argv:
            out = Path(sys.argv[sys.argv.index("--json") + 1])
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"report written to {out}")
        print("autonomous repair loop verified: 6/6 faults repaired, 2/2 unsolvable targets "
              "stopped boundedly, full regression after every accepted repair")


if __name__ == "__main__":
    main()