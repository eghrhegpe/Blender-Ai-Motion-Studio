#!/usr/bin/env python3
"""Plan exact native V8 frame ranges, verify shard outputs, and combine checked MP4s.
Never invokes the model builder or substitutes missing frames.  All ranges are
inclusive, one-based; the final N21 material annex is included only as a step.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from fractions import Fraction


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


def verify_manifest(input_dir, manifest, start, end, width, height):
    data, _, total, digests = source(input_dir)
    size = end-start+1
    require(1<=start<=end<=total, 'invalid requested range')
    require(manifest['renderer']=='arachne-native-v8' and manifest['status']=='passed', 'not a passed native V8 render')
    provenance=manifest['provenance']
    require(provenance['runtimeVersion']=='0.4.0' and provenance['v8Commit']=='853a9a6f6cd2e38b01aee0f79e3d8037efdcc359', 'runtime/V8 pin mismatch')
    require(manifest['source']==digests and manifest['totalParts']==len(data['steps']) and manifest['totalSteps']==total, 'manifest source/step mismatch')
    require(manifest['range']=={'start':start,'end':end}, 'manifest global range mismatch')
    require(manifest['width']==width and manifest['height']==height and manifest['fps']==24 and manifest['secondsPerPart']==1, 'manifest format mismatch')
    require(manifest['frameCount']==manifest['renderedSteps']==manifest['renderedDistinctStates']==size, 'manifest state count mismatch')
    require(manifest['encodedFrameCount']==size*24 and abs(manifest['durationSeconds']-size)<1e-8, 'manifest encoded count mismatch')
    annex = data.get('glassAnnex')
    if annex:
        glass = provenance['native']['glassProof']
        require(glass['meshCount']==len(annex['nodeIndices'])>0 and glass['materialCount']==1 and glass['before']==glass['restored'] and len(glass['before'])==1, 'native glass ownership/restoration mismatch')
        require(glass['displayOnlyOpaqueRestorationVerified'] is (start<=len(data['steps'])), 'missing verified archived opaque display state')
        require(manifest['glassObjects']==len(annex['nodeIndices']) and manifest['glassDerivedStep']==total,'N21 glass metadata mismatch')
        def close(a,b):return isinstance(a,(float,int)) and not isinstance(a,bool) and abs(a-b)<1e-8
        def match_glass(m, opaque):
            derived=annex['derivedMaterial'];pbr=annex['opaqueMaterialPbrLinear'] if opaque else derived['pbrMetallicRoughness']
            transmission=0 if opaque else derived['extensions']['KHR_materials_transmission']['transmissionFactor']
            return (close(m['transmission'],transmission) and close(m['roughness'],pbr['roughnessFactor']) and close(m['metalness'],pbr['metallicFactor']) and close(m['opacity'],pbr['baseColorFactor'][3]) and isinstance(m['color'],list) and len(m['color'])==3 and all(close(x,y) for x,y in zip(m['color'],pbr['baseColorFactor'][:3])) and m['transparent'] is False and (opaque or close(m['ior'],derived['extensions']['KHR_materials_ior']['ior'])))
        require(match_glass(glass['before'][0],False),'final glass PBR proof differs from source')
    frames = manifest['frames']
    require([f['step'] for f in frames]==list(range(start,end+1)), 'frame range missing, duplicated or reordered')
    require(len({f['sha256'] for f in frames})==size and all(re.fullmatch('[0-9a-f]{64}',f['sha256']) for f in frames), 'duplicate/invalid image digest')
    for f in frames:
        n=f['step']
        require(f['visible']==min(n,len(data['steps'])), f'visible count at {n}')
        require(f.get('hasHistoricalKeys') is False, f'unsupported historical GUI key claim at {n}')
        require(f['node']==(data['steps'][n-1]['node'] if n<=len(data['steps']) else None), f'active node at {n}')
        require(bool(f.get('glassApplied',False))==(n>len(data['steps'])), f'glass step at {n}')
        require(f['file']==f'frames/{n:06d}.png', f'frame filename at {n}')
        if annex:
            material=f['glassMaterial'];require(isinstance(material,list) and len(material)==1 and match_glass(material[0],n<=len(data['steps'])),f'glass PBR differs at {n}')
    return frames


def sums(directory):
    (directory/'SHA256SUMS').write_text(''.join(f'{sha(p)}  {p.name}\n' for p in sorted(directory.iterdir()) if p.is_file() and p.name != 'SHA256SUMS'), encoding='utf-8')


def check_sums(directory):
    listed = {}
    for line in (directory/'SHA256SUMS').read_text().splitlines():
        h, sep, name = line.partition('  ')
        require(sep and re.fullmatch(r'[0-9a-f]{64}', h) and Path(name).name==name and name not in ('.','..') and name not in listed, 'invalid checksum manifest')
        listed[name] = h
    require(set(listed)=={p.name for p in directory.iterdir() if p.is_file() and p.name!='SHA256SUMS'}, 'unexpected/missing shard asset')
    require(all(sha(directory/name)==h for name,h in listed.items()), 'asset SHA-256 mismatch')


def shard(args):
    manifest=load(args.render/'frame-manifest.json')
    frames=verify_manifest(args.input,manifest,args.start,args.end,args.width,args.height)
    for f in frames:
        p=args.render/f['file'];require(p.is_file() and sha(p)==f['sha256'], f'capture bytes mismatch: {f["step"]}')
    video=args.render/'lesson.mp4'
    require(manifest['video']['file']=='lesson.mp4' and manifest['video']['sha256']==sha(video) and manifest['video']['bytes']==video.stat().st_size, 'shard video digest mismatch')
    probe=video_probe(video,len(frames)*24,args.width,args.height)
    pixels=compare_captures(video,args.render,args.start,len(frames),args.width,args.height)
    args.out.mkdir(parents=True, exist_ok=False)
    shutil.copyfile(video,args.out/'lesson.mp4');shutil.copyfile(args.render/'frame-manifest.json',args.out/'frame-manifest.json')
    samples=[]
    for i in sorted({0,len(frames)//2,len(frames)-1}):
        f=frames[i];name=f'sample-{f["step"]:06d}.png'
        shutil.copyfile(args.render/f['file'],args.out/name);samples.append({'step':f['step'],'file':name,'sha256':f['sha256']})
    save(args.out/'shard-proof.json',{'range':manifest['range'],'source':manifest['source'],'verifiedAllPNG':True,'samples':samples,'videoProbe':probe,'decodedCaptureParity':pixels})
    sums(args.out)
    print(f'verified shard {args.start}-{args.end}: {len(frames)} native captures')


def combine(args):
    scene_id(args.scene)
    data, proof, total, digests=source(args.input)
    require(proof['scene']==args.scene,'source scene differs from selected scene')
    target=total if args.mode=='full' else min(5,total)
    desc=load(args.plan)
    require(desc['mode']==args.mode and desc['layout']==args.layout, 'plan differs from requested mode/layout')
    ranges=sorted((r for r in desc['ranges'] if r['scene']==args.scene),key=lambda r:r['start'])
    require(bool(ranges) and ranges[0]['start']==1 and ranges[-1]['end']==target, 'plan coverage mismatch')
    next_step=1;all_frames=[];shard_reports=[];clips=[];sample_map={};decoded=[]
    for r in ranges:
        start,end=r['start'],r['end']
        require(start==next_step and r['total']==total and end>=start, 'plan ranges contain gap or overlap')
        folder=args.shards/f'v8-shard-{r["id"]}-{args.layout}'
        check_sums(folder)
        manifest=load(folder/'frame-manifest.json');verify_manifest(args.input,manifest,start,end,args.width,args.height)
        receipt=load(folder/'shard-proof.json')
        require(receipt['verifiedAllPNG'] and receipt['source']==digests and receipt['range']==manifest['range'], 'shard proof mismatch')
        parity=receipt['decodedCaptureParity'];require(parity['samplesPerState']==2 and parity['maxMeanAbsoluteRGB8Error']<=parity['thresholdRGB8']==6,'missing/failed decoded parity proof')
        require(bool(receipt['samples']), 'missing evidence samples')
        frame_by_step={f['step']:f for f in manifest['frames']}
        for item in receipt['samples']:
            require(item['file']==f'sample-{item["step"]:06d}.png' and sha(folder/item['file'])==item['sha256']==frame_by_step[item['step']]['sha256'], 'shard sample mismatch')
            sample_map[item['step']]=(folder/item['file'],item)
        v=folder/'lesson.mp4';require(sha(v)==manifest['video']['sha256'] and v.stat().st_size==manifest['video']['bytes'],'shard video changed')
        video_probe(v,(end-start+1)*24,args.width,args.height);clips.append(v.resolve())
        thumb,w,h=thumbnails(v,args.width,args.height);require(len(thumb)==(end-start+1)*2*w*h*3,'shard decoded sample count');decoded.append(thumb)
        all_frames.extend(manifest['frames']);shard_reports.append({'range':manifest['range'],'manifestSHA256':sha(folder/'frame-manifest.json'),'videoSHA256':sha(v)})
        next_step=end+1
    require([f['step'] for f in all_frames]==list(range(1,target+1)) and len({f['sha256'] for f in all_frames})==target, 'combined step gap / duplicate image SHA')
    args.out.mkdir(parents=True,exist_ok=False); video=args.out/f'{args.scene}-{args.mode}-{args.layout}.mp4'
    with tempfile.TemporaryDirectory() as t:
        ct=Path(t)/'concat.txt';require(all("'" not in p.as_posix() and '\n' not in p.as_posix() for p in clips), 'unsupported concat path')
        ct.write_text(''.join(f"file '{p.as_posix()}'\n" for p in clips),encoding='utf-8')
        subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-n','-f','concat','-safe','0','-i',str(ct),'-c','copy','-movflags','+faststart',str(video)],check=True)
    probe=video_probe(video,target*24,args.width,args.height)
    merged,w,h=thumbnails(video,args.width,args.height)
    require(merged==b''.join(decoded),'merged video thumbnail sequence differs from shard order')
    sample_records=[]
    for i in sorted(sample_map):
        p,record=sample_map[i];shutil.copyfile(p,args.out/record['file']);sample_records.append(record)
    save(args.out/'frame-manifest.json',{'schema':'arachne-native-v8-merged-v1','scene':args.scene,'mode':args.mode,'layout':args.layout,'complete':args.mode=='full','source':digests,'totalSteps':total,'renderedSteps':target,'fps':24,'width':args.width,'height':args.height,'encodedFrameCount':target*24,'frames':all_frames,'shards':shard_reports,'samples':sample_records,'allPNGsBundled':False,'mergedDecodedSampleParity':True,'sampledFramesPerState':2,'video':{'file':video.name,'bytes':video.stat().st_size,'sha256':sha(video)},'videoProbe':probe})
    shutil.copyfile(args.input/'proof.json',args.out/'source-proof.json');shutil.copyfile(args.input/'steps.json',args.out/'steps.json');sums(args.out);check_sums(args.out)
    print(f'{args.scene}: verified merged {target} native states, {target*24} video frames')


def main():
    cli=argparse.ArgumentParser();sub=cli.add_subparsers(dest='cmd',required=True)
    p=sub.add_parser('plan');p.add_argument('--root',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--scene',required=True,help='safe catalog scene ID or all');p.add_argument('--mode',choices=['smoke','full'],required=True);p.add_argument('--layout',choices=['landscape','portrait'],required=True);p.add_argument('--shard-size',type=int,default=250)
    for name in ['shard','combine']:
        p=sub.add_parser(name);p.add_argument('--input',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--width',type=int,required=True);p.add_argument('--height',type=int,required=True)
        if name=='shard':
            p.add_argument('--render',type=Path,required=True);p.add_argument('--start',type=int,required=True);p.add_argument('--end',type=int,required=True)
        else:
            p.add_argument('--scene',required=True,help='safe catalog scene ID');p.add_argument('--mode',choices=['smoke','full'],required=True);p.add_argument('--layout',choices=['landscape','portrait'],required=True);p.add_argument('--plan',type=Path,required=True);p.add_argument('--shards',type=Path,required=True)
    a=cli.parse_args(); {'plan':plan,'shard':shard,'combine':combine}[a.cmd](a)


if __name__=='__main__':main()
