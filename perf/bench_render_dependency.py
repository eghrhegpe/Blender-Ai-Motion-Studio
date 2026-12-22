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
import struct
from types import SimpleNamespace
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

class OverlayCensus(Census):
    """Only each recorded render/overlay call changes the modeled depth."""
    def __init__(self, gpu):
        super().__init__()
        self.gpu = gpu
        self.depth_history = []
        self.render_seen = False
        self.chains = Counter()
        self.previous_overlay = {}
        self.recent_complete = []
        self.count = defaultdict(Counter)
        self.geometry = None
        self.depth = None
        self.camera = None
        self.cached_mesh = None
        self.overlay_role = None
        self.admission_scene = None
        self.admitted_layer = None
        self.joint = defaultdict(Counter)
        self.pending = None

    @staticmethod
    def classify(report, pending):
        if pending is None:return
        role, hit, vertices, material, overlays, first_hit = pending
        suffix = ('zero_overlay' if not overlays else 'multi_overlay' if overlays > 1
                  else 'single_overlay_exact' if first_hit else 'single_overlay_miss')
        group = ('rgb_hit:' if hit else 'rgb_miss:') + suffix
        for counts in (report['all'],report[role]):
            counts[group] += 1
            counts['geometry_vertices_requested'] += vertices
            counts['material_vertices_requested'] += vertices if material else 0
            if hit and overlays<=1 and (not overlays or first_hit):
                counts['scene_builds_skippable'] += 1
                counts['geometry_draws_skippable'] += int(bool(vertices))
                counts['material_draws_skippable'] += int(bool(vertices) and material)
                counts['geometry_vertices_skippable'] += vertices
                counts['material_vertices_skippable'] += vertices if material else 0

    def start(self,key,role,count,payload,camera,materials):
        self.classify(self.joint,self.pending)
        self.pending=[role,key is not None and key==self.previous,count,materials,0,False]
        if self.render_seen:
            self.chains[len(self.depth_history)] += 1
        self.render_seen = True
        self.geometry = key
        # Match the runtime single-entry admission policy, separately from
        # theoretical full/ordered-history and two-entry hit opportunities.
        material_bytes=4*count if materials else 0
        self.admission_scene=key if key is not None and len(payload)+material_bytes<=self.gpu._OVERLAY_SCENE_LIMIT else None
        if self.admitted_layer is not None and self.admitted_layer[0]!=self.admission_scene:
            self.admitted_layer=None
        self.depth_history.clear()
        self.overlay_role = role
        # FBO / VAO identity is fixed within the real course process.
        self.camera = struct.pack("12f", *camera)
        if self.cached_mesh is None or self.cached_mesh[0] is not payload:
            import numpy as np
            arr = np.frombuffer(payload,dtype="f").reshape(count,7)
            self.cached_mesh = (payload,arr[:,:3].tobytes())
        self.depth = None if key is None else (
            self.camera, count, self.cached_mesh[1], bool(count and materials),
            tuple(id(getattr(self.gpu,k)) for k in ("f","matf","p","pmat","mesh","matmesh","depth")))
        self.record(key,role)

    def overlay(self,im,points,edges,faces,sel,mode,*,crop=None):
        gpu=self.gpu
        assert self.render_seen
        if crop is not None:
            crop=gpu._crop_box(crop,*im.size,"overlay")
        def arr(ary):return (ary.dtype.str,ary.shape,ary.strides,ary.tobytes())
        points_key,edges_key=arr(points),arr(edges)
        payload=(im.size,crop,mode,points_key,edges_key,
                 tuple(tuple(f) for f in faces),tuple(tuple(s) for s in sel))
        admitted=None
        if self.admission_scene is not None:
            source=gpu._overlay_payload_key(im,points,edges,faces,sel,mode,crop)
            if source is not None:admitted=(self.admission_scene,source)
        admitted_hit=admitted is not None and admitted==self.admitted_layer
        self.pending[4] += 1
        if self.pending[4]==1:self.pending[5]=admitted_hit
        self.admission_scene=None
        self.admitted_layer=admitted
        prior=tuple(self.depth_history)
        self.depth_history.append(payload)
        complete=None if self.geometry is None else (self.geometry,prior,payload)
        depth=None if self.depth is None else (self.depth,prior,payload)
        repeated=payload==self.previous_overlay.get("payload")
        hit=complete is not None and complete==self.previous_overlay.get("complete")
        near=complete is not None and complete in self.recent_complete
        depth_hit=depth is not None and depth==self.previous_overlay.get("depth")
        self.previous_overlay=dict(payload=payload,complete=complete,depth=depth)
        if complete is None:self.recent_complete.clear()
        else:
            if near:self.recent_complete.remove(complete)
            self.recent_complete.append(complete)
            if len(self.recent_complete)>2:self.recent_complete.pop(0)
        if crop is None:
            x=struct.unpack("12f",self.camera)
            uniforms={"right":x[:3],"up":x[3:6],"eye":x[6:9],"origin":x[9:11],"zoom":x[11]}
            fake_p={k:SimpleNamespace(value=v) for k,v in uniforms.items()}
            with patch.object(gpu,"p",fake_p):
                result=gpu._overlay_window(im,points)
            window=result[0] if result is not None else (0,0,*gpu.wh)
        else:window=gpu._overlay_read_window(crop)
        planned_bytes=window[2]*window[3]*4
        for role in ("all",self.overlay_role):
            self.count[role].update(
                calls=1, payload_previous=int(repeated), complete_previous=int(hit),
                complete_recent_two=int(near), depth_only_previous=int(depth_hit),
                runtime_admitted_previous=int(admitted_hit),
                runtime_admitted_planned_rgba_bytes=planned_bytes*admitted_hit,
                unkeyed=int(complete is None), planned_rgba_bytes=planned_bytes,
                repeat_point_edge_input_bytes=(points.nbytes+edges.nbytes)*repeated,
                complete_previous_planned_rgba_bytes=planned_bytes*hit,
                depth_only_previous_planned_rgba_bytes=planned_bytes*depth_hit)

    def summary(self):
        chains=self.chains.copy()
        if self.render_seen:chains[len(self.depth_history)] += 1
        joint=defaultdict(Counter,{k:v.copy() for k,v in self.joint.items()})
        self.classify(joint,self.pending)
        overlay_count={k:dict(v) for k,v in sorted(self.count.items())}
        self.overlays=overlay_count.get("all",{}).get("calls",0)
        return {**super().summary(),"overlay_by_role":overlay_count,
                "overlay_calls_per_render":dict(sorted(chains.items())),
                "terminal_candidates_by_role":{k:dict(v) for k,v in sorted(joint.items())},
                "overlay_bytes_are_planned_not_measured":True,
                "runtime_admission_assumes_cache_enabled":True}


def run(course,track='compute',max_frames=None,overlays=False):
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
        census=OverlayCensus(gpu) if overlays else Census()
        def sink(rows,right,up,eye,origin,zoom,base,finish,selected,ground,blobs,
                 tints=None,palette=(),*,crop=None,fabric=False,reuse_live=False):
            if crop is not None:crop=gpu._crop_box(crop,*gpu.out.size,'render')
            mesh_count,payload,*_,key=gpu._prepare_scene(rows,right,up,eye,origin,zoom,base,finish,
                                      selected,ground,blobs,tints,palette,crop=crop,
                                      fabric=fabric,reuse_live=reuse_live)
            role='magnifier' if crop is not None else 'hero' if finish>1.5 else 'lesson'
            if overlays:census.start(key,role,mesh_count,payload,(*right,*up,*eye,*origin,zoom),len(palette)>1)
            else:census.record(key,role)
            return Image.new('RGB',gpu.out.size)
        def overlay_sink(*args,**kwargs):
            if overlays:census.overlay(*args,**kwargs)
            else:census.overlays+=1
        cut.viewport.cache_clear()
        cut._transition_anchor.cache_clear()
        gpu.reset_upload_cache()
        cut.perf.reset()
        count=round(cut.total*cut.FPS)
        stop=min(count,max_frames) if max_frames is not None else count
        with patch.object(gpu,'_TERMINAL_FRAME_ENABLED',False),patch.object(gpu,'render',sink),patch.object(gpu,'overlay',overlay_sink):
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
    ap.add_argument('--overlays',action='store_true',help='Also count exact overlay payload and depth dependencies, and planned crop readback bytes')
    ap.add_argument('--json',type=Path)
    args=ap.parse_args()
    if args.max_frames is not None and args.max_frames<1:
        ap.error('--max-frames must be positive')
    report=run(args.course,args.track,args.max_frames,args.overlays)
    content=json.dumps(report,indent=2,ensure_ascii=False,sort_keys=True)+'\n'
    if args.json:args.json.write_text(content,encoding='utf8')
    else:print(content,end='')

if __name__=='__main__':
    main()
