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


class SurfaceCageTest(unittest.TestCase):
    def test_raw_target_identity_keeps_signed_zero_and_nan_payloads(self):
        from engine.cage_motion import _unique_targets
        raw = np.array([[0, 0, 0], [1 << 63, 0, 0], [0, 0, 0],
                        [0x7ff8000000000001, 0, 0], [0x7ff8000000000002, 0, 0]],
                       dtype=np.uint64)
        pos = raw.view(np.float64)
        compact, inverse = _unique_targets(pos)
        self.assertEqual(len(compact), 4)
        self.assertEqual(compact[inverse].view(np.uint64).tobytes(), raw.tobytes())

    def test_projects_ties_edges_and_interiors_with_exact_corner_order(self):
        from engine.cage_motion import _project_surface, project_surface
        # Coincident faces with differing normals verify that the first face
        # still wins exact ties; a separate triangle has an independent normal.
        triangles = np.array([[[0., 0., 0.], [2., 0., 0.], [0., 2., 0.]],
                              [[0., 0., 0.], [2., 0., 0.], [0., 2., 0.]],
                              [[0., 0., 3.], [2., 0., 3.], [0., 2., 3.]]])
        normals = np.array([[0., 0., 1.], [1., 0., 0.], [0., 1., 0.]])
        query = [[0.25, 0.5, 1.5], [-1., 0.5, .2], [4., 1.5, 2.75]]
        pos = np.tile(query, (11, 1))
        expected = _project_surface(triangles, normals, pos)
        actual = project_surface(triangles, normals, pos)
        for got, old in zip(actual, expected):
            self.assertEqual(got.tobytes(), old.tobytes())
        np.testing.assert_array_equal(actual[1][0], normals[0])
        np.testing.assert_array_equal(actual[1][2], normals[2])

    def test_no_duplicate_empty_single_and_varied_compact_lengths(self):
        from engine.cage_motion import _project_surface, project_surface
        rng = np.random.default_rng(422)
        triangles = rng.normal(size=(6, 3, 3))
        normals = rng.normal(size=(6, 3))
        for dtype in (np.float32, np.float64):
            for n in (0, 1, 2, 3, 7, 16, 17, 63, 64, 65):
                raw = rng.normal(size=(n, 7)).astype(dtype)[:, :3]
                for pos in (raw, np.repeat(raw, 8, axis=0)):
                    with self.subTest(corners=len(pos), distinct=n, dtype=dtype):
                        expected = _project_surface(triangles, normals, pos)
                        actual = project_surface(triangles, normals, pos)
                        for got, old in zip(actual, expected):
                            self.assertEqual(got.dtype, old.dtype)
                            self.assertEqual(got.tobytes(), old.tobytes())
