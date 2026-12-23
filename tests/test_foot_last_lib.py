"""Pure geometry gates for the Anny foot-last experiment."""
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "workbench" / "body-gt" / "foot_last"))

from foot_last_lib import (  # noqa: E402
    circular_gaussian_smooth,
    heel_weight,
    lower_envelope,
    pitch_transform,
    rings_to_quads,
    sample_outer_radii,
    section_segments,
)


class FootLastGeometryTests(unittest.TestCase):
    def test_circular_smooth_preserves_mean_and_closes_seam(self):
        values = np.array([1.0, 2.0, 3.0, 2.0, 1.0, 0.5, 0.8, 1.2])
        smoothed = circular_gaussian_smooth(values, 1.0)
        self.assertEqual(smoothed.shape, values.shape)
        self.assertAlmostEqual(smoothed.mean(), values.mean(), places=8)
        self.assertLess(abs(smoothed[0] - smoothed[-1]), 0.5)

    def test_section_segments_and_outer_radius(self):
        v = np.array([
            [0.0, 0.0, 0.0],
            [1.0, 0.0, 1.0],
            [0.0, 1.0, 1.0],
        ])
        tri = np.array([[0, 1, 2]])
        segments = section_segments(v, tri, 0.5)
        self.assertEqual(segments.shape, (1, 2, 2))
        square = np.array([
            [[-0.5, -0.5], [0.5, -0.5]],
            [[0.5, -0.5], [0.5, 0.5]],
            [[0.5, 0.5], [-0.5, 0.5]],
            [[-0.5, 0.5], [-0.5, -0.5]],
        ])
        radii = sample_outer_radii(square, (0.0, 0.0), count=16, smooth_sigma=0.5)
        self.assertEqual(radii.shape, (16,))
        self.assertTrue(np.all(np.isfinite(radii)))
        self.assertGreater(radii.max(), 0.6)

    def test_pitch_raises_negative_y_heel_for_negative_angle(self):
        v = np.array([[0.0, -1.0, 0.0], [0.0, 1.0, 0.0]])
        out = pitch_transform(v, -10.0, 0.0, 0.0)
        self.assertGreater(out[0, 2], 0.0)
        self.assertLess(out[1, 2], 0.0)

    def test_heel_weight_is_unity_at_heel_and_zero_at_toe(self):
        y = np.array([0.18, 0.06, -0.06])
        w = heel_weight(y, 0.18, -0.06)
        np.testing.assert_allclose(w, [0.0, 0.5, 1.0], atol=1e-6)

    def test_lower_envelope_interpolates_bins(self):
        y = np.array([0.0, 0.0, 0.1, 0.1])
        z = np.array([0.02, 0.01, 0.03, 0.02])
        q = np.array([0.05])
        self.assertAlmostEqual(lower_envelope(y, z, q)[0], 0.015, places=6)

    def test_ring_quad_count(self):
        faces = rings_to_quads(22, 32)
        self.assertEqual(faces.shape, (21 * 32, 4))
        self.assertEqual(int(faces[:, 0].min()), 0)
        self.assertEqual(int(faces[:, 3].max()), 22 * 32 - 1)


if __name__ == "__main__":
    unittest.main()
