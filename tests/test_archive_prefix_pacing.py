"""Reference-only pacing retains states and rejects similar-looking prefixes."""
import copy,hashlib,json,struct,sys,tempfile,unittest,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'workbench/arachne-course'))
import archive_prefix_pacing as m


def sha(b):return hashlib.sha256(b).hexdigest()


def model(steps,frames=(),metadata=b'{}',base_bin=b'ABCD'):
    offset=len(base_bin);binary=base_bin+metadata
    binary+=b' '*((-len(binary))%4)
    d={'asset':{'extras':{'arachneHardSurface':{'version':2,'base':0,'binLength':offset,
       'steps':steps,'frames':list(frames)}}},'bufferViews':[{'buffer':0,'byteOffset':offset,'byteLength':len(metadata)}]}
    j=json.dumps(d,separators=(',',':')).encode();j+=b' '*((-len(j))%4)
    return struct.pack('<4sIIII',b'glTF',2,28+len(j)+len(binary),len(j),0x4e4f534a)+j+struct.pack('<II',len(binary),0x004e4942)+binary


class ReferencePacing(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.archive=self.root/'new.arcd';self.reference=self.root/'reference.arcd';self.report=self.root/'replay.json'
        self.states=self.root/'states';self.states.mkdir()
        self.steps=[{'type':'addPrimitive','shape':'cube'},{'type':'vertexPatch','moves':[[1,[1,0,0]]]},{'type':'assignMaterial','color':'#123456'}]
        self.frame={'at':1,'changes':[{'node':0,'matrix':list(range(16))}]}
        self.ref=model(self.steps[:2],[self.frame]);self.raw=model(self.steps,[self.frame])
        self.write_archive(self.archive,self.raw);self.write_archive(self.reference,self.ref)
        self.bodies=[b'first',b'stored frame',self.ref,self.raw]
        self.rows=[]
        for i,(b,op) in enumerate(zip(self.bodies,[self.steps[0],{'type':'matrixFrame','changes':self.frame['changes']},self.steps[1],self.steps[2]]),1):
            name=f'state-{i}.glb';(self.states/name).write_bytes(b)
            r={'index':i,'file':name,'sha256':sha(b),'before':sha(self.bodies[i-2]) if i>1 else 'base',
               'operation':op,'committedMeshOperation':i!=2}
            if i==2:r['recipeAnchor']=1
            else:r['recipeStep']=i if i<2 else i-1
            self.rows.append(r)
        self.replay={'sourceGLBSha256':sha(self.raw),'rows':self.rows,'recipeOperations':3,
                     'storedMatrixFrames':1,'finalByteExact':True}
        self.save_report()
    def write_archive(self,p,b):
        with zipfile.ZipFile(p,'w') as z:z.writestr('registration/model.glb',b)
    def save_report(self):self.report.write_text(json.dumps(self.replay))
    def prove(self):return m.prove_reference_prefix(self.archive,self.reference,self.report)
    def default(self):
        rows=[];cursor=0
        for i,r in enumerate(self.rows,1):
            hold=m.TEACHING_HOLD[r['operation']['type']]
            rows.append({'state':i,'phase':1 if i<4 else 2,'nativeType':r['operation']['type'],'checkpointSha256':r['sha256'],
                         'sourceFrame':cursor,'hold':hold});cursor+=hold
        return {'schema':'bams-native-archive-prefix-v1','status':'passed','sourceArchiveSha256':m.v.sha(self.archive),
                'sourceGLBSha256':sha(self.raw),'replayReportSha256':m.v.sha(self.report),'rows':rows,'sourceFrames':cursor,
                'chapters':[{'phase':1,'sourceFrame':0,'label':'01'},{'phase':2,'sourceFrame':rows[-1]['sourceFrame'],'label':'02'}]}
    def test_actual_boundary_and_all_states_preserved(self):
        p=self.prove();self.assertEqual(p['prefixRecipeSteps'],2);self.assertEqual(p['prefixStoredMatrixFrames'],1)
        a=self.default();b=m.with_reference_timing(copy.deepcopy(a),p)
        self.assertEqual([r['hold'] for r in b['rows']],[8,8,18,18])
        self.assertEqual([r['uncompressedHold'] for r in b['rows']],[24,48,36,18])
        self.assertEqual([r['checkpointSha256'] for r in b['rows']],[r['checkpointSha256'] for r in a['rows']])
        self.assertEqual(b['chapters'][1]['sourceFrame'],34)
        self.assertEqual(m.verify_reference_timing(self.archive,self.reference,self.report,b),b['referencePacing'])
    def test_reject_changed_prefix_recipe_even_if_reference_is_declared_checkpoint(self):
        bad=copy.deepcopy(self.steps[:2]);bad[0]['shape']='sphere'
        self.write_archive(self.reference,model(bad,[self.frame]))
        with self.assertRaisesRegex(ValueError,'strict embedded recipe prefix'):self.prove()
    def test_reject_changed_base(self):
        for kw in ({'metadata':b'{"x":1}'},{'base_bin':b'ZZZZ'}):
            self.write_archive(self.reference,model(self.steps[:2],[self.frame],**kw))
            with self.assertRaisesRegex(ValueError,'embedded base differs'):self.prove()
    def test_reject_changed_stored_transform(self):
        bad=copy.deepcopy(self.frame);bad['changes'][0]['matrix'][2]=99
        self.write_archive(self.reference,model(self.steps[:2],[bad]))
        with self.assertRaisesRegex(ValueError,'stored matrix frames differ'):self.prove()
    def test_reject_duplicate_digest(self):
        self.rows[0]['sha256']=sha(self.ref);self.save_report()
        with self.assertRaisesRegex(ValueError,'one exact prefix checkpoint'):self.prove()
    def test_reject_checkpoint_disk_tamper(self):
        (self.states/self.rows[2]['file']).write_bytes(b'not the archived final')
        with self.assertRaisesRegex(ValueError,'actual checkpoint bytes differ'):self.prove()
    def test_reject_forged_clock_or_state(self):
        p=m.with_reference_timing(self.default(),self.prove())
        for mut in (lambda q:q['rows'][-1].update(hold=8),
                    lambda q:q['rows'][0].update(uncompressedHold=7),
                    lambda q:q['chapters'][1].update(sourceFrame=9),
                    lambda q:q['rows'][0].update(checkpointSha256='0'*64),
                    lambda q:q['rows'].pop(0),lambda q:q['chapters'].pop(0)):
            q=copy.deepcopy(p);mut(q)
            with self.assertRaises(ValueError):m.verify_reference_timing(self.archive,self.reference,self.report,q)


if __name__=='__main__':unittest.main()
