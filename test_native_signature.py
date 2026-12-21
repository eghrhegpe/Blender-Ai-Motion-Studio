"""Unit coverage for tolerant replay signatures (no Blender subprocess needed).

Blender's `bmesh.ops.subdivide_edges(use_grid_fill=True)` can jitter float32 coordinates
by one ULP between runs (different process memory layout). When such a value lands on a
decimal rounding boundary, the old `round(x, 5)` signature flipped bins and failed
`('skirt same-version', 59)` intermittently. These tests pin the tolerant matcher that
replaced exact rounded equality.
"""
from collections import Counter
import unittest

import test_native_replay as nr

# Real values captured from two exports of `courses/skirt/skirt.json` (snapshot 58):
# the y coordinate sits on the -0.068755 rounding tie.
FLIP_A = (-0.19612309336662292, -0.06875499337911606, -0.24846120178699493)
FLIP_B = (-0.19612309336662292, -0.06875500082969666, -0.24846120178699493)


def topology(verts):
    points = [nr.point(v) for v in verts]
    edges = [tuple(sorted((points[0], points[1])))]
    faces = [tuple(sorted(points))]
    selections = (Counter([points[0]]), Counter(), Counter())
    return "VERT", Counter(points), Counter(edges), Counter(faces), selections


class TolerantSignatureTests(unittest.TestCase):
    def test_rounding_boundary_flip_matches(self):
        self.assertTrue(nr.same(Counter([nr.point(FLIP_A)]), Counter([nr.point(FLIP_B)])))

    def test_nested_topology_and_mesh_steps_tolerate_ulp_drift(self):
        a = topology([FLIP_A, (0.0, 0.0, 0.0), (1.0, 0.0, 0.0)])
        b = topology([FLIP_B, (0.0, 0.0, 0.0), (1.0, 0.0, 0.0)])
        self.assertTrue(nr.same(a, b))
        nr.assert_match(([a],), ([b],), "skirt same-version")

        materials = Counter({0: 3})
        steps_a = [[("Skirt", (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (1.0, 1.0, 1.0), "Skirt_Main")]]
        self.assertTrue(nr.same(steps_a, steps_a))
        self.assertTrue(nr.same((a, materials), (b, materials)))

    def test_real_geometry_drift_still_fails(self):
        moved = list(FLIP_A)
        moved[1] += 1e-4
        a = topology([FLIP_A, (0.0, 0.0, 0.0), (1.0, 0.0, 0.0)])
        b = topology([tuple(moved), (0.0, 0.0, 0.0), (1.0, 0.0, 0.0)])
        self.assertFalse(nr.same(a, b))
        with self.assertRaises(AssertionError) as caught:
            nr.assert_match(([a],), ([b],), "skirt same-version")
        self.assertEqual(caught.exception.args[0], ("skirt same-version", 1))

    def test_multiplicity_and_materials_remain_exact(self):
        one = Counter([nr.point(FLIP_A)])
        two = Counter([nr.point(FLIP_B), nr.point(FLIP_B)])
        self.assertFalse(nr.same(one, two))
        self.assertFalse(nr.same(Counter({0: 2}), Counter({0: 1})))
        self.assertTrue(nr.same(Counter({0: 2}), Counter({0: 2})))

    def test_facet_vertex_order_may_swap_with_jitter(self):
        p1, p2 = nr.point(FLIP_A), nr.point((0.1, 0.2, 0.3))
        q1, q2 = nr.point(FLIP_B), nr.point((0.1, 0.2, 0.3))
        self.assertTrue(nr.same(Counter([(p1, p2)]), Counter([(q2, q1)])))
        self.assertFalse(nr.same(Counter([(p1, p2)]), Counter([(q1, nr.point((0.1, 0.3, 0.3)))])))


if __name__ == "__main__":
    unittest.main()