# test-suite: unit geometry order=52
"""The inverse-skinning used to author knee corrective keys must be exact where it claims to be."""
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "workbench" / "body-gt"))

import knee_corrective_math as K  # noqa: E402


def rigid(angle_deg=0.0, axis=(1.0, 0.0, 0.0), offset=(0.0, 0.0, 0.0)):
    from math import cos, sin, radians

    a = radians(angle_deg)
    c, s = cos(a), sin(a)
    x, y, z = np.array(axis, dtype=float) / np.linalg.norm(axis)
    R = np.array([
        [c + x * x * (1 - c), x * y * (1 - c) - z * s, x * z * (1 - c) + y * s],
        [y * x * (1 - c) + z * s, c + y * y * (1 - c), y * z * (1 - c) - x * s],
        [z * x * (1 - c) - y * s, z * y * (1 - c) + x * s, c + z * z * (1 - c)],
    ])
    M = np.eye(4)
    M[:3, :3] = R
    M[:3, 3] = offset
    return M


class InverseSkinTest(unittest.TestCase):
    def test_single_bone_rotation_recovers_the_delta_exactly(self):
        rest = np.array([[0.0, 0.0, 0.0], [0.1, -0.02, -0.4], [0.3, 0.1, -0.2]])
        bone_rest = np.eye(4)
        bone_pose = rigid(60.0, offset=(0.0, 0.0, 0.0))
        w = np.ones((3, 1))
        S = K.skin_matrices(w, bone_pose[None], bone_rest[None])
        delta_true = np.array([[0.0, 0.0, 0.0], [0.0, -0.01, 0.0], [0.01, 0.0, -0.005]])
        corrected = K.apply(S, rest + delta_true)
        got = K.rest_delta(corrected, rest, S)
        self.assertLess(float(np.abs(got - delta_true).max()), 1e-12)

    def test_two_bones_with_one_transform_behave_like_one_bone(self):
        rest = np.array([[0.1, 0.0, -0.4], [0.2, 0.05, -0.3]])
        pose = rigid(45.0, offset=(0.05, -0.02, 0.0))
        rest_m = np.stack([np.eye(4), np.eye(4)])
        w = np.array([[0.7, 0.3], [0.2, 0.8]])
        S = K.skin_matrices(w, np.stack([pose, pose]), rest_m)
        delta = np.array([[0.0, -0.008, 0.0], [0.004, 0.0, 0.003]])
        got = K.rest_delta(K.apply(S, rest + delta), rest, S)
        self.assertLess(float(np.abs(got - delta).max()), 1e-12)

    def test_non_orthogonal_rest_matrix_is_handled(self):
        """A shear/scale rest matrix catches an A @ B^T index bug that rotations hide."""
        rest_bone = np.eye(4)
        rest_bone[:3, :3] = np.array([[1.0, 0.2, 0.0], [0.0, 1.0, 0.1], [0.0, 0.0, 1.5]])
        pose_bone = rigid(25.0, offset=(0.02, 0.0, 0.0)) @ rest_bone      # rigid motion of that frame
        rest = np.array([[0.1, 0.02, -0.4], [0.11, -0.03, -0.35]])
        w = np.ones((2, 1))
        S = K.skin_matrices(w, pose_bone[None], rest_bone[None])
        # the LBS prediction of the rest mesh must equal the posed mesh, exactly
        expected = K.apply(np.stack([pose_bone @ np.linalg.inv(rest_bone)] * 2), rest)
        self.assertLess(float(np.abs(K.apply(S, rest) - expected).max()), 1e-12)

    def test_skin_matrix_is_pose_times_inverse_rest(self):
        rest_bone = np.eye(4)
        rest_bone[:3, :3] = np.array([[1.0, 0.3, 0.0], [0.1, 1.0, 0.0], [0.0, 0.0, 2.0]])
        pose_bone = rigid(40.0, offset=(0.1, -0.05, 0.2))
        S = K.skin_matrices(np.ones((1, 1)), pose_bone[None], rest_bone[None])[0]
        self.assertLess(float(np.abs(S - pose_bone @ np.linalg.inv(rest_bone)).max()), 1e-12)

    def test_blend_matrix_rejects_shape_mismatch(self):
        with self.assertRaises(ValueError):
            K.blend_matrices(np.ones((3, 2)), np.stack([np.eye(4)] * 3))

    def test_ramp_is_a_plateau_past_the_authored_angle(self):
        self.assertEqual(K.ramp(0.0, 60.0), 0.0)
        self.assertAlmostEqual(K.ramp(30.0, 60.0), 0.5, places=12)
        self.assertEqual(K.ramp(60.0, 60.0), 1.0)
        self.assertEqual(K.ramp(120.0, 60.0), 1.0)   # clamped, never overshoots
        self.assertLess(K.ramp(10.0, 60.0), K.ramp(20.0, 60.0))

    def test_ramp_rejects_zero_angle(self):
        with self.assertRaises(ValueError):
            K.ramp(10.0, 0.0)


if __name__ == "__main__":
    unittest.main()