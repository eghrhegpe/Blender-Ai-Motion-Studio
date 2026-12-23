"""Pure controls for the experimental native garment weight partition."""
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"courses/skirt/variants"))
from real_body_rig import pelvis_ancestor, weights

class TestRealSkirtRig(unittest.TestCase):
    def test_ancestor(self):
        self.assertEqual(pelvis_ancestor(["root","pelvis","upperleg01.L","upperleg01.R"],[-1,0,1,1]),"pelvis")
        with self.assertRaises(ValueError):
            pelvis_ancestor(["upperleg01.L","upperleg01.R"],[-1,-1])

    def test_normalized_anatomical_partition(self):
        kw=dict(center_x=.01,waist_z=1.,hem_z=.5,side_fade=.08)
        self.assertEqual(weights(-.1,.98,**kw),(1.,0.,0.))
        self.assertEqual(weights(.01,.5,**kw),(1.,0.,0.))
        for z in (.5,.6,.8,.98):
            left=weights(-.09,z,**kw)
            right=weights(.11,z,**kw)
            self.assertAlmostEqual(sum(left),1.)
            self.assertEqual(left[2],0.)
            self.assertEqual(right[1],0.)
            self.assertAlmostEqual(left[1],right[2])
        self.assertAlmostEqual(weights(-.09,.5,**kw)[1],.70)
        with self.assertRaises(ValueError):
            weights(.1,.6,**{**kw,"side_fade":0})

if __name__=="__main__":
    unittest.main()
