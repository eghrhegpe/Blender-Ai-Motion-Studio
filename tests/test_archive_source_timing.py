# test-suite: unit
"""Regression controls for exact existing-material and original-clock projection."""
import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('archive_prefix_plan',ROOT/'workbench/arachne-course/archive_prefix_plan.py')
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)


class ExistingMaterial(unittest.TestCase):
    def test_actual_named_assignment_even_without_color_request(self):
        mat={'name':'paint','pbrMetallicRoughness':{'baseColorFactor':[.013702083043526807,.03954623527052923,.08437621153575764,1]}}
        old={'materials':[{'name':'untouched'},mat], 'nodes':[{'mesh':0}], 'meshes':[{'primitives':[{'material':0}]}]}
        after=copy.deepcopy(old);after['meshes'][0]['primitives'][0]['material']=1
        op={'type':'assignMaterial','mode':'existing','name':'paint'}
        self.assertEqual(mod.existing_material_color(op,old,after,{0}),'#1F3852')
        with self.assertRaisesRegex(ValueError,'per-face binding'):
            mod.existing_material_color(dict(op,parts=[{'primitive':0,'selected':[0]}]),old,after,{0})
        for changed in (old,{**after,'materials':[mat,mat]},
                        {**after,'materials':[old['materials'][0],{**mat,'pbrMetallicRoughness':{'baseColorFactor':[0,0,0,1]}}]}):
            with self.assertRaises(ValueError):
                mod.existing_material_color(op,old,changed,{0})


class SourceClock(unittest.TestCase):
    def test_source_duration_only_when_all_exact_samples_match(self):
        # Explicitly synthetic pre-validated load_bound fixture. Actual native
        # replay and actual registered MP4 are the local integration test.
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);course=p/'course.json';course.write_text('{}')
            payload={'sourceArchiveSha256':'a'*64,'nativeEvidence':{'archiveSha256':'a'*64,'registeredGlbSha256':'b'*64,'allCheckpointsByteExact':True}}
            (p/'events.json').write_text(json.dumps(payload));film=p/'old.mp4'
            events=[{'index':i,'nativeStateIndex':i+1,'nativeRevision':i+1,'nativeType':typ,'checkpointSha256':str(i)*64,'name':('原生放样 · 收腰至展开下摆' if i==0 else '加深16个真实折返 · 腰部释放至展开下摆'),'line':96+i} for i,typ in enumerate(('loft','assignMaterial'))]
            bound={'events':events,'media_verified':True,'media_metrics_verified':True,
                   'timeline':{'fps':24,'frames':55,'shots':[{'step':0,'frame':0},{'step':1,'frame':30}]},
                   'course':{'evidence':{k:{'sha256':'e'*64} for k in ('events','timeline','film')},
                             'chapters':[{'steps':[0,1]}]}}
            plan={'fps':24,'sourceFrames':48,'recipeOperations':2,'storedMatrixFrames':0,'sourceArchiveSha256':'a'*64,'sourceGLBSha256':'b'*64,
                  'rows':[{'state':i+1,'eventIndex':i,'committedMeshOperation':True,'nativeType':e['nativeType'],'checkpointSha256':e['checkpointSha256'],'sourceFrame':i*24,'hold':24} for i,e in enumerate(events)]}
            with patch('engine.procedural_contract.load_bound',return_value=bound):
                result=mod.bind_source_timing(plan,course,film)
            self.assertEqual(result['sourceFrames'],55)
            self.assertEqual([(r['sourceFrame'],r['hold']) for r in result['rows']],[(0,30),(30,25)])
            self.assertEqual(plan['sourceFrames'],48)
            with patch('engine.procedural_contract.load_bound',return_value=bound):
                labelled=mod.bind_source_timing(plan,course,film,source_semantics=True)
                self.assertEqual(labelled['sourceTiming']['semanticPolicy'],'source-event-label-v1')
                self.assertEqual([x['sourceEvent']['label'] for x in labelled['rows']],
                                 ['源：收腰至展开下摆','源：加深16个真实折返'])
                self.assertEqual(mod.bind_source_timing(labelled,course,film),labelled)
                self.assertEqual(mod.bind_source_timing(result,course,film),result)
                for field,bad in [('name','伪造'),('line',99),('label','伪造')]:
                    q=copy.deepcopy(labelled);q['rows'][0]['sourceEvent'][field]=bad
                    self.assertNotEqual(mod.bind_source_timing(q,course,film),q)
                q=copy.deepcopy(labelled);q['rows'][0]['sourceEvent'],q['rows'][1]['sourceEvent']=q['rows'][1]['sourceEvent'],q['rows'][0]['sourceEvent']
                self.assertNotEqual(mod.bind_source_timing(q,course,film),q)
                for policy in (None,'unknown'):
                    q=copy.deepcopy(labelled)
                    if policy is None:q['sourceTiming'].pop('semanticPolicy')
                    else:q['sourceTiming']['semanticPolicy']=policy
                    with self.assertRaises(ValueError):mod.bind_source_timing(q,course,film)
            for mutation in ('wrong-checkpoint','wrong-revision','sparse','unverified-media','duplicate-shot','wrong-archive'):
                bad=copy.deepcopy(bound);q=copy.deepcopy(plan)
                if mutation=='wrong-checkpoint':q['rows'][0]['checkpointSha256']='x'*64
                if mutation=='wrong-revision':bad['events'][0]['nativeRevision']=99
                if mutation=='sparse':bad['timeline']['shots'].pop()
                if mutation=='unverified-media':bad['media_metrics_verified']=False
                if mutation=='duplicate-shot':bad['timeline']['shots'].insert(1,{'step':0,'frame':12})
                if mutation=='wrong-archive':q['sourceArchiveSha256']='c'*64
                with patch('engine.procedural_contract.load_bound',return_value=bad),self.subTest(mutation=mutation),self.assertRaises(ValueError):
                    mod.bind_source_timing(q,course,film)


if __name__=='__main__':unittest.main()
