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


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('course',type=Path)
    ap.add_argument('--json',type=Path,required=True)
    args=ap.parse_args()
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
    cut.perf.reset()
    digest=hashlib.sha256()
    production=serialization=hash_time=0.
    chunks=[]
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
    after=input_hashes()
    if before!=after:raise RuntimeError('Frozen inputs changed during the trace')
    result=dict(frames=count,stream_sha256=digest.hexdigest(),checkpoints=chunks,
                production_s=production,serialization_s=serialization,hash_s=hash_time,wall_s=elapsed,
                operations=cut.perf.snapshot(),cache=cut.viewport.cache_info()._asdict(),
                renderer=cut.gpu.ctx.info.get('GL_RENDERER'),input_sha256=before,
                terminal_flag=os.environ.get('MOTION_STUDIO_TERMINAL_FRAME','0'),
                environment={name:os.environ.get(name) for name in ('MOTION_STUDIO_GL_BACKEND','EGL_PLATFORM','LIBGL_ALWAYS_SOFTWARE','OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','LP_NUM_THREADS','PYTHONHASHSEED','MOTION_STUDIO_COLOR_CACHE','MOTION_STUDIO_OVERLAY_CACHE')})
    try:
        import resource
        result['maxrss_native_units']=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        result['maxrss_platform']=sys.platform
    except ImportError:pass
    with report.open('x',encoding='utf-8') as stream:
        stream.write(json.dumps(result,indent=2,sort_keys=True)+'\n')


if __name__=='__main__':main()
