import copy
import json
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from arachne_director_verify import (_reveal_steps,_reveal_ray_hit,_reveal_fit,_reveal_geometry,
    _project_box,_verify_visibility_reveal,compare_v6_baseline)
from arachne_glb_bounds import verified_document,step_world_bounds

CAM={'eye':[0,-.25,2],'target':[0,0,0],'up':[0,1,0],'projection':'perspective','fov':37,'orthoHeight':1}
def fixture():
    rows=[{'sourceStep':n,'camera':copy.deepcopy(CAM),'mode':'visibility-close' if n in (9,10) else 'growth',
           'why':'occluded terminal part: independent view' if n in (9,10) else 'geometry growth',
           'representative':n in (9,10)} for n in range(4,11)]
    return {'sourceGroup':{'kind':'verified-native-chapter-span','end':10,'repSteps':[4,5,6]},
            'visibilityClose':{'steps':[9,10],'groupSteps':[7,8,9,10],'camera':CAM},
            'frames':rows}
def baseline_fixture():
    m={'source':{'x':'y'},'range':{'start':4,'end':10},'renderedSteps':7,'detailCaptures':[{'file':'test'}],
       'frames':[{'step':i,'outputFrame':i-4,'visible':i,'node':i,'name':str(i),
                  'actualCamera':copy.deepcopy(CAM),'nativeCaptureSha256':str(i),'mainTriangles':i*12,'screenAnchor':None}
                 for i in range(4,11)]}
    new=copy.deepcopy(m)
    for f in new['frames'][-2:]:f['actualCamera']['eye'][1]-=.5
    return m,new

class RevealProof(unittest.TestCase):
    def test_scope_and_old_compatibility(self):
        p=fixture();self.assertEqual(_reveal_steps(p),[9,10])
        legacy=copy.deepcopy(p);legacy.pop('visibilityClose')
        for r in legacy['frames']:r['mode']='growth'
        self.assertEqual(_reveal_steps(legacy),[])
        self.assertEqual(_verify_visibility_reveal({},legacy,{'frames':[{}]},None,None,None),(None,[],[]))
        with self.assertRaisesRegex(ValueError,'unplanned native visibility'):
            _verify_visibility_reveal({},legacy,{'frames':[{'visibilityReveal':{}}]},None,None,None)
        for mutate in [
            lambda p:p['visibilityClose']['steps'].reverse(),
            lambda p:p['visibilityClose']['groupSteps'].pop(),
            lambda p:p['frames'][0].update(mode='visibility-close'),
            lambda p:p['frames'][-1].update(mode='growth'),
            lambda p:p['frames'][-1]['camera'].update(eye=[1,2,3]),
            lambda p:p['sourceGroup'].update(repSteps=[4,5,9]),
            lambda p:p.pop('visibilityClose')]:
            with self.subTest(mutate=mutate):
                q=copy.deepcopy(p);mutate(q)
                with self.assertRaises(ValueError):_reveal_steps(q)

    def test_independent_first_hit_and_prefix(self):
        import numpy as np
        camera={**CAM,'eye':[0,0,2]}
        # Both front-facing triangles overlap in projection. Reveal cannot
        # name a target behind an already-visible source triangle.
        near=[[-1,-1,1],[1,-1,1],[0,1,1]]
        far=[[-1,-1,0],[1,-1,0],[0,1,0]]
        g=(np.asarray([near,far],float),np.array([3,4]),np.array([True,True]),np.array([False,False]))
        self.assertEqual(_reveal_ray_hit(g,camera,[640,360],4,1280,720),3)
        # If the nearer triangle is not yet constructed, the far target wins.
        future=(g[0],np.array([5,4]),g[2],g[3])
        self.assertEqual(_reveal_ray_hit(future,camera,[640,360],4,1280,720),4)
        # A hit on translucent nearer blocker is never claimed as opaque.
        transp=(g[0],g[1],np.array([False,True]),g[3])
        self.assertIsNone(_reveal_ray_hit(transp,camera,[640,360],4,1280,720))
        # Coplanar different object ambiguous => no verified target.
        coincident=(np.asarray([far,far],float),g[1],g[2],g[3])
        self.assertIsNone(_reveal_ray_hit(coincident,camera,[640,360],4,1280,720))

    def test_baseline_tampering(self):
        old,new=baseline_fixture()
        p=compare_v6_baseline(old,new,[9,10]);self.assertEqual(p['unchangedNativeFrames'],5)
        for mutate in [
            lambda q:q['frames'][0].update(nativeCaptureSha256='forged'),
            lambda q:q['frames'][0].update(actualCamera={}),
            lambda q:q['frames'][0].update(step=5),
            lambda q:q['detailCaptures'][0].update(file='forged'),
            lambda q:q['source'].update(x='forged')]:
            with self.subTest(mutate=mutate):
                q=copy.deepcopy(new);mutate(q)
                with self.assertRaises(ValueError):compare_v6_baseline(old,q,[9,10])

def actual_source_test(inputs,plan_path,baseline_path=None):
    """Optional original-source regression after actual plan derivation."""
    data=json.loads((inputs/'steps.json').read_bytes())
    proof=json.loads((inputs/'proof.json').read_bytes())
    geometry=verified_document((inputs/'model.glb').read_bytes(),proof)
    plan=json.loads(plan_path.read_bytes());reveal=_reveal_steps(plan);cfg=plan['visibilityClose']
    assert reveal==[416,417]
    box,ndc,elevation=_reveal_fit(cfg,geometry,data,1280,720)
    geo=_reveal_geometry(*geometry,data['steps'],417)
    for st in reveal:
        r=_project_box(step_world_bounds(*geometry,data['steps'][st-1]),cfg['camera'],1280,720)
        a=[(r[0]+r[2])/2,(r[1]+r[3])/2]
        assert _reveal_ray_hit(geo,cfg['camera'],a,st,1280,720)==st,(st,a)
    print(json.dumps({'groupProjectedRect':box,'maxGroupNDC':ndc,'elevation':elevation,
                      'sourceTriangles':len(geo[0]),'targetHits':reveal}))
    if baseline_path:
        old=json.loads(baseline_path.read_bytes());new=copy.deepcopy(old)
        for f in new['frames']:
            if f['step'] in reveal:f['actualCamera']=cfg['camera']
        assert compare_v6_baseline(old,new,reveal)['unchangedNativeFrames']==118

if __name__=='__main__':
    import argparse
    ap=argparse.ArgumentParser();ap.add_argument('--inputs',type=Path);ap.add_argument('--plan',type=Path);ap.add_argument('--baseline',type=Path);a=ap.parse_args()
    result=unittest.main(argv=[sys.argv[0]],exit=False)
    if not result.result.wasSuccessful():sys.exit(1)
    if a.inputs or a.plan:
        if not a.inputs or not a.plan:ap.error('both inputs and plan required')
        actual_source_test(a.inputs,a.plan,a.baseline)
