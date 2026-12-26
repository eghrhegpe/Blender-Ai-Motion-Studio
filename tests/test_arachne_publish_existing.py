#!/usr/bin/env python3
"""Offline checks for publication-only eligibility. No release API or writes to Git."""
import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import arachne_publish_existing as pub
from arachne_v8_bundle import sums


class PublishExistingTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.commit='1'*40;self.run_id=493;self.scene='future-scene';self.layout='landscape'
        self.workflow={'id':31,'path':pub.WORKFLOW_PATH}
        self.run={'id':493,'status':'completed','conclusion':'success','event':'workflow_dispatch','head_branch':'master','workflow_id':31,'path':pub.WORKFLOW_PATH,'repository':{'full_name':pub.REPO,'id':9},'head_repository':{'full_name':pub.REPO,'id':9},'head_sha':self.commit}
        self.artifacts=[{'artifacts':[{'id':81,'name':f'arachne-v8-{self.scene}-full-landscape','size_in_bytes':1234,'expired':False,'digest':'sha256:'+'2'*64,'workflow_run':{'id':493,'head_sha':self.commit,'repository_id':9,'head_repository_id':9}}]}]
        self.receipt=pub.resolve_run(pub.REPO,self.run_id,self.scene,self.layout,self.workflow,self.run,self.artifacts)

    def tearDown(self):self.tmp.cleanup()

    def resolve(self,run=None,artifacts=None):
        return pub.resolve_run(pub.REPO,self.run_id,self.scene,self.layout,self.workflow,run or self.run,artifacts if artifacts is not None else self.artifacts)

    def test_dynamic_scene_full_identity(self):
        self.assertEqual(self.receipt['artifactId'],81)
        self.assertEqual(self.receipt['tag'],f'arachne-full-v8-{self.scene}-landscape-{self.commit}')
        with self.assertRaises(ValueError):pub.resolve_run(pub.REPO,493,'../n19','landscape',self.workflow,self.run,self.artifacts)

    def test_failed_smoke_push_other_repo_and_commit(self):
        for key,value in [('status','in_progress'),('conclusion','failure'),('event','push'),('head_branch','feature'),('workflow_id',77),('path','.github/workflows/other.yml'),('head_repository',{'id':10,'full_name':'fork/x'}),('head_sha','3'*40)]:
            with self.subTest(key=key), self.assertRaises(ValueError):self.resolve(run={**self.run,key:value})
        for key,value in [('name','arachne-v8-future-scene-smoke-landscape'),('expired',True),('digest','n/a'),('workflow_run',{'id':2,'head_sha':self.commit,'repository_id':9,'head_repository_id':9})]:
            wrong=copy.deepcopy(self.artifacts);wrong[0]['artifacts'][0][key]=value
            with self.subTest(key=key), self.assertRaises(ValueError):self.resolve(artifacts=wrong)
        with self.assertRaises(ValueError):self.resolve(artifacts=self.artifacts*2)

    def test_draft_and_published_collision(self):
        self.assertIsNone(pub.require_absent_release([[]],self.receipt['tag']))
        for is_draft in (True,False):
            with self.assertRaises(ValueError):pub.require_absent_release([[{'tag_name':self.receipt['tag'],'draft':is_draft}]],self.receipt['tag'])

    def test_zip_sha_and_traversal(self):
        archive=self.root/'unsafe.zip'
        with zipfile.ZipFile(archive,'w') as z:z.writestr('../evil','evil')
        receipt={**self.receipt,'artifactBytes':archive.stat().st_size,'artifactDigest':'sha256:'+pub.sha(archive)}
        with self.assertRaises(ValueError):pub.safe_extract(archive,self.root/'unpacked',receipt)
        self.assertFalse((self.root/'evil').exists())
        with self.assertRaises(ValueError):pub.safe_extract(archive,self.root/'another',{**receipt,'artifactDigest':'sha256:'+'1'*64})

    def fixture_bundle(self,total=6):
        derived=self.root/'derived';derived.mkdir();bundle=self.root/'bundle';bundle.mkdir()
        steps=[{'node':i,'name':f'part{i}','params':{},'gui':{'menu':['Add'] if i%2==0 else None,'status':'candidate-not-executed'}} for i in range(total)]
        pub.save(derived/'steps.json',{'schema':'arachne-full-derived-v1','steps':steps,'glassAnnex':None});(derived/'model.glb').write_bytes(b'fixture source geometry')
        p={'scene':self.scene,'parts':total,'allOriginalNodeMappingsVerified':True,'stepsSha256':pub.sha(derived/'steps.json'),'glbSha256':pub.sha(derived/'model.glb'),'catalogInputs':{'source.zip':{'sha256':'c'*64},'scene.arcd':{'sha256':'a'*64},'tutorial.zip':{'sha256':'d'*64}}}
        pub.save(derived/'proof.json',p);shutil.copyfile(derived/'proof.json',bundle/'source-proof.json');shutil.copyfile(derived/'steps.json',bundle/'steps.json')
        frames=[];samples=[]
        for i in range(1,total+1):
            payload=f'fixture frame {i}'.encode();h=hashlib.sha256(payload).hexdigest();frames.append({'step':i,'visible':i,'node':i-1,'name':f'part{i-1}','totalParts':total,'glassObjects':0,'glassMaterial':None,'guiCandidate':i%2==1,'glassApplied':False,'hasHistoricalKeys':False,'file':f'frames/{i:06d}.png','sha256':h,'nativeCaptureSha256':h})
            if i in (1,total):
                name=f'sample-{i:06d}.png';(bundle/name).write_bytes(payload);samples.append({'step':i,'file':name,'sha256':h})
        video=bundle/f'{self.scene}-full-landscape.mp4'
        def encode(duration):subprocess.run(['ffmpeg','-v','error','-y','-f','lavfi','-i',f'color=teal:size=1280x720:rate=24:duration={duration}','-c:v','libx264','-threads','1','-preset','ultrafast','-an',str(video)],check=True)
        encode(total)
        manifest={'schema':'arachne-native-v8-merged-v1','mode':'full','complete':True,'scene':self.scene,'layout':'landscape','source':{'stepsSha256':p['stepsSha256'],'glbSha256':p['glbSha256'],'archiveSha256':'a'*64,'v8GitBlob':pub.V8_BLOB},'totalSteps':total,'renderedSteps':total,'width':1280,'height':720,'fps':24,'encodedFrameCount':total*24,'mergedDecodedSampleParity':True,'sampledFramesPerState':2,'frames':frames,'shards':[{'range':{'start':1,'end':total},'videoSHA256':'a'*64,'manifestSHA256':'b'*64}],'samples':samples,'video':{'file':video.name,'sha256':pub.sha(video),'bytes':video.stat().st_size}}
        def write(m):pub.save(bundle/'frame-manifest.json',m);sums(bundle)
        write(manifest)
        return bundle,derived,manifest,encode,write,video

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'requires ffmpeg/ffprobe')
    def test_bundle_full_and_truncated_video(self):
        b,d,m,encode,write,v=self.fixture_bundle()
        result=pub.verify_bundle(b,d,self.receipt)
        self.assertEqual(result['totalSteps'],6);self.assertEqual(result['durationSeconds'],6)
        self.assertEqual(result['sourceTutorialZipSha256'],'d'*64)
        original_proof=pub.load(d/'proof.json')
        for bad in (None,{}, {'sha256':'invalid'}, {'sha256':42}):
            forged=copy.deepcopy(original_proof)
            if bad is None: forged['catalogInputs'].pop('tutorial.zip')
            else: forged['catalogInputs']['tutorial.zip']=bad
            # Even matching proof files must carry the verified tutorial digest.
            pub.save(d/'proof.json',forged)
            shutil.copyfile(d/'proof.json',b/'source-proof.json')
            sums(b)
            with self.subTest(bad=bad),self.assertRaisesRegex(ValueError,'tutorial archive digest'):
                pub.verify_bundle(b,d,self.receipt)
        pub.save(d/'proof.json',original_proof)
        shutil.copyfile(d/'proof.json',b/'source-proof.json')
        sums(b)
        for key,value in [('complete',False),('mode','smoke'),('scene','other'),('renderedSteps',5),('frames',m['frames'][1:]),('mergedDecodedSampleParity',False)]:
            write({**m,key:value})
            with self.subTest(key=key),self.assertRaises(ValueError):pub.verify_bundle(b,d,self.receipt)
        encode(3);m['video']={'file':v.name,'sha256':pub.sha(v),'bytes':v.stat().st_size};write(m)
        with self.assertRaises(ValueError):pub.verify_bundle(b,d,self.receipt)


    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'requires ffmpeg/ffprobe')
    def test_directed_full_bundle_checks_actual_encoded_extent(self):
        b,d,m,encode,write,v=self.fixture_bundle(3)
        first=m['frames']
        m.update(schema='arachne-native-v8-directed-merged-v1',range={'start':1,'end':3},
                 introFrameCount=0,introFrames=[],
                 frameCount=4,renderedDistinctStates=3,decodedFramesCompared=12,publicReleaseEligible=True,
                 encodedFrameCount=12,durationSeconds=12/24)
        m['shards'][0].update(decodedFramesCompared=12,directorPreviewSHA256='a'*64,
                              directorProofSHA256='b'*64,directorCameraPlanSHA256='c'*64)
        m.pop('sampledFramesPerState')
        m['frames']=[{**first[n-1],'startFrame':a,'endFrame':z,'file':f'frames/{i:06d}.png'}
                     for i,(n,a,z) in enumerate(((1,0,4),(1,4,5),(2,5,6),(3,6,12)),1)]
        for sample in m['samples']:
            capture=next(x for x in m['frames'] if x['step']==sample['step'])
            sample.update(startFrame=capture['startFrame'],endFrame=capture['endFrame'])
        encode(12/24)
        m['video']={'file':v.name,'sha256':pub.sha(v),'bytes':v.stat().st_size}
        write(m)
        result=pub.verify_bundle(b,d,self.receipt)
        self.assertEqual(result['encodedFrameCount'],12)
        self.assertEqual(result['durationSeconds'],12/24)
        self.assertEqual(result['timingSchema'],m['schema'])
        for changed in ({'decodedFramesCompared':11},{'schema':'arachne-directed-preview-v1'},{'publicReleaseEligible':False},{'publicReleaseEligible':None},
                        {'introFrameCount':4}):
            write({**m,**changed})
            with self.assertRaises(ValueError):pub.verify_bundle(b,d,self.receipt)
        wrong=copy.deepcopy(m);wrong['shards'][0]['decodedFramesCompared']=11;write(wrong)
        with self.assertRaisesRegex(ValueError,'shard encoded range'):pub.verify_bundle(b,d,self.receipt)
        wrong=copy.deepcopy(m);wrong['frames'][1]['name']='wrong';write(wrong)
        with self.assertRaisesRegex(ValueError,'native state'):pub.verify_bundle(b,d,self.receipt)

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'requires ffmpeg/ffprobe')
    def test_three_state_full_allowed_but_smoke_or_gui_claim_rejected(self):
        b,d,m,encode,write,v=self.fixture_bundle(3)
        self.assertEqual(pub.verify_bundle(b,d,self.receipt)['totalSteps'],3)
        wrong={**m,'mode':'smoke'};write(wrong)
        with self.assertRaises(ValueError):pub.verify_bundle(b,d,self.receipt)
        for key,value in [('totalParts',4),('guiCandidate',False),('name','other'),('hasHistoricalKeys',True)]:
            wrong=copy.deepcopy(m);wrong['frames'][0][key]=value;write(wrong)
            with self.subTest(key=key),self.assertRaises(ValueError):pub.verify_bundle(b,d,self.receipt)


if __name__=='__main__':unittest.main()
