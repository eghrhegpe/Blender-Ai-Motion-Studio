# test-suite: unit
"""Real course sidecars plus small timing-only controls; optional existing film proofs."""
import copy
import hashlib
import json
import os
from pathlib import Path
import unittest
import zipfile
import sys

ROOT=Path(os.environ.get('BAMS_TIMING_REPO',Path(__file__).resolve().parents[1]))
sys.path.insert(0,str(ROOT/'scripts'))
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from scripts.film_timing_query import project_blender, project_arachne, project_procedural, project_joined_intro, query_step, query_frame
from scripts.arachne_v8_bundle import canonicalize_preview

class Timing(unittest.TestCase):
    def test_real_quarry(self):
        p=project_procedural(ROOT/'courses/quarry-procedural/quarry-procedural.json')
        self.assertEqual((p['fps'],p['encodedFrameCount'],p['totalSteps'],len(p['steps'])),(30,900,2684,281))
        self.assertTrue(p['sourceCoverageComplete']);self.assertFalse(p['complete']);self.assertFalse(p['allSourceStepsSampled'])
        self.assertEqual(query_frame(p,0),{'kind':'sampled-anchor','step':0,'sampledFrame':True})
        self.assertEqual(query_frame(p,1),{'kind':'sampled-anchor','step':0,'sampledFrame':False})
        self.assertIsNone(query_step(p,15))
        self.assertEqual(query_step(p,2683)['sampleFrames'],[898])
        for frame in (-1,900,True):
            with self.assertRaises(ValueError):query_frame(p,frame)

    def test_fixed_legacy_and_negative(self):
        source=json.dumps({'schema':'arachne-full-derived-v1','steps':[{},{}]}).encode()
        m=dict(schema='arachne-native-v8-merged-v1',source={'stepsSha256':hashlib.sha256(source).hexdigest()},
               totalSteps=2,fps=24,mode='full',complete=True,renderedSteps=2,encodedFrameCount=48,
               frames=[{'step':1,'visible':1},{'step':2,'visible':2}])
        p=project_arachne(source,m)
        self.assertEqual(query_step(p,2)['startFrame'],24)
        self.assertEqual(query_frame(p,23)['step'],1);self.assertEqual(query_frame(p,24)['step'],2)
        self.assertIsNone(query_step(p,3))
        for field,value in [('encodedFrameCount',47),('fps',30),('complete',False)]:
            bad=dict(m,**{field:value})
            with self.assertRaises(ValueError):project_arachne(source,bad)
        with self.assertRaises(ValueError):project_arachne(source+b' ',m)

    def test_formal_tiny_contract(self):
        src=json.dumps({'chapters':[{'steps':[{},{}]}]}).encode()
        rows=[{'sourceFrame':i,'sha256':'a'*64,'kind':kind} for i,kind in enumerate(['intro','operation','operation','operation','outro'])]
        for i,step in [(1,1),(2,1),(3,2)]:rows[i]['step']=step
        proof={'schema':'bams.formal.shared.v1','export':{'source':{'course':hashlib.sha256(src).hexdigest()}},
               'timeline':{'fps':30,'introEnd':1,'outroStart':4,'totalFrames':5},'fps':30,'frames':5,'duration':5/30,
               'probe':{'streams':[{'codec_type':'video','nb_read_frames':'5','r_frame_rate':'30/1'}]},'records':rows}
        p=project_blender(src,proof)
        self.assertEqual(query_step(p,1),{'step':1,'startFrame':1,'endFrame':3})
        self.assertEqual(query_frame(p,4),{'kind':'outro','step':None})
        bad=copy.deepcopy(proof);bad['records'][4]['step']=2
        with self.assertRaises(ValueError):project_blender(src,bad)

    def test_directed_tiny_contract(self):
        src=json.dumps({'schema':'arachne-full-derived-v1','steps':[{},{}]}).encode()
        m=dict(schema='arachne-native-v8-directed-merged-v1',source={'stepsSha256':hashlib.sha256(src).hexdigest()},
               totalSteps=2,fps=24,mode='full',range={'start':1,'end':2},complete=True,renderedSteps=2,renderedDistinctStates=2,
               introFrameCount=1,introFrames=[{'startFrame':0,'endFrame':1}],frameCount=3,encodedFrameCount=5,durationSeconds=5/24,
               frames=[{'step':i,'visible':i,'startFrame':a,'endFrame':b} for i,a,b in [(1,1,2),(1,2,4),(2,4,5)]])
        p=project_arachne(src,m)
        self.assertEqual(query_step(p,1),{'step':1,'startFrame':1,'endFrame':4})
        self.assertEqual(query_frame(p,0),{'kind':'intro','step':None})
        self.assertTrue(p['allSourceStepsSampled'])
        m['frames'][1]['startFrame']=3
        with self.assertRaises(ValueError):project_arachne(src,m)

    @unittest.skipUnless(os.environ.get('BAMS_TIMING_BLENDER_PROOF'),'existing formal proof not supplied')
    def test_actual_formal(self):
        source=Path(os.environ['BAMS_TIMING_BLENDER_SOURCE']).read_bytes()
        proof=json.loads(Path(os.environ['BAMS_TIMING_BLENDER_PROOF']).read_bytes())
        p=project_blender(source,proof)
        self.assertEqual(query_frame(p,0),{'kind':'intro','step':None})
        self.assertEqual(query_frame(p,p['introFrameCount'])['step'],1)
        self.assertEqual(query_frame(p,p['encodedFrameCount']-1),{'kind':'outro','step':None})
        self.assertEqual(len(p['steps']),p['totalSteps'])
        for key,value in [('kind','intro'),('sourceFrame',-1),('step',2)]:
            bad=copy.deepcopy(proof);bad['records'][p['introFrameCount']][key]=value
            with self.assertRaises(ValueError):project_blender(source,bad)
        with self.assertRaises(ValueError):project_blender(source+b' ',proof)

    @unittest.skipUnless(os.environ.get('BAMS_TIMING_DIRECTOR_ZIP'),'existing actual director archive not supplied')
    def test_actual_n20_director(self):
        source=Path(os.environ['BAMS_TIMING_N20_SOURCE']).read_bytes()
        with zipfile.ZipFile(os.environ['BAMS_TIMING_DIRECTOR_ZIP']) as z:
            raw=json.loads(z.read('evidence/v2-manifest.json'))
            proof=json.loads(z.read('workbench/arachne-course/scene-observation-audit/n20-director-proof.json'))
            plan=z.read('evidence/camera-plan.json')
            joined=json.loads(z.read('workbench/arachne-course/scene-observation-audit/n20-director-joined-proof.json'))
        m=canonicalize_preview(raw,proof,source,plan)
        p=project_arachne(source,m)
        self.assertEqual((p['encodedFrameCount'],p['sourceEnd'],p['complete']),(620,71,False))
        self.assertEqual(query_step(p,1),{'step':1,'startFrame':0,'endFrame':28})
        p=project_joined_intro(p,joined,raw['video']['sha256'])
        self.assertEqual((p['encodedFrameCount'],p['introFrameCount']),(692,72))
        self.assertEqual(query_frame(p,71),{'kind':'intro','step':None})
        self.assertEqual(query_frame(p,72),{'kind':'source','step':1})
        self.assertEqual(query_frame(p,691),{'kind':'source','step':71})
        self.assertIsNone(query_step(p,72))
        m['frames'][1]['startFrame']+=1
        with self.assertRaises(ValueError):project_arachne(source,m)
        for field,value in [('leadFrames',71),('decodedGeometryFramesIdentical',619),('geometrySha256','0'*64)]:
            bad=dict(joined,**{field:value})
            repaired=canonicalize_preview(raw,proof,source,plan)
            with self.assertRaises(ValueError):project_joined_intro(project_arachne(source,repaired),bad,raw['video']['sha256'])

if __name__=='__main__':unittest.main()
