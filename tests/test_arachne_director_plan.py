import copy,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from arachne_director_semantics import derive
from arachne_director_plan import make,verify_teaching_plan

def fixture(lengths=(1,1,1), reverse=False):
    steps=[];sizes=[.1,.2]
    row_order=list(enumerate(lengths))
    if reverse:row_order.reverse()
    for row,l in row_order:
        for z,length in ((l/2,l),(l+.01+(3-l)/2,3-l)):
            i=len(steps)
            steps.append({'chapter':1,'name':str(i),'params':{'name':str(i),'shape':'cube','size':[.2,.1,length],'position':[row*.21,0,z],'rotation':[0,0,0],'material':{'name':str(row)}},
                          'teaching':{'geometry':{'vertexCount':24,'triangles':12,'attributes':['POSITION','NORMAL']}},'provenance':{'batch':i//4+1}})
    return {'scene':'fixture','steps':steps,'renderCamera':{'projection':'perspective','eye':[2,4,-7],'target':[0,0,1],'up':[0,1,0],'fov':37,'orthoHeight':1}}

class DirectorPlanTests(unittest.TestCase):
    def test_period_one_and_reversed_chronology(self):
        for d in (fixture(),fixture((1,2,1,2),True)):
            g=derive(d)['groups'][0];r=g['layout']['repSteps'];self.assertGreaterEqual(len(r),2);self.assertEqual(r,sorted(r))
            p=make(d,g);self.assertEqual({x['sourceStep'] for x in p['frames']},set(range(1,len(d['steps'])+1)))
            self.assertIn('focus',{x['mode'] for x in p['frames']});self.assertIn('layout',{x['mode'] for x in p['frames']})
            self.assertEqual(derive(d)['guiClaim'],False)
        self.assertFalse(derive(fixture())['groups'][0]['layout']['staggerFirstJointVerified'])
    def test_names_not_required_and_gap_rotation_perturbation(self):
        d=fixture((1,2,1,2));g=derive(d);x=copy.deepcopy(d)
        for s in x['steps']:s['name']='unknown';s['params']['name']='fake'
        self.assertEqual(derive(x),g)
        x=copy.deepcopy(d);x['steps'][3]['params']['position'][2]+=.3
        self.assertFalse(any(q['start']==1 and q['end']==len(d['steps']) for q in derive(x)['groups']))
        x=copy.deepcopy(d);x['steps'][3]['params']['rotation']=[0,20,0]
        self.assertFalse(any(q['start']==1 and q['end']==len(d['steps']) for q in derive(x)['groups']))
    def test_reject_unearned_teaching_claims(self):
        d=fixture((1,2,1,2)); p=make(d,derive(d)['groups'][0])
        verify_teaching_plan(d,p)
        for mutate in (
            lambda q:q['sourceGroup']['layout'].update(gapM=.5),
            lambda q:q['frames'][0].update(why='batch completion'),
            lambda q:q['frames'][0].update(representative=False),
            lambda q:q['frames'][0].update(sourceStep=2),
            lambda q:q.update(fps=7),
        ):
            x=copy.deepcopy(p);mutate(x)
            with self.assertRaises(ValueError):verify_teaching_plan(d,x)
if __name__=='__main__':unittest.main()

