#!/usr/bin/env python3
"""Prepend a separate native title shot without altering any lesson frames.

The output is an optional presentation track. The source film/time axis stays
unchanged. Verify decoded frame hashes of *every* intro and teaching frame, not
just container duration. No renderer or model edits.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from fractions import Fraction
from pathlib import Path
import shutil
import subprocess
import tempfile


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def probe(path):
    proc = subprocess.run(['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', str(path)],
                          capture_output=True, check=True, timeout=60)
    streams = json.loads(proc.stdout)['streams']
    require(len(streams) == 1 and streams[0]['codec_type'] == 'video', 'expected one silent video stream')
    s = streams[0]
    return {k: s[k] for k in ('codec_name','width','height','pix_fmt','avg_frame_rate','time_base','nb_frames','duration')}


def hashes(path):
    proc = subprocess.run(['ffmpeg','-v','error','-threads','1','-i',str(path),'-map','0:v:0',
                           '-f','framemd5','-'], capture_output=True,check=True,timeout=180)
    rows = [line.decode('ascii').strip().split(',') for line in proc.stdout.splitlines()
            if line and not line.startswith(b'#')]
    require(all(len(row) == 6 for row in rows), 'invalid decoded frame digest report')
    return [row[-1].strip() for row in rows]


def attach(intro, geometry, out, *, fps, lead_frames, geometry_frames, geometry_sha256):
    intro,geometry,out = (Path(x).resolve() for x in (intro,geometry,out))
    require(not out.exists(), 'output must be a new directory')
    require(intro.is_file() and geometry.is_file() and intro != geometry, 'distinct input movies required')
    require(type(fps) is int and fps > 0 and type(lead_frames) is int and lead_frames > 0
            and type(geometry_frames) is int and geometry_frames > 0, 'invalid timeline')
    require(sha(geometry) == geometry_sha256, 'geometry cut digest does not match source evidence')
    a,b = probe(intro),probe(geometry)
    for field in ('codec_name','width','height','pix_fmt','avg_frame_rate','time_base'):
        require(a[field] == b[field], 'intro and geometry encoding mismatch: '+ field)
    require(a['codec_name'] == 'h264' and a['pix_fmt'] == 'yuv420p', 'expected portable H.264')
    for s, frames in ((a,lead_frames),(b,geometry_frames)):
        require(Fraction(s['avg_frame_rate']) == fps and int(s['nb_frames']) == frames
                and abs(float(s['duration']) - frames/fps) <= .001, 'input time axis mismatch')
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.native-intro-',dir=out.parent) as tmp:
        work=Path(tmp); bundle=work/'output'; bundle.mkdir();
        shutil.copyfile(intro, work/'intro.mp4');shutil.copyfile(geometry,work/'geometry.mp4')
        (work/'concat.txt').write_text("file 'intro.mp4'\nfile 'geometry.mp4'\n", encoding='ascii')
        merged=bundle/'lesson-intro.mp4'
        subprocess.run(['ffmpeg','-nostdin','-v','error','-f','concat','-safe','1','-i',str(work/'concat.txt'),
                        '-map','0:v:0','-c','copy','-movflags','+faststart',str(merged)],check=True,timeout=120)
        m=probe(merged); total=lead_frames+geometry_frames
        require(int(m['nb_frames']) == total and Fraction(m['avg_frame_rate']) == fps
                and abs(float(m['duration'])-total/fps)<=.001, 'combined time axis mismatch')
        hi,hg,hm=hashes(intro),hashes(geometry),hashes(merged)
        require(len(hi)==lead_frames and len(hg)==geometry_frames and hm==hi+hg,
                'combined decoded frames differ from exact input sequence')
        require(sha(geometry)==geometry_sha256, 'geometry changed during packaging')
        report={'schema':'bams-procedural-intro-v1','status':'passed','fps':fps,'leadFrames':lead_frames,
                'geometryFrames':geometry_frames,'totalFrames':total,'seconds':total/fps,
                'introSha256':sha(intro),'geometrySha256':geometry_sha256,'videoSha256':sha(merged),
                'videoBytes':merged.stat().st_size,'decodedFramesIdentical':total,
                'decodedGeometryFramesIdentical':geometry_frames,'mode':'stream-copy; decoded frame hashes matched exactly'}
        (bundle/'intro-binding.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
        require(not out.exists(),'output directory appeared during validation');bundle.rename(out)
    return report


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ('intro','geometry','out'):
        ap.add_argument('--'+name,required=True,type=Path)
    for name in ('fps','lead-frames','geometry-frames'):
        ap.add_argument('--'+name,required=True,type=int)
    ap.add_argument('--geometry-sha256',required=True)
    print(json.dumps(attach(**vars(ap.parse_args())),ensure_ascii=False))


if __name__ == '__main__':
    main()
