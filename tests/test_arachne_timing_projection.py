import copy, hashlib, json, unittest, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from arachne_timing_projection import from_fixed_manifest,from_camera_plan

class TestTimingProjection(unittest.TestCase):
    def setUp(self):
        self.raw=json.dumps({'schema':'arachne-full-derived-v1','steps':[{}, {}, {}],'glassAnnex':{'kind':'test'}}).encode()
        self.digest=hashlib.sha256(self.raw).hexdigest()
        self.full={'schema':'arachne-native-v8-merged-v1','source':{'stepsSha256':self.digest},'totalSteps':4,
                   'fps':24,'mode':'full','complete':True,'renderedSteps':4,'encodedFrameCount':96,
                   'frames':[{'step':n,'visible':min(n,3)} for n in range(1,5)]}
    def test_legacy_full(self):
        p=from_fixed_manifest(self.raw,self.full)
        self.assertIs(p['complete'],True)
        self.assertEqual(p['steps'],[dict(step=n,startFrame=(n-1)*24,endFrame=n*24) for n in range(1,5)])
    def test_legacy_smoke_even_if_all(self):
        s={**self.full,'mode':'smoke','complete':False}
        self.assertFalse(from_fixed_manifest(self.raw,s)['complete'])
        s['complete']=True
        with self.assertRaises(ValueError):from_fixed_manifest(self.raw,s)
    def test_fixed_partial(self):
        s={**self.full,'schema':'arachne-fixed-part-render-v1','range':{'start':2,'end':3},'status':'passed',
           'renderer':'arachne-native-v8','secondsPerPart':1,'frameCount':2,'renderedDistinctStates':2,
           'renderedSteps':2,'encodedFrameCount':48,'durationSeconds':2,'complete':False,'frames':self.full['frames'][1:3]}
        p=from_fixed_manifest(self.raw,s)
        self.assertEqual(p['steps'],[dict(step=2,startFrame=0,endFrame=24),dict(step=3,startFrame=24,endFrame=48)])
        s['complete']=True
        with self.assertRaises(ValueError):from_fixed_manifest(self.raw,s)
    def test_negative_full(self):
        for key,value in [('encodedFrameCount',95),('totalSteps',3),('renderedSteps',3),('complete',False),
                          ('frames',self.full['frames'][:-1]),('frames',self.full['frames'][::-1]),
                          ('frames',[self.full['frames'][0]]*4),('source',{'stepsSha256':'no'})]:
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):
                from_fixed_manifest(self.raw,{**self.full,key:value})
    def test_v5_span_shape(self):
        # Same absolute range, camera cadence and context as the verified
        # native lamp plan, but portable timing-only fixture (not geometry).
        raw=json.dumps({'schema':'arachne-full-derived-v1','steps':[{}]*1195}).encode()
        rows=[]
        for step,n in zip(range(397,418),[20,10,3,3,18,10,3,3,3,3,3,3,3,3,3,3,3,18,3,10,10]):
            rows.extend([{'frame':len(rows)+j,'sourceStep':step} for j in range(n)])
        # The actual renderer uses an exact source plan rather than this fixture.
        plan={'stepsSha256':hashlib.sha256(raw).hexdigest(),'fps':12,
              'sourceStart':397,'sourceStepCount':21,'prebuiltContextCount':396,
              'sourceGroup':{'kind':'verified-native-chapter-span','start':397,'end':417},
              'durationSeconds':len(rows)/12,'frames':rows}
        p=from_camera_plan(raw,plan)
        self.assertEqual((p['sourceStart'],p['sourceEnd'],p['encodedFrameCount'],p['complete']), (397,417,276,False))
        self.assertEqual(len(p['steps']),21)
        self.assertEqual(p['steps'][0],{'step':397,'startFrame':0,'endFrame':40})
        self.assertEqual(p['steps'][-1]['endFrame'],276)
        self.assertTrue(all(a['endFrame']==b['startFrame'] for a,b in zip(p['steps'],p['steps'][1:])))
        for key,value in [('durationSeconds',11.4),('complete',True),('prebuiltContextCount',395),
                          ('sourceStart',398),('sourceStepCount',20),('fps',10)]:
            with self.subTest(key=key),self.assertRaises(ValueError):
                from_camera_plan(raw,{**plan,key:value})
        actions=[lambda r:r.pop(0),lambda r:r[5].update(frame=3),lambda r:r[20].update(sourceStep=399),
                 lambda r:r[30].update(sourceStep=397),lambda r:r[-1].update(sourceStep=416),
                 lambda r:r[-1].update(sourceStep=418)]
        for act in actions:
            bad=copy.deepcopy(plan);act(bad['frames'])
            with self.assertRaises(ValueError):from_camera_plan(raw,bad)

if __name__=='__main__':unittest.main()
