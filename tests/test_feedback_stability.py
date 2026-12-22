# test-suite: blender order=24
"""Round-5 feedback stability gate (A/B/C) + unified geometry budget evidence.

Pure checks read ``variants/feedback_evidence.json`` and verify:
  * A/B/C share identical initial rings, sample zone, real-Blender measurement and
    independent hard budget constraints (radial max/P95/RMS, rim, key height);
  * every round keeps its full error curve, ring movement, change direction and
    ring count; curvature is recorded as advisory only;
  * C (global fit) converges on all three shapes with blender geometry OK;
    B stabilizes drum but stalls on hourglass; A oscillates on drum to max_iterations;
  * the unreachable-target probe (radial_max=0.001 m) shows C recognizing the floor
    (stops early as stalled) while A blindly runs to max_iterations;
  * non-converged B/C terminal stops re-export and re-measure the historical best
    observed ring state, so final_metrics is never the last rejected trial.

Default mode also re-exports and re-measures the stored C/drum final rings in real
Blender and runs ``engine/check.py``.
"""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent.parent
LATHE = ROOT / "courses/lathe_intent"
VARIANTS = LATHE / "variants"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "engine"))
from toolchain import blender_command  # noqa: E402

SHAPES = ("hourglass_vase", "trumpet_lamp", "drum_vessel")
METHODS = ("A", "B", "C")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def pure_tests():
    mod = load("feedback_stability_pure", VARIANTS / "feedback_stability.py")
    doc = read_json(VARIANTS / "feedback_evidence.json")
    budget = doc["meta"]["budget_hard_constraints"]
    hard_keys = {"radial_max", "radial_p95", "radial_rms", "rim_height", "key_height"}
    assert set(budget) == hard_keys, budget
    assert doc["meta"]["curvature_advisory"] is True
    assert doc["meta"]["ring_staging"]["insertion"].startswith("disabled")

    cases = doc["cases"]
    assert set(cases) == {f"{m}:{s}" for m in METHODS for s in SHAPES}
    # Shared staging: same ring count per shape across all methods.
    for shape in SHAPES:
        counts = {cases[f"{m}:{shape}"]["ring_count"] for m in METHODS}
        assert len(counts) == 1, (shape, counts)
        ring_zs = {tuple(cases[f"{m}:{shape}"]["ring_z_final"]) for m in METHODS
                   if cases[f"{m}:{shape}"]["stop_reason"] == "converged"}
        if len(ring_zs) > 1:
            raise AssertionError(f"{shape}: converged methods disagree on ring z: {ring_zs}")

    for key, case in cases.items():
        assert case["method"] in METHODS and case["shape"] in SHAPES
        assert case["rounds"] == len(case["history"])
        assert len(case["ring_z_final"]) == case["ring_count"]
        assert len(case["control_radii_final"]) == case["ring_count"]
        assert case["totals"]["ring_movement_l1"] > 0
        assert "best_iteration" in case and 1 <= case["best_iteration"] <= case["rounds"]
        assert "best_metrics" in case
        for h in case["history"]:
            m = h["metrics"]
            assert {"radial_max", "radial_rms", "radial_p95", "rim_height", "key_height",
                    "curvature_max", "curvature_mean"} <= set(m), (key, h["iteration"])
            curve = h["radial_error_curve"]
            assert len(curve) >= 20
            assert all({"z", "target", "measured", "error"} <= set(row) for row in curve)
            fb = h["feedback"]
            assert {"sign_flip_rings", "step_l1", "step_linf"} <= set(fb)
            d = h["direction"]
            assert {"class", "delta_max", "delta_rms", "delta_p95"} <= set(d)
            checks = h["budget"]["checks"]
            assert set(checks) == hard_keys
            assert h["budget"]["hard_met"] == all(checks.values())
            # Curvature must remain advisory, never one of the hard boolean gates.
            assert "curvature_advisory" in h["budget"]
            assert "curvature_mean" not in checks

        # Recompute the independent budget verdict on final metrics.
        verdict = mod.budget_checks(case["final_metrics"], case["budget"])
        assert case["budget_met"] == verdict["hard_met"], key

        if case["budget_met"]:
            assert case["stop_reason"] == "converged", key
            fm = case["final_metrics"]
            assert fm["radial_max"] <= budget["radial_max"]
            assert fm["radial_p95"] <= budget["radial_p95"]
            assert fm["radial_rms"] <= budget["radial_rms"]
            assert fm["rim_height"] <= budget["rim_height"]
            assert fm["key_height"] <= budget["key_height"]
            assert case["verified"]["geometry_check"] == "OK", key
            # Verified re-measured final metrics are within tolerance too.
            vfm = case["verified"]["final_metrics"]
            assert vfm["radial_max"] <= budget["radial_max"], (key, vfm)
            assert case["verified"]["final_metrics"] == case["final_metrics"] or \
                   abs(vfm["radial_max"] - case["final_metrics"]["radial_max"]) < 1e-9, key

    # Expected method outcomes under the shared unified budget.
    c_results = {s: cases[f"C:{s}"] for s in SHAPES}
    assert all(c["budget_met"] and c["stop_reason"] == "converged" for c in c_results.values())
    assert all(c["rounds"] <= 3 for c in c_results.values())
    assert all(c["verified"]["geometry_check"] == "OK" for c in c_results.values())

    assert cases["B:drum_vessel"]["budget_met"] is True
    assert cases["B:trumpet_lamp"]["budget_met"] is True
    b_hour = cases["B:hourglass_vase"]
    assert b_hour["budget_met"] is False
    assert b_hour["stop_reason"] == "stalled_no_improvement"
    assert b_hour["rounds"] < mod.MAX_ITERATIONS
    assert b_hour["best_iteration"] < b_hour["rounds"]

    a_drum = cases["A:drum_vessel"]
    assert a_drum["budget_met"] is False
    assert a_drum["stop_reason"] == "max_iterations"
    assert a_drum["rounds"] == mod.MAX_ITERATIONS
    direction_classes = [h["direction"]["class"] for h in a_drum["history"]]
    assert direction_classes.count("worsened") >= 3
    assert a_drum["totals"]["ring_movement_l1"] > 5 * c_results["drum_vessel"]["totals"]["ring_movement_l1"]

    # Cumulative rounds / movement: C strictly cheaper than both local methods here.
    total_rounds = {m: sum(cases[f"{m}:{s}"]["rounds"] for s in SHAPES) for m in METHODS}
    assert total_rounds["C"] < total_rounds["B"] < total_rounds["A"], total_rounds
    c_move = sum(c_results[s]["totals"]["ring_movement_l1"] for s in SHAPES)
    a_move = sum(cases[f"A:{s}"]["totals"]["ring_movement_l1"] for s in SHAPES)
    assert c_move < a_move, (c_move, a_move)

    # Round-6 new blind shapes (one new intent per existing feature family) under C.
    blind = read_json(VARIANTS / "blind_round6_evidence.json")
    blind_cases = blind["cases"]
    assert set(blind_cases) == {"blind_upper_waist", "blind_bottom_flare", "blind_short_bulge"}
    assert blind["meta"]["post_blind_generic_fix"]["honesty"].startswith("not one-shot blind")
    assert "2/3" in blind["meta"]["post_blind_generic_fix"]["honesty"]
    initial_fail = blind["initial_failure"]["blind_bottom_flare"]
    assert initial_fail["budget_met"] is False and initial_fail["stop_reason"] == "oscillation_detected"
    assert initial_fail["final_metrics"]["radial_max"] > budget["radial_max"]
    for name, case in blind_cases.items():
        intent = read_json(LATHE / f"intent_{name}.json")
        shape = intent["shape"]
        assert intent["group"] == "blind" and shape["segments"] == 32
        assert len(shape["features"]) == 1
        assert not ({"sampling", "config", "rings", "ring_z", "steps", "cmd"} & set(intent))
        assert case["budget_met"] is True and case["stop_reason"] == "converged"
        fm = case["final_metrics"]
        assert fm["radial_max"] <= budget["radial_max"], (name, fm)
        assert fm["radial_rms"] <= budget["radial_rms"], (name, fm)
        assert fm["radial_p95"] <= budget["radial_p95"], (name, fm)
        assert fm["rim_height"] <= budget["rim_height"], (name, fm)
        assert fm["key_height"] <= budget["key_height"], (name, fm)
        assert case["verified"]["geometry_check"] == "OK", name
        assert case["rounds"] == len(case["history"]) and case["rounds"] <= 3
        assert round(shape["base_z"] + 0.05, 2) in [round(z, 2) for z in case["ring_z_final"]], name
        for h in case["history"]:
            assert len(h["radial_error_curve"]) >= 20
            assert {"radial_max", "radial_rms", "radial_p95", "rim_height", "key_height"} <= set(h["metrics"])
    assert len({c["ring_count"] for c in blind_cases.values()}) == 3
    blind_total_rounds = sum(c["rounds"] for c in blind_cases.values())

    # Round-7 boundary blind shapes (new uses of existing tokens only, initial C run).
    r7 = read_json(VARIANTS / "blind_round7_evidence.json")
    r7_cases = r7["cases"]
    assert set(r7_cases) == {
        "C:blind_lower_sharp_waist", "C:blind_top_flare", "C:blind_wide_bulge"}
    assert r7["meta"]["status"].startswith("initial blind run")
    for key, case in r7_cases.items():
        name = case["shape"]
        intent = read_json(LATHE / f"intent_{name}.json")
        shape = intent["shape"]
        assert intent["group"] == "blind" and shape["segments"] == 32
        assert len(shape["features"]) == 1
        assert not ({"sampling", "config", "rings", "ring_z", "steps", "cmd"} & set(intent))
        assert case["method"] == "C"
        assert case["budget_met"] is True and case["stop_reason"] == "converged"
        fm = case["final_metrics"]
        for field in ("radial_max", "radial_p95", "radial_rms", "rim_height", "key_height"):
            assert fm[field] <= budget[field], (name, field, fm[field])
        assert case["verified"]["geometry_check"] == "OK", name
        assert case["rounds"] == len(case["history"]) and 1 <= case["rounds"] <= 4
        assert round(shape["base_z"] + 0.05, 2) in [round(z, 2) for z in case["ring_z_final"]], name
        assert all(len(h["radial_error_curve"]) >= 20 for h in case["history"])
    assert len({c["ring_count"] for c in r7_cases.values()}) == 3
    # Negative evidence for candidate mitigations that were reverted (not adopted).
    attempts = r7["reverted_candidate_attempts"]
    assert attempts["E_accepted_only_broyden_wide_bulge"]["stop_reason"] == "oscillation_detected"
    assert attempts["E_accepted_only_broyden_wide_bulge"]["best_metrics"]["radial_max"] > budget["radial_max"]
    assert attempts["D_risk_cap_0.75_probe"]["best_metrics"]["radial_max"] > 0.001
    assert attempts["E_accepted_only_broyden_probe"]["best_metrics"]["radial_max"] > 0.001
    assert attempts["F_slope_weighted_probe"]["best_metrics"]["radial_max"] > 0.001
    assert attempts["F_slope_weighted_probe"]["rounds"] >= 6
    assert attempts["F_slope_weighted_lower_sharp_waist"]["best_metrics"]["radial_max"] >= r7_cases["C:blind_lower_sharp_waist"]["final_metrics"]["radial_max"]

    # Unreachable target probe: C knows when to stop; A does not.
    probes = doc["probes"]
    pa = probes["A:drum_vessel"]
    pc = probes["C:drum_vessel"]
    assert pa["budget"]["radial_max"] == 0.001 and pc["budget"]["radial_max"] == 0.001
    assert pa["budget_met"] is False and pa["stop_reason"] == "max_iterations"
    assert pa["rounds"] == mod.MAX_ITERATIONS
    assert pc["budget_met"] is False
    assert pc["stop_reason"] in ("stalled_no_improvement", "oscillation_detected")
    assert pc["rounds"] < mod.MAX_ITERATIONS
    assert pc["rounds"] < pa["rounds"]
    assert pc["diagnostics"]["max_sign_flip_rings"] > 0
    # Non-converged B/C terminal stops restore the historical best measured state.
    assert b_hour["final_state_restored"] is True and pc["final_state_restored"] is True
    for restored in (b_hour, pc):
        for field in ("radial_max", "radial_rms", "radial_p95"):
            assert restored["final_metrics"][field] == restored["best_metrics"][field], (field, restored["shape"])
            assert restored["last_trial_metrics"][field] > restored["final_metrics"][field], (field, restored["shape"])
        assert restored["last_trial_metrics"] == restored["history"][-1]["metrics"]

    # Generic module must not branch on shape names in algorithm code.
    algorithm_src = (VARIANTS / "feedback_stability.py").read_text(encoding="utf-8").lower().split("def assemble_evidence(")[0]
    for shape in ("hourglass", "trumpet", "drum_vessel"):
        assert shape not in algorithm_src, f"shape branch leaked: {shape}"
    print("pure feedback tests: OK (" +
          ", ".join(f"{m}:{total_rounds[m]} rounds" for m in METHODS) +
          f"; C all 3 converged; B drum OK / hourglass stalled@{b_hour['rounds']}; "
          f"A drum oscillated {a_drum['rounds']} rounds; probe C stopped@{pc['rounds']} vs A {pa['rounds']}; "
          f"blind-6 3/3 in {blind_total_rounds} rounds after generic support-snap fix; "
          f"blind-7 boundary 3/3 initial in {sum(c['rounds'] for c in r7_cases.values())} rounds; "
          "D/E/F candidate mitigations reverted; non-converged B/C stop restored best state)")


def blender_tests():
    mod = load("feedback_stability_blender", VARIANTS / "feedback_stability.py")
    li = mod.li
    doc = read_json(VARIANTS / "feedback_evidence.json")
    case = doc["cases"]["C:drum_vessel"]
    intent = read_json(LATHE / "intent_drum_vessel.json")
    surface = li.ShapeSpec(intent)
    blender = blender_command()
    with TemporaryDirectory(prefix="feedback-stability-") as td:
        work = Path(td)
        lesson_path = work / "drum_vessel.json"
        contracts = li.provisional_contracts("drum_vessel", surface)
        target = li.build_target(surface, intent["title"], intent["object"],
                                 case["ring_z_final"], case["control_radii_final"], "drum_vessel")
        lesson = li.planner.plan(target, contracts)
        lesson_path.write_text(json.dumps(lesson, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        li.export_lesson(blender, lesson_path)
        sample_zs = mod.dense_zs(surface)
        radial, _rstats, axial = li.measure_case(surface, lesson_path, intent["object"], sample_zs)
        metrics = mod.compute_metrics(surface, radial, axial)
        verdict = mod.budget_checks(metrics, case["budget"])
        assert verdict["hard_met"], metrics
        assert metrics["radial_max"] == case["final_metrics"]["radial_max"], (metrics, case["final_metrics"])
        # Freeze measured contracts, regenerate lesson, run real engine/check.py.
        target_path = work / "target_drum_vessel.json"
        target_path.write_text(json.dumps(target, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        frozen = li.measure_mod.measure(target, lesson_path)
        lesson = li.planner.plan(target, {"drum_vessel": frozen})
        lesson_path.write_text(json.dumps(lesson, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        li.export_lesson(blender, lesson_path)
        checked = subprocess.run(
            [sys.executable, str(ROOT / "engine/check.py"), str(lesson_path)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        assert checked.returncode == 0 and "geometry OK" in checked.stdout, checked.stdout + checked.stderr
        print(f"blender C/drum: OK ({checked.stdout.strip().splitlines()[-1]}; "
              f"max {metrics['radial_max']}m rms {metrics['radial_rms']}m p95 {metrics['radial_p95']}m)")


if __name__ == "__main__":
    pure_tests()
    if "--no-blender" not in sys.argv:
        blender_tests()