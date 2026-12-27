# test-suite: unit
"""Contract tests: generated solid-color native-capture stand-ins, not native geometry proof."""
import hashlib
import json
import shutil
import struct
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch
import zlib

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from arachne_timing_projection import from_manifest, merge_directed, DIRECTED_PART, DIRECTED_MERGED
import arachne_v8_bundle as bundle

S=json.dumps({'schema':'arachne-full-derived-v1','steps':[{}, {}, {}]}).encode()
def manifest():
    return {'schema':DIRECTED_MERGED,'source':{'stepsSha256':hashlib.sha256(S).hexdigest()},
            'range':{'start':1,'end':3},'totalSteps':3,'renderedSteps':3,'renderedDistinctStates':3,
            'complete':True,'mode':'full','fps':24,'introFrameCount':3,'introFrames':[{'startFrame':0,'endFrame':3}],
            'frameCount':4,'encodedFrameCount':15,'durationSeconds':15/24,
            'frames':[{'step':s,'visible':s,'startFrame':a,'endFrame':b} for s,a,b in [(1,3,5),(1,5,9),(2,9,10),(3,10,15)]]}

class DirectedTiming(unittest.TestCase):
    def test_variable_intro(self):
        self.assertEqual(from_manifest(S,manifest())['steps'],
                         [{'step':1,'startFrame':3,'endFrame':9},{'step':2,'startFrame':9,'endFrame':10},{'step':3,'startFrame':10,'endFrame':15}])
    def test_merge_intro_offsets(self):
        m=manifest();a=dict(m,schema=DIRECTED_PART,renderer='arachne-native-v8',status='passed',complete=False,
                          range={'start':1,'end':2},frameCount=3,renderedDistinctStates=2,renderedSteps=2,
                          encodedFrameCount=10,durationSeconds=10/24,frames=m['frames'][:3])
        b=dict(a,range={'start':3,'end':3},frameCount=1,renderedDistinctStates=1,renderedSteps=1,
               encodedFrameCount=5,durationSeconds=5/24,introFrameCount=0,introFrames=[],
               frames=[dict(m['frames'][3],startFrame=0,endFrame=5)])
        self.assertEqual(from_manifest(S,merge_directed(S,[a,b],'full'))['steps'],from_manifest(S,m)['steps'])
        with self.assertRaises(ValueError):merge_directed(S,[b,a],'full')
        with self.assertRaises(ValueError):merge_directed(S,[a],'full')
        b['introFrameCount']=1
        with self.assertRaises(ValueError):merge_directed(S,[a,b],'full')
    def test_negative(self):
        mutations=[lambda m:m['frames'][2].update(startFrame=8),lambda m:m['frames'][2].update(startFrame=10),
                   lambda m:m['frames'][2].update(step=1),lambda m:m.update(encodedFrameCount=16),
                   lambda m:m.update(durationSeconds=0),lambda m:m.update(introFrameCount=2),
                   lambda m:m['introFrames'][0].update(step=1),lambda m:m.update(frameCount=3),
                   lambda m:m.update(complete=False),lambda m:m['frames'][0].update(visible=True),
                   lambda m:m.update(schema='arachne-directed-preview-v1')]
        for mutate in mutations:
            m=manifest();mutate(m)
            with self.assertRaises(ValueError):from_manifest(S,m)

def png(path, color,w=128,h=72):
    def chunk(tag,payload):return struct.pack('>I',len(payload))+tag+payload+struct.pack('>I',zlib.crc32(tag+payload)&0xffffffff)
    path.write_bytes(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,2,0,0,0))+
                     chunk(b'IDAT',zlib.compress((b'\x00'+bytes(color)*w)*h))+chunk(b'IEND',b''))

@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg required')
class RealMux(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.p=Path(self.tmp.name)
        self.input=self.p/'input';self.input.mkdir();(self.input/'model.glb').write_bytes(b'fixture')
        bundle.save(self.input/'steps.json',{'schema':'arachne-full-derived-v1','steps':[{'node':i} for i in range(1,4)]})
        self.digests={'stepsSha256':bundle.sha(self.input/'steps.json'),'glbSha256':bundle.sha(self.input/'model.glb'),
                      'archiveSha256':'0'*64,'v8GitBlob':'590ad52aaef95db5e66cc5150ce9d190803174a6'}
        bundle.save(self.input/'proof.json',dict(self.digests,parts=3,allOriginalNodeMappingsVerified=True,scene='n20',
                    catalogInputs={'scene.arcd':{'sha256':'0'*64}}))
        self.shards=self.p/'shards';self.shards.mkdir()
        self.plan=self.p/'plan.json'
        self.ranges=[{'scene':'n20','start':a,'end':b,'total':3,'id':f'n20-{a:06d}-{b:06d}'} for a,b in [(1,2),(3,3)]]
        bundle.save(self.plan,{'mode':'full','layout':'landscape','ranges':self.ranges})
    def render(self,r,steps):
        start,end=r['start'],r['end'];render=self.p/f'render{start}';(render/'frames').mkdir(parents=True)
        n=len(steps);plan={'stepsSha256':self.digests['stepsSha256'],'sourceStart':start,'prebuiltContextCount':start-1,
             'sourceStepCount':end-start+1,'fps':12,'durationSeconds':n/12,
             'sourceGroup':{'kind':'verified-native-chapter-span','start':start,'end':end},
             'frames':[{'frame':i,'sourceStep':s} for i,s in enumerate(steps)]}
        bundle.save(self.input/'camera-plan.json',plan)
        frames=[]
        for i,s in enumerate(steps):
            f=f'frames/{i+1:06d}.png';png(render/f,((s*60+i*15)%255,75,190))
            frames.append({'step':s,'visible':s,'node':s,'file':f,'sha256':bundle.sha(render/f),'outputFrame':i,
                           'hasHistoricalKeys':False,'startFrame':2*i,'endFrame':2*(i+1)})
        v=render/'lesson.mp4';subprocess.run(['ffmpeg','-v','error','-framerate','12','-i',str(render/'frames/%06d.png'),
             '-vf','fps=24','-frames:v',str(n*2),'-c:v','libx264','-bf','0','-pix_fmt','yuv420p',str(v)],check=True)
        video={'file':v.name,'sha256':bundle.sha(v),'bytes':v.stat().st_size}
        raw={'schema':'arachne-directed-preview-v1','renderer':'arachne-native-v8','status':'passed','source':self.digests,
             'range':{'start':start,'end':end},'cameraPlanSHA256':bundle.sha(self.input/'camera-plan.json'),
             'complete':False,'totalParts':3,'totalSteps':3,'renderedSteps':end-start+1,'renderedDistinctStates':end-start+1,
             'frameCount':n,'encodedFrameCount':n*2,'durationSeconds':n/12,'fps':24,'width':128,'height':72,
             'provenance':{'runtimeVersion':'0.4.0','v8Commit':'853a9a6f6cd2e38b01aee0f79e3d8037efdcc359'},
             'frames':frames,'video':video}
        bundle.save(render/'frame-manifest.json',raw)
        # Only the native geometry/camera verifier is stubbed; this substitute performs actual FFmpeg
        # capture parity so the fixture exercises staging and stream-copy validation honestly.
        def verify(inp,src,out,*args):
            actual=subprocess.check_output(bundle.thumbnail_args(v,128,72,True)[0])
            refs=subprocess.check_output(['ffmpeg','-v','error','-framerate','12','-i',str(src/'frames/%06d.png'),
                       '-vf','scale=96:54:flags=area','-f','rawvideo','-pix_fmt','rgb24','-'])
            k=96*54*3;self.assertEqual(len(actual),n*2*k);self.assertEqual(len(refs),n*k)
            worst=max(sum(abs(x-y) for x,y in zip(actual[i*k:(i+1)*k],refs[i//2*k:(i//2+1)*k]))/k for i in range(n*2))
            self.assertLessEqual(worst,6)
            out.mkdir();bundle.save(out/'preview-proof.json',{'schema':'arachne-directed-preview-proof-v1','status':'passed',
                          'publicReleaseEligible':False,'source':self.digests,'video':video,'captureFPS':12,'nativeCaptures':n,
                          'actualCameraReadbacks':n,'encodedFrames':n*2,'sourceSteps':end-start+1,'sourceRange':raw['range'],
                          'threshold':6,'maxThumbnailMeanRGB8Error':worst})
        args=types.SimpleNamespace(input=self.input,render=render,out=self.shards/f'v8-shard-{r["id"]}-landscape',
               start=start,end=end,width=128,height=72,directed=True,v8_dir=self.p)
        with patch.dict(sys.modules,{'arachne_director_verify':types.SimpleNamespace(verify=verify)}):bundle.shard(args)
        return args.out
    def combine(self,name):
        return subprocess.run([sys.executable,'-B',str(ROOT/'scripts/arachne_v8_bundle.py'),'combine',
            '--input',str(self.input),'--out',str(self.p/name),'--width','128','--height','72','--scene','n20',
            '--mode','full','--layout','landscape','--plan',str(self.plan),'--shards',str(self.shards)],
            text=True,capture_output=True)
    def test_mux_then_interval_tamper(self):
        a=self.render(self.ranges[0],[1,1,2]);b=self.render(self.ranges[1],[3,3])
        done=self.combine('good');self.assertEqual(done.returncode,0,done.stderr)
        m=bundle.load(self.p/'good/frame-manifest.json')
        self.assertEqual(m['encodedFrameCount'],10);self.assertEqual(m['decodedFramesCompared'],10)
        self.assertEqual(m['decodedThumbnailSHA256'],bundle.decoded_digest(self.p/'good/n20-full-landscape.mp4',128,72,10))
        self.assertEqual(from_manifest((self.input/'steps.json').read_bytes(),m)['steps'],
                         [{'step':1,'startFrame':0,'endFrame':4},{'step':2,'startFrame':4,'endFrame':6},{'step':3,'startFrame':6,'endFrame':10}])
        self.assertEqual(m['samples'][-1]['startFrame'],6)
        tamper=bundle.load(b/'frame-manifest.json');tamper['frames'][0]['endFrame']=3;tamper['frames'][1]['startFrame']=3
        bundle.save(b/'frame-manifest.json',tamper);bundle.sums(b)
        bad=self.combine('bad');self.assertNotEqual(bad.returncode,0)
        self.assertIn('canonical directed manifest differs',bad.stderr)

    def test_attach_intro_real_mux_and_source_rejection(self):
        self.render(self.ranges[0],[1,1,2]); self.render(self.ranges[1],[3,3])
        done=self.combine('body');self.assertEqual(done.returncode,0,done.stderr)
        capture=self.p/'capture';capture.mkdir()
        bundle.save(capture/'capture-report.json',{'syntheticFixture':True})
        def compose(c,v,course,out,registered_input=None):
            # The native compositor alone is stubbed. The actual renderer is
            # independently tested on registered N19; this checks the mux/gates.
            (out/'frames').mkdir(parents=True)
            rows=[]
            for i in range(72):
                f=out/'frames'/f'{i:04}.png';png(f,(i*3,90,150))
                rows.append({'nativeCaptureSha256':bundle.sha(f),'compositeSha256':bundle.sha(f)})
            bundle.save(out/'intro-report.json',{'status':'passed','sourceKind':'registered-scene','frames':72,
                'sourceStepsSha256':self.digests['stepsSha256'],'sourceArchiveSha256':self.digests['archiveSha256'],
                'sourceGLBSha256':self.digests['glbSha256'],'proof':rows})
        args=types.SimpleNamespace(bundle=self.p/'body',input=self.input,capture=capture,v8_dir=self.p,out=self.p/'joined')
        with patch.dict(sys.modules,{'arachne_native_intro_compose':types.SimpleNamespace(run=compose)}):
            bundle.attach_intro(args)
            m=bundle.load(args.out/'frame-manifest.json')
            self.assertEqual(m['introFrameCount'],72);self.assertEqual(m['encodedFrameCount'],82)
            self.assertFalse(m['publicReleaseEligible'])
            self.assertEqual(m['frames'][0]['startFrame'],72)
            self.assertEqual(m['samples'][-1]['startFrame'],78)
            self.assertEqual(m['introProof']['coverSha256'],bundle.sha(args.out/'cover-frame0.png'))
            original_body=bundle.load(args.bundle/'frame-manifest.json')
            self.assertEqual((args.out/'body-manifest.json').read_bytes(),(args.bundle/'frame-manifest.json').read_bytes())
            self.assertEqual(m['introProof']['bodyManifestSha256'],bundle.sha(args.out/'body-manifest.json'))
            self.assertEqual(m['introProof']['bodyDecodedSha256'],original_body['decodedThumbnailSHA256'])
            self.assertEqual(m['decodedThumbnailSHA256'],m['introProof']['joinedDecodedSha256'])
            bundle.check_sums(args.out)
            with self.assertRaisesRegex(ValueError,'intro-free'):
                bundle.attach_intro(types.SimpleNamespace(**dict(vars(args),bundle=args.out,out=self.p/'again')))
            # A recomputed file checksum must not hide a changed decoded-sequence receipt.
            body_manifest=args.bundle/'frame-manifest.json'
            bundle.save(body_manifest,dict(original_body,decodedThumbnailSHA256='f'*64));bundle.sums(args.bundle)
            with self.assertRaisesRegex(ValueError,'body decoded digest differs'):
                bundle.attach_intro(types.SimpleNamespace(**dict(vars(args),out=self.p/'forged-digest')))
            # Legacy proofs predate the decoded sequence digest. They still mux; the
            # new proof re-decodes and binds the original legacy manifest exactly.
            legacy=dict(original_body);legacy.pop('decodedThumbnailSHA256')
            bundle.save(body_manifest,legacy);bundle.sums(args.bundle)
            legacy_args=types.SimpleNamespace(**dict(vars(args),out=self.p/'legacy'))
            bundle.attach_intro(legacy_args)
            self.assertEqual(bundle.load(legacy_args.out/'body-manifest.json'),legacy)
            self.assertFalse(bundle.load(legacy_args.out/'frame-manifest.json')['publicReleaseEligible'])
            body=args.bundle/'steps.json';body.write_text('wrong source');bundle.sums(args.bundle)
            with self.assertRaisesRegex(ValueError,'source bytes mismatch'):
                bundle.attach_intro(types.SimpleNamespace(**dict(vars(args),out=self.p/'bad')))

@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'FFmpeg required')
class MaterialAnnex(unittest.TestCase):
    def test_mixed_chapter_actual_mux_with_glass_contract(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);inp=p/'input';inp.mkdir();(inp/'model.glb').write_bytes(b'fixture')
            opaque=dict(roughnessFactor=.5,metallicFactor=0,baseColorFactor=[1,1,1,1])
            derived=dict(pbrMetallicRoughness=dict(roughnessFactor=.2,metallicFactor=0,baseColorFactor=[.5,.6,.7,1]),
                         extensions={'KHR_materials_transmission':{'transmissionFactor':.9},'KHR_materials_ior':{'ior':1.5}})
            glass=dict(kind='material-transform-not-native-part-add',nodeIndices=[0],opaqueMaterialPbrLinear=opaque,derivedMaterial=derived)
            bundle.save(inp/'steps.json',dict(schema='arachne-full-derived-v1',steps=[dict(node=0)],glassAnnex=glass))
            d=dict(stepsSha256=bundle.sha(inp/'steps.json'),glbSha256=bundle.sha(inp/'model.glb'),
                   archiveSha256='0'*64,v8GitBlob='590ad52aaef95db5e66cc5150ce9d190803174a6')
            bundle.save(inp/'proof.json',dict(d,parts=1,allOriginalNodeMappingsVerified=True,scene='n21',
                         catalogInputs={'scene.arcd':{'sha256':'0'*64}}))
            final=dict(transmission=.9,roughness=.2,metalness=0,opacity=1,color=[.5,.6,.7],transparent=False,ior=1.5)
            prior=dict(transmission=0,roughness=.5,metalness=0,opacity=1,color=[1,1,1],transparent=False)
            plan=dict(stepsSha256=d['stepsSha256'],sourceStart=1,prebuiltContextCount=0,sourceStepCount=1,fps=12,durationSeconds=1/12,
                      sourceGroup=dict(kind='verified-native-chapter-span',start=1,end=1),frames=[dict(frame=0,sourceStep=1)])
            bundle.save(inp/'camera-plan.json',plan)
            plans=inp/'chapter-plans';plans.mkdir();name='chapter-000001-000001.json';shutil.copyfile(inp/'camera-plan.json',plans/name)
            index=dict(schema='arachne-native-chapter-index-v1',complete=False,sourceStepsSha256=d['stepsSha256'],
                       glbSha256=d['glbSha256'],sourceTotalSteps=2,entries=[
                       dict(kind='director',start=1,end=1,planFile=name,planSha256=bundle.sha(plans/name),encodedFrameCount=2),
                       dict(kind='fixed-native-material-annex',start=2,end=2,planFile=None,planSha256=None,encodedFrameCount=24)])
            idx=plans/'chapter-index.json';bundle.save(idx,index)
            shards=p/'shards';shards.mkdir()
            for i,count,col,material in ((1,2,(70,90,190),prior),(2,24,(180,90,60),final)):
                r=p/f'render-{i}';(r/'frames').mkdir(parents=True)
                file=f'frames/{i:06d}.png';png(r/file,col);v=r/'lesson.mp4'
                subprocess.run(['ffmpeg','-v','error','-loop','1','-framerate','24','-i',str(r/file),
                     '-frames:v',str(count),'-c:v','libx264','-bf','0','-pix_fmt','yuv420p',str(v)],check=True)
                video=dict(file='lesson.mp4',sha256=bundle.sha(v),bytes=v.stat().st_size)
                native=dict(glassProof=dict(displayOnlyOpaqueRestorationVerified=i==1,meshCount=1,materialCount=1,before=[final],restored=[final]))
                frame=dict(step=i,visible=1,node=0 if i==1 else None,file=file,sha256=bundle.sha(r/file),
                           nativeCaptureSha256='a'*64,glassApplied=i==2,hasHistoricalKeys=False,glassMaterial=[material])
                m=dict(schema='arachne-directed-preview-v1' if i==1 else 'arachne-fixed-part-render-v1',
                       renderer='arachne-native-v8',status='passed',source=d,range=dict(start=i,end=i),complete=False,
                       encodingPolicy='proof-cfr-no-b-v1',
                       presentationClock=dict(kind='verified-chapter-index-v1',chapterIndexSha256=bundle.sha(idx),startFrame=0 if i==1 else 2,endFrame=2 if i==1 else 26,totalFrames=26),
                       provenance=dict(runtimeVersion='0.4.0',v8Commit='853a9a6f6cd2e38b01aee0f79e3d8037efdcc359',native=native),
                       totalParts=1,totalSteps=2,renderedSteps=1,renderedDistinctStates=1,frameCount=1,encodedFrameCount=count,
                       durationSeconds=count/24,fps=24,width=128,height=72,glassObjects=1,glassDerivedStep=2,frames=[frame],video=video)
                if i==1:
                    m['cameraPlanSHA256']=bundle.sha(inp/'camera-plan.json');frame.update(outputFrame=0,startFrame=0,endFrame=2)
                else:m['secondsPerPart']=1
                bundle.save(r/'frame-manifest.json',m)
                folder=shards/f'director-proof-shard-n21-{i:06d}-{i:06d}-landscape'
                args=types.SimpleNamespace(input=inp,render=r,out=folder,start=i,end=i,width=128,height=72,directed=i==1,v8_dir=p)
                def verify(inp,src,out,*args):
                    # Synthetic native geometry and camera only; real pixels are decoded.
                    actual=subprocess.check_output(bundle.thumbnail_args(v,128,72,True)[0])
                    expected=subprocess.check_output(['ffmpeg','-v','error','-i',str(r/file),'-vf','scale=96:54:flags=area','-f','rawvideo','-pix_fmt','rgb24','-'])
                    k=96*54*3;worst=max(sum(abs(a-b) for a,b in zip(actual[j*k:(j+1)*k],expected))/k for j in range(count))
                    self.assertLessEqual(worst,6);out.mkdir()
                    bundle.save(out/'preview-proof.json',dict(schema='arachne-directed-preview-proof-v1',status='passed',
                         publicReleaseEligible=False,source=d,video=video,captureFPS=12,nativeCaptures=1,actualCameraReadbacks=1,
                         encodedFrames=2,sourceSteps=1,sourceRange=m['range'],threshold=6,maxThumbnailMeanRGB8Error=worst))
                with patch.dict(sys.modules,{'arachne_director_verify':types.SimpleNamespace(verify=verify)}):bundle.shard(args)
            args=types.SimpleNamespace(input=inp,plan=idx,shards=shards,out=p/'merged',scene='n21',layout='landscape',mode='full',width=128,height=72)
            # Chapter planner's GLB interpretation is intentionally stubbed; actual source
            # binding, glass PBR checks, native receipts, samples and mux are exercised.
            with patch.dict(sys.modules,{'arachne_director_plan':types.SimpleNamespace(write_or_verify_chapters=lambda *a,**k:index)}):
                bundle.combine(args)
            m=bundle.load(args.out/'frame-manifest.json')
            self.assertEqual(m['encodedFrameCount'],26)
            self.assertEqual(m['decodedFramesCompared'],26)
            self.assertFalse(m['publicReleaseEligible'])
            self.assertEqual(m['frames'][-1]['sourceStateKind'],'fixed-native-material-annex')
            self.assertEqual((m['frames'][-1]['startFrame'],m['frames'][-1]['endFrame']),(2,26))
            self.assertEqual(m['shards'][-1]['decodedFramesCompared'],24)
            self.assertEqual(m['presentationClock']['totalFrames'],26)
            retained=args.out/'chapter-index.json'
            self.assertEqual(retained.read_bytes(),idx.read_bytes())
            self.assertEqual(bundle.sha(retained),m['presentationClock']['chapterIndexSha256'])
            self.assertEqual(m['decodedThumbnailSHA256'],bundle.decoded_digest(args.out/'n21-full-landscape.mp4',128,72,26))
            bundle.check_sums(args.out)
            timing=from_manifest((inp/'steps.json').read_bytes(),m)
            self.assertEqual(bundle.retained_chapter_index(inp,args.out,m,timing,d),retained)
            # Source-side index rescues the old proof format without the retained copy.
            retained.unlink();bundle.sums(args.out)
            self.assertEqual(bundle.retained_chapter_index(inp,args.out,m,timing,d),idx)
            # Rehashed but modified bundled bytes cannot override the source index.
            bad_index=json.loads(idx.read_text());bad_index['entries'][1]['encodedFrameCount']=23
            bundle.save(retained,bad_index);bundle.sums(args.out)
            with self.assertRaisesRegex(ValueError,'differs from derived input'):
                bundle.retained_chapter_index(inp,args.out,m,timing,d)
            # Without derived plans, the bundled index must still match the original
            # clock and all encoded ranges; a forged index+clock cannot hide a gap.
            kept=idx.read_bytes();idx.unlink()
            with self.assertRaisesRegex(ValueError,'clock/digest mismatch'):
                bundle.retained_chapter_index(inp,args.out,m,timing,d)
            forged=dict(m,presentationClock=dict(m['presentationClock'],chapterIndexSha256=bundle.sha(retained)))
            with self.assertRaisesRegex(ValueError,'coverage mismatch'):
                bundle.retained_chapter_index(inp,args.out,forged,timing,d)
            idx.write_bytes(kept)
            # A visually encoded chapter reset must not enter global merge.
            tail=shards/'director-proof-shard-n21-000002-000002-landscape'
            original=bundle.load(tail/'frame-manifest.json');bad_clock=json.loads(json.dumps(original))
            bad_clock['presentationClock']['startFrame']=0
            bundle.save(tail/'frame-manifest.json',bad_clock);bundle.sums(tail)
            args.out=p/'clock-reset'
            with patch.dict(sys.modules,{'arachne_director_plan':types.SimpleNamespace(write_or_verify_chapters=lambda *a,**k:index)}):
                with self.assertRaisesRegex(ValueError,'presentation clock mismatch'):bundle.combine(args)
            bundle.save(tail/'frame-manifest.json',original);bundle.sums(tail)
            # Even a correctly bound fixed-state video may contain B-frames.
            # The chapter merge refuses it rather than silently clipping time.
            tail=shards/'director-proof-shard-n21-000002-000002-landscape'
            v=tail/'lesson.mp4';sample=tail/'sample-000002.png'
            subprocess.run(['ffmpeg','-v','error','-y','-loop','1','-framerate','24','-i',str(sample),
                            '-frames:v','24','-c:v','libx264','-bf','3','-pix_fmt','yuv420p',str(v)],check=True)
            wrong=bundle.load(tail/'frame-manifest.json')
            wrong['video']=dict(file='lesson.mp4',sha256=bundle.sha(v),bytes=v.stat().st_size)
            bundle.save(tail/'frame-manifest.json',wrong);bundle.sums(tail)
            args.out=p/'bad'
            with patch.dict(sys.modules,{'arachne_director_plan':types.SimpleNamespace(write_or_verify_chapters=lambda *a,**k:index)}):
                with self.assertRaisesRegex(ValueError,'no-B-frame encoding'):bundle.combine(args)


    def test_material_annex_all_frame_parity_and_negative(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);capture=p/'capture.png';png(capture,(180,90,60));v=p/'lesson.mp4'
            source=json.dumps({'schema':'arachne-full-derived-v1','steps':[{'node':0}],
                'glassAnnex':{'kind':'material-transform-not-native-part-add'}}).encode()
            digest=hashlib.sha256(source).hexdigest()
            f={'step':2,'visible':1,'node':None,'glassApplied':True,'hasHistoricalKeys':False,
               'sha256':bundle.sha(capture)}
            m={'schema':'arachne-fixed-part-render-v1','source':{'stepsSha256':digest},
               'renderer':'arachne-native-v8','status':'passed','totalSteps':2,'range':{'start':2,'end':2},
               'encodedFrameCount':24,'durationSeconds':1,'fps':24,'frameCount':1,'renderedSteps':1,
               'renderedDistinctStates':1,'complete':False,'frames':[f]}
            def encode(bad=False):
                for i in range(24):
                    png(p/f'{i:06d}.png',(0,240,0) if bad and i==5 else (180,90,60))
                subprocess.run(['ffmpeg','-v','error','-y','-framerate','24','-start_number','0','-i',
                    str(p/'%06d.png'),'-c:v','libx264','-pix_fmt','yuv420p',str(v)],check=True)
            encode()
            projected,worst=bundle.verified_annex_projection(source,m,v,capture,128,72)
            self.assertLess(worst,6)
            self.assertEqual(projected['frames'][0]['sourceStateKind'],'fixed-native-material-annex')
            self.assertFalse(projected['publicReleaseEligible'])
            self.assertEqual(from_manifest(source,projected)['steps'],[{'step':2,'startFrame':0,'endFrame':24}])
            for wrong in ({**m,'range':{'start':1,'end':1}}, {**m,'encodedFrameCount':23},
                          {**m,'frames':[{**f,'node':0}]}, {**m,'frames':[{**f,'glassApplied':False}]}):
                with self.assertRaises(ValueError):bundle.verified_annex_projection(source,wrong,v,capture,128,72)
            encode(bad=True)
            # This changed frame evades the legacy two-point sample but fails this gate.
            self.assertLessEqual(len(bundle.thumbnails(v,128,72)[0]),2*96*54*3)
            with self.assertRaisesRegex(ValueError,'decoded frame differs'):
                bundle.verified_annex_projection(source,m,v,capture,128,72)

if __name__=='__main__':unittest.main()
