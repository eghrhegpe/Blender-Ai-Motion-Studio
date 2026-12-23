"""Negative controls for matched-time cloth pleat fidelity."""
import importlib.util
from pathlib import Path
import unittest

import numpy as np

path = Path(__file__).resolve().parents[1] / "courses/skirt/variants/cloth_shape_metrics.py"
spec = importlib.util.spec_from_file_location("cloth_shape_metrics", path)
metrics = importlib.util.module_from_spec(spec)
spec.loader.exec_module(metrics)


def ring(amplitude):
    theta = np.arange(16) * np.pi / 8
    radii = .2 + amplitude * (-1.) ** np.arange(16)
    return np.column_stack((radii*np.cos(theta), radii*np.sin(theta), np.zeros(16)))


class TestMatchedPleats(unittest.TestCase):
    def test_same_count_shallower_is_not_fidelity(self):
        m = metrics.compare_hem(ring(.01), ring(.002), range(16))
        self.assertEqual(m["retained_crests"], 8)
        self.assertAlmostEqual(m["amplitude_ratio"], .2)

    def test_misphased_same_count(self):
        m = metrics.compare_hem(ring(.01), ring(-.01), range(16))
        self.assertEqual(m["retained_crests"], 0)
        self.assertEqual(m["opposite_columns"], 16)
        self.assertAlmostEqual(m["amplitude_ratio"], -1.)

    def test_world_translation_invariant(self):
        m = metrics.compare_hem(ring(.01), ring(.01)+[.3,-.4,1.], range(16))
        self.assertEqual(m["retained_crests"], 8)
        self.assertAlmostEqual(m["amplitude_ratio"], 1.)

    def test_flat_reference_no_false_pass(self):
        m = metrics.compare_hem(ring(0.), ring(.01), range(16))
        self.assertIsNone(m["amplitude_ratio"])
        self.assertEqual(m["standing_crests"], 0)

    def test_rejects_invalid_inputs(self):
        with self.assertRaises(ValueError):
            metrics.compare_hem(ring(.01), ring(.01), [0,1,2,2])
        with self.assertRaises(ValueError):
            metrics.compare_hem(ring(.01), ring(.01)*np.nan, range(16))

if __name__ == "__main__":
    unittest.main()
