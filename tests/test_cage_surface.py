# test-suite: unit order=28
"""Chunked closest-point-on-cage search matches the reference loop bit for bit."""
import unittest
import warnings
import numpy as np
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engine.cage_motion import project_surface
from engine.cage_surface import closest_cage_surface


def reference_cage_surface(A, N, P):
    """Original film.cage loop kept as the correctness oracle."""
    nz = N[:, 0]/np.maximum(np.linalg.norm(N[:, 0], axis=1, keepdims=True), 1e-9)
    best = np.full(len(P), 1e9)
    BP = np.zeros_like(P)
    BN = np.zeros_like(P)
    for k in range(len(A)):
        a0, b, c = A[k]
        ab = b-a0; ac = c-a0; ap = P-a0
        d1 = ab@ab; d2 = ab@ac; d3 = ac@ac; det = d1*d3-d2*d2
        r1 = ap@ab; r2 = ap@ac
        s = (d3*r1-d2*r2)/det; t = (d1*r2-d2*r1)/det
        q = a0+s[:, None]*ab+t[:, None]*ac
        d = np.where((s >= 0) & (t >= 0) & (s+t <= 1), np.linalg.norm(P-q, axis=1), 1e9); Q = q
        for S0, E0 in ((a0, b), (b, c), (c, a0)):
            dv = E0-S0; tt = np.clip(((P-S0)@dv)/(dv@dv), 0, 1)
            Qe = S0+tt[:, None]*dv; de = np.linalg.norm(P-Qe, axis=1)
            m = de < d; d = np.where(m, de, d); Q = np.where(m[:, None], Qe, Q)
        m = d < best; best = np.where(m, d, best); BP[m] = Q[m]; BN[m] = nz[k]
    return BP, BN


def assert_matches(test, A, N, P, divisions=None):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        expected_p, expected_n = reference_cage_surface(A, N, P)
        if divisions is None:
            got_p, got_n = closest_cage_surface(A, N, P)
        else:
            got_p, got_n = closest_cage_surface(A, N, P, divisions=divisions)
    test.assertEqual(got_p.dtype, expected_p.dtype)
    test.assertEqual(got_n.dtype, expected_n.dtype)
    test.assertEqual(got_p.tobytes(), expected_p.tobytes())
    test.assertEqual(got_n.tobytes(), expected_n.tobytes())
    return got_p, got_n


class CageSurfaceTest(unittest.TestCase):
    def test_grid_cell_rounding_cannot_drop_closer_face(self):
        lo, hi = -6.142908764913047, 38.633007783199865
        p, t = 5.05107037211518, 6.4503177642437075
        e = np.nextafter(t-p, np.inf)
        A = np.array([[[t, 0, 0], [t, .2, 0], [t, 0, .2]],
                      [[p, e, 0], [p+.2, e, 0], [p, e, .2]],
                      [[lo, 4, 0], [lo, 4.2, 0], [lo, 4, .2]],
                      [[hi, 4, 0], [hi, 4.2, 0], [hi, 4, .2]]])
        N = np.repeat(np.array([[-1., 0, 0], [0, -1, 0], [1, 0, 0], [1, 0, 0]])[:, None, :], 3, axis=1)
        P = np.array([[p, 0, 0], [p, 0, .1]])
        assert_matches(self, A, N, P)

    def test_candidate_percentile_counts_dense_and_empty_once(self):
        A = np.array([[[0., 0, 0], [32, 32, 0], [0, 0, 32]],
                      [[0., 0, 0], [.4, 0, 0], [0, .4, 0]],
                      [[31., 31, 31], [31.4, 31, 31], [31, 31.4, 31]]])
        N = np.tile([0., 0, 1], (3, 3, 1))
        P = np.array([[.2, .2, .1], *[[20+i*.01, 20, 20] for i in range(9)]])
        stats = {}
        closest_cage_surface(A, N, P, stats=stats)
        self.assertEqual(stats["mode"], "spatial")
        self.assertEqual(stats["dense_triangles"], 1)
        self.assertEqual(stats["candidate_tests"], 11)
        self.assertEqual(stats["candidate_p50"], 1)
        self.assertEqual(stats["candidate_p90"], 10)

    def test_nonfinite_surface_does_not_hide_valid_projection(self):
        A = np.array([[[0., 0, 0], [1, 0, 0], [0, 1, 0]],
                      [[np.nan, 1, 1], [np.nan, 2, 1], [np.nan, 1, 2]]])
        N = np.tile([0., 0, 1], (2, 3, 1))
        P = np.array([[.3, .2, .12], [.2, .1, .1]])
        assert_matches(self, A, N, P)

    def test_finite_cell_extent_overflow_keeps_the_local_triangle(self):
        A = np.array([[[-1e308, 0, 0], [-1e308, 1, 0], [-1e308, 0, 1]],
                      [[1e308, 0, 0], [1e308, 1, 0], [1e308, 0, 1]]])
        N = np.repeat(np.array([[-1., 0, 0], [1., 0, 0]])[:, None, :], 3, axis=1)
        P = np.array([[1e308, .2, .3], [1e308, 1., 0.]])
        assert_matches(self, A, N, P)

    def test_coarse_coordinate_spacing_uses_legacy_projection(self):
        x = 1e15
        A = np.array([[[x, 0, 0], [x+1, 0, 0], [x, 1, 0]]])
        N = np.tile([0., 0, 1], (1, 3, 1))
        P = np.array([[x+.25, .25, .1], [x+.5, .25, .3]])
        stats = {}
        actual = closest_cage_surface(A, N, P, stats=stats)
        expected = reference_cage_surface(A, N, P)
        for got, old in zip(actual, expected):
            self.assertEqual(got.tobytes(), old.tobytes())
        self.assertEqual(stats["fallback_reason"], "unsafe_grid")

    def test_finite_far_minority_never_casts_unrepresentable_cell_index(self):
        A = np.array([[[0., 0, 0], [1, 0, 0], [0, 1, 0]]])
        N = np.tile([0., 0, 1], (1, 3, 1))
        P = np.array([[.3, .2, .12], [1e30, .1, .1]])
        stats = {}
        with np.errstate(invalid="raise"):
            expected = reference_cage_surface(A, N, P)
            actual = closest_cage_surface(A, N, P, stats=stats)
        for got, old in zip(actual, expected):
            self.assertEqual(got.tobytes(), old.tobytes())
        self.assertEqual(stats["mode"], "delegated")
        self.assertEqual(stats["fallback_reason"], "unsafe_grid")
        closest_cage_surface(A, N, P[:1], stats=stats)
        self.assertEqual(stats["mode"], "spatial")
        self.assertIsNone(stats["fallback_reason"])

    def test_matches_reference_bytes_and_is_chunk_independent(self):
        rng = np.random.default_rng(7)
        count = 25
        centres = rng.normal(size=(count, 1, 3))
        offsets = np.array([[[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]]])
        A = centres + offsets
        N = np.repeat(np.array([[[0., 0., 2.], [0., 0., 2.], [0., 0., 2.]]]), count, axis=0)
        P = rng.normal(size=(37, 3))*2
        P[0] = A[3, 1]  # exact vertex tie across triangles
        P[1] = (A[4, 0]+A[4, 1])/2  # exact edge tie
        P[2] = A[2].mean(0)  # interior projection
        assert_matches(self, A, N, P)
        for divisions in (3, 8, 64):
            assert_matches(self, A, N, P, divisions=divisions)

    def test_duplicate_targets_are_deduplicated_without_changing_bytes(self):
        rng = np.random.default_rng(11)
        A = rng.normal(size=(12, 3, 3))
        N = np.repeat(np.array([[[0., 0., 1.], [0., 0., 0.], [0., 0., 0.]]]), 12, axis=0)
        base = rng.normal(size=(9, 3))
        P = np.repeat(base, 5, axis=0)
        P[3] = np.array([1.5, -1.5, 2.5])
        P[4] = P[3]
        stats = {}
        expected_p, expected_n = assert_matches(self, A, N, P)
        got_p, got_n = closest_cage_surface(A, N, P, stats=stats)
        self.assertEqual(got_p.tobytes(), expected_p.tobytes())
        self.assertEqual(got_n.tobytes(), expected_n.tobytes())
        self.assertLess(stats["points_unique"], stats["points_total"])
        self.assertEqual(stats["cell_entries"], stats["points_unique"])

    def test_equidistant_candidates_keep_first_triangle_normal_and_position(self):
        # Query at the origin is exactly 1 m from triangle 0 (+X plane) and 1 m from
        # triangle 1 (-X plane), with distinct normals.  Triangle 0 must win.
        A = np.array([[[1., -1., -1.], [1., 1., -1.], [1., 0., 1.]],
                      [[-1., -1., 1.], [-1., 1., 1.], [-1., 0., -1.]],
                      [[0., 1., -1.], [1., 1., 1.], [-1., 1., 1.]]])
        N = np.array([[[7., 0., 0.], [0., 0., 0.], [0., 0., 0.]],
                      [[-3., 0., 0.], [0., 0., 0.], [0., 0., 0.]],
                      [[0., 5., 0.], [0., 0., 0.], [0., 0., 0.]]])
        P = np.array([[0., 0., 0.], [0., 0., 0.], [1e-12, 0., 0.], [-1e-12, 0., 0.]])
        expected_p, expected_n = assert_matches(self, A, N, P)
        np.testing.assert_array_equal(expected_n[0], [1., 0., 0.])
        np.testing.assert_array_equal(expected_p[0], [1., 0., 0.])
        got_p, got_n = closest_cage_surface(A, N, P)
        self.assertEqual(got_n.tobytes(), expected_n.tobytes())

    def test_long_skinny_triangles_and_multiscale_clusters(self):
        rng = np.random.default_rng(23)
        long_tris = []
        normals = []
        for j in range(24):
            y = j*1e-4
            long_tris.append([[0., y, 0.], [120., y, 0.], [0., y+1e-5, 0.]])
            normals.append([0., 0., 1.])
        # Dense local cluster near (1, 1, 1), scale ~1e-3.
        centres = np.array([1., 1., 1.]) + rng.normal(scale=1e-3, size=(40, 1, 3))
        offsets = np.array([[[0., 0., 0.], [1e-3, 0., 0.], [0., 1e-3, 0.]]])
        cluster = centres + offsets
        normals += [[0., 0., 1.]]*len(cluster)
        # Far-scale coarse triangles around 800 m.
        far_centres = np.array([800., -400., 300.]) + rng.normal(scale=30., size=(8, 1, 3))
        far_offsets = np.array([[[0., 0., 0.], [80., 0., 0.], [0., 60., 0.]]])
        far = far_centres + far_offsets
        normals += [[0., 0., 1.]]*len(far)
        A = np.concatenate([np.array(long_tris), cluster, far])
        N = np.repeat(np.array(normals)[:, None, :], 3, axis=1)
        P = np.concatenate([
            np.stack([rng.uniform(0, 120, 60), rng.uniform(-0.01, 0.01, 60),
                      rng.uniform(-0.02, 0.02, 60)], axis=1),
            rng.normal(scale=2e-3, size=(60, 3)) + np.array([1., 1., 1.]),
            rng.normal(scale=40., size=(30, 3)) + np.array([800., -400., 300.]),
            np.array([[5000., -5000., 5000.], [1.0005, 1.0005, 1.0005]]),
        ])
        stats = {}
        expected_p, expected_n = assert_matches(self, A, N, P)
        got_p, got_n = closest_cage_surface(A, N, P, stats=stats)
        self.assertEqual(got_p.tobytes(), expected_p.tobytes())
        self.assertEqual(got_n.tobytes(), expected_n.tobytes())
        T, U = stats["triangles"], stats["points_unique"]
        self.assertLessEqual(stats["candidate_tests"], T*U)
        self.assertLessEqual(stats["fallback_tests"], T*U)
        self.assertEqual(stats["fallback_tests"], stats["fallback_points"]*T)
        self.assertGreater(stats["fallback_points"], 0)
        self.assertGreater(stats["candidate_tests"], 0)

    def test_degenerate_and_zero_area_triangles_match_oracle(self):
        A = np.array([
            [[0., 0., 0.], [0., 0., 0.], [0., 0., 0.]],           # point degenerate
            [[0., 0., 0.], [2., 0., 0.], [4., 0., 0.]],           # collinear
            [[0., 0., 1.], [0., 0., 1.], [1., 0., 1.]],           # repeated vertex
            [[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]],           # healthy triangle
            [[0., 0., 2.], [2., 0., 2.], [1., 0., 2.]],           # zero-area far
        ])
        N = np.repeat(np.array([[[0., 0., 1.], [0., 0., 0.], [0., 0., 0.]]]),
                      len(A), axis=0)
        N[3] = [[0., 0., 4.], [0., 0., 0.], [0., 0., 0.]]
        rng = np.random.default_rng(31)
        P = np.concatenate([rng.normal(scale=2., size=(25, 3)),
                            np.array([[0., 0., 0.], [1., 0., 0.], [2., 0., 0.]])])
        stats = {}
        expected_p, expected_n = assert_matches(self, A, N, P)
        got_p, got_n = closest_cage_surface(A, N, P, stats=stats)
        self.assertEqual(got_p.tobytes(), expected_p.tobytes())
        self.assertEqual(got_n.tobytes(), expected_n.tobytes())
        # All-degenerate cage must produce the same zero result, not crash.
        A0 = A[:2].copy()
        assert_matches(self, A0, N[:2], P)
        self.assertEqual(closest_cage_surface(A0, N[:2], P)[0].tobytes(),
                         reference_cage_surface(A0, N[:2], P)[0].tobytes())

    def test_continuous_modifier_sequence_and_rebuilt_index_stats(self):
        rng = np.random.default_rng(41)
        base_centres = rng.normal(size=(20, 1, 3))
        offsets = np.array([[[0., 0., 0.], [0.2, 0., 0.], [0., 0.2, 0.]]])
        prev = None
        for step in range(5):
            u = step/4
            A = base_centres*(1+0.3*u) + offsets
            N = np.repeat(np.array([[[0., 0., 1.], [0., 0., 0.], [0., 0., 0.]]]), len(A), axis=0)
            P = np.resize(base_centres[:, 0, :], (30, 3))*(1+0.3*u) + rng.normal(scale=0.05, size=(30, 3))
            stats = {}
            expected_p, expected_n = assert_matches(self, A, N, P)
            got_p, got_n = closest_cage_surface(A, N, P, stats=stats)
            self.assertEqual(got_p.tobytes(), expected_p.tobytes())
            self.assertEqual(got_n.tobytes(), expected_n.tobytes())
            for key in ("index_build_s", "search_s", "total_s"):
                self.assertGreaterEqual(stats[key], 0.0)
            self.assertAlmostEqual(stats["total_s"], stats["index_build_s"] + stats["search_s"], places=6)
            self.assertGreaterEqual(stats["max_candidates_per_triangle"], 1)
            if prev is not None:
                self.assertEqual(stats["triangles"], len(A))
            prev = (got_p, got_n)

    def test_index_span_guard_and_far_fallback_counters(self):
        # One triangle spanning the whole cubic bounding box with divisions=100
        # triggers the cell-enumeration guard instead of looping millions of cells.
        A = np.array([[[0., 0., 0.], [100., 0., 0.], [0., 100., 100.]],
                      [[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]]])
        N = np.repeat(np.array([[[0., 0., 1.], [0., 0., 0.], [0., 0., 0.]]]), 2, axis=0)
        P = np.array([[0.2, 0.2, -0.1], [1e4, -1e4, 1e4]])
        stats = {}
        assert_matches(self, A, N, P, divisions=100)
        got_p, got_n = closest_cage_surface(A, N, P, divisions=100, stats=stats)
        self.assertEqual(got_p.tobytes(), reference_cage_surface(A, N, P)[0].tobytes())
        self.assertGreaterEqual(stats["dense_triangles"], 1)
        self.assertGreaterEqual(stats["fallback_points"], 1)
        self.assertEqual(stats["fallback_tests"], stats["fallback_points"]*stats["triangles"])
        self.assertLessEqual(stats["candidate_tests"], stats["triangles"]*stats["points_unique"])
        self.assertLessEqual(stats["fallback_tests"], stats["triangles"]*stats["points_unique"])


    def test_single_row_batches_match_full_array_rounding(self):
        # NumPy's 1-row matvec rounding differs by one ULP from a >=2-row batch.
        # This triangle/target pair reproduces that rounding split; the spatial
        # search must match the two-row reference even when the fallback batch
        # has only one point (or one unique duplicated target).
        rng = np.random.default_rng(1977)
        a0 = np.array([-119.1, 300.7, -1660.3])
        tri = np.array([[a0, a0 + [1900.3, -270.2, 50.4], a0 + [-1200.9, 2100.6, -90.1]]])
        far = np.array([[5117.76410602, 3142.17550458, -10310.28777063]])
        near = tri.mean(axis=1)  # one row, shape (1,3)
        for P in (np.vstack([far, near]), np.vstack([far, far])):
            N = np.array([[[0., 0., 1.], [0., 0., 0.], [0., 0., 0.]]])
            stats = {}
            assert_matches(self, tri, N, P)
            got_p, got_n = closest_cage_surface(tri, N, P, stats=stats)
            self.assertEqual(stats["points_total"], 2)
            self.assertTrue(stats["points_unique"] in (1, 2))
        # A genuinely single-target call keeps the one-row reference path.
        N = np.array([[[0., 0., 1.], [0., 0., 0.], [0., 0., 0.]]])
        assert_matches(self, tri, N, far)

    def test_adaptive_full_scan_for_widely_spread_targets(self):
        rng = np.random.default_rng(53)
        centres = np.array([1., 1., 1.]) + rng.normal(scale=1e-3, size=(100, 1, 3))
        A = centres + np.array([[[0., 0., 0.], [2e-3, 0., 0.], [0., 2e-3, 0.]]])
        N = np.repeat(np.array([[[0., 0., 1.], [0., 0., 0.], [0., 0., 0.]]]), len(A), axis=0)
        P = np.array([1., 1., 1.]) + rng.normal(scale=4e-3, size=(200, 3))
        stats = {}
        assert_matches(self, A, N, P)
        got_p, got_n = closest_cage_surface(A, N, P, stats=stats)
        self.assertEqual(stats["mode"], "full_scan")
        self.assertEqual(stats["candidate_tests"], len(A)*stats["points_unique"])
        self.assertEqual(stats["fallback_points"], 0)


    def test_film_wires_spatial_cage(self):
        from pathlib import Path
        source = (Path(__file__).resolve().parent.parent / "engine" / "film.py").read_text()
        self.assertIn("from cage_surface import closest_cage_surface", source)
        self.assertIn("return closest_cage_surface(A,N,P)", source)


    def test_non_float64_and_non_row_major_inputs_delegate_to_full_batch(self):
        from engine.cage_motion import project_surface
        x0 = [-.4035171927590659, -.2245579393998227, 1.8058984585637645]
        x1 = [-1.0866306352208048, -.7378914103478548, 1.2864326056604978]
        A = np.array([[x0, x1, [-.25883901334108467, -.4881914648946394, 1.7362953810265636]],
                      [x1, x0, [-1.1511552873851505, -.8485658290710154, 1.679139719439885]]],
                     dtype=np.float32)
        N = np.array([[[-.10121902479422368, -.12270217177022215, .25435975716016324],
                       [0., 0., 0.], [0., 0., 0.]],
                      [[.2590812870989689, -.3017818618429059, -.04248051950919218],
                       [0., 0., 0.], [0., 0., 0.]]], dtype=np.float32)
        p = [-.5280865331062558, -.16295582325806943, 1.5501580283981253]
        q = [-.5369670078582583, -.16962915838039383, 1.5434049723103829]
        P = np.array([p, q, p, p, p, q, p], dtype=np.float32)
        stats = {}
        got = closest_cage_surface(A, N, P, stats=stats)
        exp = project_surface(A, N[:, 0], P)
        self.assertEqual(got[0].tobytes(), exp[0].tobytes())
        self.assertEqual(got[1].tobytes(), exp[1].tobytes())
        self.assertEqual(stats["mode"], "delegated")
        # Fortran-ordered float64 views also take the original-batch path.
        A64 = np.asfortranarray(np.arange(2*3*3, dtype=np.float64).reshape(2, 3, 3))/10
        N64 = np.asfortranarray(np.tile(np.array([[[0., 0., 1.], [0., 0., 0.], [0., 0., 0.]]]), (2, 1, 1)))
        P64 = np.asfortranarray(np.ones((2, 3))*0.3)
        exp64 = project_surface(A64, N64[:, 0], P64)
        got64 = closest_cage_surface(A64, N64, P64)
        self.assertEqual(got64[0].tobytes(), exp64[0].tobytes())
        self.assertEqual(got64[1].tobytes(), exp64[1].tobytes())

    def test_empty_and_invalid_inputs(self):
        A = np.zeros((0, 3, 3)); N = np.zeros((0, 3, 3)); P = np.zeros((4, 3))
        p, n = closest_cage_surface(A, N, P)
        self.assertEqual((p.shape, n.shape), ((4, 3), (4, 3)))
        self.assertEqual(p.tobytes(), np.zeros_like(P).tobytes())
        Ap = np.array([[[0., 0., 0.], [1., 0., 0.], [0., 1., 0.]]])
        Np = np.array([[[0., 0., 1.], [0., 0., 0.], [0., 0., 0.]]])
        p, n = closest_cage_surface(Ap, Np, np.zeros((0, 3)))
        self.assertEqual(p.shape, (0, 3))
        with self.assertRaises(ValueError):
            closest_cage_surface(Ap, Np, P[:1], divisions=0)


class FullBatchCageTest(unittest.TestCase):
    def compare_full_batch(self, triangles, normals, targets):
        expected = reference_cage_surface(triangles, normals[:, None, :], targets)
        actual = project_surface(triangles, normals, targets)
        self.assertTrue(np.all(np.linalg.norm(expected[1], axis=1) > 0))
        np.testing.assert_array_equal(actual[1], expected[1])
        self.assertEqual(actual[0].tobytes(), expected[0].tobytes())

    def test_shared_edge_projection_matches_reference_batch(self):
        # Faces share their first edge in opposite corner order. The query lies
        # outside both faces, so rounding in the two edge projections can decide
        # which face supplies the normal. No absolute normal is baked into the test:
        # the earlier full-batch kernel remains the oracle on each platform.
        x0 = [2.2853206549724097, .4329287561744052, .269419436774903]
        x1 = [1.4136640129780549, .8683103856476857, .4944917255718949]
        triangles = np.array([[x0, x1, [1.467809440531577, .9599088480584095, .2047716730286761]],
                              [x1, x0, [1.3050579661360546, .5043549546672083, .3341214334084519]]])
        normals = np.array([[-.14675506415241787, -.2403497728108872, -.10341633263355748],
                            [-.012094002749645796, .16423204188276264, -.36452924644877266]])
        p = [2.2305315448764134, .6298488232145545, .4696865074065183]
        q = [2.219200008530487, .6355087843977071, .4726124471608792]
        for layout, rows in (("C", [p, p]), ("F", [p, q, p, p, p, q, p])):
            with self.subTest(order=layout, rows=len(rows)):
                targets = np.array(rows, order=layout)
                self.compare_full_batch(triangles, normals, targets)

    def test_float32_two_distinct_targets_preserve_edge_normals(self):
        x0 = [-.4035171927590659, -.2245579393998227, 1.8058984585637645]
        x1 = [-1.0866306352208048, -.7378914103478548, 1.2864326056604978]
        triangles = np.array([[x0, x1, [-.25883901334108467, -.4881914648946394, 1.7362953810265636]],
                              [x1, x0, [-1.1511552873851505, -.8485658290710154, 1.6791397194399091]]],
                             dtype=np.float32)
        normals = np.array([[-.10121902479422368, -.12270217177022215, .25435975716016324],
                            [.2590812870989689, -.3017818618429059, -.04248051950919218]],
                           dtype=np.float32)
        p = [-.5280865331062558, -.16295582325806943, 1.5501580283981253]
        q = [-.5369670078582583, -.16962915838039383, 1.5434049723103829]
        targets = np.array([p, q, p, p, p, q, p], dtype=np.float32)
        self.compare_full_batch(triangles, normals, targets)


if __name__ == "__main__":
    unittest.main()
