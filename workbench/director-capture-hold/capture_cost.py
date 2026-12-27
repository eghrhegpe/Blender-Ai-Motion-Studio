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

VARIANTS=('A','B','C','A2')
FIELDS=('wallMs','preSerializeMs','pngDataUrlMs','postSerializeMs','finishMs','readMs','repeatReadMs','encodeMs','flipMs')

def verify_cost(plan, report, spec, triangles, directory):
    directory=Path(directory)
    if (report.get('publicReleaseEligible') is not False or report.get('nativeProof') is not False
            or report.get('complete') is not False or report.get('encodedFrameCount')!=0
            or (directory/'lesson.mp4').exists() or (directory/'frame-manifest.json').exists()):
        raise ValueError('Diagnostic isolation violated')
    verify_runtime_receipt(report['provenance']['holdABRuntime'])
    cost=report['provenance']['native']['captureCost']
    wanted=select_cost_frames(plan['frames'])
    if cost['selectedFrames']!=wanted or cost['backend'].get('version','').find('WebGL 2')<0:
        raise ValueError('Native sample selection/backend mismatch')
    if not isinstance(cost.get('cdpGPU'),dict): raise ValueError('Missing actual browser backend receipt')
    rows=report['captureCostRows']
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
        prefix=f'capture-cost/{i:06d}-{v}'
        actual=_image(file(r['pngFile'],r['pngSha256'],prefix+'.png'),1280,720)
        if v=='A': baseline=actual; baseline_sha=r['pngSha256']
        else:
            if not np.array_equal(actual,baseline): raise ValueError('Native PNG changed under diagnostic at '+prefix)
            png_byte_parity &= r['pngSha256']==baseline_sha
        if v=='C':
            raw=np.frombuffer(file(r['rawFile'],r['rawSha256'],prefix+'.rgba').read_bytes(),dtype=np.uint8)
            if raw.size!=1280*720*4 or r['repeatEqual'] is not True: raise ValueError('Unstable repeated native readback')
            raw=raw.reshape(720,1280,4)
            fixed=_image(file(r['fixedFile'],r['fixedSha256'],prefix+'-fixed.png'),1280,720)
            def parity(a,b):
                delta=np.abs(a.astype(np.int16)-b.astype(np.int16))
                changed=np.any(delta!=0,axis=2)
                return {'exact':bool(np.array_equal(a,b)),'maxError':int(delta.max()),'meanAbsError':float(delta.mean()),
                        'changedPixels':int(changed.sum()),'alphaChangedPixels':int((delta[:,:,3]!=0).sum()),
                        'opaqueChangedPixels':int((changed & (b[:,:,3]==255)).sum()),
                        'zeroAlphaChangedPixels':int((changed & (b[:,:,3]==0)).sum()),
                        'partialAlphaChangedPixels':int((changed & (b[:,:,3]>0) & (b[:,:,3]<255)).sum())}
            compared.append({'frame':i,'step':n,'rawVsNative':parity(raw,actual),'fixedVsNative':parity(fixed,actual),'fixedVsRaw':parity(fixed,raw)})
    observed={p.relative_to(directory).as_posix() for p in (directory/'capture-cost').iterdir()}
    if observed!=allowed: raise ValueError('Unexpected or missing diagnostic files')
    return {'schema':'native-capture-cost-diagnostic-v1','status':'passed','publicReleaseEligible':False,'nativeProof':False,
            'backend':cost['backend'],'cdpGPU':cost['cdpGPU'],'selectedFrames':wanted,'nativePngParity':True,'nativePngByteParity':bool(png_byte_parity),
            'pixelComparability':all(x['rawVsNative']['exact'] and x['fixedVsRaw']['exact'] for x in compared),
            'comparisons':compared,'timings':{v:{f:{'count':len(a),'medianMs':statistics.median(a),'minMs':min(a),'maxMs':max(a)} for f,a in d.items() if a} for v,d in timing.items()},
            'scope':'native PNG wrapper A/B/C/A2; preSerialize includes prepare + draw submit + notify; finish is diagnostic; PNG call includes base64, implicit synchronization and browser conversion; 2D encode is separate control; subtraction is not causal'}
def main():
    p=argparse.ArgumentParser()
    for key in ('plan','input','bundle'):p.add_argument(key,type=Path)
    a=p.parse_args(); plan=json.loads(a.plan.read_bytes()); report=json.loads((a.bundle/'hold-ab-report.json').read_bytes())
    if report['cameraPlanSHA256']!=sha(a.plan.read_bytes()):raise ValueError('Plan digest differs')
    steps=(a.input/'steps.json').read_bytes();glb=(a.input/'model.glb').read_bytes()
    spec=json.loads(steps);proof=json.loads((a.input/'proof.json').read_bytes())
    if (report['source']['stepsSha256']!=sha(steps) or report['source']['glbSha256']!=sha(glb)
            or report['source']['archiveSha256']!=proof['catalogInputs']['scene.arcd']['sha256']
            or plan['stepsSha256']!=sha(steps) or not proof.get('allOriginalNodeMappingsVerified')):
        raise ValueError('Source/plan/GLB binding differs')
    t=_triangles(glb,proof,spec['steps'])
    print(json.dumps(verify_cost(plan,report,spec,t,a.bundle),ensure_ascii=False))
if __name__=='__main__':main()
