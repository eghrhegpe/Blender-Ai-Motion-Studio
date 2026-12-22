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

    def test_prototype_matches_legacy_and_only_closed_variant_appends_stop(self):
        for name, surface in self.shapes.items():
            with self.subTest(shape=name):
                legacy = surface.dense_samples()
                self.assertEqual(self.s.prototype_dense_samples(surface, include_end=False), legacy)
                self.assertLess(legacy[-1], surface.top - 0.015)
                closed = self.s.prototype_dense_samples(surface, include_end=True)
                self.assertAlmostEqual(closed[-1], surface.top - 0.015, places=4)
                self.assertEqual(len(closed), len(legacy) + 1)
                # production entry stays end-exclusive until contract upgrade is approved
                self.assertLess(surface.dense_samples()[-1], surface.top - 0.015)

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

    def test_coverage_certificate_requires_endpoints_key_anchor_and_peak_consistency(self):
        surface = self.shapes["drum_vessel"]
        start = surface.base_z + 0.05
        stop = surface.top - 0.02
        ref = {"radial_max": 0.0065}
        full = sorted(set(list(sample_zs(surface, 0.01, True)) + [round(surface.key_z, 4)]))
        good = self.s.coverage_certificate(
            surface, full, {"radial_max": 0.0064, "worst_z": 0.55}, ref)
        self.assertTrue(good["feature_coverage_verified"])
        missing_key = [z for z in full if abs(z - surface.key_z) > 0.0005]
        bad_key = self.s.coverage_certificate(
            surface, missing_key, {"radial_max": 0.0064, "worst_z": 0.55}, ref)
        self.assertFalse(bad_key["target_key_anchored"])
        self.assertFalse(bad_key["feature_coverage_verified"])
        no_endpoint = [z for z in full if z < stop - 1e-4]
        bad_end = self.s.coverage_certificate(
            surface, no_endpoint, {"radial_max": 0.0064, "worst_z": 0.55}, ref)
        self.assertFalse(bad_end["endpoints_covered"])
        missed = self.s.coverage_certificate(
            surface, full, {"radial_max": 0.0040, "worst_z": 0.55}, ref)
        self.assertFalse(missed["peak_consistent"])
        self.assertFalse(missed["feature_coverage_verified"])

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
        shapes = doc["shapes"]
        self.assertEqual(len(shapes), 9)
        for name, record in shapes.items():
            self.assertEqual(record["geometry_check"], "OK", name)
            self.assertTrue(record["status"]["sampled_pass"], name)
            self.assertTrue(record["status"]["refined_pass"], name)
            self.assertTrue(record["status"]["feature_coverage_verified"], name)
            self.assertTrue(record["contracts"]["production_prototype_matches_open"], name)
            self.assertTrue(record["contracts"]["production_closed_0.03"]["sampling"]["covers_stop"], name)
        # 0.005 closed is 9/9; 0.001 closed exposes lower_sharp P95 0.0061 > 0.006
        self.assertTrue(all(r["status"]["pressure_0.005_pass"] for r in shapes.values()))
        failed = sorted(n for n, r in shapes.items() if not r["status"]["pressure_0.001_pass"])
        self.assertEqual(failed, ["blind_lower_sharp_waist"])
        m = shapes["blind_lower_sharp_waist"]["contracts"]["acceptance_closed_0.001"]["metrics"]
        self.assertGreater(m["radial_p95"], 0.006)
        self.assertLessEqual(m["radial_max"], 0.008)


if __name__ == "__main__":
    unittest.main()
