#!/usr/bin/env python3
"""Extract an already-designed course film title frame. Never re-typeset it.

The cover is exactly the selected decoded RGB frame, resized to 1200x675
using Pillow LANCZOS and stored lossless. The sidecar records the actual film
SHA and zero-based frame index so the poster can be reproduced and checked.
For films without an opening/title frame, generate a real film opener first;
do not silently use a late operation or stamp text over a different picture.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from PIL import Image

W,H=1200,675
RESIZE='Pillow LANCZOS, RGB, 16:9 full-frame'


def digest(path):
    with Path(path).open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()


def decode_frame(film, frame):
    rows=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=width,height','-of','json',str(film)],timeout=30))['streams']
    if len(rows)!=1: raise ValueError('film has no video stream')
    w,h=rows[0]['width'],rows[0]['height']
    if w*9!=h*16: raise ValueError('course cover requires full 16:9 title frame; no silent crop')
    raw=subprocess.check_output(['ffmpeg','-nostdin','-v','error','-threads','1','-i',str(film),'-map','0:v:0',
                                 '-vf',f'select=eq(n\\,{frame})','-frames:v','1','-f','rawvideo','-pix_fmt','rgb24','-threads','1','-'],timeout=120)
    if len(raw)!=w*h*3: raise ValueError('requested frame absent or malformed')
    return Image.frombytes('RGB',(w,h),raw).resize((W,H),Image.Resampling.LANCZOS)


def make_cover(film,out,*,course,release,source_video_sha256,frame=0,check=False):
    film,out=Path(film),Path(out)
    if type(frame) is not int or frame<0: raise ValueError('frame must be a zero-based non-negative integer')
    if digest(film)!=source_video_sha256: raise ValueError('source video SHA-256 mismatch')
    image=decode_frame(film,frame);expected=image.tobytes();sidecar=out.with_suffix(out.suffix+'.json')
    if not check:
        out.parent.mkdir(parents=True,exist_ok=True)
        image.save(out,'WEBP',lossless=True,method=6)
    with Image.open(out) as loaded:
        if loaded.size!=(W,H) or loaded.convert('RGB').tobytes()!=expected:
            raise ValueError('cover pixels differ from selected resized film frame')
    data={'schema':'bams-film-frame-cover-v1','course':course,'release':release,'sourceVideoSha256':source_video_sha256,
          'frame':frame,'width':W,'height':H,'resize':RESIZE,'coverSha256':digest(out),
          'pixelSha256':hashlib.sha256(expected).hexdigest()}
    if check:
        if json.loads(sidecar.read_text())!=data: raise ValueError('cover provenance sidecar mismatch')
    else: sidecar.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    return data


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--film',required=True,type=Path);ap.add_argument('--out',required=True,type=Path)
    ap.add_argument('--course',required=True);ap.add_argument('--release',required=True)
    ap.add_argument('--source-video-sha256',required=True);ap.add_argument('--frame',default=0,type=int)
    ap.add_argument('--check',action='store_true');args=ap.parse_args()
    print(json.dumps(make_cover(**vars(args)),ensure_ascii=False))

if __name__=='__main__': main()
