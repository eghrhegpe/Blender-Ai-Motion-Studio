"""Chunked closest-point-on-cage search matches the reference loop bit for bit."""
import unittest
import numpy as np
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


if __name__ == "__main__":
    unittest.main()