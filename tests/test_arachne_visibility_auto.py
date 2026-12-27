"""Portable V8 first-blocked-pair tests and optional original scenes.

Run python tests/test_arachne_visibility_auto.py [n21-input] [n20-input v7-camera-plan.json].
"""
import copy
import hashlib
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from arachne_visibility_proof import PrefixRaycast,choose_first_blocked_pair,safe_anchor_samples
from arachne_director_plan import make_span,verify_teaching_plan
if __package__:
    from .test_arachne_visibility_proof import fixture, box
else:
    from test_arachne_visibility_proof import fixture, box


def interior_fixture():
    p,r=fixture()
    # A fifth independent source step remains wide. Two middle steps have
    # their own held rows, demonstrating that all of each hold is replaced.
    extra=np.array([[.65,.1,-.1],[.75,.2,.1]])
    vertex,tri=box(*extra)
    r=PrefixRaycast(r.triangles+[tri],r.vertices+[vertex],np.concatenate([r.bounds,extra[None]]))
    p['sourceStepCount']=5
    p['frames']=[
       {'frame':k,'sourceStep':n,'camera':p['sourceCamera'],'representative':n!=5}
       for k,n in enumerate([1,2,3,3,4,4,5])
    ]
    return p,r


class VisibilityAutoTests(unittest.TestCase):
    def test_first_nonterminal_pair_and_true_prefix(self):
        p,r=interior_fixture()
        a=choose_first_blocked_pair(p,r)
        self.assertEqual(a,choose_first_blocked_pair(p,r))
        self.assertEqual(a['policy'],'first-blocked-pair-v1')
        self.assertEqual(a['steps'],[3,4]);self.assertEqual(a['groupSteps'],[1,2,3,4])
        self.assertEqual([x['frame'] for x in a['wideCenterBlockers']],[2,3,4,5])
        self.assertEqual({x['firstHitStep'] for x in a['wideCenterBlockers']},{2})
        self.assertLessEqual(a['elevationDegrees'],0)
        for proof in a['sampleProof']:
            self.assertGreaterEqual(proof['safeAnchorRaysHit'],1)
            self.assertGreaterEqual(proof['safeAnchorPixel'][1],255)
            self.assertLessEqual(proof['safeAnchorPixel'][1],666)

    def test_pair_blocker_must_hold_on_every_frame_and_rep(self):
        p,r=interior_fixture()
        a=choose_first_blocked_pair(p,r)
        q=copy.deepcopy(p);q['frames'][3]['camera']=a['camera']
        with self.assertRaisesRegex(ValueError,'no consecutive representative pair'):
            choose_first_blocked_pair(q,r)
        q=copy.deepcopy(p);q['frames'][3]['representative']=False
        with self.assertRaisesRegex(ValueError,'no consecutive representative pair'):
            choose_first_blocked_pair(q,r)

    def test_safe_anchor_is_hard_gate(self):
        p,r=interior_fixture()
        with patch('arachne_visibility_proof.safe_anchor_samples',return_value=None):
            with self.assertRaisesRegex(ValueError,'no shared low camera'):
                choose_first_blocked_pair(p,r)

    def test_sample_projection_not_center_only(self):
        eye=[0,0,-1];camera={'eye':eye,'target':[0,0,0],'up':[0,1,0],'fov':90,'projection':'perspective'}
        # Center pixel is above HUD safety line; lower vertices sit within it.
        # All rays return step1 to isolate projection/safe-anchor gate.
        verts=np.array([[-.1,.2,0],[.1,.2,0],[-.1,.8,0],[.1,.8,0]])
        r=PrefixRaycast([np.empty((0,3,3))],[verts],np.array([[[-.1,.2,0],[.1,.8,0]]]))
        r.first_hit=lambda eye,delta,n:1
        result=safe_anchor_samples(r,camera,1)
        self.assertIsNotNone(result)
        self.assertGreaterEqual(result['safeAnchorPixel'][1],255)
        self.assertLessEqual(result['safeAnchorPixel'][1],666)
        # No projected hit if all first-hit rays are another source object.
        r.first_hit=lambda eye,delta,n:0
        self.assertIsNone(safe_anchor_samples(r,camera,1))


def verified_input(root):
    raw=(root/'model.glb').read_bytes()
    spec_bytes=(root/'steps.json').read_bytes()
    proof=json.loads((root/'proof.json').read_text(encoding='utf-8'))
    assert hashlib.sha256(raw).hexdigest()==proof['glbSha256']
    assert hashlib.sha256(spec_bytes).hexdigest()==proof['stepsSha256']
    return json.loads(spec_bytes),raw,proof


def actual_n21(root):
    spec,raw,proof=verified_input(root)
    wide=make_span(spec,raw,proof,781,796)
    v8=make_span(spec,raw,proof,781,796,visibility_auto=True)
    assert len(wide['frames'])==len(v8['frames'])==108
    assert v8['sourceGroup']==wide['sourceGroup']
    assert v8['sourceGroup']['repSteps']==[781,786]
    assert v8['visibilityClose']['steps']==[786,787]
    assert v8['visibilityClose']['groupSteps']==[784,785,786,787]
    assert v8['visibilityClose']['selectedIndex']==74
    assert len(v8['visibilityClose']['wideCenterBlockers'])==28
    assert {r['firstHitStep'] for r in v8['visibilityClose']['wideCenterBlockers']}=={781}
    assert [q['safeAnchorRaysHit'] for q in v8['visibilityClose']['sampleProof']]==[4,2]
    assert all(a['sourceStep']==b['sourceStep'] for a,b in zip(wide['frames'],v8['frames']))
    assert sum(a==b for a,b in zip(wide['frames'],v8['frames']))==80
    assert {b['sourceStep'] for a,b in zip(wide['frames'],v8['frames']) if a!=b}=={786,787}
    assert verify_teaching_plan(spec,v8,raw,proof)
    negatives=[
        lambda p:p['visibilityClose'].update(policy='unknown'),
        lambda p:p['visibilityClose'].update(steps=[787,788]),
        lambda p:p['visibilityClose'].update(groupSteps=[781,782]),
        lambda p:p['visibilityClose'].update(selectedIndex=73),
        lambda p:p['visibilityClose']['sampleProof'][1]['safeAnchorPixel'].__setitem__(1,200),
        lambda p:p['visibilityClose']['sampleProof'][1].update(safeAnchorRaysHit=0),
        lambda p:p['visibilityClose']['wideCenterBlockers'][0].update(firstHitStep=782),
        lambda p:p['frames'][39].update(why='occluded terminal part: independent view'),
        lambda p:p['frames'][67].update(camera=p['visibilityClose']['camera']),
        lambda p:p.pop('visibilityClose'),
    ]
    for mutate in negatives:
        q=copy.deepcopy(v8);mutate(q)
        try:verify_teaching_plan(spec,q,raw,proof)
        except ValueError:pass
        else:raise AssertionError('tampered V8 plan accepted')
    print(json.dumps({'N21':{'wideFramesUnchanged':80,'changedFrames':28,'tamperNegatives':len(negatives),
                             'selection':v8['visibilityClose']}},ensure_ascii=False,indent=2))


def legacy_v7(root,path):
    spec,raw,proof=verified_input(root)
    v7=make_span(spec,raw,proof,397,417,visibility_close=True)
    v7['stepsSha256']=proof['stepsSha256']
    encoded=(json.dumps(v7,ensure_ascii=False,indent=2)+'\n').encode()
    assert encoded==path.read_bytes()
    assert verify_teaching_plan(spec,v7,raw,proof)
    print('V7 legacy byte-identical; SHA256',hashlib.sha256(encoded).hexdigest())


if __name__=='__main__':
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(VisibilityAutoTests)
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():sys.exit(1)
    if len(sys.argv)>1: actual_n21(Path(sys.argv[1]))
    if len(sys.argv)==4: legacy_v7(Path(sys.argv[2]),Path(sys.argv[3]))
    elif len(sys.argv)>2: raise SystemExit('expected N21 input and optional N20 input + V7 plan')
