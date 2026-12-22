# test-suite: blender order=27
"""Build an unseen lesson in isolation. Only the engine and one JSON are copied."""
from pathlib import Path
import hashlib, json, os, shutil, subprocess, sys, tempfile, zipfile

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root/'engine'))
from toolchain import blender_command
with tempfile.TemporaryDirectory() as folder:
    work = Path(folder)
    shutil.copytree(root/'engine', work/'engine', ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copy2(root/'studio.py', work)
    source = work/'courses/block/block.json'
    source.parent.mkdir(parents=True)
    steps = [dict(cmd='ADD', title='添加方块'), dict(cmd='S Z 0.3', title='压薄方块')]
    lesson = dict(title='方块', chapters=[dict(title='形状', steps=steps)])
    source.write_text(json.dumps(lesson), encoding='utf8')

    def run(action, *options, success=True):
        proc = subprocess.run([sys.executable,'studio.py',action,'block',*options],cwd=work,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if (proc.returncode==0) != success:
            raise RuntimeError(proc.stdout.decode(errors='replace'))
        return proc.stdout

    run('build')
    first = source.read_bytes()
    run('pack','--version','V1')
    with zipfile.ZipFile(work/'releases/block-V1/block-V1-offline.zip') as package:
        assert package.testzip() is None
        html = package.read('index.html').decode()
        assert '方块' in html and '陶瓷杯' not in html and html.count('data-at=')==2
        assert len(package.read('lesson.mp4'))>10000
        required = {"replay.py", "replay.json", "build-inputs.json"}
        members = package.namelist()
        assert required <= set(members) and len(members) == len(set(members))
        release = work/'releases/block-V1'
        receipt = json.loads(package.read('build-inputs.json'))
        assert receipt["artifacts"]["replay.py"] == hashlib.sha256(package.read('replay.py')).hexdigest()
        assert package.read('replay.py') == (release/'replay.py').read_bytes()
        with tempfile.TemporaryDirectory(prefix="only-replay-") as dest:
            isolated = Path(dest)
            script = isolated/'独立回放.py'
            script.write_bytes(package.read('replay.py'))
            out_replay = isolated/'新文件夹'
            blender = blender_command()
            env = {k:v for k,v in os.environ.items() if k not in ('PYTHONHOME','PYTHONPATH')}
            subprocess.run([blender,'-b','--factory-startup','--python-exit-code','1','--python',script,
                            '--','--output',out_replay],cwd=isolated,env=env,check=True,timeout=120)
            info = json.loads((out_replay/'replay.json').read_text(encoding='utf-8'))
            assert info["steps"] == 2 and not (out_replay/'.incomplete').exists()
            probe = ("import bpy; o=bpy.context.object; m=o.data; "
                     "assert (len(m.vertices),len(m.edges),len(m.polygons))==(8,12,6); "
                     "assert all(abs(a-b)<1e-5 for a,b in zip(o.dimensions,(2,2,.6)))")
            subprocess.run([blender,'-b',out_replay/'model.blend','--python-exit-code','1',
                            '--python-expr',probe],cwd=isolated,env=env,check=True,timeout=120)
    assert b'already exists' in run('pack','--version','V1',success=False)
    steps[1]['cmd']='S Z 0.6'
    source.write_text(json.dumps(lesson),encoding='utf8')
    run('preview')
    assert b'Build this version' in run('pack','--version','V2',success=False)
    # A second run on the same course fails fast while the course lock file is held.
    lock = work/'build/block/.lock'
    with lock.open('a+b') as held:
        if os.name=='nt':
            import msvcrt; held.seek(0); msvcrt.locking(held.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl; fcntl.flock(held, fcntl.LOCK_EX)
        assert b'Another studio run is using block' in run('preview',success=False)
        assert b'Another studio run is using block' in run('pack','--version','V2',success=False)
    lock.unlink()
    good = first
    steps[1]['cmd']='G W 2'
    source.write_text(json.dumps(lesson),encoding='utf8')
    assert b'G W 2' in run('preview',success=False)
    # A failed build keeps the previous good output and its marker intact.
    assert b'G W 2' in run('build',success=False)
    out = work/'build/block/output/block'
    assert (out/'lesson.mp4').exists() and (out/'built.sha256').read_text()==hashlib.sha256(good).hexdigest()
    assert (work/'build/block/silent.mp4').exists()
    assert list((work/'build/block/runs').iterdir()), 'failed run should stay for inspection'
    assert not list((work/'build/block').glob('output.old-*'))
    print('Isolated build, page, package, overwrite, stale source, lock and failed build checks passed')
