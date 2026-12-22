"""Isolated same-terminal RGB transfer experiment; not a production renderer.

Only a declared zero/one-overlay terminal with actual Overlay work can queue
RGB. Ordinary eager render remains untouched. The temporary metadata-only
image has no pixel data (not even fake bytes) until the original paste calls
it. Any unresolved ticket is kept inside the terminal call, never returned or
published to the next frame. GL bindings/attachment identity and cache keys
stay unchanged; no GL call leaves the owning thread.

The paired mode separately queues RGBA using the existing read path before
restoring RGB; its final resize and paste still belong to the original renderer.
ModernGL read_into(Buffer) / Buffer.read() are used, deliberately without an
extra fence/finish; Buffer.read is the blocking consumer. No claim of hardware
GPU asynchrony from a software driver experiment.
"""
from collections import Counter
from contextlib import contextmanager, ExitStack
from time import perf_counter_ns
from unittest.mock import patch


def transfer_size(dimensions,viewport,components):
    if len(dimensions)!=2 or len(viewport)!=4:raise ValueError('Invalid transfer viewport')
    width,height=dimensions
    x,y,w,h=viewport
    if not (0<=x<width and 0<=y<height and 0<w<=width-x and 0<h<=height-y):
        raise ValueError('Transfer viewport outside attachment')
    return w*h*components


class Ticket:
    def __init__(self, owner, size):
        self.owner,self.size=owner,size
        self.raw=None
        self.cache_key=None

    def collect(self):
        if self.raw is not None:return self.raw
        if self.owner.pending is not self:raise RuntimeError('Stale RGB ticket')
        started=perf_counter_ns()
        raw=self.owner.buffer.read(size=self.size)
        self.owner.stats['collect_ns']+=perf_counter_ns()-started
        if len(raw)!=self.size:raise RuntimeError('Short RGB transfer')
        self.raw=raw
        self.owner.pending=None
        self.owner.stats['collected']+=1
        return raw


class PendingRGB:
    """Only size/mode are usable until a legitimate compositing consumer."""
    mode='RGB'
    def __init__(self,ticket,crop,size,make):
        self.ticket,self.crop,self.size,self.make=ticket,crop,size,make
        self.width,self.height=size
        self.image=None

    def materialize(self):
        if self.image is None:self.image=self.make(self.ticket.collect(),self.crop)
        return self.image

    def paste(self,*args,**kwargs):
        return self.materialize().paste(*args,**kwargs)


class ReadbackProbe:
    def __init__(self,gpu,mode):
        if mode not in ('direct','immediate','queued','paired'):raise ValueError(mode)
        self.gpu,self.mode=gpu,mode
        self.stats=Counter()
        self.active=False
        self.pending=None
        self.scope_ticket=None
        self.buffer=None
        self.rgba_buffer=None
        self.pending_image=None

    def discard(self):
        # A submitted transfer may still be in flight. Retire storage rather
        # than reuse it after an exception; OpenGL owns outstanding commands.
        self.pending=None
        slots=(self.buffer,self.rgba_buffer)
        self.buffer=self.rgba_buffer=None
        self.pending_image=None
        error=None
        for slot in slots:
            if slot is not None:
                try:slot.release()
                except Exception as exc:
                    self.stats['release_failures']+=1
                    if error is None:error=exc
        if error is not None:raise RuntimeError('PBO release failed') from error

    def submit(self,fbo,kwargs):
        if self.pending is not None:raise RuntimeError('Overwriting pending RGB transfer')
        viewport=kwargs.get('viewport') or (0,0,*fbo.size)
        if len(viewport)!=4 or kwargs.get('components',3)!=3 or kwargs.get('alignment',1)!=1 or kwargs.get('dtype','f1')!='f1':
            raise ValueError('Unexpected RGB transfer format')
        size=transfer_size(fbo.size,viewport,3)
        if not 0<size<=self.gpu.out.width*self.gpu.out.height*3:raise ValueError('Invalid transfer size')
        if self.buffer is None:
            self.buffer=self.gpu.ctx.buffer(reserve=self.gpu.out.width*self.gpu.out.height*3)
            self.stats['allocations']+=1
        if size>self.buffer.size:raise ValueError('RGB transfer exceeds PBO storage')
        started=perf_counter_ns()
        fbo.read_into(self.buffer,**kwargs)
        self.stats['submit_ns']+=perf_counter_ns()-started
        self.stats['submitted']+=1
        self.stats['bytes']+=size
        self.stats['high_water']=max(self.stats['high_water'],1)
        self.pending=Ticket(self,size)
        return self.pending

    def rgba_after_raster(self,source,kwargs,*,texture=False):
        """Queue the second transfer; restore RGB while RGBA is outstanding."""
        if self.pending_image is None or self.pending is None:raise RuntimeError('No owning RGB ticket')
        if texture:
            if kwargs.get('level',0)!=0 or kwargs.get('alignment',1)!=1:raise ValueError('Unexpected texture read format')
            if source.components!=4 or source.dtype!='f1':raise ValueError('Unexpected RGBA texture format')
            size=transfer_size(source.size,(0,0,*source.size),4)
        else:
            if kwargs.get('components',4)!=4 or kwargs.get('alignment',1)!=1 or kwargs.get('dtype','f1')!='f1':
                raise ValueError('Unexpected overlay read format')
            viewport=kwargs.get('viewport') or (0,0,*source.size)
            if len(viewport)!=4:raise ValueError('Unexpected overlay crop')
            size=transfer_size(source.size,viewport,4)
        cap=self.gpu.wh[0]*self.gpu.wh[1]*4
        if not 0<size<=cap:raise ValueError('Invalid overlay transfer size')
        if self.rgba_buffer is None:
            self.rgba_buffer=self.gpu.ctx.buffer(reserve=cap)
            self.stats['rgba_allocations']+=1
        if size>self.rgba_buffer.size:raise ValueError('RGBA transfer exceeds PBO storage')
        started=perf_counter_ns()
        source.read_into(self.rgba_buffer,**kwargs)
        self.stats['rgba_submit_ns']+=perf_counter_ns()-started
        self.stats['rgba_submitted']+=1
        self.stats['rgba_bytes']+=size
        self.stats['high_water']=max(self.stats['high_water'],2)
        self.pending_image.materialize()
        started=perf_counter_ns()
        raw=self.rgba_buffer.read(size=size)
        self.stats['rgba_collect_ns']+=perf_counter_ns()-started
        if len(raw)!=size:raise RuntimeError('Short overlay transfer')
        self.stats['rgba_collected']+=1
        return raw

    @contextmanager
    def installed(self):
        gpu=self.gpu
        original_terminal=gpu.render_terminal
        original_overlay=gpu.overlay
        original_image=gpu._image_from_pixels
        original_read=gpu.gl.Framebuffer.read
        original_texture_read=gpu.gl.Texture.read
        def read(fbo,*args,**kwargs):
            if fbo is gpu.linesbuf and self.active and self.mode=='paired' and self.pending is not None:
                if args:raise ValueError('Unexpected positional overlay read')
                return self.rgba_after_raster(fbo,kwargs)
            if fbo is not gpu.out or not self.active or self.mode=='direct':return original_read(fbo,*args,**kwargs)
            if args:raise ValueError('Unexpected positional RGB read parameters')
            ticket=self.submit(fbo,kwargs)
            if self.mode=='immediate':return ticket.collect()
            self.scope_ticket=ticket
            return ticket
        def texture_read(texture,*args,**kwargs):
            if texture is gpu.overlay_tex and self.active and self.mode=='paired' and self.pending is not None:
                if args:raise ValueError('Unexpected positional texture read')
                return self.rgba_after_raster(texture,kwargs,texture=True)
            return original_texture_read(texture,*args,**kwargs)
        def make(pixels,crop):
            if isinstance(pixels,Ticket):
                self.pending_image=PendingRGB(pixels,crop,gpu.out.size,original_image)
                return self.pending_image
            return original_image(pixels,crop)
        def overlay(im,*args,**kwargs):
            if isinstance(im,PendingRGB):
                ticket=im.ticket
                # Original render's private tuple would contain a ticket, not
                # a valid cache entry. Suppress it before any overlay operation;
                # the key is still needed for original overlay admission.
                entry=gpu._last_render
                if entry is not None and entry[1] is ticket:
                    ticket.cache_key=entry[0]
                    gpu._last_render=None
                self.stats['overlay_before_collect']+=int(ticket.raw is None)
            return original_overlay(im,*args,**kwargs)
        def terminal(*args,**kwargs):
            if self.active or self.pending is not None:raise RuntimeError('Nested/ticket-leaking terminal')
            self.scope_ticket=None
            self.pending_image=None
            self.active=kwargs.get('overlay_args') is not None
            try:
                result=original_terminal(*args,**kwargs)
                ticket=self.scope_ticket
                if isinstance(result,PendingRGB):
                    if result.ticket is not ticket:raise RuntimeError('Foreign ticket')
                    result=result.materialize()
                    if ticket.cache_key is not None:gpu._last_render=(ticket.cache_key,ticket.raw)
                elif ticket is not None:raise RuntimeError('RGB ticket did not return its private image')
                if self.pending is not None:raise RuntimeError('Unconsumed RGB ticket')
                return result
            except BaseException:
                try:self.discard()
                except Exception:pass # Keep the original failure, not a cleanup error.
                finally:gpu.reset_upload_cache()
                raise
            finally:
                self.active=False
                self.scope_ticket=None
                self.pending_image=None
        with ExitStack() as patches:
            patches.enter_context(patch.object(gpu.gl.Framebuffer,'read',read))
            patches.enter_context(patch.object(gpu.gl.Texture,'read',texture_read))
            patches.enter_context(patch.object(gpu,'_image_from_pixels',make))
            patches.enter_context(patch.object(gpu,'overlay',overlay))
            patches.enter_context(patch.object(gpu,'render_terminal',terminal))
            try:yield self
            except BaseException:
                if self.pending is not None:gpu.reset_upload_cache()
                try:self.discard()
                except Exception:pass
                raise
            else:
                if self.pending is not None:gpu.reset_upload_cache()
                self.discard()


def run_windows(cut,windows,mode,warmup=8):
    """Independent trials; adjacent frames preserve their exact terminal order."""
    import hashlib
    from time import perf_counter,process_time
    count=round(cut.total*cut.FPS)
    if not windows:windows=[(0,count)]
    results=[]
    for a,b in windows:
        if not 0<=a<b<=count:raise ValueError(f'Invalid window {(a,b)} for {count} frames')
        pre=max(0,a-warmup)
        cut.viewport.cache_clear();cut._transition_anchor.cache_clear();cut.gpu.reset_upload_cache()
        probe=ReadbackProbe(cut.gpu,mode)
        with probe.installed():
            for n in range(pre,a):cut.movie_frame(n)
            warm_stats=dict(probe.stats)
            probe.stats.clear();cut.perf.reset()
            digest=hashlib.sha256()
            production=serialize=hash_s=0.
            start,cpu0=perf_counter(),process_time()
            for n in range(a,b):
                t0=perf_counter();image=cut.movie_frame(n);t1=perf_counter()
                if image.mode!='RGB' or image.size!=(1440,810):raise ValueError(f'Unexpected image at frame {n}')
                rgb=image.tobytes();t2=perf_counter();digest.update(rgb);t3=perf_counter()
                production+=t1-t0;serialize+=t2-t1;hash_s+=t3-t2
            elapsed,cpu=perf_counter()-start,process_time()-cpu0
            stats=dict(probe.stats)
            if stats.get('submitted',0)!=stats.get('collected',0) or probe.pending is not None:
                raise RuntimeError('Incomplete RGB readback experiment')
            if stats.get('rgba_submitted',0)!=stats.get('rgba_collected',0):raise RuntimeError('Incomplete RGBA transfer')
            if mode in ('queued','paired') and stats.get('submitted',0)!=stats.get('overlay_before_collect',0):
                raise RuntimeError('Queued RGB was not followed by a declared Overlay')
            results.append(dict(start=a,stop=b,frames=b-a,warmup_frames=a-pre,
                        rgb_sha256=digest.hexdigest(),production_s=production,serialization_s=serialize,
                        hash_s=hash_s,wall_s=elapsed,process_cpu_s=cpu,operations=cut.perf.snapshot(),
                        transfer=stats,warmup_transfer=warm_stats,pbo_resident_bytes=sum(b.size for b in (probe.buffer,probe.rgba_buffer) if b is not None)))
    return results
