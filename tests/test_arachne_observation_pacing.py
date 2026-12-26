"""Pure timeline tests; no render runtime or video dependency."""
import copy, hashlib, json, sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from arachne_observation_pacing import derive_observation_pacing,verify_observation_pacing,source_indices_for_range,source_frame_indices

def pack(o):return json.dumps(o,sort_keys=True).encode()
def fixture():
    spec={'schema':'arachne-full-derived-v1','chapters':[{'index':0,'partCount':0,'endPartCount':0,'revision':0},
          {'index':1,'partCount':5,'endPartCount':5,'revision':1}],
          'batches':[{'chapter':0,'ordinal':0,'argv':['--json','project','create'],'receipt':{'revision':0,'partCount':0}},
          {'chapter':1,'ordinal':0,'partCount':5,'payload':'final/trajectory/parts.json','payloadSha256':'a'*64,
           'argv':['--json','part','add','--file','room.json','--from','parts.json'],'receipt':{'revision':1,'partCount':5}}],
          'glassAnnex':{'kind':'material-transform-not-native-part-add','chapter':2},'steps':[]}
    for i in range(5):
        spec['steps'].append({'name':f'plank {i}', 'chapter':1,
           'params':{'name':f'plank {i}','shape':'cube','position':[i,0,0],'size':[1,.1,2],'rotation':[0,0,0],'material':{'color':'brown'}},
           'provenance':{'batch':1,'row':i,'source':'final/trajectory/parts.json','historicalRevision':1},
           'teaching':{'commandIndices':[0],'geometry':{'vertexCount':24,'triangles':12,'attributes':['POSITION','NORMAL']}}})
    source=pack(spec);digest=hashlib.sha256(source).hexdigest()
    fixed={'schema':'arachne-native-v8-merged-v1','source':{'stepsSha256':digest},'complete':True,'mode':'full','totalSteps':6,'renderedSteps':6,'fps':24,'encodedFrameCount':144,
           'frames':[{'step':i,'visible':min(i,5)} for i in range(1,7)]}
    return spec,source,fixed

class ObservationPacingTests(unittest.TestCase):
    def test_exact_fixed_states_and_annex_preserved(self):
        spec,s,manifest=fixture();b=pack(manifest)
        p=derive_observation_pacing(s,b,kind='fixed')
        self.assertEqual([r['endFrame']-r['startFrame'] for r in p['steps']],[24,6,6,6,24,24])
        self.assertEqual(p['encodedFrameCount'],90)
        self.assertEqual(p['sourceStateCount'],6)
        self.assertTrue(p['sourceTimelineComplete']);self.assertFalse(p['publicReleaseEligible'])
        self.assertEqual(source_frame_indices(p['steps'][1]),[24,28,33,37,42,47])
        self.assertEqual(source_indices_for_range(p,1,6),[i for r in p['steps'] for i in source_frame_indices(r)])
        self.assertEqual(verify_observation_pacing(s,b,p,kind='fixed'),p)
        self.assertEqual(spec,json.loads(s))

    def test_director_holds_and_already_short_intervals_are_not_double_compressed(self):
        spec,s,_=fixture();rows=[];lengths=[24,6,18,6,24]
        for i,length in enumerate(lengths,1):
            for j in range(length//2):
                rows.append({'frame':len(rows),'sourceStep':i,'representative':i in (1,3,5),'mode':'visibility-close' if i==3 else 'growth'})
        plan={'stepsSha256':hashlib.sha256(s).hexdigest(),'sourceGroup':{'kind':'verified-native-chapter-span','start':1,'end':5},
              'sourceStart':1,'sourceStepCount':5,'prebuiltContextCount':0,'fps':12,'durationSeconds':sum(lengths)/24,'frames':rows}
        p=derive_observation_pacing(s,pack(plan),kind='director')
        self.assertEqual(p['encodedFrameCount'],sum(lengths))
        self.assertEqual(p['protectedDirectorSteps'],[1,3,5])
        self.assertFalse(p['sourceTimelineComplete'])
        self.assertEqual(p['steps'][1]['reason'],'already-short')
        self.assertEqual(p['steps'][2]['reason'],'director-representative')

    def test_false_source_and_reordered_or_edited_timing_rejected(self):
        _,s,manifest=fixture();b=pack(manifest);p=derive_observation_pacing(s,b,kind='fixed')
        for edit in (lambda x:x['steps'].pop(1),lambda x:x['steps'][1].update(endFrame=99),
                     lambda x:x.update(publicReleaseEligible=True),lambda x:x['steps'][0].update(observationRate=True)):
            q=copy.deepcopy(p);edit(q)
            with self.assertRaises(ValueError):verify_observation_pacing(s,b,q,kind='fixed')
        for edit in (lambda m:m['source'].update(stepsSha256='bad'),lambda m:m['frames'].reverse(),lambda m:m.update(encodedFrameCount=145)):
            q=copy.deepcopy(manifest);edit(q)
            with self.assertRaises(ValueError):derive_observation_pacing(s,pack(q),kind='fixed')
        with self.assertRaises(ValueError):source_indices_for_range(p,0,3)
        with self.assertRaises(ValueError):source_frame_indices({'sourceStartFrame':1,'sourceEndFrame':2,'startFrame':0,'endFrame':2})

    def test_missing_native_batch_receipts_never_invents_repetition(self):
        spec,s,manifest=fixture();del spec['batches'];s=pack(spec);manifest['source']['stepsSha256']=hashlib.sha256(s).hexdigest()
        p=derive_observation_pacing(s,pack(manifest),kind='fixed')
        self.assertEqual(p['encodedFrameCount'],144)

if __name__=='__main__':unittest.main()
