from pathlib import Path
import importlib.util
import unittest
import numpy as np

p=Path(__file__).resolve().parents[1]/"workbench/body-gt/local_proportion_fields.py"
spec=importlib.util.spec_from_file_location("fields",p)
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class Fields(unittest.TestCase):
    def test_waist_fixed_boundaries_and_height(self):
        v=np.array([[.2,0,0],[.2,0,.5],[.2,0,1.]])
        changed=m.waist(v,[0,0],0,.5,1,.2)
        np.testing.assert_allclose(changed[:,2],v[:,2])
        np.testing.assert_allclose(changed[[0,2]],v[[0,2]])
        self.assertAlmostEqual(changed[1,0],.16)
    def test_shoulder_rigid_arm_and_midline(self):
        v=np.array([[0,0,1.25],[.31,0,1.25],[.53,0,1.25],[-.31,0,1.25],[.10,0,1.55]])
        q,w=m.shoulder(v,0,.11,1.27,.2)
        np.testing.assert_allclose(q[[0,4]],v[[0,4]])
        np.testing.assert_allclose(w[1:4],1)
        self.assertAlmostEqual(q[2,0]-q[1,0],v[2,0]-v[1,0])
        self.assertAlmostEqual(q[1,0],.288)
        self.assertAlmostEqual(q[3,0],-.288)
    def test_reject_bad_parameters(self):
        with self.assertRaises(ValueError):m.waist(np.zeros((2,3)),[0,0],1,0,2,.2)
        with self.assertRaises(ValueError):m.shoulder(np.zeros((2,3)),0,0,1,.2)
if __name__=="__main__":unittest.main()
