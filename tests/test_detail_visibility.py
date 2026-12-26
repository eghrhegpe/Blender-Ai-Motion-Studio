# test-suite: unit
"""Selected-edge visibility must prove an actual active-object surface."""
import unittest,sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'engine'))
from detail_visibility import select_visible_detail
from director import OrthographicDepthQuery,visible

class DetailVisibility(unittest.TestCase):
    def setUp(self):
        self.v=np.array([[-1.,-1.,0.],[1.,-1.,0.],[1.,1.,0.],[-1.,1.,0.]])
        self.e=np.array([[0,1],[1,2],[2,3],[3,0]])
        self.f=[[0,1,2,3]]
        self.tri=self.v[[0,1,2,0,2,3]]
        self.info=('EDGE',self.v,self.e,self.f,[[0,1],[0],[]])
        self.rec={'v':self.v.tolist(),'e':self.e.tolist(),'sel':[[0,1],[0],[]],'target':[0,-1,0]}
        self.eye=np.array([0.,0.,1.])
    def run_case(self,rows,info=None,op='BEVEL',previous=None):
        return select_visible_detail(self.info if info is None else info,self.rec,previous,rows,self.eye,op,[1.,0,0])
    def test_legacy_nonselected_edge_refused(self):
        out=self.run_case([self.tri]);self.assertEqual(out['edgeIndex'],0)
        self.assertTrue(all(x['status']=='visible' for x in out['samples']))
        self.assertEqual(out['targetWorld'],[0.,-1.,0.])
    def test_full_bystander_occlusion_suppresses(self):
        out=self.run_case([self.tri+[0,0,.05],self.tri])
        self.assertEqual(out['status'],'suppressed');self.assertEqual(out['reason'],'no-verified-visible-selected-edge')
        self.assertNotIn('targetWorld',out)
    def test_coincident_unrelated_object_suppresses(self):
        self.assertNotIn('targetWorld',self.run_case([self.tri.copy(),self.tri]))
    def test_miss_not_visible_surface(self):
        q=OrthographicDepthQuery(self.tri.reshape(-1,3,3),self.eye)
        self.assertEqual(q.first_surface([5,5,0],[0,0],0,1e-6)['status'],'miss')
        self.assertEqual(visible([[5,5,0]],self.tri.reshape(-1,3,3),self.eye,1e-6),1.0)
        self.assertNotIn('targetWorld',self.run_case([self.tri+[10,0,0]]))
    def test_clear_is_bound_to_previous_exact_selection(self):
        cleared=('EDGE',self.v,self.e,self.f,[[],[],[]])
        r=self.run_case([self.tri],cleared,'CLEAR',self.rec)
        self.assertEqual(r['selectionSource'],'previous-clear')
        changed={**self.rec,'v':(self.v+[0,0,.1]).tolist()}
        self.assertNotIn('targetWorld',self.run_case([self.tri],cleared,'CLEAR',changed))
        self.assertNotIn('targetWorld',self.run_case([self.tri],cleared,'BOUNDARY',self.rec))
    def test_partial_occlusion_rejects_edge_with_hidden_sample(self):
        v=self.v.copy();v[:,0]=v[:,0]*.1-.5
        hidden=v[[0,1,2,0,2,3]]+[0,0,.1]
        out=self.run_case([hidden,self.tri]);self.assertEqual(out['status'],'suppressed');self.assertEqual(out['reason'],'no-verified-visible-selected-edge')
if __name__=='__main__':unittest.main()
