"""Independent capture lineage negative controls, synthetic fixtures only."""
from pathlib import Path
import copy,json,sys,tempfile,unittest
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
sys.path.insert(0,str(ROOT/'workbench/director-capture-hold'))
from test_arachne_capture_hold import plan,b
from arachne_capture_hold import make_schedule
from arachne_director_verify import _verify_capture_sampling,_verify_held_composites,_linked_detail_steps
from arachne_v8_bundle import sha,canonicalize_preview

class CaptureSampling(unittest.TestCase):
    def test_lineage_and_pixel_proof(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/'native-hold').mkdir();(root/'frames').mkdir()
            p=plan();source=b(p);side=make_schedule(source,protect_steps=_linked_detail_steps(p))
            schedule=root/'hold-schedule.json';schedule.write_text(json.dumps(side))
            keys={r['nativeCapturePlanFrame'] for r in side['rows'] if r['disposition']=='hold'}
            frames=[];runtime={'platform':'win32','version':'0.4.0','sourceDirty':False,
             'sourceCommit':'9b5084f59ce06e45e129710192a976996c4f2f61','cliSha256':'9005106c7e91d6506f4c9f87a3594907fca5bb7971872ec8ad10e15b60963b4f',
             'archiveSha256':'a9ff0df6effb02dc69975e332644b166ce869364c379c1bd087f1a75eff395a2','manifestSha256':'dec295dd2e670ed8a66b25d4c3c794be03949f6a932b4ab809494a0d75c03106'}
            for i,r in enumerate(side['rows']):
                k=r['nativeCapturePlanFrame'];held=r['disposition']=='hold'
                f=dict(captureKind=r['disposition'],captureRef=k,step=r['sourceStep'],visible=r['sourceStep'],node=0,name='test',
                       mainTriangles=12,screenAnchor=None,nativeMs=0 if held else 10,actualCamera=None if held else p['frames'][i]['camera'],
                       effectiveCamera=p['frames'][k]['camera'])
                if k in keys:
                    rel=f'native-hold/{k+1:06d}.png';filepath=root/rel
                    if not held:Image.new('RGBA',(1280,720),(80,90,100,255)).save(filepath)
                    f.update(rawHoldFile=rel,nativeCaptureSha256=sha(filepath))
                if held:
                    rel=f'frames/{i+1:06d}.png';Image.new('RGB',(1280,720),(80,90,100)).save(root/rel);f['file']=rel
                frames.append(f)
            m=dict(width=1280,height=720,frames=frames,publicReleaseEligible=False,
                provenance={'captureSamplingRuntime':runtime,'runtimeSourceCommit':runtime['sourceCommit']},
                captureSampling=dict(policy=side['policy'],scheduleSha256=sha(schedule),logicalFrames=len(frames),
                    nativeCaptures=side['plannedNativeCaptures'],heldFrames=side['heldPlanFrames'],publicReleaseEligible=False))
            self.assertEqual(_verify_capture_sampling(source,p,m,root,True)[0],side)
            data={'steps':[{}]*100}
            self.assertEqual(_verify_held_composites(side,m,root,data)['heldCompositesCompared'],side['heldPlanFrames'])
            h=next(i for i,r in enumerate(side['rows']) if r['disposition']=='hold')
            mutations=[
                lambda x:x['frames'][h].update(captureRef=h),
                lambda x:x['frames'][h].update(captureRef=0),
                lambda x:x['frames'][h].update(actualCamera=p['frames'][h]['camera']),
                lambda x:x['frames'][h].update(effectiveCamera=p['frames'][h]['camera']),
                lambda x:x['frames'][h].update(nativeCaptureSha256='0'*64),
                lambda x:x['frames'][h].update(nativeMs=1),
                lambda x:x['frames'][h].update(screenAnchor=[0.5,0.5]),
                lambda x:x['frames'][h].update(detailPopover={}),
                lambda x:x['captureSampling'].update(nativeCaptures=len(frames)),
            ]
            for mutate in mutations:
                x=copy.deepcopy(m);mutate(x)
                with self.assertRaises((ValueError,AssertionError)):_verify_capture_sampling(source,p,x,root,True)
            with self.assertRaises((ValueError,AssertionError)):_verify_capture_sampling(source,p,m,root,False)
            with self.assertRaises((ValueError,AssertionError)):canonicalize_preview(m,{},b'',source)
            Image.new('RGB',(1280,720),(255,0,0)).save(root/frames[h]['file'])
            with self.assertRaises((ValueError,AssertionError)):_verify_held_composites(side,m,root,data)

if __name__=='__main__':unittest.main()
