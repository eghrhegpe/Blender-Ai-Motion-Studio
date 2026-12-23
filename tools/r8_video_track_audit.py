#!/usr/bin/env python3
"""Independent video-vs-track timing audit (R8 acceptance).

Compares each step's authored start frame against (a) the first track pose of
that step and (b) the strongest video frame-difference peak within +/-20 fps
frames (candidate visual cut). Reuses local fixture data built by
tools/r8_site_fixture.py.

Usage:
  python3 tools/r8_video_track_audit.py --site /tmp/r8/site \
      --out docs/media/evidence/r8-video-track-offset.json
"""
import argparse, json, statistics, sys
ap=argparse.ArgumentParser()
ap.add_argument('--site',default='/tmp/r8/site')
ap.add_argument('--out',default='/tmp/r8/video_track_offset.json')
args=ap.parse_args()
CASES=[('mug','/tmp/mugrel/offline/lesson.mp4',f'{args.site}/practice/mug/lesson.data.js'),
       ('tshirt-d','/tmp/tshirtrel/lesson.mp4',f'{args.site}/practice/tshirt-d/lesson.data.js'),
       ('chair','release-assets/course-chair-V2/lesson.mp4',f'{args.site}/practice/chair/lesson.data.js')]
import cv2
out={}
for cid,mp4,dataf in CASES:
    s=open(dataf).read(); d=json.loads(s.split('=',1)[1].rstrip().rstrip(';'))
    steps=d['steps']; fps=d['geometry'][2]['fps']; track=d['geometry'][2]['track']
    cap=cv2.VideoCapture(mp4); prev=None; diffs=[]; n=0
    while True:
        ok,fr=cap.read()
        if not ok: break
        g=cv2.cvtColor(cv2.resize(fr,(160,90)),cv2.COLOR_BGR2GRAY).astype('int16')
        diffs.append(0.0 if prev is None else float(abs(g-prev).mean()))
        prev=g; n+=1
    cap.release()
    by={}
    for pose in track:
        if isinstance(pose,list) and len(pose)>1: by.setdefault(pose[1],[]).append(pose[0])
    rows=[]
    for j,st in enumerate(steps):
        if j==0 or 'at' not in st: continue
        exp=round(st['at']*fps)
        lo=max(1,exp-20); hi=min(len(diffs)-1,exp+20)
        if hi<lo: continue
        pk=max(range(lo,hi+1), key=lambda k: diffs[k])
        # track pose boundary for this step
        tf=min(by[j]) if by.get(j) else None
        rows.append({'step':j+1,'video_cut_frame':pk,'authored_frame':exp,'cut_delta':pk-exp,
                     'track_first_frame':tf,'track_delta':(tf-exp if tf is not None else None),
                     'peak_diff':round(diffs[pk],2),'diff_at_authored':round(diffs[exp],2)})
    cd=[r['cut_delta'] for r in rows if abs(r['cut_delta'])<=8 and r['peak_diff']>=3]
    td=[r['track_delta'] for r in rows if r['track_delta'] is not None]
    print(cid,'frames',n,'track_delta_set',sorted(set(td))[:5],'cut samples',len(cd),
          'cut_delta median',statistics.median(cd) if cd else None,'min/max',(min(cd),max(cd)) if cd else None)
    print('  sample',rows[:6])
    out[cid]={'frames':n,'fps':fps,'steps':len(steps),'track_pose_boundary_delta_frames':sorted(set(td)),
              'video_cut_peak_delta_samples':cd,'video_cut_peak_delta_median':statistics.median(cd) if cd else None,
              'rows':rows}
for cid,v in out.items():
    strong=[r for r in v['rows'] if r['peak_diff']>10]
    v['strong_cuts']={'count':len(strong),'deltas':sorted(r['cut_delta'] for r in strong),
                      'median_delta_frames':statistics.median([r['cut_delta'] for r in strong]) if strong else None}
    print(cid,'track_boundary_delta_frames',v['track_pose_boundary_delta_frames'],'strong_cuts',v['strong_cuts'])
import pathlib
pathlib.Path(args.out).parent.mkdir(parents=True,exist_ok=True)
json.dump(out,open(args.out,'w'),ensure_ascii=False,indent=2)
