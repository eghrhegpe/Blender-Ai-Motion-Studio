"""Independent capture lineage negative controls, synthetic fixtures only."""
from pathlib import Path
import copy,json,sys,tempfile,unittest
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
sys.path.insert(0,str(ROOT/'workbench/director-capture-hold'))
from test_arachne_capture_hold import plan,b
from arachne_capture_hold import make_schedule
from arachne_director_verify import _verify_capture_sampling,_verify_held_composites,_linked_detail_steps,_verify_dense_native_hud,DENSE_HUD_CONTEXT,DENSE_HUD_RAIL,_schedule_transition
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

    def test_dense_fitted_context_is_not_a_crop_or_unverified_hold(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            for d in ('hud-fit-raw','hud-fit-layout','frames'):(root/d).mkdir()
            raw=Image.new('RGBA',(1280,720),(80,90,100,255))
            src=root/'hud-fit-raw/000001.png';raw.save(src);raw.save(root/'hud-fit-origin.png')
            fit=Image.new('RGBA',(1280,720),(0,0,0,0));fit.paste(raw.resize((1024,576)),(12,72))
            dest=root/'hud-fit-layout/000001.png';fit.save(dest);fit.save(root/'frames/000001.png')
            f=dict(step=1,nativeCaptureSha256=sha(src),screenAnchor=None,file='frames/000001.png',hud={'popups':[]},
                hudFit=dict(key=0,rawFile='hud-fit-raw/000001.png',layoutFile='hud-fit-layout/000001.png',rawSha256=sha(src),layoutSha256=sha(dest),
                    displayAnchor=None,displayTargetRect=None,contextTransform=DENSE_HUD_CONTEXT,railRegion=DENSE_HUD_RAIL))
            m=dict(width=1280,height=720,publicReleaseEligible=False,frames=[f],
                   nativeHudFit=dict(policy='dense-native-hud-fit-v1',sourceFrame=0,sourceFile='hud-fit-origin.png',
                     sourceSha256=sha(src),alphaCoverage=1.,threshold=.95,contextTransform=DENSE_HUD_CONTEXT,railRegion=DENSE_HUD_RAIL))
            p={'frames':[{'representative':False}]};h={'rows':[{'nativeCapturePlanFrame':0,'disposition':'native-capture'}]};data={'steps':[{}]}
            report,_=_verify_dense_native_hud(p,m,root,data,None,h)
            self.assertEqual(report['verifiedNativeFits'],1);self.assertEqual(report['repeatGrowthFrames'],1)
            for mutate in (lambda v:v['frames'][0]['hudFit'].update(key=99),
                           lambda v:v['nativeHudFit'].update(alphaCoverage=.96),
                           lambda v:v['frames'][0]['hudFit'].update(displayAnchor=[100,100])):
                bad=copy.deepcopy(m);mutate(bad)
                with self.assertRaises((ValueError,AssertionError)):_verify_dense_native_hud(p,bad,root,data,None,h)
            # New profile must not be able to declare a cropped or misplaced fit.
            # A dense key can alias the already verified true hold raw PNG
            # without materializing a second copy. Both logical output rows
            # retain independent image and placement verification.
            (root/'native-hold').mkdir();canonical=root/'native-hold/000001.png';src.rename(canonical)
            f['rawHoldFile']='native-hold/000001.png';f['hudFit']['rawFile']=f['rawHoldFile']
            m['nativeHudFit'].update(sourceFile=f['rawHoldFile'],rawStorage='reuse-held-native-v1')
            held=copy.deepcopy(f);held['file']='frames/000002.png';fit.save(root/held['file'])
            m['frames'].append(held);p['frames'].append({'representative':False});h['rows'].append({'nativeCapturePlanFrame':0,'disposition':'hold'})
            report,_=_verify_dense_native_hud(p,m,root,data,None,h)
            self.assertEqual(report['verifiedNativeFits'],1);self.assertEqual(report['rawAliasesVerified'],1)
            self.assertEqual(report['rawAliasBytes'],canonical.stat().st_size)
            self.assertEqual(report['heldPixelProof']['heldCompositesCompared'],1)
            self.assertEqual(report['heldPixelProof']['maxOpaqueContextMeanRGB8Error'],0)
            bad=copy.deepcopy(m);bad['frames'][1]['hudFit']['rawFile']='native-hold/000002.png'
            with self.assertRaises((ValueError,AssertionError)):_verify_dense_native_hud(p,bad,root,data,None,h)
            fit.putpixel((1053,190),(1,1,1,1));fit.save(dest);f['hudFit']['layoutSha256']=sha(dest)
            with self.assertRaises((ValueError,AssertionError)):_verify_dense_native_hud(p,m,root,data,None,h)
            self.assertEqual(_schedule_transition(0,18,settled_width=752,base=DENSE_HUD_CONTEXT)['contextTransform'],DENSE_HUD_CONTEXT)
            self.assertEqual(_schedule_transition(17,18,settled_width=752,base=DENSE_HUD_CONTEXT)['contextTransform'],DENSE_HUD_CONTEXT)

if __name__=='__main__':unittest.main()
