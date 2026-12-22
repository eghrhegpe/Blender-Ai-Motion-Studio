# test-suite: unit geometry order=34
"""Shared vessel geometry pipeline tests on a synthetic thick-walled open box."""
import math
import unittest

from engine import geometry_structure as gs
from engine import vessel_geometry as vg


N = 12


def ring(half, z):
    pts = []
    # CCW from above: y=-h (+x), x=+h (+y), y=+h (-x), x=-h (-y).
    for k in range(N):
        pts.append((-half + 2 * half * k / N, -half, z))
    for k in range(N):
        pts.append((half, -half + 2 * half * k / N, z))
    for k in range(N):
        pts.append((half - 2 * half * k / N, half, z))
    for k in range(N):
        pts.append((-half, half - 2 * half * k / N, z))
    return pts


def hollow_box(side=1.0, wall=0.1, floor=0.15):
    h, b = side / 2, side / 2 - wall
    zb = floor
    V, F = [], []
    def add(pts):
        base = len(V); V.extend(pts); return base
    ob = add(ring(h, 0.0)); ot = add(ring(h, 1.0))
    it = add(ring(b, 1.0)); ib = add(ring(b, zb))
    m = 4 * N
    F.append([ob + i for i in reversed(range(m))])  # outer bottom (-z)
    for quad in (F,):
        pass
    for i in range(m):
        j = (i + 1) % m
        F.append([ob + i, ob + j, ot + j, ot + i])          # outer sides
        F.append([ot + i, ot + j, it + j, it + i])          # rim top (+z)
        F.append([it + i, it + j, ib + j, ib + i])          # inner sides
    F.append([ib + i for i in range(m)])                    # inner bottom (+z)
    return V, F


class VesselGeometryTests(unittest.TestCase):
    def setUp(self):
        self.V, self.F = hollow_box()
        self.V_test = self.V  # noqa

    def test_synthetic_shell_is_closed_and_oriented(self):
        t = gs.surface_topology(len(self.V), self.F)
        self.assertTrue(t["closed"], t)
        self.assertEqual(t["connected_components"], 1)
        self.assertTrue(t["orientation_consistent"])
        self.assertEqual(t["euler"], 2)
        self.assertEqual(t["genus"], 0)

    def test_classification_and_exact_wall(self):
        part = vg.classify_vessel(self.V, self.F)
        self.assertIsNone(part["reason"])
        self.assertEqual(len(part["inner"]), 1 + 4 * N)
        self.assertEqual(len(part["rim"]), 4 * N)
        self.assertEqual(len(part["outer"]), 1 + 4 * N)
        self.assertEqual(len(vg.subset_components(self.F, part["inner"])), 1)
        loops = vg.boundary_loop_info(self.V, self.F, part["inner"])
        self.assertEqual(loops["loop_count"], 1)
        self.assertTrue(loops["all_closed"])
        self.assertEqual(loops["boundary_edges"], 4 * N)
        wall = vg.wall_metrics(self.V, self.F, part["inner"], part["outer"])
        self.assertAlmostEqual(wall["face_center_nearest"]["distance"], 0.1, places=5)
        self.assertAlmostEqual(wall["normal_ray"]["min_m"], 0.1, places=5)
        self.assertAlmostEqual(wall["normal_ray"]["median_m"], 0.1, places=5)
        self.assertAlmostEqual(wall["true_min"]["distance"], 0.1, places=5)
        rows = vg.radial_wall_rows(self.V, self.F, part["inner"], part["outer"], [0.3, 0.5, 0.8])
        for row in rows:
            self.assertAlmostEqual(row["thickness"], 0.1, places=4)

    def test_cavity_volume_and_multires_convergence(self):
        part = vg.classify_vessel(self.V, self.F)
        cav = vg.cavity_metrics(self.V, self.F, part["inner"])
        expected = 0.8 * 0.8 * 0.85  # 0.544
        self.assertEqual(cav["cap_faces_added"], 1)
        self.assertTrue(cav["post_cap"]["closed"])
        self.assertEqual(cav["post_cap"]["components"], 1)
        self.assertTrue(cav["post_cap"]["orientation_consistent"])
        self.assertAlmostEqual(cav["volume_m3"], expected, places=4)
        self.assertLess(cav["crosscheck_grid"]["relative_diff"], 0.03)
        res = {q["grid"]: q for q in cav["multi_resolution"]}
        self.assertEqual(sorted(res), [32, 64, 96, 192])
        for q in res.values():
            self.assertLess(q["relative_diff"], 0.04, q)
        self.assertLessEqual(res[192]["relative_diff"], res[32]["relative_diff"] + 0.01)
        self.assertLessEqual(res[192]["relative_diff"], res[64]["relative_diff"] + 0.008)
        self.assertTrue(cav["convergence"]["all_below_2pct"] or
                        cav["convergence"]["max_rel_diff"] < 0.03)

    def test_missing_cavity_is_reported_not_crashed(self):
        # Standalone solid box: top ray hits the top face, which is in the rim.
        V, F = [], []
        def add(pts):
            base = len(V); V.extend(pts); return base
        ob = add(ring(0.5, 0.0)); ot = add(ring(0.5, 1.0)); m = 4 * N
        F.append([ob + i for i in reversed(range(m))])
        F.append([ot + i for i in range(m)])
        for i in range(m):
            j = (i + 1) % m
            F.append([ob + i, ob + j, ot + j, ot + i])
        part = vg.classify_vessel(V, F)
        self.assertIsNotNone(part["reason"])
        self.assertEqual(part["inner"], set())
        cav = vg.cavity_metrics(V, F, [])
        self.assertIsNone(cav["volume_m3"])

    def test_flipped_cavity_gets_positive_volume(self):
        V, F = hollow_box()
        # Reverse every face: globally inverted orientation still consistent.
        inv = [list(reversed(f)) for f in F]
        part = vg.classify_vessel(V, inv)
        self.assertIsNone(part["reason"])
        cav = vg.cavity_metrics(V, inv, part["inner"])
        self.assertAlmostEqual(cav["volume_m3"], 0.544, places=2)
        self.assertTrue(cav["post_cap"]["orientation_consistent"])


if __name__ == "__main__":
    unittest.main()
