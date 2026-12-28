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


    def test_partial_existing_material_preserves_exact_selected_triangle_and_vertex_channels(self):
        import struct

        # Minimal indexed GLB binary: every fragment shares all typed
        # vertex channels, with two independently selectable logical faces.
        def fixture(split=False):
            payload=bytearray()
            accessors=[];views=[]
            def attr(values,components=1,component=5125,extras=None):
                byte=struct.pack('<'+('f' if component==5126 else 'I')*len(values),*values)
                views.append({'buffer':0,'byteOffset':len(payload),'byteLength':len(byte)})
                payload.extend(byte)
                a={'bufferView':len(views)-1,'count':len(values)//components,
                   'type':{1:'SCALAR',2:'VEC2',3:'VEC3'}[components],'componentType':component}
                if extras is not None:a['extras']=extras
                accessors.append(a)
                return len(accessors)-1
            pos=attr([0,0,0,1,0,0,0,1,0,1,1,0],3,5126,{'arachneVertexGroups':[0,1,2,3]})
            norm=attr([0,0,1]*4,3,5126)
            uv=attr([0,0,1,0,0,1,1,1],2,5126)
            attrs={'POSITION':pos,'NORMAL':norm,'TEXCOORD_0':uv}
            def primitive(ix,mi,groups):
                return {'indices':attr(ix),'attributes':dict(attrs),'material':mi,
                        'extras':{'arachneFaceGroups':groups}}
            if split:
                prim=[primitive([1,3,2],0,[0]),primitive([1,2,0],1,[0])]
            else:
                prim=[primitive([0,1,2,1,3,2],0,[3,4])]
            mat={'name':'paint','pbrMetallicRoughness':{'baseColorFactor':[.013702083043526807,.03954623527052923,.08437621153575764,1]}}
            return {'materials':[{'name':'untouched'},mat],'nodes':[{'mesh':0}],
                    'meshes':[{'primitives':prim}],'accessors':accessors,'bufferViews':views},bytes(8)+payload

        before,bb=fixture();after,ab=fixture(True)
        op={'type':'assignMaterial','mode':'existing','name':'paint','node':0,
            'parts':[{'primitive':0,'selected':[0]}]}
        def verify(o=op,a=after,binary=ab,start=before):
            return mod.existing_material_color(o,start,a,{0},face_binary=(bb,binary))
        self.assertEqual(verify(),'#1F3852')
        wrong=copy.deepcopy(after)
        wrong['meshes'][0]['primitives'][0]['material']=1
        wrong['meshes'][0]['primitives'][1]['material']=0
        changed_uv=bytearray(ab); view=after['bufferViews'][after['accessors'][2]['bufferView']]
        struct.pack_into('<f',changed_uv,8+view['byteOffset'],.25)
        changed_table=copy.deepcopy(after);changed_table['materials'][0]['name']='bad'
        changed_groups=copy.deepcopy(before)
        changed_groups['meshes'][0]['primitives'][0]['extras']['arachneFaceGroups']=[3,3]
        changed_facegroup=copy.deepcopy(after);changed_facegroup['meshes'][0]['primitives'][0]['extras'].pop('arachneFaceGroups')
        changed_weld=copy.deepcopy(after)
        changed_weld['accessors'][0]['extras']['arachneVertexGroups']=[0,1,2,1]
        for invalid in (lambda:verify(a=wrong),lambda:verify(binary=changed_uv),
                        lambda:verify(a=changed_table),lambda:verify(start=changed_groups),
                        lambda:verify(a=changed_weld),lambda:verify(a=changed_facegroup),
                        lambda:verify(o={**op,'source':'untouched'}),
                        lambda:verify(o={**op,'parts':[{'primitive':0,'selected':[1]}]})):
            with self.assertRaises(ValueError):invalid()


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
            # Recovery is explicit and must not overwrite an existing registered receipt.
            with patch('engine.procedural_contract.load_bound',return_value=bound),                     patch('recover_native_source.recover_evidence',return_value=(payload['nativeEvidence'],p/'native-report.json','f'*64)):
                with self.assertRaisesRegex(ValueError,'override'):
                    mod.bind_source_timing(plan,course,film,recovered_native_evidence=p)
                historical=dict(payload);historical.pop('nativeEvidence')
                (p/'events.json').write_text(json.dumps(historical))
                with self.assertRaises(ValueError):mod.bind_source_timing(plan,course,film)
                recovered=mod.bind_source_timing(plan,course,film,recovered_native_evidence=p)
                self.assertEqual(recovered['sourceTiming']['historicalRecoveryManifestSha256'],'f'*64)
                self.assertEqual(recovered['sourceFrames'],55)
                self.assertEqual(mod.bind_source_timing(recovered,course,film,recovered_native_evidence=p),recovered)
                with self.assertRaises(ValueError):mod.bind_source_timing(recovered,course,film)
                tampered=copy.deepcopy(recovered);tampered['sourceTiming']['historicalRecoveryManifestSha256']='0'*64
                with self.assertRaises(ValueError):mod.bind_source_timing(tampered,course,film,recovered_native_evidence=p)
                (p/'events.json').write_text(json.dumps(payload))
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
