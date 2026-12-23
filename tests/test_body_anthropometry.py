import importlib.util
from pathlib import Path
import unittest
import numpy as np

P=Path(__file__).resolve().parents[1]/"workbench/body-gt/body_anthropometry.py"
spec=importlib.util.spec_from_file_location("measurement",P)
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

def prism(profile,offset=(0,0)):
    q=np.asarray(profile)+offset;n=len(q)
    v=np.vstack((np.c_[q,np.zeros(n)],np.c_[q,np.ones(n)]))
    f=[]
    for i in range(n):
        j=(i+1)%n;f.extend(((i,j,j+n),(i,j+n,i+n)))
    return v,np.array(f)

class SectionTest(unittest.TestCase):
    def test_closed_concave_not_convex_hull(self):
        v,f=prism([(0,0),(3,0),(3,1),(1,1),(1,3),(0,3)])
        result=m.measure_section(v,f,.53,[.5,.5])
        self.assertAlmostEqual(result["length_m"],12)
    def test_other_shell_excluded(self):
        v,f=prism([(-1,-1),(1,-1),(1,1),(-1,1)])
        w,g=prism([(-1,-1),(1,-1),(1,1),(-1,1)],(5,0))
        r=m.measure_section(np.vstack((v,w)),np.vstack((f,g+len(v))),.51,[0,0])
        self.assertEqual(r["closed_loops"],2)
        self.assertAlmostEqual(r["length_m"],8)
    def test_open_torso_refused(self):
        v,f=prism([(-1,-1),(1,-1),(1,1),(-1,1)])
        self.assertIsNone(m.measure_section(v,f[:-2],.51,[0,0])["length_m"])
    def test_invariance_and_scale(self):
        v,f=prism([(-1,-1),(1,-1),(1,1),(-1,1)])
        r=m.measure_section(v*1.2+[.3,.4,.5],f[::-1],.51*1.2+.5,[.3,.4])
        self.assertAlmostEqual(r["length_m"],9.6)
    def test_bad_indices_refused(self):
        v,f=prism([(-1,-1),(1,-1),(1,1),(-1,1)])
        f[0,0]=-1
        with self.assertRaises(ValueError):
            m.measure_section(v,f,.51,[0,0])
    def test_bowtie_refused(self):
        v,f=prism([(0,0),(2,2),(0,2),(2,0)])
        r=m.measure_section(v,f,.31,[1,.3])
        self.assertEqual(r['status'],'self_intersecting_section')
        self.assertIsNone(r['length_m'])
    def test_boundary_refused(self):
        v,f=prism([(-1,-1),(1,-1),(1,1),(-1,1)])
        for p in ([-1,0],[1,0],[-1,-1]):
            r=m.measure_section(v,f,.51,p)
            self.assertEqual(r['status'],'center_on_boundary')
            self.assertIsNone(r['length_m'])
    def test_plane_perturbation_cap(self):
        v,f=prism([(-1,-1),(1,-1),(1,1),(-1,1)])
        v=np.vstack((v,[[3,3,.51],[3,3,.5100001],[3,3,.5099999]]))
        r=m.measure_section(v,f,.51,[0,0])
        self.assertEqual(r['status'],'ambiguous_coplanar_plane')
        self.assertIsNone(r['length_m'])
        self.assertEqual(r['plane_z_m'],.51)
        r=m.measure_section(v[:-1],f,.51,[0,0])
        self.assertAlmostEqual(r['plane_z_m'],.51-1e-7)
        self.assertAlmostEqual(r['length_m'],8)
    def test_nested_shell_refused(self):
        v,f=prism([(-1,-1),(1,-1),(1,1),(-1,1)])
        w,g=prism([(-.5,-.5),(.5,-.5),(.5,.5),(-.5,.5)])
        r=m.measure_section(np.vstack((v,w)),np.vstack((f,g+len(v))),.51,[0,0])
        self.assertEqual(r["status"],"ambiguous_enclosing_loops")
        self.assertIsNone(r["length_m"])
if __name__=="__main__":unittest.main()
