"""Audit actual shared frames as the renderer finishes them (no extra renders).
Then require the authoritative final manifest exactly matches all audited rows.
"""
import argparse,json,time,collections
from pathlib import Path
if __package__:
    from .audit_shelf_frames import audit,need
else:
    from audit_shelf_frames import audit,need
def main():
    p=argparse.ArgumentParser();p.add_argument('raw',type=Path);p.add_argument('out',type=Path);p.add_argument('--legacy-dir',type=Path);p.add_argument('--geometry',type=Path,required=True);p.add_argument('--batch',type=int,default=100);a=p.parse_args()
    m=json.loads((a.raw/'manifest.json').read_bytes());ids=[q['frame'] for q in m['frames']]
    assert len(ids)==2530 and ids==list(range(60,2590))
    audited=[];reports=[]
    for i in range(0,len(ids),a.batch):
        chunk=ids[i:i+a.batch]
        deadline=time.time()+480
        for n in chunk:
            stem='frame-%06d'%n
            while not all((a.out/(stem+ext)).exists() for ext in ('.json','.png','.svg')):
                if time.time()>deadline:raise TimeoutError('waiting '+stem)
                time.sleep(.3)
        rows=[]
        for n in chunk:
            pth=a.out/('frame-%06d.json'%n)
            # Atomic file creation can be observed while bytes are being written.
            for trial in range(10):
                try:row=json.loads(pth.read_bytes());break
                except json.JSONDecodeError:time.sleep(.1)
            else:raise RuntimeError('frame sidecar incomplete')
            rows.append(row)
        q=audit(a.raw,a.out,legacy_dir=a.legacy_dir,geometry_path=a.geometry,frame_rows=rows,require_all=False)
        reports.append(q);audited.extend(rows)
        print('checked '+str(len(audited)),flush=True,file=__import__('sys').stderr)
    deadline=time.time()+30
    while not (a.out/'manifest.json').exists():
        if time.time()>deadline:raise TimeoutError('no final shared manifest')
        time.sleep(.3)
    final=json.loads((a.out/'manifest.json').read_bytes())
    need(audited==final['frames'],'authoritative final manifest diverges from frames audited')
    need(all(q['staticHeader']==reports[0]['staticHeader'] for q in reports),'static header changed across batches')
    result={'frames':len(audited),'allSteps':sorted(set(s for q in reports for s in q['allSteps'])),'staticHeader':reports[0]['staticHeader']}
    for k in ('protectedPixelSamples','changedProtectedPixelSamples','legacyControlFrames','axisGuideSamples'):result[k]=sum(q[k] for q in reports)
    counter=collections.Counter()
    for q in reports:counter.update(q['axisGuideAffected'])
    result['axisGuideAffected']=dict(counter)
    result['records']=[r for q in reports for r in q['records']]
    result['suppressed']=[{'step':r['step'],'frame':r['frame'],'popupKinds':r['popupKinds']} for r in result['records'] if any('suppressed' in v for v in r['popupKinds'])]
    need(result['allSteps']==list(range(1,32)) and result['changedProtectedPixelSamples']==0,'missing or changed source')
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
