"""Census exact 3D color dependencies on a frozen real course without drawing GL.

Run after native export in a directory containing COURSE.json and its
output/COURSE/{mesh,topology,...}.json snapshots. A GL context is initialized
by the normal engine, but GPU render and overlay calls use diagnostic sinks.
The normal lesson timeline, camera fit, viewport/transition caches and 2D
composition still run. These counts are candidate work elimination, not pixels,
GPU time, whole-build speed or permission to reuse a shared depth buffer.
"""
import argparse
from collections import Counter,defaultdict
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

class Census:
    def __init__(self):
        self.previous=None
        self.recent=[]
        self.counts=Counter(requests=0,exact_previous=0,exact_recent_two=0,unkeyed=0)
        self.roles=defaultdict(lambda:Counter(requests=0,exact_previous=0,exact_recent_two=0,unkeyed=0))
        self.frames=0
        self.no_draw=0
        self.all_repeat=0
        self.overlays=0

    def begin_frame(self):
        self.current=[]

    def record(self,key,role):
        same=key is not None and key==self.previous
        recent=key is not None and key in self.recent
        for counts in (self.counts,self.roles[role]):
            counts.update(requests=1,exact_previous=int(same),
                          exact_recent_two=int(recent),unkeyed=int(key is None))
        self.previous=key
        if key is None:
            self.recent.clear()
        else:
            if recent:self.recent.remove(key)
            self.recent.append(key)
            if len(self.recent)>2:self.recent.pop(0)
        self.current.append(same)

    def end_frame(self):
        self.frames+=1
        if not self.current:self.no_draw+=1
        elif all(self.current):self.all_repeat+=1

    def summary(self):
        return {'frames':self.frames,'frames_without_render_request':self.no_draw,
                'all_requests_exact_previous_frames':self.all_repeat,
                'overlay_requests':self.overlays,**self.counts,
                'roles':{k:dict(v) for k,v in sorted(self.roles.items())}}

def run(course,track='compute',max_frames=None):
    if 'cut' in sys.modules or 'film' in sys.modules:
        raise RuntimeError('Run each course in a separate Python process (engine imports are course-specific)')
    from PIL import Image
    root=Path(__file__).resolve().parents[1]
    source=course.resolve()
    snapshot=source.parent/'output'/source.stem
    for name in ('mesh.json','topology.json'):
        if not (snapshot/name).is_file():
            raise FileNotFoundError(snapshot/name)
    original_cwd=Path.cwd()
    original_argv=sys.argv[:]
    original_path=sys.path[:]
    original_track=os.environ.get('MOTION_STUDIO_RUN_TRACK')
    try:
        os.chdir(source.parent)
        if track=='read':os.environ['MOTION_STUDIO_RUN_TRACK']='read'
        else:os.environ.pop('MOTION_STUDIO_RUN_TRACK',None)
        sys.path.insert(0,str(root/'engine'))
        sys.argv=[str(root/'perf'/'bench_render_dependency.py'),str(source)]
        import cut
        gpu=cut.gpu
        census=Census()
        def sink(rows,right,up,eye,origin,zoom,base,finish,selected,ground,blobs,
                 tints=None,palette=(),*,crop=None,fabric=False,reuse_live=False):
            if crop is not None:crop=gpu._crop_box(crop,*gpu.out.size,'render')
            *_,key=gpu._prepare_scene(rows,right,up,eye,origin,zoom,base,finish,
                                      selected,ground,blobs,tints,palette,crop=crop,
                                      fabric=fabric,reuse_live=reuse_live)
            census.record(key,'magnifier' if crop is not None else 'hero' if finish>1.5 else 'lesson')
            return Image.new('RGB',gpu.out.size)
        def overlay_sink(*args,**kwargs):
            census.overlays+=1
        cut.viewport.cache_clear()
        cut._transition_anchor.cache_clear()
        gpu.reset_upload_cache()
        cut.perf.reset()
        count=round(cut.total*cut.FPS)
        stop=min(count,max_frames) if max_frames is not None else count
        with patch.object(gpu,'render',sink),patch.object(gpu,'overlay',overlay_sink):
            for n in range(stop):
                census.begin_frame()
                cut.movie_frame(n)
                census.end_frame()
        return {'course':source.stem,'full_frame_count':count,
                'complete':stop==count,'camera_track':track,
                'viewport_cache':cut.viewport.cache_info()._asdict(),
                'transition_cache':cut._transition_anchor.cache_info()._asdict(),
                'pack_operations':cut.perf.snapshot(),**census.summary()}
    finally:
        sys.argv=original_argv
        sys.path[:]=original_path
        os.chdir(original_cwd)
        if original_track is None:os.environ.pop('MOTION_STUDIO_RUN_TRACK',None)
        else:os.environ['MOTION_STUDIO_RUN_TRACK']=original_track

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('course',type=Path)
    ap.add_argument('--track',choices=['compute','read'],default='compute',
                    help='Reuse an already checked camera track only by explicit request')
    ap.add_argument('--max-frames',type=int,help='Diagnostic prefix only')
    ap.add_argument('--json',type=Path)
    args=ap.parse_args()
    if args.max_frames is not None and args.max_frames<1:
        ap.error('--max-frames must be positive')
    report=run(args.course,args.track,args.max_frames)
    content=json.dumps(report,indent=2,ensure_ascii=False,sort_keys=True)+'\n'
    if args.json:args.json.write_text(content,encoding='utf8')
    else:print(content,end='')

if __name__=='__main__':
    main()
