"""Frozen metric contract independent of optional Anny installation."""
import sys
import unittest
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"workbench/body-gt"))
from probe_anny_reachability import normalized_residual, local_grid, shared_metrics

from probe_anny_height_control import height_parameter, joint_stretch

class ReachabilityTest(unittest.TestCase):
    def test_tolerance_is_per_measure_not_average(self):
        e=normalized_residual([.03,0],[0,0],[.01,.01])
        self.assertEqual(np.max(np.abs(e)),3)
        self.assertGreater(np.max(np.abs(e)),1)
    def test_bad_tolerance_rejected(self):
        for s in ([0,1],[float("nan"),1],[-1,1]):
            with self.assertRaises(ValueError):normalized_residual([0,1],[0,1],s)
    def test_grid_exactly_17_and_one_coordinate_varies(self):
        g=local_grid()
        self.assertEqual(g.shape,(17,4))
        self.assertEqual(len(np.unique(g,axis=0)),17)
        np.testing.assert_equal(np.count_nonzero(g,axis=1),[0]+[1]*16)
    def test_height_interpolation_and_clipping(self):
        np.testing.assert_allclose(height_parameter([1.4,1.6,1.0],[1.8,1.9,1.2],1.6),[.5,.15,.85])
        with self.assertRaises(ValueError):height_parameter([1.8],[1.4],1.6)
    def test_joint_stretch_rigid_and_collapse(self):
        v=np.array([[0,0,0],[.05,0,0],[0,.05,0]])
        f=np.array([[0,1,2]])
        self.assertAlmostEqual(joint_stretch(v,v+[1,2,3],f,[0,0,0])["s2_min"],1)
        q=v*[1,.1,1]
        self.assertAlmostEqual(joint_stretch(v,q,f,[0,0,0])["s2_min"],.1)
        self.assertEqual(joint_stretch(v,q,f,[0,0,0])["fraction_s2_below_03"],1)
    def test_missing_horizontal_waist_refused(self):
        with self.assertRaises(ValueError):shared_metrics({"measurements_m":{},"waist_proxy":{"length_m":None}})

if __name__=="__main__":unittest.main()
