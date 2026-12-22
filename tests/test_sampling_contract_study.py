# test-suite: unit
"""P0 sampling-contract study tests (pure Python; no Blender)."""
import importlib.util
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
VARIANTS = ROOT / "courses" / "lathe_intent" / "variants"
sys.path.insert(0, str(VARIANTS))
sys.path.insert(0, str(ROOT / "engine"))

import lathe_intent as li  # noqa: E402
from expressiveness_shared import BUDGET, read_json, sample_zs  # noqa: E402


def _load_study():
    spec = importlib.util.spec_from_file_location("sampling_contract_study",
                                                  VARIANTS / "sampling_contract_study.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SamplingContractStudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.s = _load_study()
        cls.cases = cls.s.discover_control_c_cases()
        cls.shapes = {name: li.ShapeSpec(read_json(path))
                      for name, path in cls.s.discover_intents().items() if name in cls.cases}

    def test_discovers_all_nine_control_c_baselines_automatically(self):
        expected = {"hourglass_vase", "trumpet_lamp", "drum_vessel",
                    "blind_upper_waist", "blind_bottom_flare", "blind_short_bulge",
                    "blind_lower_sharp_waist", "blind_top_flare", "blind_wide_bulge"}
        self.assertEqual(set(self.cases), expected)
        for name, entry in self.cases.items():
            self.assertGreaterEqual(len(entry["ring_z"]), 6, name)
            self.assertEqual(len(entry["ring_z"]), len(entry["control_radii"]), name)
            self.assertTrue(entry["ring_z"] == sorted(entry["ring_z"]), name)

    def test_production_endpoint_contract_is_closed_and_keeps_legacy_open_grid(self):
        for name, surface in self.shapes.items():
            with self.subTest(shape=name):
                stop = surface.top - 0.015
                production = surface.dense_samples()
                self.assertAlmostEqual(production[-1], stop, places=4)
                self.assertTrue(all(a < b for a, b in zip(production[:-1], production[1:])))
                self.assertEqual(
                    production,
                    self.s.prototype_dense_samples(surface, include_end=True))
                legacy = self.s.prototype_dense_samples(surface, include_end=False)
                self.assertLess(legacy[-1], stop)
                self.assertEqual(len(production), len(legacy) + 1)

    def test_sampling_metadata_marks_tail_blind_spot_and_closed_coverage(self):
        surface = self.shapes["drum_vessel"]
        stop = surface.top - 0.02
        open_meta = self.s.sampling_metadata(surface, sample_zs(surface, 0.01, False), 0.02)
        closed_meta = self.s.sampling_metadata(surface, sample_zs(surface, 0.01, True), 0.02)
        self.assertFalse(open_meta["covers_stop"])
        self.assertGreater(open_meta["uncovered_tail_m"], 0.0)
        self.assertTrue(closed_meta["covers_stop"])
        self.assertEqual(closed_meta["uncovered_tail_m"], 0.0)
        self.assertAlmostEqual(closed_meta["last"], stop, places=4)

    def test_coverage_certificate_is_symmetric_and_tracks_reference_peak(self):
        surface = self.shapes["drum_vessel"]
        start = surface.base_z + 0.05
        stop = surface.top - 0.02
        ref = {"radial_max": 0.0065, "worst_z": 0.556}
        sampled = {"radial_max": 0.0064, "worst_z": 0.55}
        full = sorted(set(list(sample_zs(surface, 0.01, True)) + [round(surface.key_z, 4)]))
        good = self.s.coverage_certificate(surface, full, sampled, ref)
        self.assertTrue(good["coarse_feature_coverage_verified"])
        self.assertFalse(good["feature_coverage_verified"])
        self.assertEqual(good["reference_worst_z"], 0.556)
        self.assertEqual(good["sampled_worst_z"], 0.55)
        self.assertAlmostEqual(good["reference_peak_bracket_m"], 0.01, places=6)
        self.assertAlmostEqual(good["peak_location_delta_m"], 0.006, places=4)
        self.assertAlmostEqual(good["peak_value_delta_m"], 0.0001, places=4)
        self.assertEqual(good["declared_min_feature_half_width_m"], 0.001)
        self.assertIn("not a mathematical guarantee", good["coverage_scope"])
        # 10 mm spacing passes the coarse 20 mm rule but not the strict half-width rule.
        self.assertTrue(good["coarse_feature_coverage_verified"])
        self.assertFalse(good["declared_scale_gap_ok"])
        self.assertFalse(good["declared_scale_location_ok"])
        self.assertFalse(good["declared_scale_verified"])
        dense_peak = sorted(set(full + [round(0.556 + k * 0.001, 6) for k in range(-2, 3)]))
        strict = self.s.coverage_certificate(
            surface, dense_peak, {"radial_max": 0.0064, "worst_z": 0.556}, ref)
        self.assertEqual(strict["reference_peak_bracket_m"], 0.0)
        self.assertEqual(strict["peak_location_delta_m"], 0.0)
        self.assertTrue(strict["declared_scale_gap_ok"])
        self.assertTrue(strict["declared_scale_location_ok"])
        self.assertTrue(strict["declared_scale_verified"])
        self.assertTrue(strict["feature_coverage_verified"])
        self.assertTrue(strict["coarse_feature_coverage_verified"])
        missing_key = [z for z in full if abs(z - surface.key_z) > 0.0005]
        bad_key = self.s.coverage_certificate(surface, missing_key, sampled, ref)
        self.assertFalse(bad_key["target_key_anchored"])
        self.assertFalse(bad_key["feature_coverage_verified"])
        no_endpoint = [z for z in full if z < stop - 1e-4]
        bad_end = self.s.coverage_certificate(surface, no_endpoint, sampled, ref)
        self.assertFalse(bad_end["endpoints_covered"])
        missed = self.s.coverage_certificate(
            surface, full, {"radial_max": 0.0040, "worst_z": 0.55}, ref)
        self.assertFalse(missed["peak_consistent"])
        self.assertFalse(missed["feature_coverage_verified"])
        # P1 counterfactual: sampled_max far above reference must also fail.
        over = self.s.coverage_certificate(
            surface, full, {"radial_max": 0.0100, "worst_z": 0.55}, ref)
        self.assertFalse(over["peak_value_consistent"])
        self.assertFalse(over["peak_consistent"])
        self.assertFalse(over["feature_coverage_verified"])
        self.assertAlmostEqual(over["peak_value_delta_m"], 0.0035, places=4)
        self.assertAlmostEqual(over["peak_overestimate_m"], 0.0035, places=4)
        # Missing reference location or a peak outside the domain fails closed.
        no_location = self.s.coverage_certificate(
            surface, full, sampled, {"radial_max": 0.0065})
        self.assertFalse(no_location["peak_location_consistent"])
        self.assertFalse(no_location["reference_peak_covered"])
        self.assertFalse(no_location["feature_coverage_verified"])
        outside = self.s.coverage_certificate(
            surface, full, sampled, {"radial_max": 0.0065, "worst_z": stop + 0.05})
        self.assertFalse(outside["reference_peak_covered"])
        self.assertFalse(outside["feature_coverage_verified"])
        # Too-wide bracket around the reference peak must also fail.
        sparse = sorted(set([start, 0.55, stop] + [z for z in full if abs(z - surface.key_z) <= 0.0005]))
        wide = self.s.coverage_certificate(surface, sparse, sampled, ref)
        self.assertGreater(wide["reference_peak_bracket_m"], 0.02)
        self.assertFalse(wide["reference_peak_covered"])
        self.assertFalse(wide["feature_coverage_verified"])

    def test_geometry_failure_gates_pass_flags_but_keeps_measurement_status(self):
        contracts = {label: {"budget": {"hard_all_met": True}} for label in (
            "production_closed_0.03", "acceptance_closed_0.01",
            "acceptance_closed_0.005", "acceptance_closed_0.001")}
        substep = {
            "curvature_residual": {
                "certificate": {"coarse_feature_coverage_verified": True}},
            "curvature_residual_scale_refined": {
                "certificate": {"feature_coverage_verified": True}}}
        ok = self.s.compute_status(contracts, substep, "OK")
        self.assertTrue(ok["geometry_verified"])
        for key in ("sampled_pass", "refined_pass", "feature_coverage_verified",
                    "pressure_0.005_pass", "pressure_0.001_pass"):
            self.assertTrue(ok[key], key)
        failed = self.s.compute_status(contracts, substep, "FAIL")
        self.assertFalse(failed["geometry_verified"])
        for key in ("sampled_pass", "refined_pass", "feature_coverage_verified",
                    "pressure_0.005_pass", "pressure_0.001_pass"):
            self.assertFalse(failed[key], key)
        self.assertTrue(all(failed["measurement"].values()))
        self.assertTrue(failed["measurement"]["production_budget_pass"])
        self.assertTrue(failed["measurement"]["feature_certificate_pass"])
        missing = self.s.compute_status(contracts, substep)
        self.assertFalse(missing["geometry_verified"])
        self.assertFalse(missing["sampled_pass"])
        self.assertTrue(missing["measurement"]["production_budget_pass"])

    def test_peak_neighborhood_refine_uses_sampled_peak_only(self):
        class _Probe:
            def error(self, z):
                return 0.01 - (z - 0.049) ** 2

        zs = [0.0, 0.02, 0.04, 0.049, 0.06, 0.08, 0.1]
        refined, added, meta = self.s._peak_neighborhood_refine(
            _Probe(), 0.0, 0.1, zs, sample_step_m=0.001, radius_m=0.002,
            relative_threshold=0.5)
        self.assertGreater(added, 0)
        self.assertEqual(meta["peak_count"], 1)
        self.assertEqual(meta["peak_z"], [0.049])
        self.assertEqual(meta["sample_step_m"], 0.001)
        self.assertTrue(set(zs) <= set(refined))
        for z in (0.047, 0.048, 0.049, 0.050, 0.051):
            self.assertIn(z, refined)
        gaps = [b - a for a, b in zip(refined[:-1], refined[1:])]
        local = [b - a for a, b in zip(refined[:-1], refined[1:])
                 if 0.047 - 1e-6 <= a and b <= 0.051 + 1e-6]
        self.assertTrue(local)
        self.assertLessEqual(max(gaps), 0.02 + 1e-9)
        self.assertLessEqual(max(local), 0.001 + 1e-9)

    def test_provenance_identity_invalidates_stale_resume(self):
        prov = self.s.compute_provenance(
            self.cases, "/nonexistent/blender", blender_version_str="Blender test 9.9")
        self.assertEqual(prov["study_schema"], 3)
        for key in ("source_hashes", "planner_hash", "measurement_hash",
                    "blender_version", "sampling_config_hash"):
            self.assertIn(key, prov)
        self.assertEqual(len(prov["planner_hash"]), 64)
        self.assertEqual(len(prov["measurement_hash"]), 64)
        self.assertEqual(len(prov["sampling_config_hash"]), 64)
        sources = prov["source_hashes"]
        for required in (
            "courses/lathe_intent/variants/sampling_contract_study.py",
            "courses/lathe_intent/variants/sampling_provenance.py",
            "courses/lathe_intent/variants/lathe_intent.py",
            "courses/lathe_intent/variants/expressiveness_shared.py",
            "courses/goblet/variants/plan_vessel.py",
            "courses/goblet/variants/measure_contracts.py",
            "engine/check.py", "engine/export.py",
            "engine/scene.py", "engine/theme.py", "engine/teaching_numbers.py",
        ):
            self.assertIn(required, sources)
            self.assertEqual(len(sources[required]), 64)
        discovery = prov["dependency_discovery"]
        self.assertIn("static AST", discovery["mode"])
        self.assertIn("courses/goblet/variants/plan_vessel.py",
                      {entry["path"] for entry in discovery["dynamic_loads"]})
        self.assertIn("engine/check.py", discovery["script_references"])
        self.assertIn("engine/export.py", discovery["script_references"])
        self.assertTrue(set(discovery["runtime_files_checked"]) <= set(discovery["study_files"]))
        self.assertTrue(any(k.startswith("courses/lathe_intent/intent_") for k in sources))
        self.assertTrue(any(k.endswith("evidence.json") for k in sources))
        prev = {"geometry_check": "OK", "status": {}, "provenance": prov}
        self.assertTrue(self.s.resume_allowed(prev, prov))
        self.assertFalse(self.s.resume_allowed(
            {"geometry_check": "FAIL", "status": {}, "provenance": prov}, prov))
        self.assertFalse(self.s.resume_allowed(
            {"geometry_check": "OK", "status": {}}, prov))
        changed = dict(prov)
        changed["source_hashes"] = dict(prov["source_hashes"])
        changed["source_hashes"]["engine/scene.py"] = "0" * 64
        self.assertFalse(self.s.resume_allowed(prev, changed))
        changed_blender = dict(prov, blender_version="Blender other")
        self.assertFalse(self.s.resume_allowed(prev, changed_blender))
        self.assertEqual(prov, self.s.compute_provenance(
            self.cases, "/nonexistent/blender", blender_version_str="Blender test 9.9"))

    def test_synthetic_substep_study_exposes_fixed_grid_limits(self):
        study = self.s.synthetic_extremum_study()
        rows = {row["bump_half_width_m"]: row for row in study["rows"]}
        self.assertNotIn(0.02, rows)  # contract check: keys are half widths
        self.assertEqual(rows[0.004]["strategies"]["fixed_0.02"]["sampled_max_m"], 0.0)
        self.assertTrue(rows[0.004]["strategies"]["fixed_0.01"]["detected"])
        self.assertEqual(rows[0.0004]["strategies"]["fixed_0.001"]["sampled_max_m"], 0.0)
        self.assertFalse(rows[0.0004]["strategies"]["fixed_0.001"]["detected"])
        for row in study["rows"]:
            self.assertEqual(row["strategies"]["fixed_0.001"]["count"], 651)

    def test_real_nine_shape_evidence_records_three_level_statuses(self):
        path = VARIANTS / "sampling_contract_study_evidence.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        meta = doc["meta"]
        self.assertEqual(meta["study_schema"], 3)
        provenance = meta["provenance"]
        self.assertEqual(provenance["study_schema"], 3)
        self.assertEqual(len(provenance["planner_hash"]), 64)
        self.assertEqual(len(provenance["measurement_hash"]), 64)
        self.assertEqual(len(provenance["sampling_config_hash"]), 64)
        self.assertIn("Blender", provenance["blender_version"])
        self.assertEqual(meta["min_declared_feature_half_width_m"], 0.001)
        shapes = doc["shapes"]
        self.assertEqual(len(shapes), 9)
        for name, record in shapes.items():
            self.assertEqual(record["geometry_check"], "OK", name)
            self.assertEqual(record["provenance"], provenance, name)
            self.assertTrue(record["status"]["geometry_verified"], name)
            self.assertTrue(record["status"]["sampled_pass"], name)
            self.assertTrue(record["status"]["refined_pass"], name)
            self.assertTrue(record["status"]["feature_coverage_verified"], name)
            st = record["status"]
            for flag, measurement_key in (
                ("sampled_pass", "production_budget_pass"),
                ("refined_pass", "refined_budget_pass"),
                ("feature_coverage_verified", "feature_certificate_pass"),
                ("pressure_0.005_pass", "pressure_0.005_budget_pass"),
                ("pressure_0.001_pass", "pressure_0.001_budget_pass"),
            ):
                self.assertEqual(
                    st[flag], st["geometry_verified"] and st["measurement"][measurement_key], name)
            self.assertTrue(record["contracts"]["production_closed_matches_prototype"], name)
            self.assertTrue(record["contracts"]["production_contains_stop"], name)
            self.assertTrue(
                record["contracts"]["production_closed_0.03"]["sampling"]["covers_stop"], name)
            legacy = record["substep"]["curvature_residual"]["certificate"]
            self.assertIsNotNone(legacy["reference_worst_z"], name)
            self.assertIsNotNone(legacy["sampled_worst_z"], name)
            self.assertIsNotNone(legacy["reference_peak_bracket_m"], name)
            self.assertIsNotNone(legacy["peak_location_delta_m"], name)
            self.assertIsNotNone(legacy["peak_value_delta_m"], name)
            self.assertEqual(legacy["declared_min_feature_half_width_m"], 0.001, name)
            self.assertTrue(legacy["coarse_feature_coverage_verified"], name)
            cert = record["substep"]["curvature_residual_scale_refined"]["certificate"]
            self.assertIsNotNone(cert["reference_peak_bracket_m"], name)
            self.assertIsNotNone(cert["peak_location_delta_m"], name)
            self.assertTrue(cert["declared_scale_gap_ok"], name)
            self.assertTrue(cert["declared_scale_location_ok"], name)
            self.assertTrue(cert["declared_scale_verified"], name)
            self.assertTrue(cert["feature_coverage_verified"], name)
            self.assertTrue(cert["coarse_feature_coverage_verified"], name)
            self.assertGreater(record["substep"]["curvature_residual_scale_refined"]["peak_refinement"]["added_points"], 0, name)
        # Legacy curvature/residual grid was coarse-certified 9/9 but strict half-width only 3/9.
        aligned = sorted(n for n, r in shapes.items()
                         if r["substep"]["curvature_residual"]["certificate"]["declared_scale_verified"])
        self.assertEqual(aligned, ["blind_bottom_flare", "blind_upper_waist", "trumpet_lamp"])
        # 0.005 closed is 9/9; 0.001 closed exposes lower_sharp P95 0.0061 > 0.006
        self.assertTrue(all(r["status"]["pressure_0.005_pass"] for r in shapes.values()))
        failed = sorted(n for n, r in shapes.items() if not r["status"]["pressure_0.001_pass"])
        self.assertEqual(failed, ["blind_lower_sharp_waist"])
        m = shapes["blind_lower_sharp_waist"]["contracts"]["acceptance_closed_0.001"]["metrics"]
        self.assertGreater(m["radial_p95"], 0.006)
        self.assertLessEqual(m["radial_max"], 0.008)
        # Production endpoint closure must not erase the historical open-grid divergence.
        hist = shapes["blind_short_bulge"]["contracts"]["historical_open_0.03"]["metrics"]
        prod = shapes["blind_short_bulge"]["contracts"]["production_closed_0.03"]["metrics"]
        self.assertLess(hist["radial_max"], prod["radial_max"])


if __name__ == "__main__":
    unittest.main()
