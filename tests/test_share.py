# test-suite: opt-in share order=2
"""Isolated build with --share: GIF/WebP strips, 1080x1920 vertical and 1080x1080 square clips, manifest and pack."""
from pathlib import Path
import json, shutil, subprocess, sys, tempfile, zipfile

from PIL import Image

root = Path(__file__).resolve().parents[1]
FPS = 30


def streams(path):
    out = subprocess.check_output(['ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', str(path)])
    return json.loads(out)['streams']


def check_animated_webp(path, frame_limit):
    """Decode an animated WebP with Pillow (ffmpeg < 5 cannot read animated WebP).

    ffmpeg's libwebp_anim encoder may merge identical consecutive frames, so the decoded count
    is bounded by the GIF frame count rather than equal to it; every frame must still decode.
    """
    with Image.open(path) as im:
        assert im.format == 'WEBP' and im.size == (480, 537), (im.format, im.size)
        assert getattr(im, 'is_animated', False), path
        decoded = 0
        try:
            while True:
                im.load()
                decoded += 1
                assert decoded <= frame_limit + 1, (path, decoded, frame_limit)
                im.seek(im.tell() + 1)
        except EOFError:
            pass
    assert decoded >= 1, path
    return decoded


def run(work, action, *options, success=True):
    proc = subprocess.run([sys.executable, 'studio.py', action, 'block', *options], cwd=work,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if (proc.returncode == 0) != success:
        raise RuntimeError(proc.stdout.decode(errors='replace'))
    return proc.stdout


with tempfile.TemporaryDirectory() as folder:
    work = Path(folder)
    shutil.copytree(root / 'engine', work / 'engine', ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copy2(root / 'studio.py', work)
    source = work / 'courses/block/block.json'
    source.parent.mkdir(parents=True)
    lesson = dict(title='方块', chapters=[dict(title='形状', steps=[
        dict(cmd='ADD', title='添加方块'),
        dict(cmd='S Z 0.3', title='压薄方块'),
    ]), dict(title='细节', steps=[dict(cmd='S X 1.4', title='拉长方块')])])
    source.write_text(json.dumps(lesson), encoding='utf8')

    # preview / pack must refuse --share instead of silently ignoring it
    assert b'--share only applies to build' in run(work, 'preview', '--share', success=False)

    out = run(work, 'build', '--share')
    built = work / 'build/block/output/block'
    share = built / 'share'
    meta = json.loads((built / 'lesson.meta.json').read_text(encoding='utf8'))
    manifest = json.loads((share / 'manifest.json').read_text(encoding='utf8'))
    assert len(meta['steps']) == len(manifest['steps']) == 3, meta['steps']
    assert 'share' in out.decode('utf8', 'replace')
    total = len(meta['steps'])
    for entry, step in zip(manifest['steps'], meta['steps']):
        idx = step['index'] + 1
        duration = step['length'] / FPS
        assert entry['index'] == step['index'] and entry['title'] == step['title']
        # GIF: compact strip layout at 480 wide (stage 405 + strip 132), 12fps, looped
        gif, webp = share / entry['gif'], share / entry['webp']
        assert entry['gif'] == f'step-{idx:02d}.gif' and entry['webp'] == f'step-{idx:02d}.webp'
        assert gif.stat().st_size == entry['gif_bytes'] > 2000
        assert webp.stat().st_size == entry['webp_bytes'] > 1000
        assert webp.stat().st_size < gif.stat().st_size
        vs = streams(gif)[0]
        assert vs['codec_name'] == 'gif' and (vs['width'], vs['height']) == (480, 537), vs
        assert entry['frames'] == int(vs['nb_frames'])
        assert abs(entry['frames'] - duration * 12) <= 1.01, (entry, vs, duration)
        assert abs(float(vs['duration']) - duration) < 0.12
        assert entry['gif_bytes'] < 1_500_000, 'per-step forum GIF should stay small'
        with webp.open('rb') as fp:
            head = fp.read(16)
        assert head[:4] == b'RIFF' and head[8:12] == b'WEBP' and head[12:16] == b'VP8X', head
        subprocess.run(['ffmpeg', '-v', 'error', '-xerror', '-i', str(gif), '-f', 'null', '-'], check=True)
        check_animated_webp(webp, entry['frames'])
        # vertical: 1080x1920 h264 + aac, one clip per step with exactly the step frames
        vert = share / entry['vertical']
        assert entry['vertical'] == f'vertical/step-{idx:02d}.mp4' and vert.stat().st_size == entry['vertical_bytes'] > 5000
        vstreams = streams(vert)
        assert [s['codec_name'] for s in vstreams] == ['h264', 'aac'], vstreams
        v = vstreams[0]
        assert (v['width'], v['height'], v['avg_frame_rate'], v['pix_fmt']) == (1080, 1920, '30/1', 'yuv420p'), v
        assert entry['vertical_frames'] == int(v['nb_frames']) == step['length'], (entry, v, step)
        assert abs(float(v['duration']) - duration) < 0.02
        subprocess.run(['ffmpeg', '-v', 'error', '-xerror', '-i', str(vert), '-f', 'null', '-'], check=True)
        assert vstreams[1]['sample_rate'] == '48000'
        # square: 1080x1080 h264 + aac, one clip per step with exactly the step frames
        sq = share / entry['square']
        assert entry['square'] == f'square/step-{idx:02d}.mp4' and sq.stat().st_size == entry['square_bytes'] > 5000
        sstreams = streams(sq)
        assert [s['codec_name'] for s in sstreams] == ['h264', 'aac'], sstreams
        sv = sstreams[0]
        assert (sv['width'], sv['height'], sv['avg_frame_rate'], sv['pix_fmt']) == (1080, 1080, '30/1', 'yuv420p'), sv
        assert entry['square_frames'] == int(sv['nb_frames']) == step['length'], (entry, sv, step)
        assert abs(float(sv['duration']) - duration) < 0.02
        subprocess.run(['ffmpeg', '-v', 'error', '-xerror', '-i', str(sq), '-f', 'null', '-'], check=True)
        assert sstreams[1]['sample_rate'] == '48000'
    # merged full-lesson outputs: one GIF/WebP over all steps, one 1080x1920 MP4 over all steps
    merged = manifest['merged']
    step_frames = sum(step['length'] for step in meta['steps'])
    total_dur = step_frames / FPS
    total_gif_frames = sum(e['frames'] for e in manifest['steps'])
    assert merged['gif'] == 'full.gif' and merged['webp'] == 'full.webp'
    assert merged['vertical'] == 'vertical/full.mp4'
    fg, fw = share / merged['gif'], share / merged['webp']
    assert fg.stat().st_size == merged['gif_bytes'] > 2000
    assert fw.stat().st_size == merged['webp_bytes'] > 1000
    assert fw.stat().st_size < fg.stat().st_size
    assert merged['frames'] == total_gif_frames and merged['duration'] == round(total_dur, 3)
    fvs = streams(fg)[0]
    assert fvs['codec_name'] == 'gif' and (fvs['width'], fvs['height']) == (480, 537), fvs
    assert int(fvs['nb_frames']) == total_gif_frames, (fvs, total_gif_frames)
    assert abs(float(fvs['duration']) - total_dur) < 0.35, (fvs, total_dur)
    with fw.open('rb') as fp:
        head = fp.read(16)
    assert head[:4] == b'RIFF' and head[8:12] == b'WEBP' and head[12:16] == b'VP8X', head
    subprocess.run(['ffmpeg', '-v', 'error', '-xerror', '-i', str(fg), '-f', 'null', '-'], check=True)
    check_animated_webp(fw, total_gif_frames)
    fv = share / merged['vertical']
    assert fv.stat().st_size == merged['vertical_bytes'] > 5000
    fstreams = streams(fv)
    assert [s['codec_name'] for s in fstreams] == ['h264', 'aac'], fstreams
    fv0 = fstreams[0]
    assert (fv0['width'], fv0['height'], fv0['avg_frame_rate'], fv0['pix_fmt']) == (1080, 1920, '30/1', 'yuv420p'), fv0
    assert merged['vertical_frames'] == int(fv0['nb_frames']) == step_frames, (merged, fv0, step_frames)
    assert abs(float(fv0['duration']) - total_dur) < 0.05 and fstreams[1]['sample_rate'] == '48000'
    subprocess.run(['ffmpeg', '-v', 'error', '-xerror', '-i', str(fv), '-f', 'null', '-'], check=True)
    fsq = share / merged['square']
    assert merged['square'] == 'square/full.mp4' and fsq.stat().st_size == merged['square_bytes'] > 5000
    fsstreams = streams(fsq)
    assert [s['codec_name'] for s in fsstreams] == ['h264', 'aac'], fsstreams
    fsq0 = fsstreams[0]
    assert (fsq0['width'], fsq0['height'], fsq0['avg_frame_rate'], fsq0['pix_fmt']) == (1080, 1080, '30/1', 'yuv420p'), fsq0
    assert merged['square_frames'] == int(fsq0['nb_frames']) == step_frames, (merged, fsq0, step_frames)
    assert abs(float(fsq0['duration']) - total_dur) < 0.05 and fsstreams[1]['sample_rate'] == '48000'
    subprocess.run(['ffmpeg', '-v', 'error', '-xerror', '-i', str(fsq), '-f', 'null', '-'], check=True)
    assert (share / '使用说明.txt').exists()
    print('share build OK:', [(e['gif_bytes'], e['vertical_bytes'], e['square_bytes']) for e in manifest['steps']], flush=True)
    print('merged OK:', {k: merged[k] for k in ('gif_bytes', 'webp_bytes', 'frames', 'vertical_bytes', 'square_bytes', 'duration')}, flush=True)

    # pack ships the share folder next to the offline bundle
    run(work, 'pack', '--version', 'V1')
    release = work / 'releases/block-V1'
    assert (release / 'share/step-01.gif').exists() and (release / 'share/vertical/step-03.mp4').exists()
    assert (release / 'share/full.gif').exists() and (release / 'share/vertical/full.mp4').exists()
    assert (release / 'share/square/step-03.mp4').exists() and (release / 'share/square/full.mp4').exists()
    assert (release / 'share/manifest.json').exists() and (release / 'share/使用说明.txt').exists()
    with zipfile.ZipFile(release / 'block-V1-offline.zip') as z:
        names = set(z.namelist())
        assert {'share/step-01.gif', 'share/step-01.webp', 'share/vertical/step-01.mp4',
                'share/square/step-01.mp4', 'share/full.gif', 'share/full.webp',
                'share/vertical/full.mp4', 'share/square/full.mp4',
                'share/manifest.json', 'lesson.mp4', 'index.html'} <= names, sorted(names)
        assert z.testzip() is None
    sums = (release / 'SHA256SUMS.txt').read_text(encoding='utf8')
    assert 'share/step-01.gif' in sums and 'share/vertical/step-03.mp4' in sums
    assert 'share/square/step-03.mp4' in sums
    assert 'share/full.gif' in sums and 'share/vertical/full.mp4' in sums and 'share/square/full.mp4' in sums

    # --share gif renders only the forum strips (per-step + merged); stale vertical clips are dropped
    run(work, 'build', '--share', 'gif')
    share = work / 'build/block/output/block/share'
    manifest = json.loads((share / 'manifest.json').read_text(encoding='utf8'))
    assert all('gif' in e and 'vertical' not in e and 'square' not in e for e in manifest['steps'])
    assert 'gif' in manifest['merged'] and 'vertical' not in manifest['merged'] and 'square' not in manifest['merged']
    assert (share / 'full.gif').exists() and (share / 'full.webp').exists()
    assert (share / 'step-01.gif').exists() and not (share / 'vertical').exists() and not (share / 'square').exists()

    # --share vertical renders only the clips (per-step + merged)
    run(work, 'build', '--share', 'vertical')
    share = work / 'build/block/output/block/share'
    manifest = json.loads((share / 'manifest.json').read_text(encoding='utf8'))
    assert all('vertical' in e and 'gif' not in e and 'square' not in e for e in manifest['steps'])
    assert 'vertical' in manifest['merged'] and 'gif' not in manifest['merged'] and 'square' not in manifest['merged']
    assert (share / 'vertical/step-01.mp4').exists() and (share / 'vertical/full.mp4').exists()
    assert not (share / 'step-01.gif').exists() and not (share / 'full.gif').exists() and not (share / 'square').exists()

    # --share square renders only the 1080x1080 clips (per-step + merged)
    run(work, 'build', '--share', 'square')
    share = work / 'build/block/output/block/share'
    manifest = json.loads((share / 'manifest.json').read_text(encoding='utf8'))
    assert all('square' in e and 'gif' not in e and 'vertical' not in e for e in manifest['steps'])
    assert 'square' in manifest['merged'] and 'gif' not in manifest['merged'] and 'vertical' not in manifest['merged']
    assert (share / 'square/step-01.mp4').exists() and (share / 'square/full.mp4').exists()
    assert not (share / 'step-01.gif').exists() and not (share / 'full.gif').exists() and not (share / 'vertical').exists()

    print('Share formats: per-step + merged GIF/WebP strips, 1080x1920 vertical and 1080x1080 square clips, pack and --only modes OK')