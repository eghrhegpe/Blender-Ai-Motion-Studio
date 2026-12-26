"""Portable geometry negatives; optional SHA-bound actual N20 replay.

python tests/test_arachne_visibility_proof.py [inputs/n20] [old-camera-plan.json]
"""
import copy
import hashlib
import json
import sys
import unittest
from pathlib import Path
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from arachne_visibility_proof import PrefixRaycast,choose_terminal_close
from arachne_director_plan import make_span,verify_teaching_plan

FACES=[(0,2,1),(0,3,2),(4,5,6),(4,6,7),(0,4,7),(0,7,3),(1,2,6),(1,6,5),(0,1,5),(0,5,4),(3,7,6),(3,6,2)]
def box(lo,hi):
    x,y,z=lo;X,Y,Z=hi
    v=np.array([[x,y,z],[X,y,z],[X,Y,z],[x,Y,z],[x,y,Z],[X,y,Z],[X,Y,Z],[x,Y,Z]],dtype=float)
    return v,v[np.array(FACES)]

def fixture():
    # Four root meshes: ground, upper plate, two terminal occluded parts.
    bounds=np.array([[[-.8,-.12,-.8],[.8,-.1,.8]],
                     [[-.5,.45,-.5],[.5,.5,.5]],
                     [[-.19,.18,-.08],[-.04,.25,.08]],
                     [[.04,.18,-.08],[.19,.25,.08]]])
    parts=[box(*b) for b in bounds];ray=PrefixRaycast([x[1] for x in parts],[x[0] for x in parts],bounds)
    cam={'eye':[.2,4,-.5],'target':[0,.2,0],'projection':'perspective','fov':37,'up':[0,1,0],'orthoHeight':1}
    plan={'sourceStart':1,'sourceStepCount':4,'sourceCamera':cam,'frames':[{'frame':i,'sourceStep':i+1,'camera':cam,'representative':True} for i in range(4)]}
    return plan,ray

class VisibilityProofTests(unittest.TestCase):
    def test_shared_terminal_candidate_and_real_occlusion(self):
        p,r=fixture();self.assertEqual(r.center_hit(p['sourceCamera'],3),2);self.assertEqual(r.center_hit(p['sourceCamera'],4),2)
        a=choose_terminal_close(p,r);b=choose_terminal_close(p,r)
        self.assertEqual(a,b);self.assertEqual(a['steps'],[3,4]);self.assertEqual(a['groupSteps'],[1,2,3,4])
        self.assertEqual([x['firstHitStep'] for x in a['wideCenterBlockers']],[2,2])
        for proof in a['sampleProof']:
            self.assertEqual(proof['centerFirstHit'],proof['step'])
            self.assertGreaterEqual(proof['vertexRaysHit'],4);self.assertGreaterEqual(proof['gridRaysHit'],5)
            self.assertLessEqual(proof['projectedBoundsNDC'][1][1],1-2*205/720)
    def test_negative_already_visible_nonrep_and_no_shared_candidate(self):
        p,r=fixture();a=choose_terminal_close(p,r);q=copy.deepcopy(p)
        q['frames'][-1]['camera']=a['camera']
        with self.assertRaises(ValueError):choose_terminal_close(q,r)
        q=copy.deepcopy(p);q['frames'][-1]['representative']=False
        with self.assertRaises(ValueError):choose_terminal_close(q,r)
        original=r.target_proof
        r.target_proof=lambda cam,n:None if n==4 else original(cam,n)
        with self.assertRaises(ValueError):choose_terminal_close(p,r)
    def test_visible_prefix_and_parallel_rays_and_ambiguous_tie(self):
        # Far box at source 1 and nearer box at source 2; a future blocker
        # cannot affect the first checkpoint. Identical third box is ambiguous.
        bounds=np.array([[[-1,-1,0],[1,1,.1]],[[-.3,-.3,1],[.3,.3,1.1]],[[-.3,-.3,1],[.3,.3,1.1]]])
        parts=[box(*b) for b in bounds];ray=PrefixRaycast([x[1] for x in parts],[x[0] for x in parts],bounds)
        self.assertEqual(ray.first_hit([0,0,2],[0,0,-1],1),1)
        self.assertEqual(ray.first_hit([0,0,2],[0,0,-1],2),2)
        self.assertIsNone(ray.first_hit([0,0,2],[0,0,-1],3))
        self.assertIsNone(ray.first_hit([2,0,2],[0,0,-1],2))

def actual_n20(root,old=None):
    raw=(root/'model.glb').read_bytes();spec_bytes=(root/'steps.json').read_bytes()
    spec=json.loads(spec_bytes);proof=json.loads((root/'proof.json').read_text())
    assert hashlib.sha256(spec_bytes).hexdigest()==proof['stepsSha256']
    assert hashlib.sha256(raw).hexdigest()==proof['glbSha256']
    # Test contract uses the actual archived lamp chapter only; algorithm
    # itself is independent of names and absolute state numbers.
    v6=make_span(spec,raw,proof,397,417);v6['stepsSha256']=proof['stepsSha256']
    v7=make_span(spec,raw,proof,397,417,visibility_close=True);v7['stepsSha256']=proof['stepsSha256']
    assert len(v6['frames'])==len(v7['frames'])==138
    assert sum(a==b for a,b in zip(v6['frames'],v7['frames']))==118
    changed={b['sourceStep'] for a,b in zip(v6['frames'],v7['frames']) if a!=b}
    assert changed=={416,417}
    assert v7['visibilityClose']['steps']==[416,417]
    assert len(v7['visibilityClose']['wideCenterBlockers'])==20
    assert {r['firstHitStep'] for r in v7['visibilityClose']['wideCenterBlockers']}=={414}
    assert all(f['sourceStep']!=402 or f['mode']!='visibility-close' for f in v7['frames'])
    assert verify_teaching_plan(spec,v7,raw,proof)
    mutations=[
        lambda q:q['visibilityClose']['sampleProof'][0].update(gridRaysHit=25),
        lambda q:q['visibilityClose'].update(steps=[402,417]),
        lambda q:q['visibilityClose']['camera']['eye'].__setitem__(0,9),
        lambda q:q['visibilityClose']['wideCenterBlockers'][0].update(firstHitStep=402),
        lambda q:q['frames'][-1].update(why='first primitive shape'),
        lambda q:q['frames'][-1]['camera']['eye'].__setitem__(0,8),
        lambda q:q.pop('visibilityClose'),
        lambda q:q['frames'][0].update(mode='visibility-close'),
    ]
    for mutate in mutations:
        q=copy.deepcopy(v7);mutate(q)
        try:verify_teaching_plan(spec,q,raw,proof)
        except ValueError:pass
        else:raise AssertionError('tampered visibility close plan passed')
    if old is not None:
        rendered_old=json.loads(old.read_text())
        assert v6==rendered_old
        assert (json.dumps(v6,ensure_ascii=False,indent=2)+'\n').encode()==old.read_bytes()
    print(json.dumps({'legacyExact':old is not None,'changedFrames':20,'unchangedFrames':118,'tamperNegatives':len(mutations),
                      'selection':v7['visibilityClose']},ensure_ascii=False,indent=2))

if __name__=='__main__':
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(VisibilityProofTests)
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():sys.exit(1)
    if len(sys.argv)>1:actual_n20(Path(sys.argv[1]),Path(sys.argv[2]) if len(sys.argv)>2 else None)
