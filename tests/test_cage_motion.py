# test-suite: unit order=27
"""Rows can be split into smaller batches without changing nearest-cage choices."""
import unittest
from pathlib import Path
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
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

    def test_single_distinct_target_keeps_legacy_matvec_batch(self):
        from unittest.mock import patch
        from engine.cage_motion import _project_surface, project_surface
        triangle = np.array([
            [0.09077237214590668, -0.0671680757968015, 0.07337584908138821],
            [-0.06608916591741844, -0.07796027663566758, 0.03706338691231525],
            [0.02130565623444559, 0.18246991695949846, 0.044617810460803035],
        ])
        triangles = np.array([triangle, triangle[[1, 0, 2]]])
        normals = np.array([[0., 0., 1.], [0., 0., -1.]])
        point = [0.008320264238284898, 0.04002895684430661, 0.05005644031965126]
        pos = np.repeat(np.array([point]), 33, axis=0)
        expected = _project_surface(triangles, normals, pos)
        with patch("engine.cage_motion._project_surface", wraps=_project_surface) as kernel:
            actual = project_surface(triangles, normals, pos)
        for got, old in zip(actual, expected):
            self.assertEqual(got.tobytes(), old.tobytes())
        # The ULP-level tie depends on BLAS; the full row shape is mandatory.
        self.assertIs(kernel.call_args.args[2], pos)

    def test_float32_compaction_can_change_the_winning_normal(self):
        from unittest.mock import patch
        from engine.cage_motion import _project_surface, project_surface
        triangle = np.array([
            [-0.025993630290031433, 0.001216068398207426, 0.10431229323148727],
            [0.08489932119846344, 0.21377559006214142, 0.1611965149641037],
            [-0.18926875293254852, 0.015559330582618713, -0.11345533281564713],
        ], dtype=np.float32)
        triangles = np.array([triangle, triangle[[1, 0, 2]]])
        normals = np.array([[0., 0., 1.], [0., 0., -1.]], dtype=np.float32)
        points = np.array([
            [0.014722759835422039, 0.1322624832391739, 0.10368841141462326],
            [-0.6906715035438538, -0.6249025464057922, -0.1800190508365631],
        ], dtype=np.float32)
        pos = np.resize(points, (33, 3))
        for face_normals in (normals, normals.astype(np.float64)):
            expected = _project_surface(triangles, face_normals, pos)
            with patch("engine.cage_motion._project_surface", wraps=_project_surface) as kernel:
                actual = project_surface(triangles, face_normals, pos)
            for got, old in zip(actual, expected):
                self.assertEqual(got.tobytes(), old.tobytes())
            self.assertIs(kernel.call_args.args[2], pos)

    def test_column_major_float64_keeps_original_projection_layout(self):
        from unittest.mock import patch
        from engine.cage_motion import _project_surface, project_surface
        triangle = np.array([
            [-0.09200483159079227, -0.0660627228905684, 0.10093030367056523],
            [0.16564077551539005, 0.21743260468011874, -0.028373259676036856],
            [0.050246261031279695, -0.2568261233247059, 0.09973432002288456],
        ])
        neighbor = np.array([triangle[1], triangle[0], triangle[0]+triangle[1]-triangle[2]])
        triangles = np.array([triangle, neighbor])
        normals = np.array([[0., 0., 1.], [0., 0., -1.]])
        points = np.array([
            [0.060228889698328035, -0.16177976713230183, 0.07821883541762616],
            [-1.2366244022235653, -0.38488769023121155, -1.0229611933559863],
        ])
        pos = np.asfortranarray(np.resize(points, (33, 3)))
        expected = _project_surface(triangles, normals, pos)
        with patch("engine.cage_motion._project_surface", wraps=_project_surface) as kernel:
            actual = project_surface(triangles, normals, pos)
        for got, old in zip(actual, expected):
            self.assertEqual(got.tobytes(), old.tobytes())
        self.assertIs(kernel.call_args.args[2], pos)

    def test_row_major_course_xyz_view_still_compacts(self):
        from unittest.mock import patch
        from engine.cage_motion import _project_surface, project_surface
        rows = np.array([[0., 0., 0., 0., 0., 1., 1.],
                         [1., 0., 0., 0., 0., 1., 1.],
                         [0., 1., 0., 0., 0., 1., 1.]])
        triangles = rows[:, :3].reshape(-1, 3, 3)
        normals = rows[:, 3:6].reshape(-1, 3, 3)[:, 0]
        pos = np.tile(rows, (10, 1))[:, :3]
        expected = _project_surface(triangles, normals, pos)
        with patch("engine.cage_motion._project_surface", wraps=_project_surface) as kernel:
            actual = project_surface(triangles, normals, pos)
        for got, old in zip(actual, expected):
            self.assertEqual(got.tobytes(), old.tobytes())
        self.assertEqual(len(kernel.call_args.args[2]), 3)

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
