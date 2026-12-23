import unittest,sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"workbench/body-gt"))
from vroid_retarget_math import knee_for_target

class TwoBone(unittest.TestCase):
    def test_two_sphere_intersection(self):
        h=np.array([0.,0.,0.]);a=np.array([0.,0.,-1.5])
        for pole in ([1.,0.,0.],[-1.,0.,0.],[0.,1.,0.]):
            k=knee_for_target(h,a,1.,1.,pole)
            self.assertAlmostEqual(np.linalg.norm(k-h),1.)
            self.assertAlmostEqual(np.linalg.norm(k-a),1.)
            self.assertGreater(np.dot(k-h,pole),0)
    def test_reject_both_reach_limits(self):
        for a in ([0,0,2.1],[0,0,.2],[0,0,0]):
            with self.assertRaises(ValueError):knee_for_target([0,0,0],a,1.5,.5,[1,0,0])
    def test_pole_rejected_when_degenerate(self):
        with self.assertRaises(ValueError):knee_for_target([0,0,0],[0,0,1],1.,1.,[0,0,1])
    def test_full_extension(self):
        np.testing.assert_allclose(knee_for_target([0,0,0],[0,0,2],1.,1.,[1,0,0]),[0,0,1])
    def test_finite(self):
        with self.assertRaises(ValueError):knee_for_target([0,0,0],[0,0,float('nan')],1.,1.,[1,0,0])
if __name__=='__main__':unittest.main()
