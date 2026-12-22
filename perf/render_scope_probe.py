"""Optional host-side nested render timing; never inserts a GL synchronization.

Call durations include driver submissions, blocking reads and software-renderer
workers; process CPU sums all threads. These are not independent hardware GPU
phase durations. Only instrument diagnostic runs, never compare their wall
clock to uninstrumented traces.
"""
from collections import Counter, defaultdict
from contextlib import contextmanager, ExitStack
from functools import wraps
from time import perf_counter_ns, process_time_ns
from unittest.mock import patch


class ScopeRecorder:
    def __init__(self, wall=perf_counter_ns, cpu=process_time_ns):
        self.wall,self.cpu=wall,cpu
        self.stack=[]
        self.totals=defaultdict(lambda:[0]*6)
        self.work=Counter()

    @contextmanager
    def scope(self,name):
        w0,c0=self.wall(),self.cpu()
        frame=[0,0,name]
        self.stack.append(frame)
        failed=False
        try:yield
        except BaseException:
            failed=True
            raise
        finally:
            cpu,wall=self.cpu()-c0,self.wall()-w0
            assert self.stack.pop() is frame
            if self.stack:
                self.stack[-1][0]+=wall
                self.stack[-1][1]+=cpu
            total=self.totals[name]
            for i,v in enumerate((1,int(failed),wall,cpu,wall-frame[0],cpu-frame[1])):
                total[i]+=v

    def summary(self):
        if self.stack:raise RuntimeError('Outstanding scope')
        fields=('calls','errors','wall_inclusive_ns','cpu_inclusive_ns','wall_exclusive_ns','cpu_exclusive_ns')
        return {k:dict(zip(fields,v)) for k,v in sorted(self.totals.items())}


FUNCTION_SCOPES={
    'render_terminal':'terminal','render':'scene.eager','_prepare_scene':'scene.prepare',
    '_pack_rows':'scene.pack','_image_from_pixels':'rgb.restore','_overlay_cache_key':'overlay.key',
    '_overlay_payload_key':'overlay.payload','overlay':'overlay','_overlay':'overlay.eager',
    '_paste_overlay':'overlay.layer_fresh','_paste_cached_overlay':'overlay.layer_cached',
    '_write_vertices':'gl.vertex_buffer_write',
}


@contextmanager
def instrument_render(cut,recorder):
    """Patch callable entry points only, preserving all GL resource identities."""
    from PIL import Image
    gpu=cut.gpu
    gl=gpu.gl
    with ExitStack() as patches:
        def install(owner,attr,select,work=None):
            original=getattr(owner,attr)
            @wraps(original)
            def invoke(*a,**kw):
                tag=select(*a,**kw)
                if tag is None:return original(*a,**kw)
                with recorder.scope(tag):result=original(*a,**kw)
                if work is not None:work(tag,*a,**kw)
                if tag.endswith('.read_wait') and isinstance(result,(bytes,bytearray)):
                    recorder.work[tag+'.bytes']+=len(result)
                return result
            patches.enter_context(patch.object(owner,attr,invoke))
        def fixed(tag):return lambda *a,**kw:tag
        def label_for(obj,choices):
            return next((tag for name,tag in choices if obj is getattr(gpu,name)),None)
        def vertex(self,*a,**kw):
            return label_for(self,(('mesh','gl.mesh.submit'),('matmesh','gl.material.submit'),('lines','gl.overlay_draw.submit'),('vao','gl.fullscreen.submit')))
        def vertex_work(tag,self,*a,**kw):
            vertices=kw.get('vertices',a[1] if len(a)>1 else -1)
            if isinstance(vertices,int) and vertices>=0:
                recorder.work[tag+'.vertices']+=vertices
                recorder.work[tag+'.known_vertices_calls']+=1
            else:recorder.work[tag+'.unknown_vertices']+=1
        def read(self,*a,**kw):
            return label_for(self,(('out','gl.rgb.read_wait'),('linesbuf','gl.rgba.read_wait'),('overlay_tex','gl.rgba.read_wait')))
        def clear(self,*a,**kw):
            return label_for(self,(('f','gl.scene_clear.submit'),('matf','gl.material_clear.submit'),('clearbuf','gl.overlay_clear.submit')))
        def layer(tag):
            return lambda *a,**kw:tag if any(x[2] in ('overlay.layer_fresh','overlay.layer_cached') for x in recorder.stack) else None
        for method,tag in FUNCTION_SCOPES.items():install(gpu,method,fixed(tag))
        install(gl.VertexArray,'render',vertex,vertex_work)
        install(gl.Framebuffer,'read',read)
        install(gl.Texture,'read',read)
        install(gl.Framebuffer,'clear',clear)
        install(Image.Image,'resize',layer('overlay.resize'))
        install(Image.Image,'paste',layer('overlay.compose'))
        install(Image,'frombytes',layer('overlay.restore'))
        # CPU layout scopes only; no replacing cached viewport functions.
        for method in ('hero_layout','lesson_panel_layout','op_hud_layout'):
            install(cut.render_plan,method,fixed('layout.'+method))
        yield recorder


def validate_scope_record(scopes,operations,work):
    """Fail closed if instrumentation missed a known, independently counted call."""
    parent=scopes['movie_frame']
    for clock in ('wall','cpu'):
        if parent[clock+'_inclusive_ns']!=sum(t[clock+'_exclusive_ns'] for t in scopes.values()):
            raise RuntimeError(f'Unbalanced {clock} scope totals')
    pairs=(('gl.scene_clear.submit','gpu.scene_depth_build'),
           ('gl.material.submit','gpu.material_pass'),
           ('gl.overlay_clear.submit','gpu.overlay_raster'),
           ('gl.fullscreen.submit','gpu.fullscreen_draw'),
           ('gl.rgb.read_wait','gpu.readback'),('gl.rgba.read_wait','gpu.overlay_readback'))
    for scope,counter in pairs:
        record=scopes.get(scope,{})
        observed=record.get('calls',0)-record.get('errors',0)
        if observed!=operations.get(counter,0):raise RuntimeError(f'Scope {scope} did not match {counter}')
    for scope in ('gl.mesh.submit','gl.material.submit','gl.overlay_draw.submit','gl.fullscreen.submit'):
        record=scopes.get(scope,{})
        calls=record.get('calls',0)-record.get('errors',0)
        if work.get(scope+'.unknown_vertices',0) or work.get(scope+'.known_vertices_calls',0)!=calls:
            raise RuntimeError(f'Scope {scope} vertices missing or unknown')
    for metric,counter in (('gl.rgb.read_wait.bytes','gpu.readback_bytes'),
                           ('gl.rgba.read_wait.bytes','gpu.overlay_readback_bytes')):
        if work.get(metric,0)!=operations.get(counter,0):raise RuntimeError(f'Scope {metric} did not match {counter}')


def run_scope_windows(cut,windows,*,warmup=8):
    """Measure exact, consecutive windows after explicit short preroll.

    A window is [start, stop). Reset GL/viewport state between windows; CPU
    geometry and font caches may stay warm. These are diagnostics, not a whole
    trace or proof of wall-clock savings. Hash every measured RGB frame.
    """
    import hashlib
    count=round(cut.total*cut.FPS)
    if not windows:windows=[(0,count)]
    records=[]
    for a,b in windows:
        if not (0<=a<b<=count):raise ValueError(f'Invalid frame window {(a,b)} for {count} frames')
        pre=max(0,a-warmup)
        cut.viewport.cache_clear()
        cut._transition_anchor.cache_clear()
        cut.gpu.reset_upload_cache()
        for n in range(pre,a):cut.movie_frame(n)
        cut.perf.reset()
        recorder=ScopeRecorder()
        digest=hashlib.sha256()
        with instrument_render(cut,recorder):
            for n in range(a,b):
                with recorder.scope('movie_frame'):
                    im=cut.movie_frame(n)
                if im.mode!='RGB' or im.size!=(1440,810):raise ValueError(f'Invalid RGB frame {n}')
                digest.update(im.tobytes())
        scopes,operations,work=recorder.summary(),cut.perf.snapshot(),dict(recorder.work)
        validate_scope_record(scopes,operations,work)
        records.append(dict(start=a,stop=b,warmup_frames=a-pre,frames=b-a,
                            rgb_sha256=digest.hexdigest(),scopes=scopes,
                            submitted_work=work,operations=operations))
    return records
