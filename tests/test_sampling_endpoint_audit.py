# test-suite: unit
"""P0 sampling-endpoint coverage audit: independent regression tests.

Pure Python; does not modify production contracts or the lathe_intent planner.
"""
import importlib.util
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
VARIANTS = ROOT / "courses" / "lathe_intent" / "variants"
sys.path.insert(0, str(VARIANTS))
sys.path.insert(0, str(ROOT / "engine"))

import lathe_intent as li  # noqa: E402
from expressiveness_shared import ENDPOINT_STEPS, read_json, resolve_shapes, sample_zs  # noqa: E402


def _load_audit():
    spec = importlib.util.spec_from_file_location("expressiveness_endpoint_audit",
                                                  VARIANTS / "expressiveness_endpoint_audit.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SamplingEndpointAuditTests(unittest.TestCase):
    def setUp(self):
        self.audit = _load_audit()
        self.shapes = [(name, li.ShapeSpec(read_json(path))) for name, path in resolve_shapes()]

    def test_endpoint_steps_include_pressure_step(self):
        self.assertEqual([label for label, _ in ENDPOINT_STEPS], ["0.02", "0.01", "0.005", "0.001"])

    def test_open_grid_misses_stop_and_closed_grid_appends_exactly_one_point(self):
        for name, surface in self.shapes:
            start = surface.base_z + self.audit.BOTTOM_MARGIN
            stop = surface.top - self.audit.TOP_MARGIN
            for label, step in ENDPOINT_STEPS:
                with self.subTest(shape=name, step=label):
                    open_zs = sample_zs(surface, step, include_end=False)
                    closed_zs = sample_zs(surface, step, include_end=True)
                    self.assertAlmostEqual(open_zs[0], start, places=4)
                    self.assertLess(open_zs[-1], stop)
                    self.assertLessEqual(stop - open_zs[-1], step + 1e-6)
                    self.assertAlmostEqual(closed_zs[-1], stop, places=4)
                    self.assertEqual(len(closed_zs), len(open_zs) + 1)
                    rep = self.audit.grid_report(surface, step, include_end=True)
                    self.assertTrue(rep["covers_domain_start"])
                    self.assertTrue(rep["covers_domain_stop"])
                    self.assertEqual(rep["uncovered_tail_m"], 0.0)

    def test_boundary_counterfactuals_expose_tail_blind_spot_and_residual_risk(self):
        surface = self.shapes[2][1]
        rep10 = self.audit.counterfactual_report(surface, 0.01)
        top = rep10["top_boundary"]
        self.assertEqual(top["open_max_sampled_m"], 0.0)
        self.assertAlmostEqual(top["closed_max_sampled_m"], self.audit.DEFECT_DELTA, places=6)
        self.assertTrue(top["open_hidden"])
        self.assertTrue(top["closed_eliminates_hidden"])
        bottom = rep10["bottom_boundary"]
        self.assertAlmostEqual(bottom["open_max_sampled_m"], self.audit.DEFECT_DELTA, places=6)
        self.assertAlmostEqual(bottom["closed_max_sampled_m"], self.audit.DEFECT_DELTA, places=6)
        waist = rep10["narrow_waist_tail"]
        self.assertEqual(waist["open_max_sampled_m"], 0.0)
        self.assertGreater(waist["closed_max_sampled_m"], 0.0)
        self.assertTrue(waist["closed_eliminates_hidden"])
        local = rep10["local_extremum_inside_tail"]
        self.assertEqual(local["open_max_sampled_m"], 0.0)
        self.assertEqual(local["closed_max_sampled_m"], 0.0)
        self.assertFalse(local["closed_eliminates_hidden"],
                         "a single endpoint cannot reveal sub-step extrema; document residual risk")

    def test_real_shape_audit_reports_all_steps_and_positive_tail_gaps(self):
        result = self.audit.audit()
        self.assertEqual(set(result["shapes"]), {name for name, _ in self.shapes})
        for name, report in result["shapes"].items():
            self.assertEqual(sorted(report["steps"]), ["0.001", "0.005", "0.01", "0.02"])
            for label, step_rep in report["steps"].items():
                self.assertGreater(step_rep["open"]["uncovered_tail_m"], 0.0, f"{name}@{label}")
                self.assertEqual(step_rep["closed"]["uncovered_tail_m"], 0.0)
                self.assertFalse(step_rep["open"]["covers_domain_stop"])
                self.assertTrue(step_rep["closed"]["covers_domain_stop"])

    def test_production_entrypoint_is_mapped_and_endpoint_is_closed(self):
        sites = self.audit.scan_sampling_sites(ROOT)
        production = [s for s in sites if s["role"] == "production_lathe_intent_acceptance"]
        self.assertEqual(len(production), 1)
        self.assertIn("self.top - 0.015", production[0]["source"])
        self.assertIn("np.arange", production[0]["source"])
        self.assertNotIn("linspace", production[0]["source"])
        self.assertIn("courses/lathe_intent/variants/lathe_intent.py", production[0]["path"])
        self.assertFalse(any(s["path"].endswith("expressiveness_endpoint_audit.py") for s in sites))
        for name, surface in self.shapes:
            with self.subTest(shape=name):
                self.assertAlmostEqual(
                    surface.dense_samples()[-1], surface.top - 0.015, places=4)

    def test_shared_sampling_default_stays_end_exclusive_for_reproducibility(self):
        surface = self.shapes[0][1]
        legacy = sample_zs(surface, 0.01)
        explicit = sample_zs(surface, 0.01, include_end=True)
        stop = surface.top - 0.02
        self.assertLess(legacy[-1], stop)
        self.assertAlmostEqual(explicit[-1], stop, places=4)


if __name__ == "__main__":
    unittest.main()
