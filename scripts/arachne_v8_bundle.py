#!/usr/bin/env python3
"""Plan exact native V8 frame ranges, verify shard outputs, and combine checked MP4s.
Never invokes the model builder or substitutes missing frames.  All ranges are
inclusive, one-based; the final N21 material annex is included only as a step.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from fractions import Fraction
from arachne_timing_projection import from_manifest, merge_directed, DIRECTED_PART, DIRECTED_MERGED, MAX_EVIDENCE_BYTES


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def invoke(argv):
    return subprocess.check_output(argv, text=True, encoding='utf-8')


def source(input_dir):
    data, proof = load(input_dir/'steps.json'), load(input_dir/'proof.json')
    steps = data['steps']
    # A short course can be complete; mode and exact coverage, not part count,
    # distinguish a full film from the five-state smoke preview.
    require(len(steps) == proof['parts'] > 0 and proof['allOriginalNodeMappingsVerified'], 'invalid native source proof')
    digests = {'stepsSha256': sha(input_dir/'steps.json'), 'glbSha256': sha(input_dir/'model.glb')}
    require(all(proof[k] == v for k, v in digests.items()), 'source mismatch')
    digests.update(archiveSha256=proof['catalogInputs']['scene.arcd']['sha256'], v8GitBlob='590ad52aaef95db5e66cc5150ce9d190803174a6')
    return data, proof, len(steps)+int(bool(data.get('glassAnnex'))), digests


def scene_id(value):
    require(isinstance(value,str) and re.fullmatch(r'[a-z0-9][a-z0-9-]{0,31}',value) and value!='all','unsafe scene ID')
    return value


def plan(args):
    from arachne_full import derive
    catalog=load(args.root/'docs/media/arachne/catalog.json')
    ids=[scene_id(w['id']) for w in catalog['works']]
    require(ids and len(set(ids))==len(ids),'empty/duplicate catalog scenes')
    selections=ids if args.scene=='all' else [scene_id(args.scene)]
    require(all(scene in ids for scene in selections),'scene not present in catalog')
    result = []
    args.out.mkdir(parents=True, exist_ok=False)
    for scene in selections:
        path = args.out/scene
        derive(args.root, scene, path)
        _, _, total, _ = source(path)
        limit = total if args.mode == 'full' else min(total, 5)
        for start in range(1, limit+1, args.shard_size):
            end = min(limit, start+args.shard_size-1)
            result.append({'scene': scene, 'start': start, 'end': end, 'total': total, 'id': f'{scene}-{start:06d}-{end:06d}'})
    save(args.out/'plan.json', {'mode': args.mode, 'layout': args.layout, 'scenes': selections, 'ranges': result})
    print(json.dumps({'include': result}, ensure_ascii=False, separators=(',', ':')))


def video_probe(video, count, width, height, fps=24):
    probe = json.loads(invoke(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(video)]))
    streams = probe['streams']
    require(len(streams)==1 and streams[0]['codec_type']=='video', 'expected one silent video stream')
    s = streams[0]
    require(s['width']==width and s['height']==height and Fraction(s['avg_frame_rate'])==fps, 'dimensions/fps mismatch')
    require(int(s['nb_frames'])==count and abs(float(probe['format']['duration'])-count/fps)<=1/fps+.001, 'video frame count/duration mismatch')
    return probe


def thumbnail_args(video, width, height, all_frames=False):
    w,h=(96,54) if width>=height else (54,96)
    select='' if all_frames else 'select=not(mod(n\\,12)),'
    return ['ffmpeg','-v','error','-threads','1','-i',str(video),'-vf',f'{select}scale={w}:{h}:flags=area','-fps_mode','passthrough','-f','rawvideo','-pix_fmt','rgb24','-'],w,h


def thumbnails(video, width, height):
    """Decode first and midpoint image of each one-second hold, for pixel/order evidence."""
    w,h=(96,54) if width>=height else (54,96)
    raw=subprocess.check_output(['ffmpeg','-v','error','-threads','1','-i',str(video),'-vf',f'select=not(mod(n\\,12)),scale={w}:{h}:flags=area','-fps_mode','passthrough','-f','rawvideo','-pix_fmt','rgb24','-'])
    return raw,w,h


def compare_captures(video, render, start, count, width, height):
    actual,w,h=thumbnails(video,width,height)
    reference=subprocess.check_output(['ffmpeg','-v','error','-threads','1','-framerate','1','-start_number',str(start),'-i',str(render/'frames/%06d.png'),'-frames:v',str(count),'-vf',f'scale={w}:{h}:flags=area','-f','rawvideo','-pix_fmt','rgb24','-'])
    k=w*h*3
    require(len(reference)==count*k and len(actual)==count*2*k,'decoded thumbnail sample count mismatch')
    worst=0.0
    for i in range(count*2):
        a,b=actual[i*k:(i+1)*k],reference[(i//2)*k:(i//2+1)*k]
        error=sum(abs(x-y) for x,y in zip(a,b))/k
        worst=max(worst,error)
        require(error<=6, f'decoded video differs from capture at step {start+i//2}, sample {i%2}: RGB thumbnail MAE {error:.3f}')
    return {'samplesPerState':2,'width':w,'height':h,'maxMeanAbsoluteRGB8Error':worst,'thresholdRGB8':6,'method':'lossy thumbnail parity; first+middle of each state, not pixel-identical certification'}


def decoded_digest(video,width,height,count,acc=None):
    """Bounded-memory all-frame thumbnail sequence digest, including order."""
    argv,w,h=thumbnail_args(video,width,height,True)
    own=hashlib.sha256(); n=0; k=w*h*3
    with subprocess.Popen(argv,stdout=subprocess.PIPE) as proc:
        while True:
            b=proc.stdout.read(k*64)
            if not b: break
            n+=len(b);own.update(b)
            if acc is not None: acc.update(b)
        require(proc.wait()==0,'thumbnail decoder failed')
    require(n==count*k,'decoded frame sequence count mismatch')
    return own.hexdigest()


def preview_manifest_digest(manifest):
    """One canonical JSON identity, independent of whitespace and platform encoding."""
    return hashlib.sha256(json.dumps(manifest,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode('utf-8')).hexdigest()


def verify_exact_anchor_receipt(plan,raw,receipt):
    """Bind the independent verifier's scope before canonicalizing a release shard."""
    require(('anchorPolicy' in plan)==('anchorPolicy' in raw) and plan.get('anchorPolicy')==raw.get('anchorPolicy'),
            'director anchor policy mismatch')
    if 'anchorPolicy' not in plan:
        require('exactAnchorProof' not in receipt,'unexpected exact anchor receipt')
        return
    from arachne_director_plan import EXACT_PIXEL_POLICY
    require(plan['anchorPolicy']==EXACT_PIXEL_POLICY,'unknown director anchor policy')
    check=receipt.get('exactAnchorProof')
    require(isinstance(check,dict) and check.get('policy')==EXACT_PIXEL_POLICY,'missing exact anchor verification')
    require(check.get('canonicalPreviewManifestSha256')==preview_manifest_digest(raw),'exact anchor receipt not bound to verified preview manifest')
    reps={f['sourceStep'] for f in plan['frames'] if f['representative']}
    anchors=[f for f in raw['frames'] if f.get('screenAnchor') is not None]
    hit={f['step'] for f in anchors}
    require(hit<=reps and check.get('logicalFrames')==check.get('actualCaptureFrames')==len(anchors)
            and check.get('distinctNativeRasters')==len({f['nativeCaptureSha256'] for f in anchors})
            and check.get('pixelFirstHitSteps')==sorted(hit) and check.get('missingRepresentativeSteps')==sorted(reps-hit)
            and type(check.get('independentRayQueries')) is int
            and int(bool(anchors))<=check['independentRayQueries']<=len(anchors)
            and check.get('exactDetailCaptures')==len(raw.get('detailCaptures',[])),
            'exact anchor receipt coverage mismatch')


def canonicalize_preview(raw, receipt, source_bytes, plan_bytes):
    """Only call on output of the independent native verifier; this does not run it."""
    require('captureSampling' not in raw,'capture-hold proof cannot be a release shard')
    require(raw.get('schema')=='arachne-directed-preview-v1' and raw.get('complete') is False,
            'not independently checkable directed preview')
    require(receipt.get('schema')=='arachne-directed-preview-proof-v1' and receipt.get('status')=='passed' and
            receipt.get('publicReleaseEligible') is False and receipt.get('source')==raw.get('source') and
            receipt.get('video')==raw.get('video'),'director proof mismatch')
    require(raw.get('cameraPlanSHA256')==hashlib.sha256(plan_bytes).hexdigest(),'directed camera plan digest mismatch')
    plan=json.loads(plan_bytes)
    verify_exact_anchor_receipt(plan,raw,receipt)
    require(plan.get('fps')==receipt.get('captureFPS') and plan.get('stepsSha256')==raw.get('source',{}).get('stepsSha256'),'director camera plan source/FPS mismatch')
    from arachne_timing_projection import from_camera_plan
    camera_timing=from_camera_plan(source_bytes,plan)
    require((camera_timing['sourceStart'],camera_timing['sourceEnd'],camera_timing['encodedFrameCount'])==(raw['range']['start'],raw['range']['end'],raw['encodedFrameCount']),'director camera plan range mismatch')
    fps=receipt.get('captureFPS');require(type(fps) is int and fps>0 and 24%fps==0,'invalid capture FPS')
    factor=24//fps; rows=raw['frames']; n=len(rows)
    require(n==receipt.get('nativeCaptures')==receipt.get('actualCameraReadbacks')==raw.get('frameCount') and
            n*factor==receipt.get('encodedFrames')==raw.get('encodedFrameCount'),'directed proof counts mismatch')
    require(receipt.get('threshold')==6 and 0<=receipt.get('maxThumbnailMeanRGB8Error',-1)<=6,'director parity proof')
    r=raw['range'];require(receipt.get('sourceSteps')==r['end']-r['start']+1,'director source range mismatch')
    require(receipt.get('sourceRange',r)==r,'director source range mismatch')
    result=dict(raw,schema=DIRECTED_PART,complete=r['start']==1 and r['end']==raw['totalSteps'],
                publicReleaseEligible=False,
                introFrameCount=0,introFrames=[],frames=[])
    for i,f in enumerate(rows):
        require(f.get('outputFrame')==i and f.get('step')==plan['frames'][i].get('sourceStep'),'director capture index/state mismatch')
        a,b=i*factor,(i+1)*factor
        require(f.get('startFrame',a)==a and f.get('endFrame',b)==b,'director encoded interval mismatch')
        result['frames'].append(dict(f,startFrame=a,endFrame=b))
    from_manifest(source_bytes,result)
    return result


def glass_material_matches(annex,m,opaque):
    """One numeric material check for previews, probes and production shards."""
    def close(a,b):return type(a) in (float,int) and abs(a-b)<1e-8
    derived=annex['derivedMaterial'];pbr=annex['opaqueMaterialPbrLinear'] if opaque else derived['pbrMetallicRoughness']
    transmission=0 if opaque else derived['extensions']['KHR_materials_transmission']['transmissionFactor']
    return (isinstance(m,dict) and close(m.get('transmission'),transmission)
            and close(m.get('roughness'),pbr['roughnessFactor']) and close(m.get('metalness'),pbr['metallicFactor'])
            and close(m.get('opacity'),pbr['baseColorFactor'][3]) and isinstance(m.get('color'),list) and len(m['color'])==3
            and all(close(x,y) for x,y in zip(m['color'],pbr['baseColorFactor'][:3])) and m.get('transparent') is False
            and (opaque or close(m.get('ior'),derived['extensions']['KHR_materials_ior']['ior'])))


def verify_glass_provenance(data,manifest,start):
    annex=data.get('glassAnnex')
    if not annex:return
    glass=manifest['provenance']['native']['glassProof'];total=len(data['steps'])+1
    require(glass['meshCount']==len(annex['nodeIndices'])>0 and glass['materialCount']==1 and glass['before']==glass['restored'] and len(glass['before'])==1,
            'native glass ownership/restoration mismatch')
    require(glass['displayOnlyOpaqueRestorationVerified'] is (start<=len(data['steps'])),
            'missing verified archived opaque display state')
    require(manifest['glassObjects']==len(annex['nodeIndices']) and manifest['glassDerivedStep']==total,'N21 glass metadata mismatch')
    require(glass_material_matches(annex,glass['before'][0],False),'final glass PBR proof differs from source')


def verify_glass_frame(data,frame,*,strict_stage=True):
    annex=data.get('glassAnnex')
    if not annex:return
    n=frame['step'];opaque=n<=len(data['steps'])
    material=frame.get('glassMaterial')
    require(type(n) is int and 1<=n<=len(data['steps'])+1
            and (not strict_stage or (frame.get('glassApplied') is (not opaque) and frame.get('glassObjects')==len(annex['nodeIndices'])))
            and isinstance(material,list) and len(material)==1 and glass_material_matches(annex,material[0],opaque),
            f'glass PBR differs at {n}')


def verify_manifest(input_dir, manifest, start, end, width, height):
    data, _, total, digests = source(input_dir)
    size = end-start+1
    directed=manifest.get('schema')==DIRECTED_PART
    require(directed or manifest.get('schema')=='arachne-fixed-part-render-v1','unsupported shard manifest schema')
    timing=from_manifest((input_dir/'steps.json').read_bytes(),manifest)
    require((timing['sourceStart'],timing['sourceEnd'])==(start,end),'manifest timing range mismatch')
    require(1<=start<=end<=total, 'invalid requested range')
    require(manifest['renderer']=='arachne-native-v8' and manifest['status']=='passed', 'not a passed native V8 render')
    provenance=manifest['provenance']
    require(provenance['runtimeVersion']=='0.4.0' and provenance['v8Commit']=='853a9a6f6cd2e38b01aee0f79e3d8037efdcc359', 'runtime/V8 pin mismatch')
    require(manifest['source']==digests and manifest['totalParts']==len(data['steps']) and manifest['totalSteps']==total, 'manifest source/step mismatch')
    require(manifest['range']=={'start':start,'end':end}, 'manifest global range mismatch')
    require(manifest['width']==width and manifest['height']==height and manifest['fps']==24 and (directed or manifest['secondsPerPart']==1), 'manifest format mismatch')
    if not directed:
        require(manifest['frameCount']==manifest['renderedSteps']==manifest['renderedDistinctStates']==size, 'manifest state count mismatch')
        require(manifest['encodedFrameCount']==size*24 and abs(manifest['durationSeconds']-size)<1e-8, 'manifest encoded count mismatch')
    verify_glass_provenance(data,manifest,start)
    frames = manifest['frames']
    if not directed:
        require([f['step'] for f in frames]==list(range(start,end+1)), 'frame range missing, duplicated or reordered')
        require(len({f['sha256'] for f in frames})==size, 'duplicate image digest')
    else:
        for i,f in enumerate(manifest['introFrames'],1):
            require(f['file']==f'intro-frames/{i:06d}.png' and re.fullmatch('[0-9a-f]{64}',f['sha256']), 'invalid intro capture file/digest')
    require(all(re.fullmatch('[0-9a-f]{64}',f['sha256']) for f in frames), 'invalid image digest')
    for i,f in enumerate(frames,1):
        n=f['step']
        require(f['visible']==min(n,len(data['steps'])), f'visible count at {n}')
        require(f.get('hasHistoricalKeys') is False, f'unsupported historical GUI key claim at {n}')
        require(f['node']==(data['steps'][n-1]['node'] if n<=len(data['steps']) else None), f'active node at {n}')
        require(bool(f.get('glassApplied',False))==(n>len(data['steps'])), f'glass step at {n}')
        require(f['file']==f'frames/{i if directed else n:06d}.png', f'frame filename at {n}')
        verify_glass_frame(data,f,strict_stage=manifest.get('anchorPolicy') is not None)
    return frames


def sums(directory):
    (directory/'SHA256SUMS').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in sorted(directory.iterdir()) if p.is_file() and p.name != 'SHA256SUMS'), encoding='utf-8')


def check_sums(directory):
    require(all(p.is_file() and not p.is_symlink() for p in directory.iterdir()),
            'unexpected nested or linked shard asset')
    listed = {}
    for line in (directory/'SHA256SUMS').read_text().splitlines():
        h, sep, name = line.partition('  ')
        require(sep and re.fullmatch(r'[0-9a-f]{64}', h) and Path(name).name==name and name not in ('.','..') and name not in listed, 'invalid checksum manifest')
        listed[name] = h
    require(set(listed)=={p.name for p in directory.iterdir() if p.is_file() and p.name!='SHA256SUMS'}, 'unexpected/missing shard asset')
    require(all(sha(directory/name)==h for name,h in listed.items()), 'asset SHA-256 mismatch')


def shard(args):
    source_bytes=(args.input/'steps.json').read_bytes()
    raw=load(args.render/'frame-manifest.json');manifest=raw;director_receipt=None
    if getattr(args,'directed',False):
        require(raw.get('schema')=='arachne-directed-preview-v1' and args.v8_dir is not None,
                'directed shard requires raw preview and pinned V8 directory')
        from arachne_director_verify import verify
        with tempfile.TemporaryDirectory() as tmp:
            verified=Path(tmp)/'verified'
            plan=load(args.input/'camera-plan.json')
            close=bool(plan.get('visibilityClose'))
            verify(args.input,args.render,verified,True,True,None,close,close,args.v8_dir)
            director_receipt=load(verified/'preview-proof.json')
        manifest=canonicalize_preview(raw,director_receipt,source_bytes,(args.input/'camera-plan.json').read_bytes())
    else:
        require(raw.get('schema')=='arachne-fixed-part-render-v1','directed render must use independent verification gate')
    frames=verify_manifest(args.input,manifest,args.start,args.end,args.width,args.height)
    directed=manifest['schema']==DIRECTED_PART
    for f in manifest.get('introFrames',[])+frames:
        p=args.render/f['file'];require(p.is_file() and sha(p)==f['sha256'], f'capture bytes mismatch: {f["file"]}')
    video=args.render/'lesson.mp4'
    require(manifest['video']['file']=='lesson.mp4' and manifest['video']['sha256']==sha(video) and manifest['video']['bytes']==video.stat().st_size, 'shard video digest mismatch')
    probe=video_probe(video,manifest['encodedFrameCount'],args.width,args.height)
    if directed:
        pixels={'method':'directed-capture-span-v1','decodedFramesCompared':manifest['encodedFrameCount'],
                'maxMeanAbsoluteRGB8Error':director_receipt['maxThumbnailMeanRGB8Error'],'thresholdRGB8':6}
    else:
        pixels=compare_captures(video,args.render,args.start,len(frames),args.width,args.height)
    args.out.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(video,args.out/'lesson.mp4')
    if directed:
        save(args.out/'frame-manifest.json',manifest)
        shutil.copyfile(args.render/'frame-manifest.json',args.out/'director-preview-manifest.json')
        save(args.out/'director-proof.json',director_receipt)
        shutil.copyfile(args.input/'camera-plan.json',args.out/'director-camera-plan.json')
    else:
        shutil.copyfile(args.render/'frame-manifest.json',args.out/'frame-manifest.json')
    samples=[]; first={}
    for f in frames:first.setdefault(f['step'],f)
    states=list(first)
    for i in sorted({0,len(states)//2,len(states)-1}):
        f=first[states[i]];name=f'sample-{f["step"]:06d}.png'
        shutil.copyfile(args.render/f['file'],args.out/name)
        sample={'step':f['step'],'file':name,'sha256':f['sha256']}
        if directed:sample.update(startFrame=f['startFrame'],endFrame=f['endFrame'])
        samples.append(sample)
    save(args.out/'shard-proof.json',{'range':manifest['range'],'source':manifest['source'],'verifiedAllPNG':True,'samples':samples,'videoProbe':probe,'decodedCaptureParity':pixels})
    sums(args.out)
    print(f'verified shard {args.start}-{args.end}: {len(frames)} native captures')


def verified_annex_projection(source_bytes, manifest, video, sample, width, height):
    """Project an already verified singleton material state, never an ADD.

    Call only after verify_manifest checks the original glass owner, archived PBR,
    restoration and source. Independently compare all 24 decoded thumbnails with
    the retained PNG; a two-frame legacy receipt is not sufficient at this seam.
    """
    data=json.loads(source_bytes); total=len(data['steps'])+1
    require(bool(data.get('glassAnnex')) and
            manifest.get('schema')=='arachne-fixed-part-render-v1' and
            manifest.get('range')=={'start':total,'end':total} and
            manifest.get('encodedFrameCount')==24 and
            len(manifest.get('frames',[]))==1,
            'fixed material annex must be exact final singleton')
    f=manifest['frames'][0]
    require(f.get('step')==total and f.get('visible')==total-1 and
            f.get('node') is None and f.get('glassApplied') is True and
            f.get('hasHistoricalKeys') is False and
            sha(sample)==f['sha256'],'material annex identity/capture mismatch')
    argv,w,h=thumbnail_args(video,width,height,True)
    actual=subprocess.check_output(argv)
    ref=subprocess.check_output(['ffmpeg','-v','error','-threads','1','-i',str(sample),
          '-frames:v','1','-vf',f'scale={w}:{h}:flags=area','-f','rawvideo','-pix_fmt','rgb24','-'])
    k=w*h*3
    require(len(actual)==24*k and len(ref)==k,'material annex decoded count mismatch')
    worst=max(sum(abs(a-b) for a,b in zip(actual[i*k:(i+1)*k],ref))/k for i in range(24))
    require(worst<=6,'material annex decoded frame differs from native capture')
    result=dict(manifest,schema=DIRECTED_PART,complete=False,publicReleaseEligible=False,
                introFrameCount=0,introFrames=[],frames=[dict(f,startFrame=0,endFrame=24,
                sourceStateKind='fixed-native-material-annex')])
    from_manifest(source_bytes,result)
    return result,worst


def combine(args):
    scene_id(args.scene)
    data, proof, total, digests=source(args.input)
    require(proof['scene']==args.scene,'source scene differs from selected scene')
    target=total if args.mode=='full' else min(5,total)
    desc=load(args.plan)
    chapter_index=desc.get('schema')=='arachne-native-chapter-index-v1'
    if chapter_index:
        require(args.mode=='full' and args.layout=='landscape','chapter index proof supports full landscape only')
        require(desc.get('complete') is False and desc.get('sourceStepsSha256')==digests['stepsSha256'] and
                desc.get('glbSha256')==digests['glbSha256'] and desc.get('sourceTotalSteps')==total,'chapter index source mismatch')
        require(args.plan.name=='chapter-index.json' and all(e.get('kind') in
                ('director','fixed-native-material-annex') for e in desc['entries']),
                'chapter index contains unsupported non-director states')
        from arachne_director_plan import write_or_verify_chapters
        require(write_or_verify_chapters(data,(args.input/'model.glb').read_bytes(),proof,
                digests['stepsSha256'],args.plan.parent,verify=True)==desc,'chapter index proof mismatch')
        ranges=[dict(e,scene=args.scene,total=total,id=f"{args.scene}-{e['start']:06d}-{e['end']:06d}") for e in desc['entries']]
    else:
        require(desc['mode']==args.mode and desc['layout']==args.layout, 'plan differs from requested mode/layout')
        ranges=sorted((r for r in desc['ranges'] if r['scene']==args.scene),key=lambda r:r['start'])
    require(bool(ranges) and ranges[0]['start']==1 and ranges[-1]['end']==target, 'plan coverage mismatch')
    source_bytes=(args.input/'steps.json').read_bytes()
    next_step=1;all_frames=[];shard_reports=[];clips=[];clip_frames=[];sample_map={};decoded=[]
    directed=None;directed_manifests=[];encoded_cursor=0;decoded_stream=hashlib.sha256()
    for r in ranges:
        start,end=r['start'],r['end']
        require(start==next_step and r['total']==total and end>=start, 'plan ranges contain gap or overlap')
        prefix='director-proof-shard' if chapter_index else 'v8-shard'
        folder=args.shards/f'{prefix}-{r["id"]}-{args.layout}'
        check_sums(folder)
        manifest=load(folder/'frame-manifest.json');verify_manifest(args.input,manifest,start,end,args.width,args.height)
        current_directed=manifest.get('schema')==DIRECTED_PART
        is_annex=chapter_index and r.get('kind')=='fixed-native-material-annex'
        if chapter_index:
            if is_annex:
                require(bool(data.get('glassAnnex')) and start==end==total==len(data['steps'])+1 and
                        directed is True and not current_directed and r['encodedFrameCount']==24 and
                        r['planFile'] is None and r['planSha256'] is None and
                        not any((folder/k).exists() for k in ('director-camera-plan.json','director-proof.json','director-preview-manifest.json')),
                        'invalid fixed final material annex in verified chapter index')
            else:
                require(current_directed and manifest['encodedFrameCount']==r['encodedFrameCount'] and
                        sha(folder/'director-camera-plan.json')==r['planSha256'],'chapter stage does not match verified index plan')
        require(is_annex or directed is None or directed==current_directed,'mixed fixed/director shard schemas')
        if not is_annex: directed=current_directed
        if current_directed:
            raw=load(folder/'director-preview-manifest.json'); director_receipt=load(folder/'director-proof.json')
            require(canonicalize_preview(raw,director_receipt,(args.input/'steps.json').read_bytes(),(folder/'director-camera-plan.json').read_bytes())==manifest,'canonical directed manifest differs from verified preview')
            directed_manifests.append(manifest)
        receipt=load(folder/'shard-proof.json')
        require(receipt['verifiedAllPNG'] and receipt['source']==digests and receipt['range']==manifest['range'], 'shard proof mismatch')
        parity=receipt['decodedCaptureParity']
        require(0<=parity['maxMeanAbsoluteRGB8Error']<=parity['thresholdRGB8']==6,'missing/failed decoded parity proof')
        if current_directed:
            require(parity.get('method')=='directed-capture-span-v1' and parity.get('decodedFramesCompared')==manifest['encodedFrameCount'] and parity['maxMeanAbsoluteRGB8Error']==director_receipt['maxThumbnailMeanRGB8Error'],'directed exhaustive parity proof mismatch')
        else:require(parity.get('samplesPerState')==2,'legacy parity sample count mismatch')
        require(bool(receipt['samples']), 'missing evidence samples')
        if is_annex:
            require(len(receipt['samples'])==1 and receipt['samples'][0].get('step')==total,
                    'missing unique material annex sample')
        frame_by_step={}
        for f in manifest['frames']:frame_by_step.setdefault(f['step'],f)
        for item in receipt['samples']:
            require(item['file']==f'sample-{item["step"]:06d}.png' and sha(folder/item['file'])==item['sha256']==frame_by_step[item['step']]['sha256'], 'shard sample mismatch')
            if current_directed:
                ref=frame_by_step[item['step']]
                require((item.get('startFrame'),item.get('endFrame'))==(ref['startFrame'],ref['endFrame']),'sample interval mismatch')
                item=dict(item,startFrame=item['startFrame']+encoded_cursor,endFrame=item['endFrame']+encoded_cursor)
            elif is_annex:
                item=dict(item,startFrame=encoded_cursor,endFrame=encoded_cursor+24)
            sample_map[item['step']]=(folder/item['file'],item)
        v=folder/'lesson.mp4';require(sha(v)==manifest['video']['sha256'] and v.stat().st_size==manifest['video']['bytes'],'shard video changed')
        vp=video_probe(v,manifest['encodedFrameCount'],args.width,args.height)
        if chapter_index:
            require(manifest.get('presentationClock')==dict(kind='verified-chapter-index-v1',
                chapterIndexSha256=sha(args.plan),startFrame=encoded_cursor,
                endFrame=encoded_cursor+manifest['encodedFrameCount'],
                totalFrames=sum(e['encodedFrameCount'] for e in desc['entries'])),
                'chapter presentation clock mismatch')
            require(manifest.get('encodingPolicy')=='proof-cfr-no-b-v1' and
                    vp['streams'][0].get('has_b_frames')==0,
                    'chapter proof requires independently verified no-B-frame encoding')
        clips.append(v.resolve());clip_frames.append(manifest['encodedFrameCount'])
        if is_annex:
            projected,worst=verified_annex_projection(source_bytes,manifest,v,sample_map[total][0],args.width,args.height)
            directed_manifests.append(projected)
        if directed:decoded_digest(v,args.width,args.height,manifest['encodedFrameCount'],decoded_stream)
        else:
            thumb,w,h=thumbnails(v,args.width,args.height);require(len(thumb)==(end-start+1)*2*w*h*3,'shard decoded sample count');decoded.append(thumb)
        encoded_cursor+=manifest['encodedFrameCount']
        all_frames.extend(manifest['frames']);shard_report={'range':manifest['range'],'manifestSHA256':sha(folder/'frame-manifest.json'),'videoSHA256':sha(v)}
        if current_directed:
            shard_report.update(directorPreviewSHA256=sha(folder/'director-preview-manifest.json'),directorProofSHA256=sha(folder/'director-proof.json'),directorCameraPlanSHA256=sha(folder/'director-camera-plan.json'),decodedFramesCompared=manifest['encodedFrameCount'])
            if 'exactAnchorProof' in director_receipt:shard_report['exactAnchorProof']=director_receipt['exactAnchorProof']
        if is_annex:
            shard_report.update(kind='fixed-native-material-annex',decodedFramesCompared=24,
                  maxMeanAbsoluteRGB8Error=worst,shardProofSHA256=sha(folder/'shard-proof.json'))
        shard_reports.append(shard_report)
        next_step=end+1
    if directed:
        merged_timing=merge_directed((args.input/'steps.json').read_bytes(),directed_manifests,args.mode)
        require(merged_timing['encodedFrameCount']==encoded_cursor,'merged frame count mismatch')
        # Raw per-capture HUD/camera, transition and pixel evidence stays in the verified shard.
        # The public manifest keeps native source identity, timing, digest and the exact shard pointer.
        public_keys={'step','visible','node','name','totalParts','glassApplied','hasHistoricalKeys','guiCandidate',
                     'glassObjects','glassMaterial','file','sha256','nativeCaptureSha256','startFrame','endFrame','sourceStateKind'}
        merged_timing['frames']=[dict({k:v for k,v in f.items() if k in public_keys},
            shardId=next(r['id'] for r in ranges if r['start']<=f['step']<=r['end'])) for f in merged_timing['frames']]
    else:
        require([f['step'] for f in all_frames]==list(range(1,target+1)) and len({f['sha256'] for f in all_frames})==target, 'combined step gap / duplicate image SHA')
    args.out.mkdir(parents=True,exist_ok=False); video=args.out/f'{args.scene}-{args.mode}-{args.layout}.mp4'
    with tempfile.TemporaryDirectory() as t:
        ct=Path(t)/'concat.txt';require(all("'" not in p.as_posix() and '\n' not in p.as_posix() for p in clips), 'unsupported concat path')
        # The MP4 format duration may round a 2-frame clip to 84ms rather
        # than exactly 2/24 seconds. Override the concat demuxer's offset with
        # the independently verified frame count so a seam cannot drift.
        ct.write_text(''.join(f"file '{p.as_posix()}'\nduration {n/24:.9f}\n" for p,n in zip(clips,clip_frames)),encoding='utf-8')
        subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-n','-f','concat','-safe','0','-i',str(ct),'-c','copy','-movflags','+faststart',str(video)],check=True)
    probe=video_probe(video,encoded_cursor,args.width,args.height)
    if directed:
        require(decoded_digest(video,args.width,args.height,encoded_cursor)==decoded_stream.hexdigest(),'merged video thumbnail sequence differs from shard order')
    else:
        merged,w,h=thumbnails(video,args.width,args.height)
        require(merged==b''.join(decoded),'merged video thumbnail sequence differs from shard order')
    sample_records=[]
    for i in sorted(sample_map):
        p,record=sample_map[i];shutil.copyfile(p,args.out/record['file']);sample_records.append(record)
    manifest={'schema':'arachne-native-v8-merged-v1','scene':args.scene,'mode':args.mode,'layout':args.layout,'complete':args.mode=='full','source':digests,'totalSteps':total,'renderedSteps':target,'fps':24,'width':args.width,'height':args.height,'encodedFrameCount':target*24,'frames':all_frames,'shards':shard_reports,'samples':sample_records,'allPNGsBundled':False,'mergedDecodedSampleParity':True,'sampledFramesPerState':2,'video':{'file':video.name,'bytes':video.stat().st_size,'sha256':sha(video)},'videoProbe':probe}
    if directed:
        manifest.update(merged_timing,source=digests,decodedFramesCompared=encoded_cursor,
                        decodedThumbnailSHA256=decoded_stream.hexdigest())
        if chapter_index:
            manifest['encodingPolicy']='proof-cfr-no-b-v1'
            manifest['presentationClock']=dict(kind='verified-chapter-index-v1',chapterIndexSha256=sha(args.plan),
                startFrame=0,endFrame=encoded_cursor,totalFrames=encoded_cursor)
            # The digest must remain auditable after temporary chapter artifacts expire.
            shutil.copyfile(args.plan,args.out/'chapter-index.json')
        manifest.pop('sampledFramesPerState')
        manifest['publicReleaseEligible']=False
        from_manifest((args.input/'steps.json').read_bytes(),manifest)
    save(args.out/'frame-manifest.json',manifest)
    require((args.out/'frame-manifest.json').stat().st_size<=MAX_EVIDENCE_BYTES and
            (args.input/'steps.json').stat().st_size<=MAX_EVIDENCE_BYTES,
            'full film evidence exceeds shared staging limit; compact proof, do not silently remove navigation')
    shutil.copyfile(args.input/'proof.json',args.out/'source-proof.json');shutil.copyfile(args.input/'steps.json',args.out/'steps.json');sums(args.out);check_sums(args.out)
    print(f'{args.scene}: verified merged {target} native states, {encoded_cursor} video frames')


def verify_retained_anchor_summary(row,shard,plan):
    """Keep the verified compact coverage, not another source of locator coordinates."""
    from arachne_director_plan import EXACT_PIXEL_POLICY
    report=shard.get('exactAnchorProof')
    if plan is None or plan.get('anchorPolicy')!=EXACT_PIXEL_POLICY:
        require(report is None,'retained exact anchor evidence lacks its source policy')
        return
    require(isinstance(report,dict) and report.get('policy')==EXACT_PIXEL_POLICY
            and re.fullmatch('[0-9a-f]{64}',report.get('canonicalPreviewManifestSha256') or '') is not None,
            'missing retained exact anchor proof')
    reps={f['sourceStep'] for f in plan['frames'] if f['representative']}
    hit=report.get('pixelFirstHitSteps');missing=report.get('missingRepresentativeSteps')
    require(isinstance(hit,list) and isinstance(missing,list) and all(type(i) is int for i in hit+missing)
            and hit==sorted(set(hit)) and missing==sorted(set(missing))
            and not set(hit)&set(missing) and set(hit)|set(missing)==reps,
            'retained exact anchor representative coverage differs from plan')
    n=report.get('logicalFrames');actual=report.get('actualCaptureFrames');queries=report.get('independentRayQueries');rasters=report.get('distinctNativeRasters')
    maximum=sum(f['representative'] for f in plan['frames'])
    from arachne_director_verify import _linked_detail_steps
    require(all(type(v) is int for v in (n,actual,queries,rasters)) and len(hit)<=n==actual<=maximum
            and int(bool(n))<=queries<=n and int(bool(n))<=rasters<=n
            and report.get('exactDetailCaptures')==len(_linked_detail_steps(plan)),
            'retained exact anchor frame or detail coverage mismatch')


def retained_chapter_index(input_dir, bundle_dir, manifest, timing, digests):
    """Resolve the original full-body chapter index without inventing a new clock.

    New combined proofs include the exact verified index. Historical ones can
    still use their original derived input's chapter-plans directory.
    """
    clock=manifest.get('presentationClock')
    if clock is None or not timing['complete']:
        return None
    local=input_dir/'chapter-plans'/'chapter-index.json'
    bundled=bundle_dir/'chapter-index.json'
    index=bundled if bundled.is_file() else local
    require(index.is_file() and not index.is_symlink(),'complete chapter proof requires its original chapter index')
    if bundled.is_file() and local.is_file():
        require(bundled.read_bytes()==local.read_bytes(),'retained chapter index differs from derived input')
    total=timing['encodedFrameCount']
    require(clock==dict(kind='verified-chapter-index-v1',chapterIndexSha256=sha(index),
                       startFrame=0,endFrame=total,totalFrames=total),'retained chapter index clock/digest mismatch')
    desc=load(index)
    require(desc.get('schema')=='arachne-native-chapter-index-v1' and desc.get('complete') is False and
            desc.get('sourceStepsSha256')==digests['stepsSha256'] and desc.get('glbSha256')==digests['glbSha256'] and
            desc.get('sourceTotalSteps')==timing['totalSteps'],'retained chapter index source mismatch')
    rows=desc.get('entries');shards=manifest.get('shards')
    require(isinstance(rows,list) and isinstance(shards,list) and len(rows)==len(shards),
            'retained chapter index shard coverage mismatch')
    next_step=1;encoded=0
    for row,shard in zip(rows,shards):
        end=row.get('end');count=row.get('encodedFrameCount');kind=row.get('kind')
        require(row.get('start')==next_step and type(end) is int and next_step<=end<=timing['totalSteps'] and
                type(count) is int and count>0 and kind in ('director','fixed-native-material-annex') and
                shard.get('range')=={'start':next_step,'end':end} and shard.get('decodedFramesCompared')==count,
                'retained chapter index coverage mismatch')
        require(count==timing['steps'][end-1]['endFrame']-timing['steps'][next_step-1]['startFrame'],
                'retained chapter index encoded interval mismatch')
        if kind=='director':
            require(row.get('planSha256')==shard.get('directorCameraPlanSHA256') and
                    re.fullmatch('[0-9a-f]{64}',row.get('planSha256') or '') is not None,
                    'retained chapter index director plan digest mismatch')
            filename=row.get('planFile');plan=None
            if isinstance(filename,str) and filename==f'chapter-{next_step:06d}-{end:06d}.json':
                candidate=local.parent/filename
                if candidate.is_file() and not candidate.is_symlink():
                    require(sha(candidate)==row['planSha256'],'retained local director plan digest mismatch')
                    plan=load(candidate)
            # New exact receipts require the independently regenerated chapter
            # plan; old proof-only bundles without that policy remain valid.
            if 'exactAnchorProof' in shard or (plan is not None and 'anchorPolicy' in plan):
                verify_retained_anchor_summary(row,shard,plan)
        else:
            require('exactAnchorProof' not in shard and shard.get('kind')==kind and next_step==end==timing['totalSteps'] and count==24 and
                    row.get('planSha256') is None and row.get('planFile') is None,
                    'retained chapter index material annex mismatch')
        encoded+=count;next_step=end+1
    require(next_step==timing['totalSteps']+1 and encoded==total,'retained chapter index coverage mismatch')
    return index


def attach_intro(args):
    """Prefix a verified registered-scene native orbit to an existing directed
    proof. Geometry/body video are never re-rendered. The input bundle remains
    intact and the result stays proof-only, including full source coverage.
    """
    from arachne_native_intro_compose import run as compose
    src=args.bundle.resolve(); out=args.out.resolve()
    require(not out.exists() and not out.is_relative_to(src) and not src.is_relative_to(out),
            'intro output overlaps source bundle')
    check_sums(src)
    _, proof, _, digests=source(args.input)
    sb=(args.input/'steps.json').read_bytes()
    m=load(src/'frame-manifest.json')
    timing=from_manifest(sb,m)
    require(m['schema'] in (DIRECTED_MERGED,DIRECTED_PART) and m.get('publicReleaseEligible') is False and
            m.get('source')==digests and timing['sourceStart']==1 and not timing['introFrameCount'],
            'intro requires a verified intro-free directed proof starting at source step 1')
    is_part=m['schema']==DIRECTED_PART
    if is_part:
        verify_manifest(args.input,m,1,timing['sourceEnd'],m['width'],m['height'])
        raw=load(src/'director-preview-manifest.json'); receipt=load(src/'director-proof.json')
        plan=(src/'director-camera-plan.json').read_bytes()
        require(canonicalize_preview(raw,receipt,sb,plan)==m,'directed shard receipt mismatch')
        shard=load(src/'shard-proof.json')
        parity=shard['decodedCaptureParity']
        require(shard['range']==m['range'] and shard['source']==digests and shard['verifiedAllPNG'] is True and
                parity['method']=='directed-capture-span-v1' and parity['decodedFramesCompared']==timing['encodedFrameCount'] and
                parity['maxMeanAbsoluteRGB8Error']==receipt['maxThumbnailMeanRGB8Error'],'directed shard parity mismatch')
        m=dict(m,scene=proof['scene'],layout='landscape',samples=shard['samples'])
    else:
        require(m.get('scene')==proof['scene'] and m.get('mergedDecodedSampleParity') is True and
                m.get('decodedFramesCompared')==timing['encodedFrameCount'],'merged proof parity mismatch')
        require((src/'steps.json').read_bytes()==sb and
                (src/'source-proof.json').read_bytes()==(args.input/'proof.json').read_bytes(),
                'intro bundle source bytes mismatch')
    # A staged part is only a chapter proof, never eligible for publication.
    for sample in m['samples']:
        require(sample['file']==f"sample-{sample['step']:06d}.png" and
                sha(src/sample['file'])==sample['sha256'],'body sample digest mismatch')
    chapter_index=retained_chapter_index(args.input,src,m,timing,digests)
    w,h=m['width'],m['height']; count=timing['encodedFrameCount']
    require(m.get('layout')=='landscape' and w*9==h*16, 'registered hero supports landscape only')
    filename=m['video']['file']
    require(re.fullmatch(r'[a-z0-9-]+\.mp4',filename),'unsafe body video name')
    body=src/filename
    require(sha(body)==m['video']['sha256'] and body.stat().st_size==m['video']['bytes'],'body video mismatch')
    body_probe=video_probe(body,count,w,h)
    require(body_probe['streams'][0].get('has_b_frames')==0,'body must use no-B-frame proof encoding')
    with tempfile.TemporaryDirectory() as td:
        tmp=Path(td); intro=tmp/'hero'
        # Re-run the existing native-capture title compositor, validating all
        # 72 source frame digests and actual source archive bindings.
        compose(args.capture,args.v8_dir/'lesson-visuals.mjs',None,intro,registered_input=args.input)
        report=load(intro/'intro-report.json')
        lead=report['frames']
        require(lead==72 and report['status']=='passed' and report['sourceKind']=='registered-scene'
                and report['sourceStepsSha256']==digests['stepsSha256']
                and report['sourceArchiveSha256']==digests['archiveSha256']
                and report['sourceGLBSha256']==digests['glbSha256'],'registered intro source mismatch')
        prefix=tmp/'prefix.mp4'
        subprocess.run(['ffmpeg','-v','error','-n','-framerate','24','-start_number','0',
            '-i',str(intro/'frames/%04d.png'),'-vf',f'scale={w}:{h}:flags=lanczos',
            '-frames:v',str(lead),'-c:v','libx264','-threads','2','-preset','veryfast','-bf','0','-crf','20',
            '-pix_fmt','yuv420p','-an','-movflags','+faststart',str(prefix)],check=True)
        video_probe(prefix,lead,w,h)
        # Verify encoded prefix against all actual title composites, then
        # stream-copy both clips and check the entire ordered decoded sequence.
        raw=subprocess.check_output(thumbnail_args(prefix,w,h,True)[0]); k=96*54*3
        ref=subprocess.check_output(['ffmpeg','-v','error','-threads','1','-framerate','24','-start_number','0',
            '-i',str(intro/'frames/%04d.png'),'-vf',f'scale={w}:{h}:flags=lanczos,scale=96:54:flags=area',
            '-frames:v',str(lead),'-f','rawvideo','-pix_fmt','rgb24','-'])
        require(len(raw)==len(ref)==lead*k,'intro encoded parity frame count mismatch')
        worst=max(sum(abs(x-y) for x,y in zip(raw[i*k:(i+1)*k],ref[i*k:(i+1)*k]))/k for i in range(lead))
        require(worst<=8,'intro encoded parity failed')
        combined=tmp/'joined.mp4'; concat=tmp/'concat.txt'
        require(all("'" not in p.as_posix() and '\n' not in p.as_posix() for p in (prefix,body)),'unsupported concat path')
        concat.write_text(f"file '{prefix.as_posix()}'\nduration {lead/24:.9f}\nfile '{body.as_posix()}'\nduration {count/24:.9f}\n",encoding='utf-8')
        subprocess.run(['ffmpeg','-v','error','-n','-f','concat','-safe','0','-i',str(concat),
            '-c','copy','-movflags','+faststart',str(combined)],check=True)
        probe=video_probe(combined,count+lead,w,h)
        stream=hashlib.sha256()
        prefix_digest=decoded_digest(prefix,w,h,lead,stream)
        body_digest=decoded_digest(body,w,h,count,stream)
        if 'decodedThumbnailSHA256' in m:
            require(m['decodedThumbnailSHA256']==body_digest,'body decoded digest differs from merged proof')
        require(decoded_digest(combined,w,h,count+lead)==stream.hexdigest(),'intro/body decoded sequence mismatch')
        # Actual decoded first frame, not an independent cover renderer.
        cover=tmp/'cover.png'
        subprocess.run(['ffmpeg','-v','error','-n','-i',str(combined),'-frames:v','1',str(cover)],check=True)
        output=tmp/'output';output.mkdir()
        for p in src.iterdir():
            if p.name not in (filename,'frame-manifest.json','SHA256SUMS'):
                require(p.is_file() and not p.is_symlink(),'unsafe bundle member')
                shutil.copyfile(p,output/p.name)
        if is_part:
            shutil.copyfile(args.input/'steps.json',output/'steps.json')
            shutil.copyfile(args.input/'proof.json',output/'source-proof.json')
        shutil.copyfile(combined,output/filename);shutil.copyfile(cover,output/'cover-frame0.png')
        shutil.copyfile(src/'frame-manifest.json',output/'body-manifest.json')
        if chapter_index is not None:
            shutil.copyfile(chapter_index,output/'chapter-index.json')
        shutil.copyfile(intro/'intro-report.json',output/'intro-report.json')
        shutil.copyfile(args.capture/'capture-report.json',output/'intro-capture-report.json')
        def shift(row):
            return dict(row,startFrame=row['startFrame']+lead,endFrame=row['endFrame']+lead)
        m.update(introFrameCount=lead,introFrames=[dict(file=f'intro-frames/{i+1:06d}.png',startFrame=i,endFrame=i+1,
            nativeCaptureSha256=r['nativeCaptureSha256'],sha256=r['compositeSha256'])
            for i,r in enumerate(report['proof'])],frames=[shift(f) for f in m['frames']],
            samples=[shift(f) for f in m['samples']],encodedFrameCount=count+lead,
            durationSeconds=(count+lead)/24,decodedFramesCompared=count+lead,videoProbe=probe,
            decodedThumbnailSHA256=stream.hexdigest(),
            video=dict(file=filename,bytes=(output/filename).stat().st_size,sha256=sha(output/filename)),
            encodingPolicy='proof-cfr-no-b-v1',publicReleaseEligible=False,
            introProof=dict(captureReportSha256=sha(output/'intro-capture-report.json'),
                introReportSha256=sha(output/'intro-report.json'),bodyVideoSha256=sha(body),
                bodyManifestSha256=sha(output/'body-manifest.json'),bodyDecodedSha256=body_digest,
                introDecodedSha256=prefix_digest,joinedDecodedSha256=stream.hexdigest(),
                coverFrame=0,coverSha256=sha(output/'cover-frame0.png'),maxRGB8MAE=worst))
        # No intro is reported as modeling action; all states shift by exactly 72.
        from_manifest(sb,m)
        save(output/'frame-manifest.json',m)
        require((output/'frame-manifest.json').stat().st_size<=MAX_EVIDENCE_BYTES,'intro evidence exceeds limit')
        sums(output);check_sums(output)
        shutil.copytree(output,out)
    print(f"{proof['scene']}: verified native intro {lead} + body {count} frames, proof-only")


def promote_directed(args):
    """Accept a joined proof only inside the official full producer's CI run.

    The chapter verifier and intro compositor have already checked the raw
    native captures in this same workflow. Re-run the independent retained
    media / frame-zero preflight on a byte-checked copy before writing the
    production receipt. Neither this command nor its callers publish Releases.
    """
    from arachne_publish_existing import preflight_directed_intro

    commit, run_id, scene = args.source_commit, args.run_id, args.scene
    require(scene in ('n19','n20','n21'), 'unsupported production scene')
    require(isinstance(commit,str) and re.fullmatch(r'[0-9a-f]{40}',commit) and
            type(run_id) is int and run_id>0, 'invalid production run identity')
    expected_env = {
        'GITHUB_ACTIONS': 'true',
        'GITHUB_EVENT_NAME': 'workflow_dispatch',
        'GITHUB_REF': 'refs/heads/master',
        'GITHUB_WORKFLOW_REF': 'eghrhegpe/Blender-Ai-Motion-Studio/.github/workflows/arachne-full-release.yml@refs/heads/master',
        'GITHUB_REPOSITORY': 'eghrhegpe/Blender-Ai-Motion-Studio',
        'GITHUB_SHA': commit,
        'GITHUB_RUN_ID': str(run_id),
    }
    require(all(os.environ.get(k)==v for k,v in expected_env.items()),
            'production acceptance requires the official manual master full-render run')
    src, out = args.bundle.resolve(), args.out.resolve()
    require(not out.exists() and not out.is_relative_to(src) and not src.is_relative_to(out),
            'production output overlaps or already exists')
    check_sums(src)
    require(not (src/'production-proof.json').exists(), 'input is already a production candidate')
    with tempfile.TemporaryDirectory(dir=out.parent) as td:
        staged = Path(td)/'production'
        shutil.copytree(src, staged)
        check_sums(staged)
        manifest_path = staged/'frame-manifest.json'
        manifest = load(manifest_path)
        require(manifest.get('schema')==DIRECTED_MERGED and manifest.get('mode')=='full' and
                manifest.get('complete') is True and manifest.get('publicReleaseEligible') is False and
                manifest.get('scene')==scene and manifest.get('layout')=='landscape',
                'production requires the requested complete landscape director proof')
        preflight = preflight_directed_intro(staged, args.input)
        require(preflight.get('status')=='passed' and preflight.get('publicReleaseEligible') is False and
                preflight.get('scene')==scene and preflight.get('source')==manifest['source'] and
                preflight.get('encodedFrames')==manifest['encodedFrameCount'] and
                preflight.get('introFrames')==72,
                'independent joined media preflight mismatch')
        # Do not modify the preserved proof or its original body manifest.
        # Publisher rechecks all proof and this sole eligibility change against
        # the immutable official workflow artifact metadata.
        manifest['publicReleaseEligible']=True
        save(manifest_path,manifest)
        receipt=dict(schema='arachne-directed-production-v1',status='passed',
                     scene=scene,layout='landscape',sourceCommit=commit,runId=run_id,
                     source=manifest['source'],manifestSHA256=sha(manifest_path),preflight=preflight)
        save(staged/'production-proof.json',receipt)
        sums(staged)
        check_sums(staged)
        staged.rename(out)
    print(f'{scene}: official director production candidate {run_id} ({commit}), not published')


def main():
    cli=argparse.ArgumentParser();sub=cli.add_subparsers(dest='cmd',required=True)
    p=sub.add_parser('plan');p.add_argument('--root',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--scene',required=True,help='safe catalog scene ID or all');p.add_argument('--mode',choices=['smoke','full'],required=True);p.add_argument('--layout',choices=['landscape','portrait'],required=True);p.add_argument('--shard-size',type=int,default=250)
    for name in ['shard','combine']:
        p=sub.add_parser(name);p.add_argument('--input',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--width',type=int,required=True);p.add_argument('--height',type=int,required=True)
        if name=='shard':
            p.add_argument('--render',type=Path,required=True);p.add_argument('--start',type=int,required=True);p.add_argument('--end',type=int,required=True);p.add_argument('--directed',action='store_true');p.add_argument('--v8-dir',type=Path)
        else:
            p.add_argument('--scene',required=True,help='safe catalog scene ID');p.add_argument('--mode',choices=['smoke','full'],required=True);p.add_argument('--layout',choices=['landscape','portrait'],required=True);p.add_argument('--plan',type=Path,required=True);p.add_argument('--shards',type=Path,required=True)
    p=sub.add_parser('attach-intro')
    for name in ('input','bundle','capture','v8-dir','out'):
        p.add_argument('--'+name,type=Path,required=True)
    p=sub.add_parser('promote-director')
    for name in ('input','bundle','out'):
        p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--scene',choices=['n19','n20','n21'],required=True)
    p.add_argument('--source-commit',required=True)
    p.add_argument('--run-id',type=int,required=True)
    a=cli.parse_args(); {'plan':plan,'shard':shard,'combine':combine,'attach-intro':attach_intro,
                         'promote-director':promote_directed}[a.cmd](a)


if __name__=='__main__':main()
