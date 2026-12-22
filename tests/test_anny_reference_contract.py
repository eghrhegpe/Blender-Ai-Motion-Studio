"""Pure fixture controls for the optional Anny reference exporter."""
import importlib.util
from pathlib import Path
import unittest
import numpy as np

spec=importlib.util.spec_from_file_location("anny_ref_probe",Path(__file__).resolve().parents[1]/"workbench/body-gt/probe_anny_reference.py")
probe=importlib.util.module_from_spec(spec); spec.loader.exec_module(probe)


class AnnyReferenceContract(unittest.TestCase):
    def test_components_preserved_and_open_mesh_detected(self):
        v=np.array([(-1,-1,-1),(1,-1,-1),(1,1,-1),(-1,1,-1),
                    (-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1)],float)
        f=np.array([(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)])
        pts=np.concatenate([v,v+(3,0,0)])
        faces=np.concatenate([f,f+8])
        r,_=probe.topology(pts,faces)
        self.assertTrue(r["closed"]); self.assertTrue(r["orientation_consistent"])
        self.assertEqual(len(r["components"]),2)
        self.assertTrue(all(abs(c["signed_volume_m3"]-8)<1e-10 for c in r["components"]))
        self.assertFalse(probe.topology(pts,faces[:-1])[0]["closed"])
        faces[0]=faces[0,::-1]
        self.assertFalse(probe.topology(pts,faces)[0]["orientation_consistent"])
        with self.assertRaises(ValueError):probe.topology(pts,faces+16)

    def test_bone_axis_and_native_pose_pivot(self):
        names=["root","upperleg01.L","lowerleg01.L","foot.L","toe.L",
               "upperleg01.R","lowerleg01.R","foot.R","toe.R"]
        parents=np.array([-1,0,1,2,3,0,5,6,7])
        heads=np.array([[0,0,0],[.1,0,0],[.1,0,-.4],[.1,0,-.8],[.1,-.15,-.85],
                        [-.1,0,0],[-.1,0,-.4],[-.1,0,-.8],[-.1,-.15,-.85]])
        probe._tree(names,parents)
        axis,chains=probe.anchors(names,parents,heads)
        np.testing.assert_array_equal(axis,np.diag([-1.,-1.,1.,1.]))
        rest=np.tile(np.eye(4),(len(heads),1,1)); rest[:,:3,3]=heads
        posed=probe.world_poses(rest,chains,parents,(50,-14),axis[1,1])
        self.assertLess(posed[2,1,3],rest[2,1,3])
        self.assertGreater(posed[6,1,3],rest[6,1,3])
        np.testing.assert_allclose(posed[[1,5],:3,3],heads[[1,5]])
        heads[8,1]=+.15
        with self.assertRaises(ValueError):probe.anchors(names,parents,heads)

    def test_bad_hierarchy_rejected(self):
        with self.assertRaises(ValueError):probe._tree(["root","cycle"],np.array([-1,1]))
