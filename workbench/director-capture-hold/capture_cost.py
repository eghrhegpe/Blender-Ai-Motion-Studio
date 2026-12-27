"""Independently verify diagnostic timing/pixel evidence; never publication."""
from __future__ import annotations
import argparse, hashlib, json, math, statistics
from pathlib import Path
import numpy as np
from PIL import Image
from arachne_capture_hold_ab import _near_camera, _triangles, _image, sha, verify_runtime_receipt

def select_cost_frames(frames):
    reps, growth, seen = [], [], set()
    for f in frames:
        if f['mode']=='visibility-close': continue
        if f['representative'] and f['sourceStep'] not in seen:
            seen.add(f['sourceStep']); reps.append(f['frame'])
        elif f['mode']=='growth': growth.append(f['frame'])
    def spread(a,n):
        return a if len(a)<=n else [a[i*(len(a)-1)//(n-1)] for i in range(n)]
    chosen=sorted(set(spread(reps,6)+spread(growth,4)))
    if not 8<=len(chosen)<=10: raise ValueError('Capture cost probe needs 8–10 original camera rows')
    return chosen

SCALE_SIZES=((1280,720),(960,540),(640,360))
SCALE_ORDERS=((0,1,2),(1,2,0),(2,0,1),(0,2,1))
def select_scale_frames(frames):
    sample=select_cost_frames(frames)
    reps=[i for i in sample if frames[i]['representative']]
    growth=[i for i in sample if frames[i]['mode']=='growth' and not frames[i]['representative']]
    if len(reps)<2 or len(growth)<2: raise ValueError('Scale probe needs two representative and two growth cameras')
    chosen=sorted({reps[0],reps[-1],growth[0],growth[-1]})
    if len(chosen)!=4: raise ValueError('Scale sample uniqueness')
    return chosen

VARIANTS=('A','B','C','A2')
FIELDS=('wallMs','preSerializeMs','pngDataUrlMs','postSerializeMs','finishMs','readMs','repeatReadMs','encodeMs','flipMs')

def verify_cost(plan, report, spec, triangles, directory, *, extent=(1280,720), scale=False):
    directory=Path(directory)
    if (report.get('publicReleaseEligible') is not False or report.get('nativeProof') is not False
            or report.get('complete') is not False or report.get('encodedFrameCount')!=0
            or (directory/'lesson.mp4').exists() or (directory/'frame-manifest.json').exists()):
        raise ValueError('Diagnostic isolation violated')
    verify_runtime_receipt(report['provenance']['holdABRuntime'])
    cost=report['provenance']['native']['captureCost']
    wanted=(select_scale_frames if scale else select_cost_frames)(plan['frames'])
    if cost['selectedFrames']!=wanted or cost['backend'].get('version','').find('WebGL 2')<0:
        raise ValueError('Native sample selection/backend mismatch')
    if not isinstance(cost.get('cdpGPU'),dict): raise ValueError('Missing actual browser backend receipt')
    w,h=extent
    base=f'capture-cost/{w}x{h}' if scale else 'capture-cost'
    rows=[r for r in report['captureCostRows'] if tuple(r['extent'])==extent] if scale else report['captureCostRows']
    if [(r['planFrame'],r['variant']) for r in rows]!=[(i,v) for i in wanted for v in VARIANTS]:
        raise ValueError('Sample/variant order differs')
    names=[s['name'] for s in spec['steps']]
    compared=[]; timing={v:{f:[] for f in FIELDS} for v in VARIANTS}; baseline=None; baseline_sha=None; png_byte_parity=True; allowed=set()
    def file(ref, digest, expected):
        if ref!=expected: raise ValueError('Unexpected diagnostic path')
        p=directory/ref
        if p.is_symlink() or not p.is_file() or sha(p.read_bytes())!=digest: raise ValueError('Missing or changed diagnostic bytes')
        allowed.add(ref)
        return p
    for r in rows:
        i,v=r['planFrame'],r['variant']; shot=plan['frames'][i]; n=shot['sourceStep']
        if r['step']!=n or r['visibleNames']!=names[:n] or r['triangles']!=triangles[n] or not _near_camera(r['actualCamera'],shot['camera']) or r['hookCount']!=1:
            raise ValueError('Native geometry/camera/hook mismatch')
        m=r['metrics']; expected=set(FIELDS)
        if set(m)!=expected: raise ValueError('Incomplete timing receipt')
        for f in expected:
            x=m[f]
            active=f in FIELDS[:4] or (f=='finishMs' and v in ('B','C')) or (v=='C' and f in FIELDS[5:])
            if active:
                if type(x) not in (int,float) or not math.isfinite(x) or x<0: raise ValueError('Invalid timing '+f)
                timing[v][f].append(x)
            elif x is not None: raise ValueError('Unexpected non-null metric '+f)
        if sum(m[f] for f in FIELDS[1:4])>m['wallMs']+1: raise ValueError('Overlapping wall clock phases')
        if v in ('B','C') and r.get('pack',{}).get('rowLength')!=0: raise ValueError('Pixel pack state differs')
        prefix=f'{base}/{i:06d}-{v}'
        actual=_image(file(r['pngFile'],r['pngSha256'],prefix+'.png'),w,h)
        if v=='A': baseline=actual; baseline_sha=r['pngSha256']
        else:
            if not np.array_equal(actual,baseline): raise ValueError('Native PNG changed under diagnostic at '+prefix)
            png_byte_parity &= r['pngSha256']==baseline_sha
        if v=='C':
            raw=np.frombuffer(file(r['rawFile'],r['rawSha256'],prefix+'.rgba').read_bytes(),dtype=np.uint8)
            if raw.size!=w*h*4 or r['repeatEqual'] is not True: raise ValueError('Unstable repeated native readback')
            raw=raw.reshape(h,w,4)
            fixed=_image(file(r['fixedFile'],r['fixedSha256'],prefix+'-fixed.png'),w,h)
            def parity(a,b):
                delta=np.abs(a.astype(np.int16)-b.astype(np.int16))
                changed=np.any(delta!=0,axis=2)
                return {'exact':bool(np.array_equal(a,b)),'maxError':int(delta.max()),'meanAbsError':float(delta.mean()),
                        'changedPixels':int(changed.sum()),'alphaChangedPixels':int((delta[:,:,3]!=0).sum()),
                        'opaqueChangedPixels':int((changed & (b[:,:,3]==255)).sum()),
                        'zeroAlphaChangedPixels':int((changed & (b[:,:,3]==0)).sum()),
                        'partialAlphaChangedPixels':int((changed & (b[:,:,3]>0) & (b[:,:,3]<255)).sum())}
            compared.append({'frame':i,'step':n,'rawVsNative':parity(raw,actual),'fixedVsNative':parity(fixed,actual),'fixedVsRaw':parity(fixed,raw)})
    observed={p.relative_to(directory).as_posix() for p in (directory/base).iterdir()}
    if observed!=allowed: raise ValueError('Unexpected or missing diagnostic files')
    return {'schema':'native-capture-cost-diagnostic-v1','status':'passed','publicReleaseEligible':False,'nativeProof':False,
            'backend':cost['backend'],'cdpGPU':cost['cdpGPU'],'selectedFrames':wanted,'nativePngParity':True,'nativePngByteParity':bool(png_byte_parity),
            'pixelComparability':all(x['rawVsNative']['exact'] and x['fixedVsRaw']['exact'] for x in compared),
            'comparisons':compared,'timings':{v:{f:{'count':len(a),'medianMs':statistics.median(a),'minMs':min(a),'maxMs':max(a)} for f,a in d.items() if a} for v,d in timing.items()},
            'scope':'native PNG wrapper A/B/C/A2; preSerialize includes prepare + draw submit + notify; finish is diagnostic; PNG call includes base64, implicit synchronization and browser conversion; 2D encode is separate control; subtraction is not causal'}
def verify_scale(plan,report,spec,triangles,directory):
    directory=Path(directory);cost=report['provenance']['native']['captureCost']
    wanted=select_scale_frames(plan['frames'])
    if (report['schema']!='arachne-native-capture-scale-probe-v1' or report['status']!='passed' or report['frames']!=[]
            or any(type(report.get(k)) is not int or report[k]!=v for k,v in
                   (('frameCount',48),('renderedSteps',4),('renderedDistinctStates',4),('width',1280),('height',720)))
            or cost['selectedFrames']!=wanted
            or type(cost['devicePixelRatio']) not in (int,float) or cost['devicePixelRatio']!=1
            or cost['materialPreparationExtent']!=[report['width'],report['height']]
            or cost['scaleSizes']!=[list(x) for x in SCALE_SIZES] or cost['scaleOrders']!=[list(x) for x in SCALE_ORDERS]):
        raise ValueError('Invalid scale diagnostic contract')
    cells=[(i,SCALE_SIZES[k]) for i,order in zip(wanted,SCALE_ORDERS) for k in order]
    if [(c['planFrame'],tuple(c['extent'])) for c in cost['cells']]!=cells: raise ValueError('Incorrect scale cell order')
    rows=report['captureCostRows']
    if [(r['planFrame'],tuple(r['extent']),r['variant']) for r in rows]!=[(i,e,v) for i,e in cells for v in VARIANTS]:
        raise ValueError('Incorrect measured scale row order')
    def finite(a,n):return isinstance(a,list) and len(a)==n and all(type(x) in (int,float) and math.isfinite(x) for x in a)
    def near(a,b):return len(a)==len(b) and max(abs(x-y) for x,y in zip(a,b))<=1e-8
    baseline={};paired={}
    for c in cost['cells']:
        i=c['planFrame'];projection,clip=c['projection'],c['clip']
        if (not finite(projection,16) or not finite(clip,2) or not 0<clip[0]<clip[1]
                or c['interactiveFrames']!=0 or type(c['warmMs']) not in (int,float) or not math.isfinite(c['warmMs']) or c['warmMs']<0):
            raise ValueError('Invalid native warm/geometry receipt')
        old=baseline.setdefault(i,(projection,clip))
        if not near(old[0],projection) or not near(old[1],clip): raise ValueError('Projection differs across size')
        paired.setdefault(i,{})
    for r in rows:
        i=r['planFrame'];projection,clip=baseline[i]
        if r['drawingBuffer']!=r['extent'] or not finite(r['projection'],16) or not finite(r['clip'],2) or not near(projection,r['projection']) or not near(clip,r['clip']):
            raise ValueError('Actual framebuffer/projection differs')
        w,h=r['extent'];paired[i].setdefault(str(h),{})[r['variant']]=r['metrics']
    if {p.name for p in (directory/'capture-cost').iterdir()}!={f'{w}x{h}' for w,h in SCALE_SIZES}: raise ValueError('Unexpected scale output directories')
    by_size={str(h):verify_cost(plan,report,spec,triangles,directory,extent=(w,h),scale=True) for w,h in SCALE_SIZES}
    summaries={}
    for w,h in SCALE_SIZES:
        k=str(h);ratios=[]
        for i,metrics in paired.items():
            ref=metrics['720'];cur=metrics[k]
            if ref['C']['readMs']<=0 or ref['A']['wallMs']<=0:raise ValueError('Missing positive reference measurement')
            ratios.append({'frame':i,'step':plan['frames'][i]['sourceStep'],'firstReadRatio':cur['C']['readMs']/ref['C']['readMs'],'captureRatio':cur['A']['wallMs']/ref['A']['wallMs']})
        summaries[k]={'pixelRatio':w*h/(1280*720),'medianFirstReadRatio':statistics.median(r['firstReadRatio'] for r in ratios),
                        'medianCaptureRatio':statistics.median(r['captureRatio'] for r in ratios),'pairedRatios':ratios}
    return {'schema':'native-capture-scale-diagnostic-v1','status':'passed','publicReleaseEligible':False,'nativeProof':False,
            'backend':cost['backend'],'cdpGPU':cost['cdpGPU'],'selectedFrames':wanted,'cells':cost['cells'],
            'nativePngParity':all(x['nativePngParity'] for x in by_size.values()),'sizes':by_size,'summaries':summaries,
            'scope':'matched original wide cameras, one live context and 720p material preparation; same-size PNG parity only, cross-size pixels not expected equal'}
def main():
    p=argparse.ArgumentParser()
    for key in ('plan','input','bundle'):p.add_argument(key,type=Path)
    p.add_argument('--scale',action='store_true');p.add_argument('--archive',type=Path)
    a=p.parse_args(); plan=json.loads(a.plan.read_bytes()); report=json.loads((a.bundle/('capture-scale-report.json' if a.scale else 'hold-ab-report.json')).read_bytes())
    if report['cameraPlanSHA256']!=sha(a.plan.read_bytes()):raise ValueError('Plan digest differs')
    if a.scale and (a.archive is None or sha(a.archive.read_bytes())!=report['source']['archiveSha256']):raise ValueError('Scale probe requires independently verified original ARCD')
    steps=(a.input/'steps.json').read_bytes();glb=(a.input/'model.glb').read_bytes()
    spec=json.loads(steps);proof=json.loads((a.input/'proof.json').read_bytes())
    if (report['source']['stepsSha256']!=sha(steps) or report['source']['glbSha256']!=sha(glb)
            or report['source']['archiveSha256']!=proof['catalogInputs']['scene.arcd']['sha256']
            or plan['stepsSha256']!=sha(steps) or not proof.get('allOriginalNodeMappingsVerified')):
        raise ValueError('Source/plan/GLB binding differs')
    t=_triangles(glb,proof,spec['steps'])
    print(json.dumps((verify_scale if a.scale else verify_cost)(plan,report,spec,t,a.bundle),ensure_ascii=False))
if __name__=='__main__':main()
