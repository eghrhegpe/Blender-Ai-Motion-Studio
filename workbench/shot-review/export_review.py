"""N19 B: export source-speed clips and review images, without changing production.

Run from any directory with Python, Pillow, numpy, ffmpeg and ffprobe installed.
Only build/shot-review-n19 is written. All frame numbers in the JSON are V.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[2]
PRIMARY = ROOT / 'build/n19-rescue-20261227b/render'
HOLDS = ROOT / 'build/arachne-proof-20261227-n19-255-544'
PROBES = ROOT / 'build/arachne-checks-20261227-n19'
PROOF = ROOT / 'build/n19-rescue-20261227b/verify-clean/preview-proof.json'
OUT = ROOT / 'build/shot-review-n19'
CLIPS = {
    'cut-420-422': (1342, 1368),
    'thin-cover-485': (1832, 1844),
    'context-419-422': (1330, 1368),
    'context-484-486': (1830, 1846),
}
FONT = 'C:/Windows/Fonts/msyh.ttc'


def selected_windows():
    return sorted({v for start, end in CLIPS.values() for v in range(start, end)})


def encoded_indices():
    return [2*v+j for v in selected_windows() for j in (0,1)]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def run(command):
    return subprocess.run([str(x) for x in command], check=True, capture_output=True, text=True)


def font(size):
    return ImageFont.truetype(FONT, size)


def probe(path):
    data = json.loads(run(['ffprobe', '-v', 'error', '-count_frames', '-select_streams', 'v:0',
                          '-show_entries', 'stream=width,height,codec_name,pix_fmt,r_frame_rate,avg_frame_rate,nb_read_frames,duration:format=duration',
                          '-of', 'json', path]).stdout)
    return data


def decoded_frames(path, start=None, end=None, selected=False):
    """Yield RGB frames from a pipe; never retain the full video as bytes/arrays."""
    info = probe(path)['streams'][0]
    w, h = info['width'], info['height']
    command = ['ffmpeg','-v','error','-i',str(path),'-map','0:v:0']
    if selected:
        # Only the two requested review windows. Output order is increasing V.
        command += ['-vf',"select='between(n\\,2660\\,2735)+between(n\\,3660\\,3691)',setpts=N/FRAME_RATE/TB",'-fps_mode','passthrough']
    elif start is not None:
        command += ['-vf',f'trim=start_frame={start}:end_frame={end}','-fps_mode','passthrough']
    command += ['-f','rawvideo','-pix_fmt','rgb24','pipe:1']
    frame_bytes = w*h*3
    with tempfile.TemporaryFile() as err:
        proc = subprocess.Popen(command,stdout=subprocess.PIPE,stderr=err)
        try:
            while True:
                buf = proc.stdout.read(frame_bytes)
                if not buf:
                    break
                if len(buf) != frame_bytes:
                    raise RuntimeError('Partial decoded RGB frame')
                yield np.frombuffer(buf,dtype=np.uint8).reshape(h,w,3)
            if proc.wait() != 0:
                err.seek(0)
                raise RuntimeError(err.read().decode('utf-8',errors='replace'))
        finally:
            proc.stdout.close()
            if proc.poll() is None:
                proc.terminate()
                proc.wait()


def export_clip(source, name, bounds, source_frames):
    start, end = (2*v for v in bounds)
    target = OUT / 'clips' / (name + '.mp4')
    target.parent.mkdir(parents=True, exist_ok=True)
    # Select existing decoded frames. No interpolation, speed change or retiming.
    run(['ffmpeg', '-y', '-v', 'error', '-i', source, '-map', '0:v:0', '-an',
         '-vf', f'trim=start_frame={start}:end_frame={end},setpts=PTS-STARTPTS',
         '-r', '24', '-frames:v', str(end-start), '-c:v', 'libx264', '-preset', 'slow', '-crf', '15',
         '-pix_fmt', 'yuv420p', '-movflags', '+faststart', target])
    info = probe(target)
    assert info['streams'][0]['r_frame_rate'] == '24/1'
    assert info['streams'][0]['avg_frame_rate'] == '24/1'
    assert int(info['streams'][0]['nb_read_frames']) == end-start
    assert abs(float(info['format']['duration']) - (end-start)/24) < .001
    max_error = 0
    total_error = 0
    count = 0
    for i, decoded in enumerate(decoded_frames(target)):
        assert start+i in source_frames
        errors = np.abs(decoded.astype(np.int16)-source_frames[start+i].astype(np.int16))
        max_error = max(max_error,int(errors.max()))
        total_error += int(errors.sum())
        count += errors.size
    assert i+1 == end-start
    return {'file': target.relative_to(OUT).as_posix(), 'source': source.relative_to(ROOT).as_posix(),
            'source_index_convention': 'V = outputFrame (0-based)',
            'V_start_inclusive': bounds[0], 'V_end_exclusive': bounds[1], 'frame_count': end-start,
            'fps': 24, 'seconds': (end-start)/24, 'sha256': sha(target), 'probe': info,
            'decode_vs_source_max_abs_rgb8': max_error, 'decode_vs_source_rgb8_mae': total_error/count}


def contact_sheet(name, frames, origin, crop, rows=4):
    tile_w = 320 if crop else 640
    columns = (len(frames)+rows-1)//rows
    tiles = []
    for i, f in enumerate(frames):
        im = Image.open(PRIMARY / f['file']).convert('RGB')
        im = im.crop(crop) if crop else im
        scale = im.width/tile_w
        im = im.resize((tile_w,round(im.height/scale)), Image.Resampling.NEAREST if crop else Image.Resampling.LANCZOS)
        tiles.append(im)
    tile_h = max(im.height for im in tiles)+37
    sheet = Image.new('RGB',(columns*tile_w,rows*tile_h),'#101820')
    draw = ImageDraw.Draw(sheet)
    for i, (im,f) in enumerate(zip(tiles,frames)):
        x, y = (i//rows)*tile_w, (i%rows)*tile_h
        sheet.paste(im, (x, y+37))
        # Origin is expressed in the original frame's pixel coordinates.
        if origin is not None:
            scale = im.width/(crop[2]-crop[0] if crop else 1280)
            ox = (origin['cx'] - (crop[0] if crop else 0))*scale
            oy = (origin['cy'] - (crop[1] if crop else 0))*scale
            if crop:
                # Offset annotation avoids covering the original marker.
                draw.line((x+ox-8,y+37+oy-8,x+ox+18,y+37+oy+18), fill='#ff3c6f', width=3)
                draw.line((x+ox-8,y+37+oy+8,x+ox+18,y+37+oy+18), fill='#ff3c6f', width=3)
            else:
                draw.ellipse((x+ox-12,y+37+oy-12,x+ox+12,y+37+oy+12), outline='#ff3c6f', width=3)
        if crop:
            label = f'V{f["outputFrame"]:04d} / 步骤{f["step"]} / PNG{f["outputFrame"]+1:06d}'
        else:
            label = f'V{f["outputFrame"]:04d}  步骤{f["step"]}  原合成 PNG{f["outputFrame"]+1:06d}.png'
        draw.text((x+7,y+7), label, font=font(17 if crop else 18), fill='white')
    path = OUT / 'images' / (name + '.png')
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path)
    return {'file': path.relative_to(OUT).as_posix(), 'V_frames': [f['outputFrame'] for f in frames],
            'crop_xyxy_in_1280x720': crop, 'target_origin': origin,
            'note': '局部图为最近邻像素放大；画面外粉色虚线指向清单中心，不覆盖原图。全景图圈为叠加审阅标注。V 从 0 起；PNG 从 1 起。'}


def origin(frame):
    if frame['screenAnchor'] is None:
        return None
    return {'cx': frame['screenAnchor'][0]*1280, 'cy': frame['screenAnchor'][1]*720}


def target_diagnostics(frame):
    hud = frame['hud']
    anchor = globals()['origin'](frame)
    boxes = [{'kind': p.get('kind'), 'mode': p.get('mode'), 'rect': p['rect']} for p in hud['popups']]
    if anchor:
        crop = [anchor['cx']-24, anchor['cy']-24, anchor['cx']+24, anchor['cy']+24]
        overlaps = []
        for box in boxes:
            x0,y0,x1,y1 = box['rect']
            ix = min(crop[2],x1)-max(crop[0],x0)
            iy = min(crop[3],y1)-max(crop[1],y0)
            if ix > 0 and iy > 0:
                overlaps.append({'kind': box['kind'], 'intersection_area_px2': float(ix*iy)})
        distances = [(max(x0-anchor['cx'], anchor['cx']-x1, 0)**2 + max(y0-anchor['cy'], anchor['cy']-y1, 0)**2)**.5
                     for x0,y0,x1,y1 in (box['rect'] for box in boxes)]
        anchor = dict(anchor, x0=crop[0],y0=crop[1],x1=crop[2],y1=crop[3])
    else:
        crop = None
        overlaps = []
        distances = []
    return {'V':frame['outputFrame'],'step':frame['step'],'target':frame['name'], 'origin':anchor,
            'popup_rects':boxes, 'target_48px_crop':crop, 'popup_overlap_in_crop':overlaps,
            'popup_rect_distance_to_anchor_px':distances}


def artifact_identity(directory):
    manifest = read_json(directory/'frame-manifest.json')
    return {'artifact_id': directory.relative_to(ROOT).as_posix(),
            'video_sha256': sha(directory/'lesson.mp4') if (directory/'lesson.mp4').is_file() else None,
            'manifest_sha256': sha(directory/'frame-manifest.json'),
            'project_id': manifest.get('provenance', {}).get('projectOpen', {}).get('project'),
            'runtime_source_commit': manifest.get('provenance', {}).get('runtimeSourceCommit'),
            'v8_commit': manifest.get('provenance', {}).get('v8Commit'),
            'source_glb_sha256': manifest.get('source', {}).get('glbSha256'),
            'source_steps_sha256': manifest.get('source', {}).get('stepsSha256'),
            'source_archive_sha256': manifest.get('source', {}).get('archiveSha256')}


def native_artifact_audit(frames):
    """Compare recorded identities only. Image coordinates are not camera evidence."""
    result = []
    probe_manifest = read_json(PROBES/'frame-manifest.json')
    probe_by_v = {p['outputFrame']:p for p in probe_manifest['frames']}
    for step in (422,485):
        for f in (f for f in frames if f['step']==step):
            if f['outputFrame'] not in probe_by_v:
                result.append({'V':f['outputFrame'],'step':step,'probe_artifact_id':PROBES.relative_to(ROOT).as_posix(),
                               'primary_artifact_id':PRIMARY.relative_to(ROOT).as_posix(),'probe_png_available':False,
                               'note':'旧探针仅保留11个代表状态；此处不寻找替代图片。'})
                continue
            probe = probe_by_v[f['outputFrame']]
            assert probe['step']==step
            path = PROBES/probe['probeNativeFile']
            digest = sha(path)
            a = np.asarray(Image.open(path).convert('RGBA'))
            anchor = origin(f)
            px, py = int(anchor['cx']), int(anchor['cy'])
            crop = a[py-24:py+25,px-24:px+25,:]
            result.append({'V':f['outputFrame'], 'step':step,'probe_png_available':True,
                'primary_artifact_id':PRIMARY.relative_to(ROOT).as_posix(),
                'probe_artifact_id':PROBES.relative_to(ROOT).as_posix(),
                'probe_artifact':path.relative_to(ROOT).as_posix(), 'probe_png_sha256':digest,
                'probe_manifest_native_sha256':probe['nativeCaptureSha256'],
                'primary_manifest_native_sha256':f['nativeCaptureSha256'],
                'probe_png_matches_probe_native_sha':digest==probe['nativeCaptureSha256'],
                'native_hashes_identical_across_artifacts':probe['nativeCaptureSha256']==f['nativeCaptureSha256'],
                'recorded_cameras_identical':probe['actualCamera']==f['actualCamera'],
                'identity_relation':'same_native_bytes' if probe['nativeCaptureSha256']==f['nativeCaptureSha256'] else 'different_native_bytes_and_metadata',
                'diagnostic_anchor_xy':[px,py], 'probe_pixel_RGBA_at_primary_anchor':a[py,px].tolist(),
                'probe_crop_alpha_min':int(crop[:,:,3].min()),
                'use_for_primary_target_occlusion':probe['nativeCaptureSha256']==f['nativeCaptureSha256'],
                'note':'仅记录各批自身清单与字节身份。目标中心 RGBA 是旧探针的跨批次诊断，不作为主版目标 alpha 证据。'})
    return result


def make_comparison(step):
    # The two crops are labelled as distinct recorded artifact identities.
    v = 1362 if step==422 else 1838
    main = Image.open(PRIMARY/'frames'/f'{v+1:06d}.png').convert('RGB')
    native = Image.open(PROBES/'frames'/f'probe-native-{v+1:06d}.png').convert('RGBA')
    box = (700,430,880,580) if step==422 else (500,440,710,590)
    w,h = (box[2]-box[0])*4,(box[3]-box[1])*4
    sheet = Image.new('RGB',(max(2*w+40,1280),h+150),'#101820')
    d = ImageDraw.Draw(sheet)
    sheet.paste(main.crop(box).resize((w,h),Image.Resampling.NEAREST),(0,70))
    bg = Image.new('RGBA',native.size,'#383838')
    bg.alpha_composite(native)
    sheet.paste(bg.convert('RGB').crop(box).resize((w,h),Image.Resampling.NEAREST),(w+40,70))
    d.text((12,9),f'步骤{step} / V{v} / PNG{v+1:06d}｜左：主版原合成（粉色为清单中心标注）',font=font(22),fill='white')
    d.text((w+52,9),'右：旧探针原生 PNG｜另一批次，不作主版遮挡证据',font=font(22),fill='#ffb8a8')
    a = origin(read_json(PRIMARY/'frame-manifest.json')['frames'][v])
    cx,cy = (a['cx']-box[0])*4,(a['cy']-box[1])*4
    d.line((cx-8,cy-8+70,cx+18,cy+18+70),fill='#ff3c6f',width=3)
    d.line((cx-8,cy+8+70,cx+18,cy+18+70),fill='#ff3c6f',width=3)
    d.text((12,h+77),'两侧均为 4 倍最近邻放大。两批原生哈希、清单机位不同，各自匹配自己的清单。',font=font(18),fill='white')
    d.text((12,h+107),'不依据画面位置推断机位，也不把旧探针像素记为主版原生 alpha。',font=font(18),fill='white')
    path = OUT/'images'/f'{step}-native-artifact-comparison.png'
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(path)
    return path.relative_to(OUT).as_posix()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--images-only', action='store_true')
    args = ap.parse_args()
    manifest = read_json(PRIMARY/'frame-manifest.json')
    assert manifest['captureFps']==12 and manifest['fps']==24 and manifest['encodedFrameCount']==2*manifest['frameCount']
    frames = manifest['frames']
    assert len(frames) == 2348
    assert all(f['outputFrame'] == i and f['file'] == f'frames/{i+1:06d}.png' for i,f in enumerate(frames))
    holds = read_json(HOLDS/'frame-manifest.json')
    hold_by_v = {f['outputFrame']:f for f in holds['frames']}
    proof = read_json(PROOF)
    summary = {'schema':'n19-shot-review-v1', 'scope':'B: existing artifacts only; no production edits or candidate capture',
               'primary':PRIMARY.relative_to(ROOT).as_posix(), 'index_convention':'V = outputFrame (0-based). PNG file number = V+1. Video time = V/12. Encoded frames 2V and 2V+1.',
               'source_sha256':sha(PRIMARY/'lesson.mp4'), 'manifest_sha256':sha(PRIMARY/'frame-manifest.json'),
               'primary_proof_sha256':sha(PROOF), 'independent_proof_status':proof['status'],
               'independent_proof_nativeCaptures':proof['nativeCaptures'],
               'retained_native_wide_files':sorted(p.name for p in (PRIMARY/'native-wide').iterdir()),
               'native_wide_scope':'Only existing files; 36 total, not all 2348 native states. No probe PNG inside main render.',
               'images':[], 'clips':[], 'anchor_checks':[], 'cuts':[]}
    # PNG integrity is checked for every exported and compared state; all 2348 checked for identity too.
    png_hashes = []
    for f in frames:
        p=PRIMARY/f['file']
        actual=sha(p)
        assert actual == f['sha256'], (p,actual)
        if f['step'] in (422,485):
            im=Image.open(p)
            assert im.size==(1280,720) and im.mode=='RGBA'
        png_hashes.append({'V':f['outputFrame'],'step':f['step'],'sha256':actual})
    save_json(OUT/'png-integrity.json',png_hashes)
    summary['png_hashes_verified']=len(png_hashes)
    # Compare delivered identities. A matching PNG hash does not establish image identity.
    summary['proof_video_sha_matches']=sha(PROOF.parent/'lesson.mp4')==sha(PRIMARY/'lesson.mp4')
    summary['primary_artifact']=artifact_identity(PRIMARY)
    summary['comparison_artifacts']=[artifact_identity(HOLDS),artifact_identity(PROBES)]
    summary['proof_video_identity']={'primary_verification_copy_matches':summary['proof_video_sha_matches'],
                                    'hold_preview_is_primary':sha(HOLDS/'lesson.mp4')==sha(PRIMARY/'lesson.mp4'),
                                    'probe_video_retained':(PROBES/'lesson.mp4').is_file()}
    summary['hold_identity']={'artifact_id':HOLDS.relative_to(ROOT).as_posix(),
        'frames_directory_exists':(HOLDS/'frames').exists(), 'retained_png_directory_counts':{d.name:len(list(d.glob('*.png'))) for d in HOLDS.iterdir() if d.is_dir()},
        'capture_sampling':holds.get('captureSampling'), 'native_capture_kind_counts':{k:sum(f.get('captureKind')==k for f in holds['frames']) for k in sorted({f.get('captureKind','missing') for f in holds['frames']})}}
    for f in frames:
        if f['step'] not in (422,485):
            continue
        d=target_diagnostics(f)
        h=hold_by_v[f['outputFrame']]
        d['primary_native_sha256']=f['nativeCaptureSha256']
        d['primary_actual_camera']=f['actualCamera']
        d['comparison_hold_identity']={'artifact_id':HOLDS.relative_to(ROOT).as_posix(),
            'screenAnchor':h['screenAnchor'],'captureKind':h.get('captureKind'),'captureRef':h.get('captureRef'),
            'native_sha256':h['nativeCaptureSha256'],'composite_sha256':h['sha256'],'actualCamera':h['actualCamera'],
            'native_hashes_identical_to_primary':h['nativeCaptureSha256']==f['nativeCaptureSha256'],
            'composite_hashes_identical_to_primary':h['sha256']==f['sha256'],
            'cameras_identical_to_primary':h['actualCamera']==f['actualCamera'],
            'used_for_primary_review':False,
            'hold_png_retained':(HOLDS/h['file']).exists()}
        summary['anchor_checks'].append(d)
    hold_windows=[]
    for start,end in CLIPS.values():
        differences=[v for v in range(start,end) if any(holds['frames'][v][k]!=frames[v][k] for k in ('sha256','nativeCaptureSha256','actualCamera'))]
        hold_windows.append({'V_start_inclusive':start,'V_end_exclusive':end,'states_checked':end-start,
                             'differing_V':differences,'all_frames_retained':False,
                             'note':'旧保持帧目录无完整 frames/，仅核对该批清单；不混入主版导出。'})
    summary['hold_identity']['review_windows']=hold_windows
    # A same PNG hash is not proof that two artifacts contain identical RGB images.
    shared_hash_v=[v for v in selected_windows() if holds['frames'][v]['sha256']==frames[v]['sha256']]
    shared_pixel_v=[]
    for v in shared_hash_v:
        a=np.asarray(Image.open(PRIMARY/f'frames/{v+1:06d}.png').convert('RGBA'))
        b=np.asarray(Image.open(HOLDS/f'samples/{v+1:06d}.png').convert('RGBA'))
        if np.array_equal(a,b):
            shared_pixel_v.append(v)
    summary['hold_identity']['shared_hash_states_in_windows']=shared_hash_v
    summary['hold_identity']['shared_pixel_states_in_windows']=shared_pixel_v
    summary['hold_identity']['shared_hash_pixels_not_verified_count']=len(shared_hash_v)-len(shared_pixel_v)
    for f in frames:
        if f['step']==422:
            assert f['screenAnchor']==[.619140625,.7020833333333333]
            assert f['nativeCaptureSha256']=='fa854a8ada4d936ecc3079fa42167347da6f247cbe80fd128e77585a41f3e60b'
        if f['step']==485:
            assert f['screenAnchor']==[.469140625,.7229166666666667]
            assert f['nativeCaptureSha256']=='00deb5e7e00aacf654adba978f0d8c760763e64f3e2a6c5bfd85b1a6b9af9683'
    summary['anchor_checks_summary']={'422_anchors_constant':True,'485_anchors_constant':True,'422_target_anchor_native_sha_constant':True,
                                      '485_target_anchor_native_sha_constant':True,
                                      'note':'仅说明主版清单在各自步骤内一致。不同批次不因同一步骤号而成为同一产物。'}
    conflicts=native_artifact_audit(frames)
    save_json(OUT/'native-artifact-identity.json',conflicts)
    summary['native_artifact_identity']={'states_checked':len(conflicts),'probe_pngs_available':sum(c['probe_png_available'] for c in conflicts),
        'all_available_probe_pngs_match_own_manifest':all(c['probe_png_matches_probe_native_sha'] for c in conflicts if c['probe_png_available']),
        'native_hashes_identical_to_primary_count':sum(c.get('native_hashes_identical_across_artifacts',False) for c in conflicts),
        'recorded_cameras_identical_count':sum(c.get('recorded_cameras_identical',False) for c in conflicts),
        'comparison_images':[make_comparison(s) for s in (422,485)],
        'note':'旧探针独立匹配自身清单。原生哈希和相机元数据均不同于主版，不能交叉证明主版遮挡。'}
    for step in (422,485):
        fs=[f for f in frames if f['step']==step]
        a=origin(fs[0]); crop=(730,445,865,565) if step==422 else (535,450,675,580)
        o=dict(a,x0=crop[0],y0=crop[1],x1=crop[2],y1=crop[3])
        summary['images'].append(contact_sheet(f'{step}-zoom-all12',fs,o,crop,rows=6))
        summary['images'].append(contact_sheet(f'{step}-overview-2x6',fs,None,None,rows=2))
    for step,vs,rows in [
        ('cut-420-422-all26',list(range(1342,1368)),6),
        ('thin-485-all12',list(range(1832,1844)),4),
        ('context-419-422',list(range(1330,1368)),6),
        ('context-484-486',list(range(1830,1846)),4),
    ]:
        fs=[frames[v] for v in vs]
        summary['images'].append(contact_sheet(step,fs,None,None,rows=rows))
    a=origin(frames[1344]); summary['images'].append(contact_sheet('cut-boundary-zoom',[frames[v] for v in range(1342,1348)],
        dict(a,x0=700,y0=330,x1=1000,y1=530),(700,330,1000,530),rows=2))
    summary['images'].append(make_comparison(422));summary['images'].append(make_comparison(485))
    summary['cuts']=[{'step':421,'V':1344,'PNG':1345,'expected_hard_cut':True,'from_step':420,'to_step':421,
        'camera_before':frames[1343]['actualCamera'],'camera_after':frames[1344]['actualCamera'],
        'reason':'421 switches from wide overview to side bookcase; 422 is the next part of the same book, not a new camera cut.'}]
    indices = encoded_indices()
    selected = dict(zip(indices, decoded_frames(PRIMARY/'lesson.mp4',selected=True), strict=True))
    errors=[]
    for n, rgb in selected.items():
        v=n//2
        composite=np.asarray(Image.open(PRIMARY/frames[v]['file']).convert('RGB'))
        delta=np.abs(rgb.astype(np.int16)-composite.astype(np.int16))
        errors.append({'V':v,'encoded_frame':n,'step':frames[v]['step'],'mae_rgb8':float(delta.mean()),'max_rgb8':int(delta.max())})
        if delta.mean()>5:
            raise ValueError(f'Encoded frame {n} mismatches capture {v}: MAE {delta.mean()}')
    save_json(OUT/'source-video-png-differences.json',errors)
    summary['source_video']=probe(PRIMARY/'lesson.mp4')
    summary['source_video_png_difference_summary']={'checked_states':len(selected_windows()),'checked_encoded_frames':len(errors),'max_mae_rgb8':max(e['mae_rgb8'] for e in errors),'max_abs_rgb8':max(e['max_rgb8'] for e in errors),'lossy_h264':True}
    if not args.images_only:
        for name,bounds in CLIPS.items():
            summary['clips'].append(export_clip(PRIMARY/'lesson.mp4',name,bounds,selected))
    summary['review_limits']=['No fresh native capture or raw-pixel first-hit ray test. Existing probe and hold artifacts have different recorded identities and are not primary evidence.',
                              'Visual review covers exported short clips and enlarged selected states; not every part or every chapter.',
                              'HUD rectangles are manifest bounds, not a semantic mask of every drawn pixel.',
                              '422 changes target part; 486 changes target part to right cover. These are expected target switches, not jumps within one anchored part.',
                              'No candidate camera changes were attempted.']
    save_json(OUT/'review-evidence.json',summary)
    print(json.dumps({'out':str(OUT),'images':len(summary['images']),'clips':len(summary['clips']), 'png_hashes':len(png_hashes),
                      'video_png_max_mae':summary['source_video_png_difference_summary']['max_mae_rgb8'],
                      'probe_pngs_match_own_manifest':summary['native_artifact_identity']['all_available_probe_pngs_match_own_manifest']},ensure_ascii=False))


if __name__=='__main__':
    main()
