"""Synthetic checker fixtures, no claim of native capture."""
import copy, tempfile, unittest
from pathlib import Path
from PIL import Image
from capture_cost import select_cost_frames, select_scale_frames, verify_cost, verify_scale, VARIANTS, FIELDS, SCALE_SIZES, SCALE_ORDERS
from arachne_capture_hold_ab import sha

class CaptureCost(unittest.TestCase):
    def test_selection_and_pixel_proof(self):
        camera={'eye':[1,2,3],'target':[0,0,0],'up':[0,1,0],'projection':'perspective','fov':42,'orthoHeight':1}
        frames=[{'frame':i,'sourceStep':i+1,'camera':camera,'mode':'focus' if i%2==0 else 'growth','representative':i%2==0} for i in range(30)]
        selected=select_cost_frames(frames)
        self.assertEqual(selected,[0,1,4,9,10,16,19,22,28,29])
        spec={'steps':[{'name':str(i)} for i in range(30)]}; tri=[i*12 for i in range(31)]
        runtime={'version':'0.4.0','sourceDirty':False,'platform':'win32','sourceCommit':'9b5084f59ce06e45e129710192a976996c4f2f61','cliSha256':'9005106c7e91d6506f4c9f87a3594907fca5bb7971872ec8ad10e15b60963b4f','archiveSha256':'a9ff0df6effb02dc69975e332644b166ce869364c379c1bd087f1a75eff395a2','manifestSha256':'dec295dd2e670ed8a66b25d4c3c794be03949f6a932b4ab809494a0d75c03106'}
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);(d/'capture-cost').mkdir();rows=[]
            img=Image.new('RGBA',(1280,720),(60,90,120,255)); raw=img.tobytes()
            for i in selected:
                for v in VARIANTS:
                    prefix=f'capture-cost/{i:06d}-{v}';f=prefix+'.png';img.save(d/f)
                    m={k:None for k in FIELDS};m.update(wallMs=20,preSerializeMs=2,pngDataUrlMs=3,postSerializeMs=1)
                    if v in ('B','C'):m['finishMs']=2
                    r=dict(planFrame=i,variant=v,step=i+1,actualCamera=camera,visibleNames=[x['name'] for x in spec['steps'][:i+1]],triangles=tri[i+1],hookCount=1,metrics=m,pngFile=f,pngSha256=sha((d/f).read_bytes()),pack={'rowLength':0})
                    if v=='C':
                        m.update(readMs=1,repeatReadMs=1,encodeMs=1,flipMs=1)
                        rawf=prefix+'.rgba';fixed=prefix+'-fixed.png';(d/rawf).write_bytes(raw);img.save(d/fixed)
                        r.update(rawFile=rawf,rawSha256=sha(raw),fixedFile=fixed,fixedSha256=sha((d/fixed).read_bytes()),repeatEqual=True)
                    rows.append(r)
            report=dict(publicReleaseEligible=False,nativeProof=False,complete=False,encodedFrameCount=0,
                provenance={'holdABRuntime':runtime,'native':{'captureCost':{'selectedFrames':selected,'backend':{'version':'WebGL 2.0'},'cdpGPU':{}}}},captureCostRows=rows)
            result=verify_cost({'frames':frames},report,spec,tri,d);self.assertTrue(result['pixelComparability'])
            for change in (lambda r:r.update(publicReleaseEligible=True),lambda r:r['captureCostRows'][0].update(triangles=0),lambda r:r['captureCostRows'][0]['metrics'].update(wallMs=-1),lambda r:r['captureCostRows'][0].update(pngSha256='0'*64)):
                bad=copy.deepcopy(report);change(bad)
                with self.assertRaises(ValueError):verify_cost({'frames':frames},bad,spec,tri,d)
            # Different raw readback (e.g. premultiplied alpha) is explicitly not comparable, not silently coerced.
            c=rows[2];p=d/c['rawFile'];b=bytearray(p.read_bytes());b[0]=0;p.write_bytes(b);c['rawSha256']=sha(b)
            self.assertFalse(verify_cost({'frames':frames},report,spec,tri,d)['pixelComparability'])
    def test_scale_matched_actual_extents_and_projection(self):
        camera={'eye':[1,2,3],'target':[0,0,0],'up':[0,1,0],'projection':'perspective','fov':42,'orthoHeight':1}
        frames=[{'frame':i,'sourceStep':i+1,'camera':camera,'mode':'focus' if i%2==0 else 'growth','representative':i%2==0} for i in range(30)]
        selected=select_scale_frames(frames);self.assertEqual(selected,[0,1,28,29])
        spec={'steps':[{'name':str(i)} for i in range(30)]}; tri=[i*12 for i in range(31)]
        runtime={'version':'0.4.0','sourceDirty':False,'platform':'win32','sourceCommit':'9b5084f59ce06e45e129710192a976996c4f2f61','cliSha256':'9005106c7e91d6506f4c9f87a3594907fca5bb7971872ec8ad10e15b60963b4f','archiveSha256':'a9ff0df6effb02dc69975e332644b166ce869364c379c1bd087f1a75eff395a2','manifestSha256':'dec295dd2e670ed8a66b25d4c3c794be03949f6a932b4ab809494a0d75c03106'}
        with tempfile.TemporaryDirectory() as td:
            d=Path(td);rows=[];cells=[]
            for i,order in zip(selected,SCALE_ORDERS):
                for k in order:
                    w,h=SCALE_SIZES[k];folder=d/'capture-cost'/f'{w}x{h}';folder.mkdir(parents=True,exist_ok=True)
                    ext=[w,h];projection=[1.0]*16;clip=[0.1,100.]
                    cells.append(dict(planFrame=i,extent=ext,warmMs=20,interactiveFrames=0,projection=projection,clip=clip))
                    img=Image.new('RGBA',(w,h),(60,90,120,255));raw=img.tobytes()
                    for v in VARIANTS:
                        prefix=f'capture-cost/{w}x{h}/{i:06d}-{v}';f=prefix+'.png';img.save(d/f)
                        m={x:None for x in FIELDS};m.update(wallMs=20,preSerializeMs=2,pngDataUrlMs=3,postSerializeMs=1)
                        if v in ('B','C'):m['finishMs']=2
                        r=dict(planFrame=i,variant=v,step=i+1,actualCamera=camera,visibleNames=[x['name'] for x in spec['steps'][:i+1]],triangles=tri[i+1],hookCount=1,metrics=m,pngFile=f,pngSha256=sha((d/f).read_bytes()),pack={'rowLength':0},extent=ext,drawingBuffer=ext,projection=projection,clip=clip)
                        if v=='C':
                            m.update(readMs=1,repeatReadMs=1,encodeMs=1,flipMs=1)
                            rawf=prefix+'.rgba';fixed=prefix+'-fixed.png';(d/rawf).write_bytes(raw);img.save(d/fixed)
                            r.update(rawFile=rawf,rawSha256=sha(raw),fixedFile=fixed,fixedSha256=sha((d/fixed).read_bytes()),repeatEqual=True)
                        rows.append(r)
            cost=dict(selectedFrames=selected,backend={'version':'WebGL 2.0'},cdpGPU={},cells=cells,scaleSizes=[list(x) for x in SCALE_SIZES],scaleOrders=[list(x) for x in SCALE_ORDERS],devicePixelRatio=1,materialPreparationExtent=[1280,720])
            report=dict(schema='arachne-native-capture-scale-probe-v1',status='passed',frames=[],frameCount=48,renderedSteps=4,renderedDistinctStates=4,width=1280,height=720,publicReleaseEligible=False,nativeProof=False,complete=False,encodedFrameCount=0,provenance={'holdABRuntime':runtime,'native':{'captureCost':cost}},captureCostRows=rows)
            result=verify_scale({'frames':frames},report,spec,tri,d);self.assertTrue(result['nativePngParity']);self.assertEqual(result['summaries']['360']['pixelRatio'],0.25)
            for change in (lambda r:r['captureCostRows'][0].update(drawingBuffer=[1,1]),lambda r:r['captureCostRows'][1].update(projection=[0]*16),lambda r:r['provenance']['native']['captureCost']['cells'][0].update(interactiveFrames=1),lambda r:r.update(width=1920),lambda r:r.update(height=1080),lambda r:r.update(status='rendering'),lambda r:r.update(renderedSteps=47),lambda r:r['provenance']['native']['captureCost'].update(devicePixelRatio=True),lambda r:r.pop('renderedSteps')):
                bad=copy.deepcopy(report);change(bad)
                with self.assertRaises(ValueError):verify_scale({'frames':frames},bad,spec,tri,d)
if __name__=='__main__':unittest.main()
