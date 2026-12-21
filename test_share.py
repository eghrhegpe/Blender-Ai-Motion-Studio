"""Isolated build with --share: per-step GIF/WebP strips, 1080x1920 vertical clips, manifest and pack."""
from pathlib import Path
import json, shutil, subprocess, sys, tempfile, zipfile

root = Path(__file__).resolve().parent
FPS = 30


def streams(path):
    out = subprocess.check_output(['ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', str(path)])
    return json.loads(out)['streams']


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
        subprocess.run(['ffmpeg', '-v', 'error', '-xerror', '-i', str(webp), '-f', 'null', '-'], check=True)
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
    assert (share / '使用说明.txt').exists()
    print('share build OK:', [(e['gif_bytes'], e['vertical_bytes']) for e in manifest['steps']], flush=True)

    # pack ships the share folder next to the offline bundle
    run(work, 'pack', '--version', 'V1')
    release = work / 'releases/block-V1'
    assert (release / 'share/step-01.gif').exists() and (release / 'share/vertical/step-03.mp4').exists()
    assert (release / 'share/manifest.json').exists() and (release / 'share/使用说明.txt').exists()
    with zipfile.ZipFile(release / 'block-V1-offline.zip') as z:
        names = set(z.namelist())
        assert {'share/step-01.gif', 'share/step-01.webp', 'share/vertical/step-01.mp4',
                'share/manifest.json', 'lesson.mp4', 'index.html'} <= names, sorted(names)
        assert z.testzip() is None
    sums = (release / 'SHA256SUMS.txt').read_text(encoding='utf8')
    assert 'share/step-01.gif' in sums and 'share/vertical/step-03.mp4' in sums

    # --share gif renders only the forum strips; stale vertical clips from a previous build are dropped
    run(work, 'build', '--share', 'gif')
    share = work / 'build/block/output/block/share'
    manifest = json.loads((share / 'manifest.json').read_text(encoding='utf8'))
    assert all('gif' in e and 'vertical' not in e for e in manifest['steps'])
    assert (share / 'step-01.gif').exists() and not (share / 'vertical').exists()

    # --share vertical renders only the clips
    run(work, 'build', '--share', 'vertical')
    share = work / 'build/block/output/block/share'
    manifest = json.loads((share / 'manifest.json').read_text(encoding='utf8'))
    assert all('vertical' in e and 'gif' not in e for e in manifest['steps'])
    assert (share / 'vertical/step-01.mp4').exists() and not (share / 'step-01.gif').exists()

    print('Share formats: GIF/WebP strips, 1080x1920 vertical clips, pack and --only modes OK')