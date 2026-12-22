# test-suite: blender order=26
"""Round-12 expressiveness-audit tests (pure, no Blender)."""
import importlib.util
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VARIANTS = ROOT / "courses/lathe_intent/variants"
EVIDENCE = VARIANTS / "expressiveness_round12_evidence.json"
sys.path.insert(0, str(VARIANTS))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def pure_tests():
    # 1. Experiment B ring refinement keeps every baseline ring/endpoints and bounds local gaps.
    shared = load("expressiveness_shared_pure", VARIANTS / "expressiveness_shared.py")
    audit = load("expressiveness_audit_pure", VARIANTS / "expressiveness_audit.py")
    assert callable(audit.refine_rings)
    base = [0.02, 0.07, 0.12, 0.17, 0.22, 0.27, 0.32, 0.42, 0.52, 0.57,
            0.62, 0.67, 0.72, 0.77, 0.80]
    refined = shared.refine_rings(base, max_band=0.05)
    assert audit.refine_rings(base) == refined
    assert refined == sorted(refined)
    assert refined[0] == base[0] and refined[-1] == base[-1]
    assert all(z in refined for z in base)
    assert len(refined) > len(base)
    gaps = [b - a for a, b in zip(refined[:-1], refined[1:])]
    assert max(gaps) <= 0.05 + 1e-9, max(gaps)
    assert min(gaps) > 0

    # 1b. Auto-discovery: shared helper finds intents by declared name (not filename map),
    # discovers default audit set from evidence, and discovers converged C baselines.
    discovered = shared.discover_intents()
    assert {"blind_lower_sharp_waist", "blind_wide_bulge", "drum_vessel"} <= set(discovered)
    assert shared.audit_shape_names() == ["blind_lower_sharp_waist", "blind_wide_bulge", "drum_vessel"]
    assert [n for n, _ in shared.resolve_shapes()] == shared.audit_shape_names()
    for shape, expected_source in (
            ("blind_lower_sharp_waist", "blind_round7_evidence.json"),
            ("blind_wide_bulge", "blind_round7_evidence.json"),
            ("drum_vessel", "feedback_evidence.json")):
        baseline = shared.load_control_c_baseline(shape)
        assert baseline["source"] == expected_source, (shape, baseline["source"])
        assert baseline["section"] == "cases"
        assert len(baseline["ring_z"]) == len(baseline["control_radii"])
        assert all(b > a for a, b in zip(baseline["ring_z"][:-1], baseline["ring_z"][1:]))
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        (tmp_path / "intent_custom_shape.json").write_text(
            json.dumps({"name": "custom_shape"}), encoding="utf-8")
        (tmp_path / "intent_no_name.json").write_text(json.dumps({}), encoding="utf-8")
        tmp_intents = shared.discover_intents(tmp_path)
        assert tmp_intents["custom_shape"].name == "intent_custom_shape.json"
        assert "no_name" in tmp_intents
        tmp_ev = tmp_path / "audit_evidence.json"
        tmp_ev.write_text(json.dumps({"shapes": {"custom_shape": {}}}), encoding="utf-8")
        assert shared.audit_shape_names(tmp_path, tmp_ev) == ["custom_shape"]
        assert shared.resolve_shapes(["custom_shape"], tmp_path, tmp_ev)[0][0] == "custom_shape"
        # Baseline discovery prefers converged cases over non-converged/probe entries.
        (tmp_path / "a_evidence.json").write_text(json.dumps({
            "probes": {"C:demo": {"ring_z_final": [0.0, 1.0],
                                  "control_radii_final": [0.2, 0.3], "stop_reason": "converged"}}}),
            encoding="utf-8")
        (tmp_path / "b_evidence.json").write_text(json.dumps({
            "cases": {"C:demo": {"ring_z_final": [0.0, 0.5, 1.0],
                                 "control_radii_final": [0.2, 0.25, 0.3],
                                 "stop_reason": "converged"}}}), encoding="utf-8")
        (tmp_path / "c_evidence.json").write_text(json.dumps({
            "cases": {"C:demo": {"ring_z_final": [0.0, 1.0],
                                 "control_radii_final": [0.9, 0.9],
                                 "stop_reason": "stalled"}}}), encoding="utf-8")
        picked = shared.load_control_c_baseline("demo", tmp_path)
        assert picked["source"] == "b_evidence.json", picked
        assert picked["control_radii"] == [0.2, 0.25, 0.3]

    # 1c. Shared sampling preserves the Round-12 end-exclusive grid by default and
    # makes endpoint inclusion an explicit opt-in for the P0 coverage audit.
    class DummySurface:
        base_z = 0.0
        top = 0.30

        @staticmethod
        def r(z):
            return 0.2 + z

    excl = shared.sample_zs(DummySurface, 0.01)
    incl = shared.sample_zs(DummySurface, 0.01, include_end=True)
    assert excl[0] == 0.05 and excl[-1] < 0.28
    assert incl[-1] == 0.28 and len(incl) == len(excl) + 1
    grids, targets = shared.sampling_grids(DummySurface, shared.SAMPLING_STEPS)
    assert list(grids) == ["0.02", "0.01", "0.005"]
    assert len(grids["0.01"]) == len(excl) and len(targets["0.01"]) == len(excl)

    # 1d. Shared metric/budget helpers reproduce the official validator semantics.
    radial = [{"z": 0.1, "error": 0.001}, {"z": 0.2, "error": -0.003},
              {"z": 0.3, "error": 0.002}, {"z": 0.4, "error": None}]
    axial = {"rim_height_error": -0.001, "key_height_error": 0.004}
    metrics = shared.metrics_from_radial(radial, axial)
    assert metrics["radial_max"] == 0.003
    assert metrics["sample_count"] == 3
    assert metrics["coverage"] == [0.1, 0.4]  # parity with Round-12 validator: first/last radial row
    assert metrics["p95_method"] == "numpy.percentile(linear)"
    flags = shared.budget_checks(metrics)
    assert flags == {"hard_radial_met": True, "hard_all_met": True}
    bad = dict(metrics, radial_max=0.009, rim_height=0.001, key_height=0.004)
    assert shared.budget_checks(bad) == {"hard_radial_met": False, "hard_all_met": False}

    # 2. Quantised production helpers mirror planner rounding and round-trip exactly.
    qm = load("expressiveness_quantized_model_pure", VARIANTS / "expressiveness_quantized_model.py")
    rr = qm.realized_radii(22, [1170, 1492])
    assert abs(rr[0] - 0.22) < 1e-12
    assert abs(rr[1] - 0.22 * 1.170) < 1e-12
    assert abs(rr[2] - 0.22 * 1.170 * 1.492) < 1e-12
    decl = qm.declared_from_vars(22, [1170, 1492])
    back = qm.planner_realized_from_declared(decl)
    assert max(abs(a - b) for a, b in zip(rr, back)) < 1e-9
    # Base is rounded to 0.01 m; factors are rounded to 0.001 from declared predecessor.
    assert qm.planner_realized_from_declared([0.2167, 0.2549])[0] == 0.22
    assert abs(qm.planner_realized_from_declared([0.2167, 0.2549])[1] - 0.22 * 1.176) < 1e-12

    # 3. Evidence JSON carries the required report split, sampling metadata, and three levels.
    ev = read_json(EVIDENCE)
    assert set(ev["shapes"]) == {"blind_lower_sharp_waist", "blind_wide_bulge", "drum_vessel"}
    rep = ev["reporting"]
    assert rep["initial_qualified_rate"]["numerator"] == 0
    assert rep["initial_qualified_rate"]["denominator"] == 3
    assert rep["initial_unqualified_repair_by_baseline_control_c"]["numerator"] == 3
    assert rep["min_budget_margin_after_repair"]["offline_quantized_A_official_0.01"][
        "min_fraction_of_budget"] > rep["min_budget_margin_after_repair"]["baseline_control_c_0.01"][
        "min_fraction_of_budget"]
    assert len(ev["classification_table"]) == 4
    assert ev["experiment_C_feasibility"]["constraint_conflict_found"] is False
    assert ev["meta"]["solver_claims_global_optimum"] is False

    for shape, row in ev["shapes"].items():
        # A: continuous current-ring freedom, all sampling layers recorded.
        a = row["experiment_A_continuous"]
        for step in ("0.02", "0.01", "0.005"):
            s = a["direct_sampling"][step]
            assert s["sample_count"] > 30
            assert len(s["coverage"]) == 2 and s["coverage"][0] < s["coverage"][1]
            assert s["p95_method"] == "numpy.percentile(linear)"
            assert s["metrics"]["hard_met"] is True
        # A': production-faithful quantised factor search survives real official export.
        aq = row["experiment_A_production_quantized"]
        assert aq["best"]["planner_roundtrip_max_diff"] == 0
        off = aq["official_validation"]
        assert off["geometry_check"] == "OK"
        for step in ("0.02", "0.01", "0.005"):
            s = off["sampling"][step]
            assert s["sample_count"] > 30
            assert s["p95_method"] == "numpy.percentile(linear)"
            assert s["metrics"]["hard_all_met"] is True, (shape, step, s)
            assert s["metrics"]["radial_max"] <= 0.008
            assert s["metrics"]["radial_p95"] <= 0.006
            assert s["metrics"]["radial_rms"] <= 0.0045
        hi = off["highres_0.001_inclusive"]
        assert hi["sample_count"] >= 650
        assert hi["hard_all_met"] is True, (shape, hi)
        # Offline production-faithful objective beats baseline C acceptance snapshot on max error.
        assert off["sampling"]["0.01"]["metrics"]["radial_max"] < \
            row["baseline_control_c"]["independent_0.01"]["radial_max"]
        # B: expanded direct-only rings also meet normal budget at 0.01 and 0.005.
        b = row["experiment_B_expanded_local_rings"]
        assert b["ring_count"] > row["experiment_A_continuous"]["ring_count"]
        assert b["direct_sampling"]["0.01"]["metrics"]["hard_met"] is True
        assert b["direct_sampling"]["0.005"]["metrics"]["hard_met"] is True

    # 4. Quantisation drift is real: naive continuous optimum fails wide_bulge officially,
    # while production-aware search recovers it.
    wide = ev["shapes"]["blind_wide_bulge"]
    naive = wide["experiment_A_continuous"]["official_realization_with_naive_declared_radii"]
    assert naive["geometry_check"] == "OK"
    assert naive["sampling"]["0.01"]["metrics"]["hard_all_met"] is False
    assert naive["sampling"]["0.01"]["metrics"]["radial_max"] > 0.008
    assert wide["experiment_A_production_quantized"]["official_validation"][
        "sampling"]["0.01"]["metrics"]["hard_all_met"] is True

    # 5. Sampling blind-strip finding and probe classification.
    sf = ev["experiment_C_feasibility"]["boundary_and_sampling_findings"]
    assert sf["end_exclusive_grid_blind_strip"] is True
    ex = sf["examples"]
    assert ex["drum_B_fine_33_rings_naive"]["0.001_inclusive_grid_max"] > 0.001
    assert ex["drum_B_fine_boundary_aware"]["0.001_inclusive_grid_max"] <= 0.001
    assert ex["drum_B_fine_boundary_aware"]["sample_count"] == 651
    probe = ev["shapes"]["drum_vessel"]["probe_radial_max_0.001"]
    assert probe["A_quantized_official_radial_max_0.001_inclusive"] > 0.001
    assert probe["B_fine_boundary_aware_highres_0.001_inclusive"] <= 0.001
    assert "control_expressive_freedom" in probe["classification"]
    assert probe["probe_met_by_baseline"] is False
    assert probe["probe_met_by_B_coarse_highres"] is False

    # 6. Feasibility: no conflicting constraints; wall thinner than minimum target radius.
    for row in ev["shapes"].values():
        f = row["feasibility"]
        assert f["wall_lt_min_target_radius"] is True
        assert f["rings_strictly_increasing"] is True
        assert f["budget_signed_values_positive"] is True
        assert f["budget_internal_conflict_found"] is False
        assert f["p95_method"] == "numpy.percentile(linear)"
        for step in ("0.02", "0.01", "0.005"):
            assert f["sampling_counts"][step] > 30

    # 7. All audit/reproduction scripts exist on disk and drivers contain no duplicated shape tables.
    for script in ("expressiveness_shared.py", "expressiveness_audit.py",
                   "_expressiveness_blender.py", "expressiveness_quantized.py",
                   "_expressiveness_quantized.py", "expressiveness_quantized_model.py",
                   "expressiveness_official_validate.py"):
        assert (VARIANTS / script).exists(), script
    for driver in ("expressiveness_audit.py", "expressiveness_quantized.py",
                   "expressiveness_official_validate.py"):
        text = (VARIANTS / driver).read_text(encoding="utf-8")
        assert '"intent_blind_lower_sharp_waist.json"' not in text, driver
        assert '"intent_blind_wide_bulge.json"' not in text and '"intent_drum_vessel.json"' not in text, driver
        assert "SHAPES =" not in text, driver
        assert "def _sample_zs" not in text and "def sample_zs" not in text, driver
        assert "def _load_baseline" not in text, driver


if __name__ == "__main__":
    pure_tests()
    print("test_expressiveness_audit: OK")