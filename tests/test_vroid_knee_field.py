from pathlib import Path
import sys
import unittest
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"workbench/body-gt"))
from local_proportion_fields import knee_shift

class KneeField(unittest.TestCase):
    def test_anchor_and_identity(self):
        z=np.array([.05,.2,.5,.72,.9,1.5])
        for smooth in (False,True):
            out=knee_shift(z,.2,.5,.72,.02,smooth=smooth)
            np.testing.assert_allclose(out-z,[0,0,.02,0,0,0],atol=1e-15)
            np.testing.assert_array_equal(knee_shift(z,.2,.5,.72,0,smooth=smooth),z)
    def test_monotone(self):
        z=np.linspace(0,1,10001)
        for delta in (-.04,.04):
            for smooth in (False,True):
                self.assertTrue(np.all(np.diff(knee_shift(z,.2,.5,.72,delta,smooth=smooth))>0))
    def test_rounded_ramp_has_lower_gradient(self):
        z=np.linspace(.2,.5,3001)
        q=knee_shift(z,.2,.5,.72,.02,rounding=.18)-z
        cubic=knee_shift(z,.2,.5,.72,.02)-z
        self.assertLess(np.max(np.diff(q)),np.max(np.diff(cubic)))
        self.assertAlmostEqual(float(q[-1]),.02)
        self.assertLess(abs(q[1]-q[0]),1e-7)
        self.assertLess(abs(q[-1]-q[-2]),1e-7)
    def test_reject_nonmonotonic(self):
        for args in ((.5,.2,.72,.02),(.2,.5,.72,.2),(.2,.5,.72,float('nan'))):
            with self.assertRaises(ValueError):
                knee_shift(np.array([.3]),*args)
if __name__=='__main__':unittest.main()
