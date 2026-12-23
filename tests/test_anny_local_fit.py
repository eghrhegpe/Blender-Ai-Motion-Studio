"""Metric contract: surface tape and joint distances retain separate semantics."""
from pathlib import Path
import sys
import unittest
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"workbench/body-gt"))
from probe_anny_local_fit import metrics

class LocalMeasureTest(unittest.TestCase):
    def setUp(self):
        self.j={}
        for s,sign in (("L",1),("R",-1)):
            self.j[s+"_shoulder"]=np.array([sign*.2,0,1.4])
            self.j[s+"_elbow"]=np.array([sign*.5,0,1.4])
            self.j[s+"_wrist"]=np.array([sign*.75,0,1.4])

    def test_joint_chain_not_wrist_span(self):
        np.testing.assert_allclose(metrics(self.j,.7,1.7),[.7,.4,.3,.25,1.7])
        for s,sign in (("L",1),("R",-1)):
            self.j[s+"_wrist"]=self.j[s+"_elbow"]+np.array([0,.25,0])
        np.testing.assert_allclose(metrics(self.j,.7,1.7),[.7,.4,.3,.25,1.7])

    def test_bilateral_mean_not_single_arm(self):
        self.j["R_wrist"][0]-=.1
        np.testing.assert_allclose(metrics(self.j,.7,1.7),[.7,.4,.3,.30,1.7])

if __name__=="__main__":
    unittest.main()
