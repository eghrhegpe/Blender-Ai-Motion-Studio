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

    def tag_fixture(self):
        # Actual local Git trees, not mocked digests or a comparison of commit dates.
        repo=self.root/'git';repo.mkdir()
        def git(*args):
            return subprocess.check_output(['git','-C',str(repo),*args],text=True,
                                           stderr=subprocess.STDOUT).strip()
        git('init','-q')
        git('config','user.name','BAMS fixture')
        git('config','user.email','test@example.invalid')
        workflow=repo/'.github/workflows/demo.yml';workflow.parent.mkdir(parents=True)
        workflow.write_text("name: original\n",encoding='utf-8')
        git('add','.');git('commit','-qm','source')
        source=git('rev-parse','HEAD')
        (repo/'README').write_text('content only',encoding='utf-8')
        git('add','.');git('commit','-qm','content-only successor')
        content_commit=git('rev-parse','HEAD')
        workflow.write_text("name: updated\n",encoding='utf-8')
        git('add','.');git('commit','-qm','workflow successor')
        master=git('rev-parse','HEAD')
        receipt=dict(self.receipt,sourceCommit=source,
                     tag=f"arachne-full-v8-{self.scene}-{self.layout}-{source}")
        return repo,receipt,content_commit,master

    @staticmethod
    def tag_response(status,body,*,newline='\n'):
        return newline.join([f'HTTP/2.0 {status}','Content-Type: application/json','',
                              json.dumps(body),''])

    def test_owner_exact_lightweight_tag_accepted_even_when_workflows_differ(self):
        repo,receipt,_,master=self.tag_fixture()
        exact={'ref':'refs/tags/'+receipt['tag'],
               'object':{'type':'commit','sha':receipt['sourceCommit']}}
        for newline in ('\n','\r\n'):
            with self.subTest(newline=newline):
                self.assertEqual(pub.publication_tag_plan(
                    self.tag_response('200 OK',exact,newline=newline),0,receipt,repo,master),'existing')

    def test_wrong_or_annotated_tags_and_ambiguous_ref_rejected(self):
        repo,receipt,_,master=self.tag_fixture()
        exact={'ref':'refs/tags/'+receipt['tag'],
               'object':{'type':'commit','sha':receipt['sourceCommit']}}
        for wrong in (dict(exact,ref='refs/tags/other'),
                      dict(exact,object=dict(exact['object'],sha='f'*40)),
                      dict(exact,object=dict(exact['object'],type='tag')),
                      [exact],None):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                pub.publication_tag_plan(self.tag_response('200 OK',wrong),0,receipt,repo,master)

    def test_missing_historical_tag_requires_owner_no_token_escalation(self):
        repo,receipt,content_commit,master=self.tag_fixture()
        missing=self.tag_response('404 Not Found',{'message':'Not Found'})+'gh: Not Found (HTTP 404)\n'
        with self.assertRaisesRegex(ValueError,'repository owner must create the exact lightweight source tag'):
            pub.publication_tag_plan(missing,1,receipt,repo,master)
        # Missing tag is still legitimate for current or same-workflow successor.
        for current in (receipt['sourceCommit'],content_commit):
            self.assertEqual(pub.publication_tag_plan(missing,1,receipt,repo,current),'create')

    def test_tag_http_errors_or_missing_git_commits_fail_closed(self):
        repo,receipt,_,master=self.tag_fixture()
        for reply,status_code in ((self.tag_response('403 Forbidden',{}),1),
                                  (self.tag_response('503 Service Unavailable',{}),1),
                                  (self.tag_response('404 Not Found',{}),0),
                                  (self.tag_response('200 OK',{}),1),
                                  ('gh: network timeout',1),
                                  ('HTTP/2 404 Not Found\nHTTP/2 503 Service Unavailable\n',1)):
            with self.subTest(reply=reply,status_code=status_code),self.assertRaises(ValueError):
                pub.publication_tag_plan(reply,status_code,receipt,repo,master)
        with self.assertRaisesRegex(ValueError,'commit not available'):
            pub.publication_tag_plan(self.tag_response('404 Not Found',{}),1,receipt,repo,'f'*40)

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

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe') and shutil.which('node'),'requires ffmpeg/ffprobe/node')
    def test_directed_material_annex_cli_full_and_hidden_corruption(self):
        # Synthetic archive identity and PBR, real encoded pixels. The final
        # capture is material-only; five frames into its hold is neither the
        # first nor the midpoint of the old sparse check.
        b,d,m,_,write,v=self.fixture_bundle(2)
        data=pub.load(d/'steps.json');proof=pub.load(d/'proof.json')
        data['glassAnnex']=dict(kind='material-transform-not-native-part-add',nodeIndices=[0],
            opaqueMaterialPbrLinear=dict(roughnessFactor=.5,metallicFactor=0,baseColorFactor=[1,1,1,1]),
            derivedMaterial=dict(pbrMetallicRoughness=dict(roughnessFactor=.2,metallicFactor=0,baseColorFactor=[.5,.6,.7,1]),
                extensions={'KHR_materials_transmission':{'transmissionFactor':.9},'KHR_materials_ior':{'ior':1.5}}))
        pub.save(d/'steps.json',data);shutil.copyfile(d/'steps.json',b/'steps.json')
        proof.update(scene='n21',stepsSha256=pub.sha(d/'steps.json'))
        pub.save(d/'proof.json',proof);shutil.copyfile(d/'proof.json',b/'source-proof.json')
        receipt=dict(self.receipt,scene='n21',artifactName='arachne-v8-n21-full-landscape',tag=f'arachne-full-v8-n21-landscape-{self.commit}')
        v.unlink();v=b/'n21-full-landscape.mp4'
        prior=dict(transmission=0,roughness=.5,metalness=0,opacity=1,color=[1,1,1],transparent=False)
        final=dict(transmission=.9,roughness=.2,metalness=0,opacity=1,color=[.5,.6,.7],transparent=False,ior=1.5)
        m['frames'].append(dict(m['frames'][-1],step=3,visible=2,node=None,name='玻璃透射材质导入',guiCandidate=False,
                                glassApplied=True,sourceStateKind='fixed-native-material-annex',file='frames/000003.png'))
        m.update(scene='n21',schema=pub.DIRECTED_MERGED,range=dict(start=1,end=3),totalSteps=3,renderedSteps=3,
                renderedDistinctStates=3,frameCount=3,introFrameCount=0,introFrames=[],publicReleaseEligible=True,
                encodedFrameCount=28,decodedFramesCompared=28,durationSeconds=28/24)
        m['source']['stepsSha256']=proof['stepsSha256']
        m.pop('sampledFramesPerState')
        m['shards'][0].update(decodedFramesCompared=4,directorPreviewSHA256='a'*64,
                              directorProofSHA256='b'*64,directorCameraPlanSHA256='c'*64)
        m['shards'].append(dict(range=dict(start=3,end=3),kind='fixed-native-material-annex',
                               decodedFramesCompared=24,shardProofSHA256='e'*64,
                               maxMeanAbsoluteRGB8Error=1,manifestSHA256='a'*64,videoSHA256='b'*64))
        m['samples']=[]
        for i,f in enumerate(m['frames'],1):
            start,end=((0,2),(2,4),(4,28))[i-1]
            path=b/f'sample-{i:06d}.png';path.unlink(missing_ok=True)
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i',f'color={"teal" if i<3 else "gold"}:size=1280x720',
                            '-frames:v','1','-threads','1',str(path)],check=True)
            f.update(startFrame=start,endFrame=end,glassObjects=1,glassMaterial=[final if i==3 else prior],sha256=pub.sha(path))
            m['samples'].append(dict(step=i,file=path.name,sha256=f['sha256'],startFrame=start,endFrame=end))
        frames=self.root/'encode';frames.mkdir()
        def encode(bad=False):
            for i in range(28):
                step=1 if i<2 or (bad and i==9) else 2 if i<4 else 3
                shutil.copyfile(b/f'sample-{step:06d}.png',frames/f'{i:06d}.png')
            subprocess.run(['ffmpeg','-v','error','-y','-framerate','24','-start_number','0','-i',
                            str(frames/'%06d.png'),'-c:v','libx264','-bf','0','-threads','1','-pix_fmt','yuv420p',str(v)],check=True)
            m['video']=dict(file=v.name,bytes=v.stat().st_size,sha256=pub.sha(v));write(m)
        encode()
        with self.assertRaisesRegex(ValueError,'material annex requires formal native intro'):
            pub.verify_bundle(b,d,receipt)
        # Register a 72-frame title prefix (synthetic source/capture receipt,
        # real FFmpeg media), independently retained source index, then compare
        # actual offsets after the intro via the production CLI.
        data.update(scene='n21',renderCamera=dict(projection='perspective'))
        for step in data['steps']:step['teaching']=dict(geometry=dict(triangles=12))
        pub.save(d/'steps.json',data);shutil.copyfile(d/'steps.json',b/'steps.json')
        proof.update(schema='arachne-full-derived-v1',allNonDerivedNumericPBRVerified=True,
                     individualHistoricalFramesAvailable=False,chapters=1,stepsSha256=pub.sha(d/'steps.json'),
                     nativeRenderMetadata=dict(editableManifestSha256='e'*64,registrationSha256='f'*64))
        pub.save(d/'proof.json',proof);shutil.copyfile(d/'proof.json',b/'source-proof.json')
        m['source']['stepsSha256']=proof['stepsSha256']
        index=dict(schema='arachne-native-chapter-index-v1',complete=False,sourceStepsSha256=proof['stepsSha256'],
                   glbSha256=proof['glbSha256'],sourceTotalSteps=3,entries=[
                       dict(kind='director',start=1,end=2,encodedFrameCount=4,
                            planFile='chapter-000001-000002.json',planSha256='c'*64),
                       dict(kind='fixed-native-material-annex',start=3,end=3,encodedFrameCount=24,
                            planFile=None,planSha256=None)])
        pub.save(b/'chapter-index.json',index)
        (d/'chapter-plans').mkdir()
        shutil.copyfile(b/'chapter-index.json',d/'chapter-plans/chapter-index.json')
        body=dict(m,publicReleaseEligible=False,encodingPolicy='proof-cfr-no-b-v1',
                  presentationClock=dict(kind='verified-chapter-index-v1',chapterIndexSha256=pub.sha(b/'chapter-index.json'),
                                       startFrame=0,endFrame=28,totalFrames=28))
        prefix=self.root/'intro.mp4';old=self.root/'body.mp4'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=gold:size=1280x720:rate=24:duration=3',
                        '-c:v','libx264','-threads','1','-preset','ultrafast','-bf','0','-an',str(prefix)],check=True)
        source=dict(sourceKind='registered-scene',registeredScene='n21',sourceDerivedProofSha256=pub.sha(d/'proof.json'),
                    sourceStepsSha256=body['source']['stepsSha256'],sourceGLBSha256=body['source']['glbSha256'],
                    sourceArchiveSha256=body['source']['archiveSha256'])
        geo=dict(geometryUnchanged=True,before=dict(sha256='9'*64,meshes=2,triangles=24),after=dict(sha256='9'*64,meshes=2,triangles=24))
        rows=[];claims=[];intro_frames=[]
        for i in range(72):
            nh=hashlib.sha256(f'native {i}'.encode()).hexdigest();ch=hashlib.sha256(f'composite {i}'.encode()).hexdigest()
            a=-7.5+15*i/71;rows.append(dict(index=i,angleDegrees=a,sha256=nh))
            claims.append(dict(index=i,actualYawDegrees=a,nativeCaptureSha256=nh,compositeSha256=ch))
            intro_frames.append(dict(file=f'intro-frames/{i+1:06d}.png',startFrame=i,endFrame=i+1,
                                     nativeCaptureSha256=nh,sha256=ch))
        capture=dict(schema='bams-arachne-native-intro-capture-v1',status='passed',frames=72,fps=24,seconds=3,
                     sourceCamera=data['renderCamera'],geometry=geo,rows=rows,registeredParts=2,registeredChapters=1,
                     sourceEditableManifestSha256='e'*64,sourceRegistrationSha256='f'*64,
                     nativeRuntime=dict(version='0.4.0',sourceDirty=False,sourceCommit='33470d940a1320e71ec06b82cf1d9b911e504a4d'),
                     nativeCliSha256='12145fec7310932343bb18101501071d2fd2ee3d21b5321cbd77c932eb7b68cf',**source)
        pub.save(b/'intro-capture-report.json',capture)
        hero=dict(schema='bams-arachne-hero-intro-v1',status='passed',frames=72,fps=24,seconds=3,
                  captureReportSha256=pub.sha(b/'intro-capture-report.json'),v8GitBlob=pub.V8_BLOB,geometryInvariant=geo,
                  distinctNativeCaptures=72,decodedParity=dict(samples=72,maxRGB8MAE=1,threshold=8),proof=claims,**source)
        pub.save(b/'intro-report.json',hero)
        def join():
            body['video']=dict(file=v.name,bytes=v.stat().st_size,sha256=pub.sha(v))
            raw_body=subprocess.check_output(pub.thumbnail_args(v,1280,720,True)[0])
            body['decodedThumbnailSHA256']=hashlib.sha256(raw_body).hexdigest()
            pub.save(b/'body-manifest.json',body)
            v.replace(old);concat=self.root/'concat.txt'
            concat.write_text(f"file '{prefix}'\nduration 3\nfile '{old}'\nduration {28/24:.9f}\n")
            subprocess.run(['ffmpeg','-v','error','-f','concat','-safe','0','-i',str(concat),'-c','copy',str(v)],check=True)
            ih,bh,jh=pub.decoded_intro_body(v,1280,720,72,28)
            cover=b/'cover-frame0.png';cover.unlink(missing_ok=True)
            subprocess.run(['ffmpeg','-v','error','-i',str(v),'-frames:v','1',str(cover)],check=True)
            def shift(rows):return [dict(x,startFrame=x['startFrame']+72,endFrame=x['endFrame']+72) for x in rows]
            joined=dict(body,introFrameCount=72,introFrames=intro_frames,encodedFrameCount=100,decodedFramesCompared=100,
                    durationSeconds=100/24,decodedThumbnailSHA256=jh,frames=shift(body['frames']),samples=shift(body['samples']),
                    video=dict(file=v.name,sha256=pub.sha(v),bytes=v.stat().st_size),
                    introProof=dict(bodyManifestSha256=pub.sha(b/'body-manifest.json'),bodyVideoSha256=body['video']['sha256'],
                        introReportSha256=pub.sha(b/'intro-report.json'),captureReportSha256=pub.sha(b/'intro-capture-report.json'),
                        introDecodedSha256=ih,bodyDecodedSha256=bh,joinedDecodedSha256=jh,
                        coverFrame=0,coverSha256=pub.sha(cover),maxRGB8MAE=1))
            write(joined)
            return joined
        joined=join()
        result=pub.preflight_directed_intro(b,d)
        self.assertEqual(result['materialAnnexAllFrames']['samplesDecoded'],24)
        self.assertEqual(result['materialAnnexAllFrames']['startFrame'],76)
        self.assertEqual(result['materialAnnexAllFrames']['endFrame'],100)
        formal=dict(joined,publicReleaseEligible=True)
        def production(manifest=formal, report=result):
            write(manifest)
            r=dict(schema=pub.PRODUCTION_SCHEMA,status='passed',scene='n21',layout='landscape',
                   sourceCommit=self.commit,runId=self.run_id,source=manifest['source'],
                   manifestSHA256=pub.sha(b/'frame-manifest.json'),preflight=report)
            pub.save(b/pub.PRODUCTION_PROOF,r);sums(b)
        production()
        rp=self.root/'receipt.json';out=self.root/'proof.json';pub.save(rp,receipt)
        cmd=[sys.executable,str(Path(pub.__file__)),'verify','--bundle',str(b),'--derived',str(d),
             '--receipt',str(rp),'--out',str(out)]
        subprocess.run(cmd,check=True)
        row=pub.load(out);self.assertEqual(row['encodedFrameCount'],100)
        media_cmd=[sys.executable,str(Path(pub.__file__).with_name('arachne_publish_media.py')),
                   '--bundle',str(b),'--proof',str(out)]
        subprocess.run(media_cmd,check=True)
        self.assertEqual(pub.load(out)['retainedSampleMediaParity']['materialAnnexAllFrames']['samplesDecoded'],24)
        for key,value in [('kind','director'),('shardProofSHA256',None),('maxMeanAbsoluteRGB8Error',6.01),
                          ('directorCameraPlanSHA256','d'*64),('decodedFramesCompared',23)]:
            wrong=copy.deepcopy(formal);wrong['shards'][-1][key]=value;production(wrong)
            with self.subTest(key=key),self.assertRaisesRegex(ValueError,'material annex'):
                pub.verify_bundle(b,d,receipt)
        # A PBR lie mirrored in body and joined manifests cannot bypass
        # the publisher's independent archived-material verification.
        wrong_body=copy.deepcopy(body);wrong_body['frames'][-1]['glassMaterial'][0]['transmission']=.1
        pub.save(b/'body-manifest.json',wrong_body)
        wrong=copy.deepcopy(formal);wrong['frames'][-1]['glassMaterial'][0]['transmission']=.1
        wrong['introProof']['bodyManifestSha256']=pub.sha(b/'body-manifest.json')
        production(wrong)
        with self.assertRaisesRegex(ValueError,'glass PBR'):
            pub.verify_bundle(b,d,receipt)
        pub.save(b/'body-manifest.json',body)
        # A single wrong frame precedes the old middle and follows the first.
        # Recompute both body/joined thumbnail digests and every transport hash.
        (b/pub.PRODUCTION_PROOF).unlink()
        encode(bad=True)
        corrupted=join()
        with self.assertRaisesRegex(ValueError,'material annex decoded video differs at frame 81'):
            pub.preflight_directed_intro(b,d)
        production(dict(corrupted,publicReleaseEligible=True))
        with self.assertRaisesRegex(ValueError,'material annex decoded video differs at frame 81'):
            pub.verify_bundle(b,d,receipt)
        row.update(video=corrupted['video'],manifestSHA256=pub.sha(b/'frame-manifest.json'),
                   checksumManifestSHA256=pub.sha(b/'SHA256SUMS'))
        pub.save(out,row)
        run=subprocess.run(media_cmd,text=True,capture_output=True)
        self.assertNotEqual(run.returncode,0)
        self.assertIn('material annex decoded video differs at frame 81',run.stderr)

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe') and shutil.which('node'),'requires ffmpeg/ffprobe/node')
    def test_directed_intro_read_only_preflight_never_publication(self):
        # Synthetic source/capture receipts; real FFmpeg clips and decoded pixels.
        # This proves the media/retained-contract check, not native geometry.
        b,d,body,encode,write,v=self.fixture_bundle(2)
        data=pub.load(d/'steps.json');derived_proof=pub.load(d/'proof.json')
        data.update(scene=self.scene,renderCamera=dict(projection='perspective'))
        for step in data['steps']:step['teaching']=dict(geometry=dict(triangles=12))
        pub.save(d/'steps.json',data);shutil.copyfile(d/'steps.json',b/'steps.json')
        derived_proof.update(schema='arachne-full-derived-v1',allNonDerivedNumericPBRVerified=True,
                             individualHistoricalFramesAvailable=False,chapters=1,stepsSha256=pub.sha(d/'steps.json'),
                             nativeRenderMetadata=dict(editableManifestSha256='e'*64,registrationSha256='f'*64))
        pub.save(d/'proof.json',derived_proof);shutil.copyfile(d/'proof.json',b/'source-proof.json')
        body['source']['stepsSha256']=derived_proof['stepsSha256']
        body.update(schema=pub.DIRECTED_MERGED,range={'start':1,'end':2},introFrameCount=0,introFrames=[],
                    frameCount=2,renderedDistinctStates=2,publicReleaseEligible=False,decodedFramesCompared=48,
                    durationSeconds=2,encodingPolicy='proof-cfr-no-b-v1')
        body.pop('sampledFramesPerState')
        for i,f in enumerate(body['frames']):f.update(startFrame=i*24,endFrame=(i+1)*24)
        for sample in body['samples']:
            f=body['frames'][sample['step']-1];sample.update(startFrame=f['startFrame'],endFrame=f['endFrame'])
        body['shards'][0].update(decodedFramesCompared=48,directorPreviewSHA256='a'*64,
                                 directorProofSHA256='b'*64,directorCameraPlanSHA256='c'*64)
        index=dict(schema='arachne-native-chapter-index-v1',complete=False,sourceStepsSha256=body['source']['stepsSha256'],
                   glbSha256=body['source']['glbSha256'],sourceTotalSteps=2,
                   entries=[dict(kind='director',start=1,end=2,encodedFrameCount=48,
                                 planFile='chapter-000001-000002.json',planSha256='c'*64)])
        pub.save(b/'chapter-index.json',index)
        body['presentationClock']=dict(kind='verified-chapter-index-v1',chapterIndexSha256=pub.sha(b/'chapter-index.json'),
                                       startFrame=0,endFrame=48,totalFrames=48)
        raw_body=subprocess.check_output(pub.thumbnail_args(v,1280,720,True)[0])
        body['decodedThumbnailSHA256']=hashlib.sha256(raw_body).hexdigest()
        pub.save(b/'body-manifest.json',body)
        old=self.root/'body.mp4';v.rename(old)
        prefix=self.root/'intro.mp4'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=gold:size=1280x720:rate=24:duration=3',
                        '-c:v','libx264','-threads','1','-preset','ultrafast','-bf','0','-an',str(prefix)],check=True)
        concat=self.root/'concat.txt';concat.write_text(f"file '{prefix}'\nfile '{old}'\n")
        subprocess.run(['ffmpeg','-v','error','-f','concat','-safe','0','-i',str(concat),'-c','copy',str(v)],check=True)
        ih,bh,jh=pub.decoded_intro_body(v,1280,720,72,48)
        self.assertEqual(bh,body['decodedThumbnailSHA256'])
        cover=b/'cover-frame0.png'
        subprocess.run(['ffmpeg','-v','error','-i',str(v),'-frames:v','1',str(cover)],check=True)
        source=dict(sourceKind='registered-scene',registeredScene=self.scene,sourceDerivedProofSha256=pub.sha(d/'proof.json'),
                    sourceStepsSha256=body['source']['stepsSha256'],sourceGLBSha256=body['source']['glbSha256'],
                    sourceArchiveSha256=body['source']['archiveSha256'])
        geo=dict(geometryUnchanged=True,before=dict(sha256='9'*64,meshes=2,triangles=24),after=dict(sha256='9'*64,meshes=2,triangles=24))
        rows=[];proof=[];intro_frames=[]
        for i in range(72):
            nh=hashlib.sha256(f'native {i}'.encode()).hexdigest();ch=hashlib.sha256(f'composite {i}'.encode()).hexdigest()
            a=-7.5+15*i/71;rows.append(dict(index=i,angleDegrees=a,sha256=nh))
            proof.append(dict(index=i,actualYawDegrees=a,nativeCaptureSha256=nh,compositeSha256=ch))
            intro_frames.append(dict(file=f'intro-frames/{i+1:06d}.png',startFrame=i,endFrame=i+1,
                                     nativeCaptureSha256=nh,sha256=ch))
        capture=dict(schema='bams-arachne-native-intro-capture-v1',status='passed',frames=72,fps=24,seconds=3,
                     sourceCamera=data['renderCamera'],geometry=geo,rows=rows,registeredParts=2,registeredChapters=1,
                     sourceEditableManifestSha256='e'*64,sourceRegistrationSha256='f'*64,
                     nativeRuntime=dict(version='0.4.0',sourceDirty=False,sourceCommit='33470d940a1320e71ec06b82cf1d9b911e504a4d'),
                     nativeCliSha256='12145fec7310932343bb18101501071d2fd2ee3d21b5321cbd77c932eb7b68cf',**source)
        pub.save(b/'intro-capture-report.json',capture)
        hero=dict(schema='bams-arachne-hero-intro-v1',status='passed',frames=72,fps=24,seconds=3,
                  captureReportSha256=pub.sha(b/'intro-capture-report.json'),v8GitBlob=pub.V8_BLOB,geometryInvariant=geo,
                  distinctNativeCaptures=72,decodedParity=dict(samples=72,maxRGB8MAE=1,threshold=8),proof=proof,**source)
        pub.save(b/'intro-report.json',hero)
        def shift(rows):return [dict(x,startFrame=x['startFrame']+72,endFrame=x['endFrame']+72) for x in rows]
        m=dict(body,introFrameCount=72,introFrames=intro_frames,encodedFrameCount=120,decodedFramesCompared=120,
               durationSeconds=5,decodedThumbnailSHA256=jh,frames=shift(body['frames']),samples=shift(body['samples']),
               video=dict(file=v.name,sha256=pub.sha(v),bytes=v.stat().st_size),
               introProof=dict(bodyManifestSha256=pub.sha(b/'body-manifest.json'),bodyVideoSha256=body['video']['sha256'],
                   introReportSha256=pub.sha(b/'intro-report.json'),captureReportSha256=pub.sha(b/'intro-capture-report.json'),
                   introDecodedSha256=ih,bodyDecodedSha256=bh,joinedDecodedSha256=jh,
                   coverFrame=0,coverSha256=pub.sha(cover),maxRGB8MAE=1))
        write(m);before={p.name:pub.sha(p) for p in b.iterdir()}
        result=json.loads(subprocess.check_output([sys.executable,str(Path(pub.__file__)),
                     'preflight-directed-intro','--bundle',str(b),'--derived',str(d)]))
        self.assertEqual(result['encodedFrames'],120);self.assertFalse(result['publicReleaseEligible'])
        self.assertTrue(result['stillRequired'])
        self.assertEqual({p.name:pub.sha(p) for p in b.iterdir()},before)
        with self.assertRaisesRegex(ValueError,'proof-only'):
            pub.verify_bundle(b,d,self.receipt)
        write(dict(m,publicReleaseEligible=True))
        with self.assertRaisesRegex(ValueError,'requires independently verified native intro'):
            pub.verify_bundle(b,d,self.receipt)
        with self.assertRaisesRegex(ValueError,'proof-only'):
            pub.preflight_directed_intro(b,d)

        # Production-only gate: bind the same independently verified media to
        # the resolved official full-workflow run, with a regenerated chapter
        # index. The fixture is synthetic source evidence + real FFmpeg pixels,
        # not an assertion of genuine native execution.
        formal=dict(m,publicReleaseEligible=True)
        def production(manifest=formal, **changes):
            write(manifest)
            r=dict(schema=pub.PRODUCTION_SCHEMA,status='passed',scene=self.scene,layout=self.layout,
                   sourceCommit=self.commit,runId=self.run_id,source=manifest['source'],
                   manifestSHA256=pub.sha(b/'frame-manifest.json'),preflight=result)
            pub.save(b/pub.PRODUCTION_PROOF,dict(r,**changes));sums(b)
        production()
        with self.assertRaisesRegex(ValueError,'independently regenerated source chapter index'):
            pub.verify_bundle(b,d,self.receipt)
        (d/'chapter-plans').mkdir()
        shutil.copyfile(b/'chapter-index.json',d/'chapter-plans/chapter-index.json')
        row=pub.verify_bundle(b,d,self.receipt)
        self.assertEqual(row['introFrameCount'],72)
        self.assertEqual(row['bodyFrameCount'],48)
        self.assertEqual(row['encodedFrameCount'],120)
        self.assertEqual(row['productionProofSHA256'],pub.sha(b/pub.PRODUCTION_PROOF))
        self.assertEqual(row['cover'],dict(file='cover-frame0.png',sha256=pub.sha(cover),bytes=cover.stat().st_size,
                                         frame=0,width=1280,height=720))
        self.assertFalse(pub.preflight_directed_intro(b,d,production=True)['publicReleaseEligible'])
        with self.assertRaisesRegex(ValueError,'proof-only'):
            pub.preflight_directed_intro(b,d)
        # Recomputed checksums and a valid video do not authorize a different
        # source, run or scene, nor can a forged preflight claim accept itself.
        for change in (dict(runId=self.run_id+1),dict(sourceCommit='2'*40),dict(scene='other'),
                       dict(layout='portrait'),dict(manifestSHA256='0'*64),dict(status='unchecked'),
                       dict(source=dict(formal['source'],stepsSha256='0'*64))):
            production(**change)
            with self.subTest(change=change),self.assertRaisesRegex(ValueError,'receipt differs'):
                pub.verify_bundle(b,d,self.receipt)
        production(preflight=dict(result,coverSha256='0'*64))
        with self.assertRaisesRegex(ValueError,'preflight differs'):
            pub.verify_bundle(b,d,self.receipt)
        production()
        with self.assertRaisesRegex(ValueError,'receipt differs'):
            pub.verify_bundle(b,d,dict(self.receipt,runId=self.run_id+1))
        with self.assertRaisesRegex(ValueError,'official directed production run identity'):
            pub.verify_bundle(b,d,dict(self.receipt,artifactName='arachne-directed-proof-full-landscape'))
        wrong=copy.deepcopy(index);wrong['entries'][0]['planSha256']='0'*64
        pub.save(d/'chapter-plans/chapter-index.json',wrong)
        with self.assertRaisesRegex(ValueError,'retained chapter index differs'):
            pub.verify_bundle(b,d,self.receipt)
        shutil.copyfile(b/'chapter-index.json',d/'chapter-plans/chapter-index.json')
        # Editing a joined capture identity or offset, even with an updated
        # manifest digest and receipt, must not pass the body-prefix comparison.
        wrong=copy.deepcopy(formal);wrong['frames'][0]['sha256']='0'*64
        production(manifest=wrong)
        with self.assertRaisesRegex(ValueError,'body capture/sample timing or identity changed'):
            pub.verify_bundle(b,d,self.receipt)
        production(manifest=m)
        with self.assertRaisesRegex(ValueError,'proof-only'):
            pub.verify_bundle(b,d,self.receipt)
        (b/pub.PRODUCTION_PROOF).unlink();write(m)
        # Recompute every transport checksum around the retained runtime receipt.
        def with_runtime(r):
            pub.save(b/'intro-capture-report.json',r);capture_sha=pub.sha(b/'intro-capture-report.json')
            pub.save(b/'intro-report.json',dict(hero,captureReportSha256=capture_sha))
            write(dict(m,introProof=dict(m['introProof'],captureReportSha256=capture_sha,
                                        introReportSha256=pub.sha(b/'intro-report.json'))))
        windows=dict(capture,nativeRuntime=dict(version='0.4.0',sourceDirty=False,platform='win32-x64',
                     sourceCommit='9b5084f59ce06e45e129710192a976996c4f2f61'),
                     nativeCliSha256='9005106c7e91d6506f4c9f87a3594907fca5bb7971872ec8ad10e15b60963b4f',
                     nativePackage=dict(archiveSha256='a9ff0df6effb02dc69975e332644b166ce869364c379c1bd087f1a75eff395a2',
                                        manifestSha256='dec295dd2e670ed8a66b25d4c3c794be03949f6a932b4ab809494a0d75c03106'))
        with_runtime(windows)
        self.assertFalse(pub.preflight_directed_intro(b,d)['publicReleaseEligible'])
        # Both pinned platforms pass; an archive/manifest swap, a missing
        # Windows descriptor, or Linux masquerading as Windows cannot.
        no_package=dict(windows);no_package.pop('nativePackage')
        for forged in (dict(capture,nativeCliSha256='0'*64),no_package,
                       dict(capture,nativePackage=windows['nativePackage']),
                       dict(windows,nativePackage=None),
                       dict(windows,nativePackage=dict(windows['nativePackage'],archiveSha256='0'*64)),
                       dict(windows,nativePackage=dict(windows['nativePackage'],manifestSha256='0'*64))):
            with_runtime(forged)
            with self.assertRaisesRegex(ValueError,'unapproved registered intro runtime'):
                pub.preflight_directed_intro(b,d)
        pub.save(b/'intro-capture-report.json',capture);pub.save(b/'intro-report.json',hero)
        # A fully rehashed manifest cannot change actual offsets/decoded
        # sequence/cover pixels unnoticed.
        wrong=copy.deepcopy(m);wrong['frames'][0]['name']='other';write(wrong)
        with self.assertRaisesRegex(ValueError,'timing or identity changed'):pub.preflight_directed_intro(b,d)
        wrong=dict(m,decodedThumbnailSHA256='0'*64,introProof=dict(m['introProof'],joinedDecodedSha256='0'*64));write(wrong)
        with self.assertRaisesRegex(ValueError,'decoded sequence differs'):pub.preflight_directed_intro(b,d)
        subprocess.run(['ffmpeg','-v','error','-y','-i',str(old),'-frames:v','1',str(cover)],check=True)
        wrong=dict(m,introProof=dict(m['introProof'],coverSha256=pub.sha(cover)));write(wrong)
        with self.assertRaisesRegex(ValueError,'cover differs from actual'):pub.preflight_directed_intro(b,d)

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
