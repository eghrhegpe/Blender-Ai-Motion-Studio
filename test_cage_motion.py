"""Rows can be split into smaller batches without changing nearest-cage choices."""
import unittest
import numpy as np
from engine.cage_motion import nearest_cage_motion


class CageMotionTest(unittest.TestCase):
    def test_preserves_first_tie_with_integer_cage_and_partial_batch(self):
        cage = np.array([[1, 0, 0], [-1, 0, 0], [0, 3, 0]])
        origins = np.array([[1, 1, 0], [-1, 2, 0], [0, 0, 1]])
        pos = np.resize(np.array([[0., 0., 0.], [0., 2.6, 0.], [-3., 0., 0.]]), (1025, 3))
        index = ((pos[:, None, :] - cage[None, :, :])**2).sum(-1).argmin(1)
        expected = (cage - origins)[index]
        result = nearest_cage_motion(pos, cage, origins)
        self.assertEqual(result.dtype, expected.dtype)
        self.assertEqual(result.tobytes(), expected.tobytes())
        np.testing.assert_array_equal(result[0], [0, -1, 0])
