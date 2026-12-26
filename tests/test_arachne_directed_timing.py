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
             '-vf','fps=24','-frames:v',str(n*2),'-c:v','libx264','-pix_fmt','yuv420p',str(v)],check=True)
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
        self.assertEqual(from_manifest((self.input/'steps.json').read_bytes(),m)['steps'],
                         [{'step':1,'startFrame':0,'endFrame':4},{'step':2,'startFrame':4,'endFrame':6},{'step':3,'startFrame':6,'endFrame':10}])
        self.assertEqual(m['samples'][-1]['startFrame'],6)
        tamper=bundle.load(b/'frame-manifest.json');tamper['frames'][0]['endFrame']=3;tamper['frames'][1]['startFrame']=3
        bundle.save(b/'frame-manifest.json',tamper);bundle.sums(b)
        bad=self.combine('bad');self.assertNotEqual(bad.returncode,0)
        self.assertIn('canonical directed manifest differs',bad.stderr)

if __name__=='__main__':unittest.main()
