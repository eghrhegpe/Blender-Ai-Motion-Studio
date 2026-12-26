"""Compare every encoded checkpoint midpoint with its exact source frame."""
import argparse
import json
import hashlib
import subprocess
from pathlib import Path
import numpy as np
p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);a=p.parse_args()
root=a.root;rpath=root/'summary-timeline.json';r=json.loads(rpath.read_text());rows=r['rows'];n=len(rows)
source=root/'n21-full-landscape.mp4';movie=root/'温室铺砖-语义观摩摘要-非全量课程.mp4'
assert hashlib.sha256(source.read_bytes()).hexdigest()==r['source']['videoSha256']
assert hashlib.sha256(movie.read_bytes()).hexdigest()==r['videoSha256']
def read(file,indices):
    expr='+'.join(f'eq(n,{i})' for i in indices)
    raw=subprocess.check_output(['ffmpeg','-v','error','-threads','2','-i',str(file),'-an','-vf',
        f"trim=end_frame={max(indices)+1},select='{expr}',scale=320:180,format=rgb24",
        '-fps_mode','passthrough','-f','rawvideo','-pix_fmt','rgb24','pipe:1'])
    return np.frombuffer(raw,np.uint8).reshape(n,180,320,3)
x=read(source,[(q['sourceStartFrame']+q['sourceEndFrameExclusive'])//2 for q in rows])
y=read(movie,[(q['startFrame']+q['endFrameExclusive'])//2 for q in rows])
err=np.abs(x.astype(float)-y.astype(float)).mean(axis=(1,2,3))
assert err.max()<5,err.max()
r['decodeVerification']={'sampledFrames':n,'maximumRgbMae':float(err.max()),'averageRgbMae':float(err.mean()),'resolution':[320,180],'threshold':5}
rpath.write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
print(r['decodeVerification'])
