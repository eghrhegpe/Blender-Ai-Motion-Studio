import sys
import unittest
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"workbench/body-gt"))
from probe_anny_wholebody import expand_local, head_proxies, KNOBS, PAIRS, LOCAL

class WholeBodyTest(unittest.TestCase):
    def test_bilateral_controls_are_exactly_shared(self):
        q=np.arange(len(KNOBS),dtype=float)
        a=expand_local(q)
        self.assertEqual(set(a),set(LOCAL))
        for i,pair in enumerate(PAIRS):
            for key in pair:np.testing.assert_equal(a[key],[q[9+i]])
    def test_head_proxy_is_not_global_bbox_and_translation_invariant(self):
        v=np.array([[-2,-2,0],[2,2,0],[-.2,-.3,.95],[.2,.3,1.]])
        j=np.array([0,0,.8])
        expected=[.2,.4,.6]
        np.testing.assert_allclose(head_proxies(v,j),expected)
        np.testing.assert_allclose(head_proxies(v+[1,2,3],j+[1,2,3]),expected)
    def test_head_joint_outside_is_rejected(self):
        v=np.array([[0,0,0],[0,0,1]])
        with self.assertRaises(ValueError):head_proxies(v,[0,0,2])

if __name__=="__main__":unittest.main()
