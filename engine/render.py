from cut import *
import json
import sys
import wave
from render_feed import feed_frames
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
with wave.open('cue.wav','wb') as w:
 w.setparams((1,2,hz,0,'NONE',''));w.writeframes((audio*48000).clip(-32000,32000).astype('<i2').tobytes())
cmd=f'ffmpeg -v error -y -f rawvideo -pix_fmt rgb24 -s 1440x810 -r 30 -i - -i cue.wav -c:v libx264 -preset veryfast -crf 15 -pix_fmt yuv420p -c:a aac -b:a 160k -movflags +faststart output/{src.stem}/lesson.mp4'
p=subprocess.Popen(cmd.split(),stdin=subprocess.PIPE)
count=round(total*30)
stats={} if os.environ.get("MOTION_STUDIO_RENDER_STATS")=="1" else None
feed_frames(movie_frame,count,p.stdin,
            lambda done: print(f"[render] {done}/{count} frames fed",file=sys.stderr,flush=True),
            stats=stats)
if stats is not None:start_wait=time.perf_counter()
p.stdin.close();assert p.wait()==0
if stats is not None:start_remux=time.perf_counter()
subprocess.run(f'ffmpeg -v error -y -i output/{src.stem}/lesson.mp4 -c:v copy -an -movflags +faststart silent.mp4'.split(),check=True)
if stats is not None:
 stats.update(frames=count,encoder_drain_s=start_remux-start_wait,
              silent_remux_s=time.perf_counter()-start_remux,
              renderer=gpu.ctx.info.get("GL_RENDERER"))
 print("[render-stats] "+json.dumps(stats,sort_keys=True),file=sys.stderr,flush=True)
