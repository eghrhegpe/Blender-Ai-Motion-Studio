"""Produce the entire ordered raw RGB course trace, without FFmpeg.

Use after native export and geometry/camera-track validation. Run each variant in
its own process, sequentially, with the exact same frozen inputs and graphics
backend. The SHA256 is of concatenated RGB bytes in frame order, not MP4 bytes.
This changes the producer's pacing; it cannot establish encoded wall-clock speed.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import subprocess
from importlib import metadata


ENV_KEYS=('MOTION_STUDIO_GL_BACKEND','EGL_PLATFORM','LIBGL_ALWAYS_SOFTWARE','OPENBLAS_NUM_THREADS',
          'OMP_NUM_THREADS','LP_NUM_THREADS','PYTHONHASHSEED','MOTION_STUDIO_COLOR_CACHE',
          'MOTION_STUDIO_OVERLAY_CACHE','MOTION_STUDIO_THEME','MOTION_STUDIO_FONT',
          'MOTION_STUDIO_FONT_BOLD','MOTION_STUDIO_FONT_INDEX')


def trace_environment():return {name:os.environ.get(name) for name in ENV_KEYS}


def host_stats():
    """Host diagnostics only; not a GPU timer or a deterministic gate."""
    stats={'process_cpu_s':time.process_time()}
    try:
        import resource
        r=resource.getrusage(resource.RUSAGE_SELF)
        stats.update(voluntary_switches=r.ru_nvcsw,involuntary_switches=r.ru_nivcsw,
                     major_faults=r.ru_majflt,minor_faults=r.ru_minflt)
    except ImportError:pass
    # Linux shared cgroup counters include other processes in the group. Never
    # attribute these directly to this renderer, but flag timing conditions.
    try:
        values=dict(line.split() for line in Path('/sys/fs/cgroup/cpu.stat').read_text().splitlines())
        for name in ('usage_usec','nr_throttled','throttled_usec'):
            if name in values:stats['cgroup_mount_root_'+name]=int(values[name])
    except (OSError,ValueError):pass
    return stats


def stats_delta(before,after):
    return {k:after[k]-v for k,v in before.items() if k in after}


def trace_identity(root,cut):
    """Record source/dependency/actual selected font identity after timing."""
    identity={'python':sys.version.split()[0]}
    for package in ('numpy','Pillow','moderngl'):
        try:identity[package]=metadata.version(package)
        except metadata.PackageNotFoundError:identity[package]=None
    def git(*args):
        try:
            return subprocess.run(['git','-C',str(root),*args],check=True,timeout=5,
                                  stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True).stdout.strip()
        except (OSError,subprocess.SubprocessError):return None
    identity['git_commit']=git('rev-parse','HEAD')
    status=git('status','--porcelain')
    identity['git_dirty']=bool(status) if status is not None else None
    identity['gl']={key:cut.gpu.ctx.info.get(key) for key in ('GL_RENDERER','GL_VERSION','GL_VENDOR')}
    if hasattr(os,'sched_getaffinity'):
        try:identity['cpu_affinity']=sorted(os.sched_getaffinity(0))
        except OSError:pass
    try:identity['cgroup_mount_root_cpu_max']=Path('/sys/fs/cgroup/cpu.max').read_text().strip()
    except OSError:pass
    # Reuse the release identity's canonical digest primitives but do not call
    # its build workflow; this trace has already frozen the exact six inputs.
    sys.path.insert(0,str(root/'scripts'))
    from build_identity import digest,canonical,engine_hashes
    identity['engine_sha256']=hashlib.sha256(canonical(engine_hashes(root/'engine'))).hexdigest()
    identity['diagnostic_sha256']={name:digest(root/'perf'/name) for name in ('bench_render_trace.py','render_scope_probe.py','bench_render_dependency.py','readback_probe.py')}
    fonts={}
    for bold,name in ((False,'body'),(True,'bold')):
        face=cut.font(20,bold)
        path=getattr(face,'path',None)
        fonts[name]={'sha256':digest(Path(os.fsdecode(path))) if path and Path(os.fsdecode(path)).is_file() else None,
                     'index':getattr(face,'index',None),'face':face.getname()}
    identity['font_faces']=fonts
    return identity


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('course',type=Path)
    ap.add_argument('--json',type=Path,required=True)
    ap.add_argument('--scopes',action='store_true',help='Separate host-only scope diagnostic (not a production wall comparison)')
    ap.add_argument('--readback-probe',choices=('direct','immediate','queued','paired'),help='Independent same-frame RGB transfer experiment, not production')
    ap.add_argument('--window',action='append',default=[],metavar='START:STOP',help='Consecutive half-open frame window; repeat with a diagnostic mode')
    args=ap.parse_args()
    if args.scopes and args.readback_probe:ap.error('scope and readback experiments must run separately')
    if args.window and not (args.scopes or args.readback_probe):ap.error('--window requires a diagnostic mode')
    try:windows=[tuple(map(int,w.split(':'))) for w in args.window]
    except ValueError:ap.error('invalid window; expected START:STOP')
    if any(len(w)!=2 or not 0<=w[0]<w[1] for w in windows):ap.error('invalid window; expected 0<=START<STOP')
    source=args.course.resolve()
    report=args.json.resolve()
    if report.exists():raise FileExistsError(report)
    root=Path(__file__).resolve().parents[1]
    inputs=[source,source.parent/'.camera-track.npy',*(source.parent/'output'/source.stem/name for name in ('mesh.json','topology.json','wire.json','stacks.json'))]
    def input_hashes():
        result={}
        for p in inputs:
            with p.open('rb') as stream:result[str(p.relative_to(source.parent))]=hashlib.file_digest(stream,'sha256').hexdigest()
        return result
    before=input_hashes()
    os.environ['MOTION_STUDIO_RUN_TRACK']='read'
    os.chdir(source.parent)
    sys.path.insert(0,str(root/'engine'))
    sys.argv=[str(root/'engine'/'render.py'),str(source)]
    import cut
    count=round(cut.total*cut.FPS)
    if args.readback_probe:
        from readback_probe import run_windows
        records=run_windows(cut,windows,args.readback_probe)
        if before!=input_hashes():raise RuntimeError('Frozen inputs changed during readback experiment')
        with report.open('x',encoding='utf-8') as stream:
            json.dump(dict(kind='experimental_same_terminal_readback',mode=args.readback_probe,full_frame_count=count,
                           windows=records,renderer=cut.gpu.ctx.info.get('GL_RENDERER'),input_sha256=before,
                           terminal_flag=os.environ.get('MOTION_STUDIO_TERMINAL_FRAME','0'),
                           environment=trace_environment(),identity=trace_identity(root,cut)),stream,indent=2,sort_keys=True)
            stream.write('\n')
        return
    if args.scopes:
        from render_scope_probe import run_scope_windows
        records=run_scope_windows(cut,windows)
        if before!=input_hashes():raise RuntimeError('Frozen inputs changed during scope probe')
        with report.open('x',encoding='utf-8') as stream:
            json.dump(dict(kind='instrumented_host_scopes',full_frame_count=count,windows=records,
                           renderer=cut.gpu.ctx.info.get('GL_RENDERER'),input_sha256=before,
                           terminal_flag=os.environ.get('MOTION_STUDIO_TERMINAL_FRAME','0'),
                           environment=trace_environment(),identity=trace_identity(root,cut)),stream,indent=2,sort_keys=True)
            stream.write('\n')
        return
    cut.perf.reset()
    digest=hashlib.sha256()
    production=serialization=hash_time=0.
    chunks=[]
    host_before=host_stats()
    wall=time.perf_counter()
    for n in range(count):
        start=time.perf_counter()
        im=cut.movie_frame(n)
        rendered=time.perf_counter()
        rgb=im.tobytes()
        serialized=time.perf_counter()
        if im.mode!='RGB' or im.size!=(1440,810) or len(rgb)!=3499200:
            raise ValueError(f'Unexpected frame {n}: {im.mode} {im.size} ({len(rgb)} bytes)')
        digest.update(rgb)
        hash_time+=time.perf_counter()-serialized
        production+=rendered-start
        serialization+=serialized-rendered
        if (n+1)%300==0 or n+1==count:
            chunks.append({'frames':n+1,'sha256':digest.hexdigest()})
            print('trace',n+1,count,flush=True)
    elapsed=time.perf_counter()-wall
    host_delta=stats_delta(host_before,host_stats())
    after=input_hashes()
    if before!=after:raise RuntimeError('Frozen inputs changed during the trace')
    result=dict(frames=count,stream_sha256=digest.hexdigest(),checkpoints=chunks,
                production_s=production,serialization_s=serialization,hash_s=hash_time,wall_s=elapsed,host_delta=host_delta,
                operations=cut.perf.snapshot(),cache=cut.viewport.cache_info()._asdict(),
                renderer=cut.gpu.ctx.info.get('GL_RENDERER'),input_sha256=before,
                terminal_flag=os.environ.get('MOTION_STUDIO_TERMINAL_FRAME','0'),
                environment=trace_environment())
    try:
        import resource
        result['maxrss_native_units']=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        result['maxrss_platform']=sys.platform
    except ImportError:pass
    result['identity']=trace_identity(root,cut)
    with report.open('x',encoding='utf-8') as stream:
        stream.write(json.dumps(result,indent=2,sort_keys=True)+'\n')


if __name__=='__main__':main()
