# test-suite: unit
"""Selected-edge visibility must prove an actual active-object surface."""
import unittest,sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'engine'))
from detail_visibility import candidate_plan,select_visible_detail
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
class VertexBevelDetail(unittest.TestCase):
    def setUp(self):
        self.before={'mode':'VERT','v':[[0,0,0],[1,0,0],[1,1,0],[0,1,0]],
            'e':[[0,1],[1,2],[2,3],[3,0]],'f':[[0,1,2,3]],'sel':[[0],[],[]],'target':None}
        self.after={'mode':'VERT','v':[[.2,0,0],[1,0,0],[1,1,0],[0,1,0],[0,.2,0]],
            'origins':[[0,0,0],[1,0,0],[1,1,0],[0,1,0],[0,0,0]],
            'e':[[0,1],[1,2],[2,3],[3,4],[4,0]],'f':[[0,1,2,3,4]],'sel':[[],[],[]],'target':[0,0,0]}
        self.eye=np.array([0.,0.,1.])
    def info(self):
        return ('VERT',np.array(self.after['v']),np.array(self.after['e']),self.after['f'],self.after['sel'])
    def tri(self):
        return np.array(self.after['v'])[[0,1,2,0,2,3,0,3,4]]
    def plan(self,**kwargs):
        return candidate_plan(self.info(),self.after,self.before,[self.tri()],'BEVEL',vertex_bevel=True,phase=1.8,**kwargs)
    def test_only_actual_displaced_face_edge_at_selected_origin(self):
        p=self.plan();self.assertEqual(p['candidateCount'],1)
        self.assertEqual(p['sourceVertices'],{4:0});self.assertEqual([i for i,_ in p['candidates']],[4])
        hit=select_visible_detail(self.info(),self.after,self.before,[self.tri()],self.eye,'BEVEL',vertex_bevel=True,phase=1.8)
        self.assertEqual(hit['selectionSource'],'vertex-bevel-origin');self.assertEqual(hit['sourceVertexIndex'],0)
        self.assertEqual(hit['edgeIndex'],4);self.assertEqual(self.after['sel'],[[],[],[]])
    def test_invalid_origin_or_selection_suppresses(self):
        import copy
        for change in [
            lambda a,b:b['sel'][0].clear(),
            lambda a,b:b['v'].append([0,0,0]),
            lambda a,b:a['origins'].__setitem__(4,[0,1,0]),
            lambda a,b:a['origins'].__setitem__(4,[.01,0,0]),
            lambda a,b:a['f'].clear(),
            lambda a,b:a.pop('origins')
        ]:
            olda,oldb=copy.deepcopy(self.after),copy.deepcopy(self.before)
            change(self.after,self.before);self.assertEqual(self.plan()['status'],'suppressed')
            self.after,self.before=olda,oldb
    def test_nonvertex_command_and_wrong_phase_do_not_admit_generated_edge(self):
        for op,flag,phase in [('BEVEL',False,1.8),('CLEAR',True,1.8),('BEVEL',True,.4)]:
            p=candidate_plan(self.info(),self.after,self.before,[self.tri()],op,vertex_bevel=flag,phase=phase)
            self.assertEqual(p['status'],'suppressed')
    def test_visible_generated_edge_is_still_blocked_by_other_objects(self):
        for bystander in [self.tri()+[0,0,.05],self.tri()]:
            h=select_visible_detail(self.info(),self.after,self.before,[bystander,self.tri()],self.eye,'BEVEL',vertex_bevel=True,phase=1.8)
            self.assertEqual(h['status'],'suppressed');self.assertEqual(h['reason'],'no-verified-visible-bevel-edge')
            self.assertNotIn('sourceVertexIndex',h)


if __name__=='__main__':unittest.main()
