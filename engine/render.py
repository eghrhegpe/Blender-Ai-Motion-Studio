from cut import *
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from render_feed import encode_profile, encoder_overlap_enabled, feed_encoder
hz=48000
audio=np.zeros(round(total*hz));rng=np.random.default_rng(17)
def put(t,s):
 j=round(t*hz);audio[j:j+len(s)]+=s
def chime(t,f,amp):
 x=np.arange(hz)/hz
 put(t,amp*(1-np.exp(-x*180))*np.exp(-x*6)*(np.sin(x*2*pi*f)+.18*np.sin(x*2*pi*f*2.005)))
for i,b in enumerate(at):
 if i in offsets:chime(b,392 if i else 523.25,.072)
 for z,cue in enumerate(events[i]):
  t=b+cue.frame/FPS
  x=np.arange(3840)/hz;f=680+z*92
  noise=np.convolve(rng.normal(size=len(x)),np.ones(5)/5,'same')
  put(t,(.19*noise*np.exp(-x*190)+.085*np.sin(x*2*pi*f)*np.exp(-x*120)+.084*np.sin(x*2*pi*253)*np.exp(-x*110))*(1-np.exp(-1800*x)))
for t in [.04,last+.08]:
 for n,f in enumerate([392,587.33,783.99]):chime(t+.115*n,f,.093)
def publish(local,dest):
 dest=Path(dest);dest.parent.mkdir(parents=True,exist_ok=True)
 staged=dest.with_name(dest.name+f'.tmp-{os.getpid()}')
 shutil.copyfile(local,staged);os.replace(staged,dest)
# Encode on container-local storage: the workspace volume is shared through per-container
# FUSE clients, and an output file kept open for minutes goes stale as soon as another
# client touches the directory. Only the finished files are copied onto the workspace.
with tempfile.TemporaryDirectory(prefix='motion-studio-render-') as temp:
 local=Path(temp)
 cue=local/'cue.wav'
 with wave.open(str(cue),'wb') as w:
  w.setparams((1,2,hz,0,'NONE',''));w.writeframes((audio*48000).clip(-32000,32000).astype('<i2').tobytes())
 lesson=local/'lesson.mp4'
 cue_sha256=hashlib.sha256(cue.read_bytes()).hexdigest()
 if os.environ.get('MOTION_STUDIO_CUE'):
  # A segmented render muxes one shared cue track at the end, so keep it outside the temp dir.
  publish(cue,Path(os.environ['MOTION_STUDIO_CUE']))
 hash_path=os.environ.get('MOTION_STUDIO_FRAME_HASHES')
 frame_hashes=[] if hash_path else None
 preset,crf=encode_profile()
 # MOTION_STUDIO_FRAME_RANGE="A:B" renders one silent segment (the encoder settings stay
 # identical to a full render so the pieces concat with -c copy).
 frame_range=os.environ.get('MOTION_STUDIO_FRAME_RANGE')
 start,stop=0,round(total*30)
 if frame_range:
  start,stop=(int(x) for x in frame_range.split(':'))
 def source(n):return movie_frame(n+start)
 if frame_range:
  cmd=['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','1440x810','-r','30','-i','-',
       '-an','-c:v','libx264','-preset',preset,'-crf',f'{crf:g}','-pix_fmt','yuv420p',str(lesson)]
 else:
  cmd=['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','1440x810','-r','30','-i','-',
       '-i',str(cue),'-c:v','libx264','-preset',preset,'-crf',f'{crf:g}','-pix_fmt','yuv420p',
       '-c:a','aac','-b:a','160k','-movflags','+faststart',str(lesson)]
 count=stop-start
 if count<=0:raise SystemExit(f'Empty frame range {frame_range!r}')
 stats={} if os.environ.get("MOTION_STUDIO_RENDER_STATS")=="1" else None
 if stats is not None:stats["encode"]={'preset':preset,'crf':crf}
 if stats is not None:
  perf.reset()
  viewport_before=viewport.cache_info()
 # Default on after full-course equivalence/timing gates; =0 falls back to sync. GL remains on this thread.
 feed_encoder(cmd,source,count,
             lambda done: print(f"[render] {done}/{count} frames fed",file=sys.stderr,flush=True),
             stats=stats,overlap=encoder_overlap_enabled(),
             frame_hashes=frame_hashes)
 if frame_hashes is not None:
  target=Path(hash_path)
  target.parent.mkdir(parents=True,exist_ok=True)
  staged=target.with_name(target.name+f'.tmp-{os.getpid()}')
  staged.write_text(''.join(f'{i} {value}\n' for i,value in enumerate(frame_hashes)),
                    encoding='utf-8')
  os.replace(staged,target)
  trace_sha256=hashlib.sha256('\n'.join(frame_hashes).encode('ascii')).hexdigest()
 if stats is not None:
  stats['operations']=perf.snapshot()
  viewport_after=viewport.cache_info()
  stats['viewport_cache']={k:getattr(viewport_after,k)-getattr(viewport_before,k)
                           for k in ('hits','misses')}
  start_remux=time.perf_counter()
 if frame_range:
  target=os.environ.get('MOTION_STUDIO_SEGMENT_OUT')
  if not target:raise SystemExit('MOTION_STUDIO_FRAME_RANGE needs MOTION_STUDIO_SEGMENT_OUT')
  publish(lesson,Path(target))
  if stats is not None:
   stats.update(frames=count,cue_sha256=cue_sha256,renderer=gpu.ctx.info.get("GL_RENDERER"),
                segment=[start,stop])
   print("[render-stats] "+json.dumps(stats,sort_keys=True),file=sys.stderr,flush=True)
  raise SystemExit(0)
 silent=local/'silent.mp4'
 subprocess.run(['ffmpeg','-v','error','-y','-i',str(lesson),'-c:v','copy','-an','-movflags','+faststart',str(silent)],check=True)
 publish(lesson,Path('output')/src.stem/'lesson.mp4')
 publish(silent,'silent.mp4')
 if stats is not None:
  stats.update(frames=count,
               silent_remux_s=time.perf_counter()-start_remux,
               cue_sha256=cue_sha256,
               renderer=gpu.ctx.info.get("GL_RENDERER"))
  if frame_hashes is not None:
   stats.update(raw_frames=len(frame_hashes),raw_trace_sha256=trace_sha256)
  print("[render-stats] "+json.dumps(stats,sort_keys=True),file=sys.stderr,flush=True)
