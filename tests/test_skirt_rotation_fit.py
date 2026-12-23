import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "courses/skirt/variants"))
import real_body_rotation as rotation


class RotationFit(unittest.TestCase):
    def setUp(self):
        self.xyz = np.array([[.12,.09,0], [.12,.09,-.2], [.15,.1,-.4],
                             [.04,.13,-.32], [-.12,.09,-.4], [-.15,.1,-.2]])
        self.w = np.array([[0,0], [1,0], [.9,0], [.5,.5], [0,1], [0,.7]])
        self.pivots = np.array([[.12,.09,0], [-.12,.09,0]])
        self.axes = np.array([[0,1,0], [0,-1,0]])

    def test_recovers_mixed_finite_rotations(self):
        truth = np.radians([27, -16])
        moving = rotation.deform(self.xyz, self.w, self.pivots, self.axes, truth)
        report = rotation.fit(self.xyz, self.w, self.pivots, self.axes, moving-self.xyz)
        np.testing.assert_allclose(report["radians"], truth, atol=1e-8)
        self.assertLess(report["fitted_rms_mm"], 1e-5)

    def test_exact_seam_and_absolute_zero(self):
        angles = np.radians([32, 35])
        active = rotation.deform(self.xyz, self.w, self.pivots, self.axes, rotation.pose_angles(angles, 50))
        self.assertGreater(np.linalg.norm(active-self.xyz), .1)
        np.testing.assert_array_equal(active[0], self.xyz[0])
        for degree in (0, 10, -50):
            np.testing.assert_array_equal(self.xyz, rotation.deform(
                self.xyz, self.w, self.pivots, self.axes, rotation.pose_angles(angles,degree)))

    def test_saturates_excessive_teacher_angle(self):
        target = rotation.deform(self.xyz, self.w, self.pivots, self.axes, np.radians([50,0]))
        report = rotation.fit(self.xyz, self.w, self.pivots, self.axes, target-self.xyz, cap_deg=20)
        self.assertAlmostEqual(report["radians"][0], np.radians(20), places=7)
        self.assertTrue(report["capped"])
        self.assertGreater(report["fitted_rms_mm"], 30)

    def test_unobserved_bone_stays_zero(self):
        weights = self.w.copy()
        weights[:, 1] = 0
        target = rotation.deform(self.xyz, weights, self.pivots, self.axes, np.radians([19,0]))
        report = rotation.fit(self.xyz, weights, self.pivots, self.axes, target-self.xyz)
        self.assertEqual(report["radians"][1], 0)
        self.assertEqual(report["observable_rank"], 1)

    def test_invalid_input(self):
        for weights in (self.w*2, self.w-.1, self.w*np.nan):
            with self.assertRaises(ValueError):
                rotation.fit(self.xyz, weights, self.pivots, self.axes, self.xyz)
        with self.assertRaises(ValueError):
            rotation.fit(self.xyz, self.w, self.pivots, self.axes*0, self.xyz)


if __name__ == "__main__":
    unittest.main()
