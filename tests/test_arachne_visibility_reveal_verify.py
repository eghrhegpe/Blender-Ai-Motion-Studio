import copy
import json
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from arachne_director_verify import (_reveal_steps,_reveal_ray_hit,_reveal_fit,_reveal_geometry,_chapter_pixel_hit,
    _project_box,_verify_visibility_reveal,compare_v6_baseline,_linked_detail_steps,_verify_callout,_verified_callout_context,_check_composited_context,_scrim_rgb,_verify_interior_anchor)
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

    def test_nonterminal_auto_and_rerouted_detail(self):
        p=fixture();p['sourceGroup']['start']=4
        p['visibilityClose'].update(policy='first-blocked-pair-v1',steps=[6,7],groupSteps=[4,5,6,7])
        for r in p['frames']:
            st=r['sourceStep'];active=st in (6,7)
            r.update(mode='visibility-close' if active else 'growth',
                     representative=active,why='occluded neighboring parts: independent view' if active else 'geometry growth')
        self.assertEqual(_reveal_steps(p),[6,7]);self.assertEqual(_linked_detail_steps(p),[4,5])
        for mutation in [
            lambda q:q['visibilityClose'].update(policy='unknown'),
            lambda q:q['visibilityClose'].update(steps=[5,7]),
            lambda q:q['visibilityClose'].update(groupSteps=[5,6,7]),
            lambda q:q['frames'][2].update(why='occluded terminal part: independent view'),
            lambda q:q['sourceGroup'].update(repSteps=[6,7])]:
            q=copy.deepcopy(p);mutation(q)
            with self.assertRaises(ValueError):_reveal_steps(q)

    def test_callout_rect_and_pixels(self):
        import numpy as np
        w,h=1280,720;target=[420,310,480,360];group=[400,300,500,400];anchor=[450,330]
        raw=np.zeros((h,w,4),dtype=np.uint8);raw[300:401,400:501]=[120,130,140,255]
        composite=raw.copy()
        c={'basis':'native world mesh AABB projected through actual captured camera','canvas':[w,h],
           'padding':12,'anchor':anchor,'targetRect':target,'groupRect':group,
           'originalPanelRect':[430,300,700,350],'mode':'target-safe-card',
           'panelRect':[118,305,388,355],'endpoint':[388,330],'side':'left','groupClear':True}
        self.assertEqual(_verify_callout(c,anchor,target,group,raw.tobytes(),composite.tobytes(),w,h)[0],'target-safe-card')
        for changes in ({'panelRect':[470,300,740,370]}, {'targetRect':[100,100,200,200]},
                        {'panelRect':[510,300,780,370]}, {'padding':0}):
            with self.assertRaises(ValueError):
                _verify_callout({**c,**changes},anchor,target,group,raw.tobytes(),composite.tobytes(),w,h)
        fallback={**c,'groupRect':[0,205,1280,666],'mode':'anchor-only','panelRect':None,'endpoint':None,'side':None,'groupClear':False}
        self.assertEqual(_verify_callout(fallback,anchor,target,fallback['groupRect'],raw.tobytes(),composite.tobytes(),w,h)[0],'anchor-only')
        composite[310:355,420:480]=[7,7,7,255]
        with self.assertRaisesRegex(ValueError,'covers native'):
            _verify_callout(c,anchor,target,group,raw.tobytes(),composite.tobytes(),w,h)

    def test_precise_callout_context_mask_negative_controls(self):
        import numpy as np
        w,h=1280,720;target=[420,310,480,360];group=[400,300,500,400];anchor=[450,330]
        raw=np.zeros((h,w,4),dtype=np.uint8);raw[:]=[240,240,240,255]
        composite=raw.copy()
        for y in range(205):composite[y,:,:3]=_scrim_rgb([240]*3,y,h)
        c={'basis':'native world mesh AABB projected through actual captured camera','canvas':[w,h],
           'padding':12,'anchor':anchor,'targetRect':target,'groupRect':group,
           'originalPanelRect':[430,300,700,350],'mode':'target-safe-card',
           'panelRect':[118,305,388,355],'endpoint':[388,330],'side':'left','groupClear':True}
        composite[305:355,118:388,:3]=[14,36,46]
        composite[330,388:451,:3]=[155,241,221]
        args=(anchor,target,group,raw.tobytes())
        proof,metrics=_verified_callout_context(c,*args,composite.tobytes(),w,h)
        self.assertGreater(metrics['visibleOpaqueFraction'],.97)
        self.assertEqual(metrics['fullRGBMAE'],0)
        self.assertGreater(metrics['unmaskedRGBMAE'],0)
        for changes in [{'originalPanelRect':[0,0,500,50]},
                        {'panelRect':[0,305,388,355]},
                        {'panelRect':[410,305,680,355]},
                        {'endpoint':[388,340]}]:
            with self.assertRaises(ValueError):
                _verified_callout_context({**c,**changes},*args,composite.tobytes(),w,h)
        wrong=composite.copy();wrong[330,388:451,:3]=[240]*3
        wrong[340,388:451,:3]=[155,241,221]
        with self.assertRaisesRegex(ValueError,'leader absent'):
            _verified_callout_context(c,*args,wrong.tobytes(),w,h)
        missing=composite.copy();missing[305:355,118:388,:3]=[240]*3
        with self.assertRaisesRegex(ValueError,'card missing'):
            _verified_callout_context(c,*args,missing.tobytes(),w,h)
        over=composite.copy();over[350:620,70:390,:3]=[14,36,46]
        with self.assertRaisesRegex(ValueError,'does not show'):
            _verified_callout_context(c,*args,over.tobytes(),w,h)
        overlap=composite.copy();overlap[320:350,425:475,:3]=[14,36,46]
        with self.assertRaisesRegex(ValueError,'covers native'):
            _verified_callout_context(c,*args,overlap.tobytes(),w,h)
        # Normal/no-callout frames keep strict original full-context check.
        with self.assertRaisesRegex(ValueError,'does not show'):
            _check_composited_context(raw.tobytes(),over.tobytes(),w,h,True)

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

    def test_chapter_anchor_requires_exact_pixel_and_current_prefix(self):
        import numpy as np
        camera={**CAM,'eye':[0,0,2]}
        near=[[-1,-1,1],[1,-1,1],[0,1,1]]
        far=[[-1,-1,0],[1,-1,0],[0,1,0]]
        geo=(np.asarray([near,far],float),np.array([3,2]),np.array([True,True]),np.array([False,False]))
        checked=set()
        center=[640.5/1280,360.5/720]
        def verify(anchor=center,st=2,cam=camera):
            return _chapter_pixel_hit(geo,cam,anchor,st,1280,720,checked)
        for _ in range(2):self.assertEqual(verify(),(640,360))
        self.assertEqual(len(checked),1)
        # Same pixel, new prefix. Step 3 is now the frontmost part.
        self.assertEqual(verify(st=3),(640,360))
        self.assertEqual(len(checked),2)
        with self.assertRaisesRegex(ValueError,'blocked'):verify(st=4)
        with self.assertRaisesRegex(ValueError,'blocked'):verify(cam={**camera,'target':[6,0,0]})
        with self.assertRaisesRegex(ValueError,'perspective'):verify(cam={**camera,'projection':'orthographic'})
        for bad in [None,[],[True,center[1]],[math.nan,.5],[.5,.5],[center[0],79.5/720],[center[0],666.5/720]]:
            with self.subTest(bad=bad),self.assertRaises(ValueError):verify(bad)

    def test_strict_interior_opaque_pixel_center_and_seed(self):
        import numpy as np
        w,h=128,72
        camera={**CAM,'eye':[0,0,2]}
        near=[[-1,-1,1],[1,-1,1],[0,1,1]]
        far=[[-1,-1,0],[1,-1,0],[0,1,0]]
        geo=(np.asarray([near,far],float),np.array([5,4]),np.array([True,True]),np.array([False,False]))
        a=[64.5,36.5];raw=bytes([240,240,240,255])*(w*h)
        v={'actualCamera':camera,'safeFirstHits':1,'interiorSelection':{
           'policy':'opaque-interior-pixel-v1','radiusPixels':3,'minNeighborhoodAlpha':255,
           'seed':[64.2,36.2],'seedIndex':0,'candidateCount':9,'checked':1}}
        self.assertEqual(_verify_interior_anchor(v,a,raw,w,h,geo,4,{}),9)
        with self.assertRaisesRegex(ValueError,'target first-hit'):
            _verify_interior_anchor(v,a,raw,w,h,(geo[0],np.array([3,4]),geo[2],geo[3]),4,{})
        wrong=bytearray(raw);wrong[(35*w+63)*4+3]=254
        with self.assertRaisesRegex(ValueError,'3x3 alpha'):
            _verify_interior_anchor(v,a,bytes(wrong),w,h,geo,4,{})
        with self.assertRaisesRegex(ValueError,'pixel center'):
            _verify_interior_anchor(v,[64.4,36.5],raw,w,h,geo,4,{})
        q=copy.deepcopy(v);q['interiorSelection']['seed']=[69,36]
        with self.assertRaisesRegex(ValueError,'bounded'):
            _verify_interior_anchor(q,a,raw,w,h,geo,4,{})
        q=copy.deepcopy(v);q['interiorSelection']['candidateCount']=50
        with self.assertRaisesRegex(ValueError,'counters'):
            _verify_interior_anchor(q,a,raw,w,h,geo,4,{})
 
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
    if cfg.get("policy") is None:assert reveal==[416,417]
    box,ndc,elevation=_reveal_fit(cfg,geometry,data,1280,720)
    geo=_reveal_geometry(*geometry,data['steps'],reveal[-1])
    for st in reveal:
        r=_project_box(step_world_bounds(*geometry,data['steps'][st-1]),cfg['camera'],1280,720)
        a=[(r[0]+r[2])/2,(r[1]+r[3])/2]
        if cfg.get('policy')=='first-blocked-pair-v1':
            # Verify a truly safe actual pixel, not just a possibly occluded center.
            candidates=[a]+[[r[0]+(r[2]-r[0])*x/10,r[1]+(r[3]-r[1])*y/10]
                            for y in range(10,-1,-1) for x in range(11)]
            safe=next((p for p in candidates if 0<=p[0]<1280 and 255<=p[1]<=666 and
                       _reveal_ray_hit(geo,cfg['camera'],p,st,1280,720)==st),None)
            assert safe is not None,(st,r)
        else:assert _reveal_ray_hit(geo,cfg['camera'],a,st,1280,720)==st,(st,a)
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
