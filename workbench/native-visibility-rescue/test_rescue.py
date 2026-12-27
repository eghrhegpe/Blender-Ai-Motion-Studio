import sys,unittest
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tests'))
from test_arachne_visibility_proof import fixture,box,PrefixRaycast
from rescue_camera import rescue_camera
class TestRescue(unittest.TestCase):
    def test_repeat_and_future_geometry(self):
        p,r=fixture();cam=p['sourceCamera'];self.assertEqual(r.center_hit(cam,3),2)
        a=rescue_camera(r,cam,3);self.assertIsNotNone(a);self.assertEqual(a,rescue_camera(r,cam,3))
        new=np.array([[[-2,-2,-2],[2,2,2]]]);v,tri=box(*new[0]);q=PrefixRaycast(r.triangles+[tri],r.vertices+[v],np.concatenate([r.bounds,new]))
        self.assertEqual(a,rescue_camera(q,cam,3))
    def test_enclosed_and_coincident(self):
        p,_=fixture();cam=p['sourceCamera']
        for bounds in [np.array([[[-2,-2,-2],[2,2,2]],[[-.1,-.1,-.1],[.1,.1,.1]]]),
                       np.array([[[-.1,-.1,-.1],[.1,.1,.1]],[[-.1,-.1,-.1],[.1,.1,.1]]])]:
            parts=[box(*b) for b in bounds];ray=PrefixRaycast([x[1] for x in parts],[x[0] for x in parts],bounds)
            self.assertIsNone(rescue_camera(ray,cam,2))
if __name__=='__main__':unittest.main()
