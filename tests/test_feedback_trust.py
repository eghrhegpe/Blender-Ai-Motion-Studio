# test-suite: blender order=25
"""Round-11 model-trust diagnostic prototype tests (pure, no Blender)."""
import importlib.util
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
LATHE = ROOT / "courses/lathe_intent"
VARIANTS = LATHE / "variants"
sys.path.insert(0, str(ROOT))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def pure_tests():
    ft = load("feedback_trust_pure", VARIANTS / "feedback_trust.py")

    # 1. Trust-region ratio is defined on the explicit residual objective phi = mean(e^2).
    e_prev = np.array([0.5])
    pred = np.array([0.2])
    actual = np.array([0.3])
    obs = ft.response_diagnostics(pred, actual, e_prev, e_prev - actual)
    # phi_prev=.25, phi_pred=.09, phi_actual=.04 => (0.21)/(0.16)=1.3125
    assert obs["rho"] == 1.3125, obs
    assert obs["sufficient_signal"] is True

    # 2. Local response-direction inversion: only the affected region degrades,
    # then becomes untrusted, while other regions stay trusted (local isolation).
    rz = np.array([0.1, 0.2, 0.3, 0.4, 0.5, 0.6])
    sz = np.arange(0.1, 0.61, 0.02)
    target = np.ones(len(sz)) * 0.3
    diag = ft.TrustDiagnostics(rz, sz, target)
    base = np.full(len(sz), 0.25)
    e_prev = target - base
    pred_dm = 0.008 + 0.004 * np.sin(np.arange(len(sz)))
    actual_dm = pred_dm.copy()
    bad_idx = [i for i, z in enumerate(sz) if int(np.argmin(np.abs(rz - z))) == 2]
    actual_dm[bad_idx] = -0.02  # opposite sign in local region of ring 2
    snap1 = diag.update(pred_dm, actual_dm, e_prev, e_prev - actual_dm)
    states1 = [r["status"] for r in snap1["regions"]]
    gates1 = [r["gate"] for r in snap1["regions"]]
    assert states1 == ["trusted", "trusted", "degraded", "trusted", "trusted", "trusted"], states1
    assert gates1 == [1.0, 1.0, 0.5, 1.0, 1.0, 1.0], gates1
    assert snap1["global_status"] == "degraded" and "model_distortion" in snap1["causes"]
    snap2 = diag.update(pred_dm, actual_dm, e_prev, e_prev - actual_dm)
    states2 = [r["status"] for r in snap2["regions"]]
    gates2 = [r["gate"] for r in snap2["regions"]]
    assert states2 == ["trusted", "trusted", "untrusted", "trusted", "trusted", "trusted"], states2
    assert gates2 == [1.0, 1.0, 0.0, 1.0, 1.0, 1.0], gates2
    assert snap2["global_status"] == "untrusted"

    # 3. Recovery requires a successful independent observation and returns to trusted.
    good_next = e_prev - pred_dm
    snap3 = diag.update(pred_dm, pred_dm, e_prev, good_next)
    assert snap3["regions"][2]["status"] == "recovering"
    assert snap3["regions"][2]["gate"] == 0.5
    snap4 = diag.update(pred_dm, pred_dm, e_prev, good_next)
    assert snap4["regions"][2]["status"] == "trusted"
    assert snap4["regions"][2]["gate"] == 1.0

    # 4. Pure gate application isolates failed regions and leaves trusted deltas exact.
    base_r = [0.2] * 6
    proposed = [0.21] * 6
    gates = [1.0, 1.0, 0.0, 0.5, 1.0, 1.0]
    gated = ft.apply_trust_gate(base_r, proposed, gates)
    expected = [0.21, 0.21, 0.20, 0.205, 0.21, 0.21]
    assert all(abs(a - b) < 1e-12 for a, b in zip(gated, expected)), gated

    # 5. Sparse local sampling is labeled sampling_insufficient without freezing.
    sparse_diag = ft.TrustDiagnostics(np.array([0.1, 0.2]), np.array([0.1, 0.2]), np.array([0.3, 0.3]))
    snap_s = sparse_diag.update(np.array([0.01, 0.01]), np.array([0.01, 0.01]),
                                np.array([0.05, 0.05]), np.array([0.04, 0.04]))
    assert all(r["status"] == "trusted" and r["gate"] == 1.0 for r in snap_s["regions"])
    assert "sampling_insufficient" in snap_s["causes"]

    # 6. Persistent distortion + no-improvement can be labeled only as a
    # *possible* reachability boundary, never as a mathematical proof.
    diag_b = ft.TrustDiagnostics(rz, sz, target)
    snap_b = diag_b.update(pred_dm, actual_dm, e_prev, e_prev - actual_dm, boundary_suspect=True)
    bad_causes = [r["cause"] for r in snap_b["regions"] if r["status"] != "trusted"]
    assert bad_causes and all(c == "possible_reachability_boundary" for c in bad_causes), bad_causes

    # 7. Round-11 evidence: control baseline frozen, three groups recorded,
    # reporting split and dense acceptance metadata present.
    doc = read_json(VARIANTS / "trust_round11_evidence.json")
    assert doc["meta"]["control"].startswith("Existing Broyden")
    assert "Broyden Jacobian clip [0,1.2]" in doc["meta"]["frozen"]
    rep = doc["reporting"]["evidence_split"]
    assert rep["solvable_shapes"] == 9
    assert rep["initial_qualified"] == 1 and rep["initial_not_qualified"] == 8
    assert rep["initial_fail_repair_success"] == 8
    assert rep["independent_acceptance_audited_shapes"] == [
        "blind_lower_sharp_waist", "blind_top_flare", "blind_wide_bulge", "blind_short_bulge"]
    assert rep["independent_acceptance_passed"] == 4
    assert rep["sampling_layers"] == {
        "runtime_feedback": "0.02 m", "routine_acceptance": "0.01 m", "boundary_audit": "0.005 m"}
    comp = doc["comparison"]
    assert set(comp) == {"A", "B", "C"}
    # A: no regression on reachable wide_bulge; still 4 rounds and independent pass.
    assert comp["A"]["control"]["rounds"] == 4 and comp["A"]["trust_gated"]["rounds"] == 4
    assert comp["A"]["control"]["independent_0.01"]["hard_met"] is True
    assert comp["A"]["trust_gated"]["independent_0.01"]["hard_met"] is True
    assert comp["A"]["trust_gated"]["diagnostic_states"] == ["trusted", "degraded", "untrusted", "untrusted"]
    assert comp["A"]["trust_gated"]["gated_updates"] == 2
    # B: thin-margin lower_sharp_waist unchanged (2 rounds, identical 0.02 metrics).
    assert comp["B"]["control"]["rounds"] == 2 and comp["B"]["trust_gated"]["rounds"] == 2
    assert comp["B"]["control"]["final_metrics"] == comp["B"]["trust_gated"]["final_metrics"]
    assert comp["B"]["trust_gated"]["independent_0.01"]["hard_met"] is True
    # C: probe stops 3 vs 6 rounds with the same restored best, still unreachable.
    assert comp["C"]["control"]["rounds"] == 6
    assert comp["C"]["trust_gated"]["rounds"] == 3
    assert comp["C"]["trust_gated"]["stop_reason"] == "model_untrusted"
    assert comp["C"]["trust_gated"]["final_metrics"] == comp["C"]["control"]["final_metrics"]
    assert comp["C"]["trust_gated"]["independent_0.01"]["hard_met"] is False
    assert comp["C"]["control"]["independent_0.01"]["hard_met"] is False
    # Real Blender verification recorded for reachable prototype runs.
    for g in ("A", "B"):
        case = doc["gated_cases"][g]
        assert case["verified"]["geometry_check"] == "OK", g
        assert case["final_state_restored"] is False
    c_case = doc["gated_cases"]["C"]
    assert c_case["final_state_restored"] is True and c_case["restored_iteration"] == 2
    assert c_case["last_trial_metrics"]["radial_max"] > c_case["final_metrics"]["radial_max"]
    # Dense acceptance sampling metadata is explicit.
    for g, group in doc["gated_cases"].items():
        for label in ("independent_0.01", "boundary_0.005"):
            meta = group["acceptance"][label]["sampling"]
            assert meta["sample_count"] >= 50, (g, label, meta)
            assert meta["p95_method"] == "numpy.percentile(linear)"
            shape = read_json(LATHE / f"intent_{group['shape']}.json")["shape"]
            expected = [round(shape["base_z"] + 0.05, 4), round(shape["base_z"] + shape["height"] - 0.02, 4)]
            assert meta["coverage"] == expected, (g, label, meta, expected)

    # 8. Control baseline algorithm still exposes only A/B/C; trust layer is opt-in.
    fs = ft.fs
    assert fs.METHODS == ("A", "B", "C")
    print("trust diagnostics tests: OK (rho formula; local inversion trusted->degraded->untrusted; "
          "recovering->trusted; gate isolation; sparse sampling; boundary label; round-11 A/B/C evidence)")


if __name__ == "__main__":
    pure_tests()