"""Chunked closest-point-on-cage search matches the reference loop bit for bit."""
import unittest
import numpy as np
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engine.cage_motion import project_surface
from engine.cage_surface import closest_cage_surface


def reference_cage_surface(A, N, P):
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


class CageSurfaceTest(unittest.TestCase):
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
        expected_p, expected_n = reference_cage_surface(A, N, P)
        got_p, got_n = closest_cage_surface(A, N, P)
        self.assertEqual(got_p.tobytes(), expected_p.tobytes())
        self.assertEqual(got_n.tobytes(), expected_n.tobytes())
        for divisions in (3, 8, 64):
            p, n = closest_cage_surface(A, N, P, divisions=divisions)
            self.assertEqual(p.tobytes(), expected_p.tobytes())
            self.assertEqual(n.tobytes(), expected_n.tobytes())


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