# test-suite: unit geometry order=32
"""Analytical oracles for a fixed, exterior-ended straight circular route."""
import math
import unittest
import numpy as np
from engine.geometry_clearance import straight_clearance


class StraightClearanceTests(unittest.TestCase):
    def measure(self, vertices, start=(0,0,-2), end=(0,0,2)):
        return straight_clearance([("mesh", vertices, [(0,1,2)])], start, end)

    def test_filled_projection_not_just_edges(self):
        hit = self.measure([(-1,-1,0),(1,-1,0),(0,1,1)])
        self.assertEqual(hit, (0., "mesh", 0))

    def test_edge_and_point_projections(self):
        self.assertAlmostEqual(self.measure([(3,-1,-1),(3,1,1),(3,1,-1)])[0], 3)
        self.assertAlmostEqual(self.measure([(3,4,-1),(3,4,0),(3,4,1)])[0], 5)
        self.assertEqual(self.measure([(-1,0,-1),(1,0,1),(0,0,0)])[0], 0)

    def test_transform_scale_and_reverse(self):
        v = np.array([(3,-1,-1),(3,1,1),(3,1,-1)],dtype=float)
        q = np.array([[0.36,-.8,.48],[.48,.6,.64],[-.8,0,.6]])
        t = np.array([12.,-5.,7.])
        for scale in (1e-4,1,1000):
            p = lambda x: np.asarray(x) @ q * scale + t
            for a,b in (((0,0,-2),(0,0,2)),((0,0,2),(0,0,-2))):
                self.assertAlmostEqual(self.measure(p(v),p(a),p(b))[0]/scale,3,places=8)

    def test_tiny_filled_triangle(self):
        self.assertEqual(self.measure([(-1e-9,-1e-9,0),(1e-9,-1e-9,0),(0,1e-9,0)])[0],0)

    def test_scene_min_and_invalid_inputs(self):
        far=[(4,-1,0),(4,1,0),(4,0,1)]
        near=[(1,-1,0),(1,1,0),(1,0,1)]
        self.assertEqual(straight_clearance([("far",far,[(0,1,2)]),("near",near,[(0,1,2)])],(0,0,-2),(0,0,2)),(1.,"near",0))
        for v in ([(1,0,-2),(1,1,0),(1,0,1)], [(1,0,-3),(1,1,0),(1,0,1)], [(1,0,3),(1,1,0),(1,0,1)], [(math.nan,0,0),(1,1,0),(1,0,1)]):
            with self.assertRaises(ValueError): self.measure(v)
        for meshes,a,b in (([],(0,0,-2),(0,0,2)),([("m",far,[])],(0,0,-2),(0,0,2)),([("m",far,[(0,1,-1)])],(0,0,-2),(0,0,2)),([("m",far,[(0,1,2)])],(0,0,0),(0,0,0))):
            with self.assertRaises(ValueError): straight_clearance(meshes,a,b)
