# test-suite: unit geometry order=31
"""Exact triangle geometry regression tests (L1, no Blender required)."""
import math
import random
import unittest

from engine import geometry_math as gm


class TopologyScaleCases(unittest.TestCase):
    def test_world_length_sat_tolerance(self):
        import numpy as np
        from engine.topology_math import self_intersections
        pts=np.array([[0,0,0],[1,0,0],[0,1,0],[.6,.6,0],[1,.6,0],[.6,1,0]],float)
        tri=np.array([[0,1,2],[3,4,5]])
        overlapping=pts.copy();overlapping[3:]-=[.3,.3,0]
        transverse=np.array([[0,0,0],[1,0,0],[0,1,0],
                             [.25,.25,-1],[.25,.25,1],[.5,.25,0]],float)
        # The false pair has overlapping AABBs but is separated diagonally.
        for scale in (.0001,.001,.01,1,10):
            for translate in (np.zeros(3),np.array([.7,-1.3,.4])):
                for source,want in ((pts,0),(overlapping,1),(transverse,1)):
                    with self.subTest(scale=scale,translate=translate,want=want):
                        self.assertEqual(self_intersections(source*scale+translate,tri),want)


class TriangleDistanceCases(unittest.TestCase):
    def test_vertex_face_and_edge_edge(self):
        tri = [(0, 0, 0), (1, 0, 0), (0, 1, 0)]
        # Point straight above an interior point.
        p = (0.25, 0.25, 0.75)
        q, d2 = gm.closest_point_triangle(p, *tri)
        self.assertAlmostEqual(math.sqrt(d2), 0.75, places=7)
        self.assertEqual(tuple(round(x, 6) for x in q), (0.25, 0.25, 0.0))
        # Parallel unit squares separated by 0.5 in z.
        tri2 = [(0, 0, 0.5), (1, 0, 0.5), (0, 1, 0.5)]
        r = gm.triangle_triangle_distance(tri, tri2)
        self.assertAlmostEqual(r["distance"], 0.5, places=7)

    def test_edge_through_face_interior_is_zero(self):
        tri = [(0, 0, 0), (2, 0, 0), (0, 2, 0)]
        # Both endpoints outside; segment passes through the interior.
        seg_a, seg_b = (0.4, 0.4, -1.0), (0.4, 0.4, 1.0)
        hit = gm.segment_triangle_intersection(seg_a, seg_b, *tri)
        self.assertIsNotNone(hit)
        self.assertAlmostEqual(hit[1], 0.5, places=7)
        # Thin triangle crossing that segment: all vertices off the plane, no vertex
        # close to the other triangle, only an edge pierces the face.
        small = [(0.35, 0.35, 0.0), (0.5, 0.35, 0.0), (0.4, 0.5, 0.9)]
        # Construct a triangle whose edge pierces big triangle but its vertices are far:
        crossing, _ = gem_tri_through(tri)
        r = gm.triangle_triangle_distance(crossing[0], crossing[1])
        self.assertEqual(r["distance"], 0.0)
        self.assertIn(r["kind"], ("intersect", "coplanar_overlap"))

    def test_coplanar_overlap_and_disjoint(self):
        a = [(0, 0, 0), (2, 0, 0), (0, 2, 0)]
        b = [(0.5, 0.5, 0), (1.5, 0.5, 0), (0.5, 1.5, 0)]
        r = gm.triangle_triangle_distance(a, b)
        self.assertEqual(r["distance"], 0.0)
        self.assertEqual(r["kind"], "coplanar_overlap")
        # Coplanar, disjoint: horizontal gap 0.5.
        c = [(2.5, 0, 0), (3.5, 0, 0), (2.5, 1, 0)]
        r = gm.triangle_triangle_distance(a, c)
        self.assertAlmostEqual(r["distance"], 0.5, places=7)

    def test_degenerate_triangles(self):
        flat = [(0, 0, 0), (1, 0, 0), (2, 0, 0)]  # collinear segment
        tri = [(0, 0, 1), (1, 0, 1), (0, 1, 1)]
        r = gm.triangle_triangle_distance(flat, tri)
        self.assertAlmostEqual(r["distance"], 1.0, places=7)
        self.assertEqual(r["kind"], "degenerate")
        point = [(0.25, 0.25, 0.0)] * 3
        tri2 = [(0, 0, 2), (1, 0, 2), (0, 1, 2)]
        r = gm.triangle_triangle_distance(point, tri2)
        self.assertAlmostEqual(r["distance"], 2.0, places=7)
        # Collinear segment lying inside a coplanar triangle -> distance 0.
        inside = [(0.25, 0.0, 0), (0.5, 0.0, 0), (0.75, 0.0, 0)]
        base = [(0, 0, 0), (2, 0, 0), (0, 2, 0)]
        self.assertEqual(gm.triangle_triangle_distance(inside, base)["distance"], 0.0)

    def test_nearly_parallel_sliver_is_stable(self):
        a = [(0, 0, 0), (1, 0, 0), (0, 1, 1e-13)]
        b = [(0, 0, 1e-9), (1, 0, 1e-9), (0, 1, 1e-9 + 1e-13)]
        self.assertFalse(gm.triangles_intersect(a, b))
        r1 = gm.triangle_triangle_distance(a, b)
        r2 = gm.triangle_triangle_distance(b, a)
        self.assertTrue(math.isfinite(r1["distance"]))
        self.assertAlmostEqual(r1["distance"], r2["distance"], places=12)
        self.assertLessEqual(r1["distance"], 1e-9 + 1e-12)

    def test_bvh_matches_bruteforce_and_prunes(self):
        rng = random.Random(20261222)
        def rand_tri(offset_z=0.0):
            pts = []
            while len(pts) < 3:
                p = (rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(0.2, 1.2) + offset_z)
                if all(math.dist(p, q) > 1e-3 for q in pts):
                    pts.append(p)
            return pts
        for trial in range(12):
            ta = [rand_tri(0.0) for _ in range(36)]
            tb = [rand_tri(0.0) for _ in range(44)]
            ref = gm.brute_min_distance(ta, tb)
            bvh = gm.closest_triangle_pair(ta, tb)
            self.assertAlmostEqual(bvh["distance"], ref["distance"], places=12, msg=f"trial {trial}")
            self.assertLessEqual(bvh["candidates"], ref["candidates"])
            if trial > 2:
                self.assertLess(bvh["candidates"], ref["candidates"])
        # Crafted nearest pair far from most others; upper bound must not hide it.
        a = [[(10.0, 10.0, 10.0), (10.1, 10.0, 10.0), (10.0, 10.1, 10.0)]]
        b = [[(20.0, 20.0, 20.0), (20.1, 20.0, 20.0), (20.0, 20.1, 20.0)]]
        a.append([(0.0, 0.0, 0.0), (0.01, 0.0, 0.0), (0.0, 0.01, 0.0)])
        b.append([(0.02, 0.0, 0.0), (0.03, 0.0, 0.0), (0.02, 0.01, 0.0)])
        ref = gm.brute_min_distance(a, b)
        pruned = gm.closest_triangle_pair(a, b, upper_bound=0.05)
        self.assertAlmostEqual(ref["distance"], 0.01, places=7)
        self.assertAlmostEqual(pruned["distance"], ref["distance"], places=12)

    def test_single_segment_face_penetration(self):
        # Explicit non-coplanar edge crossing face interior (no vertex is closest).
        tri = [(0, 0, 0), (4, 0, 0), (0, 4, 0)]
        crossing = [(-1, 1, -1), (1, 2, 1), (1, 1, 2)]  # edge 0->1 crosses z=0 at t=0.5
        # Ensure exact intersection with the base triangle.
        hit = gm.segment_triangle_intersection(crossing[0], crossing[1], *tri)
        self.assertIsNotNone(hit, "constructed edge must pierce the face")
        r = gm.triangle_triangle_distance(tri, crossing)
        self.assertEqual(r["distance"], 0.0)


def gem_tri_through(tri):
    """Triangle pair where only a piercing edge reaches distance zero."""
    ta = [(0, 0, 0), (2, 0, 0), (0, 2, 0)]
    tb = [(-0.2, 0.6, -0.8), (0.4, 0.4, 0.9), (1.0, 0.4, 0.9)]
    return (ta, tb), None


if __name__ == "__main__":
    unittest.main()