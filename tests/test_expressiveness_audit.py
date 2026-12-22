"""Round-12 expressiveness-audit tests (pure, no Blender)."""
import importlib.util
import json
import sys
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
    audit = load("expressiveness_audit_pure", VARIANTS / "expressiveness_audit.py")
    base = [0.02, 0.07, 0.12, 0.17, 0.22, 0.27, 0.32, 0.42, 0.52, 0.57,
            0.62, 0.67, 0.72, 0.77, 0.80]
    refined = audit.refine_rings(base, max_band=0.05)
    assert refined == sorted(refined)
    assert refined[0] == base[0] and refined[-1] == base[-1]
    assert all(z in refined for z in base)
    assert len(refined) > len(base)
    gaps = [b - a for a, b in zip(refined[:-1], refined[1:])]
    assert max(gaps) <= 0.05 + 1e-9, max(gaps)
    assert min(gaps) > 0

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

    # 7. All audit/reproduction scripts exist on disk.
    for script in ("expressiveness_audit.py", "_expressiveness_blender.py",
                   "expressiveness_quantized.py", "_expressiveness_quantized.py",
                   "expressiveness_quantized_model.py",
                   "expressiveness_official_validate.py"):
        assert (VARIANTS / script).exists(), script


if __name__ == "__main__":
    pure_tests()
    print("test_expressiveness_audit: OK")