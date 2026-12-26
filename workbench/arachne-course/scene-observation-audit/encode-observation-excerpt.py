"""Re-encode exact source-frame intervals; never generates new geometry or claims a full film."""
import hashlib,json,subprocess,pathlib,collections
from argparse import ArgumentParser
P=ArgumentParser();P.add_argument('--root',type=pathlib.Path,default=pathlib.Path(__file__).parent);args=P.parse_args();root=args.root
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
source=root/'n21-full-landscape.mp4';spec=root/'steps.json';manifest=root/'frame-manifest.json';plan=root/'layout-proof-sampling.json';r=json.loads(plan.read_text());m=json.loads(manifest.read_text())
assert sha(spec)==r['sourceStepsSha256']==m['source']['stepsSha256']
assert sha(source)==m['video']['sha256']
assert m['schema']=='arachne-native-v8-merged-v1' and m['fps']==24 and m['complete'] and m['totalSteps']==1505
assert r['sourceRange']==[1,184] and r['sampledCount']==45
rows=[];pos=0;covered=[];seen=[]
for s in r['sampledSequence']:
 n=s['step'];kind=s['kind'];assert n>max(seen,default=0)
 seen.append(n)
 sourceStart=(n-1)*24
 # Slow representative and unclassified states stay full 1s, growth snapshots 6 actual frames.
 selected=24 if kind!='growth-checkpoint' else 6
 a=sourceStart+(24-selected)//2;b=a+selected
 row=dict(step=n,kind=kind,sourceStartFrame=a,sourceEndFrameExclusive=b,startFrame=pos,endFrameExclusive=pos+selected,coveredSourceSteps=s['sourceStepsCoveredSincePrevious'])
 assert row['coveredSourceSteps'][-1]==n
 covered+=row['coveredSourceSteps'];pos+=selected;rows.append(row)
assert covered==list(range(1,185)) and set(r['unclassifiedPreserved'])<=set(seen)
assert all(len(x['coveredSourceSteps'])<=8 for x in rows)
assert 184 in seen
expr='+'.join(f"between(n,{x['sourceStartFrame']},{x['sourceEndFrameExclusive']-1})" for x in rows)
out=root/'温室铺砖-语义观摩摘要-非全量课程.mp4'
subprocess.run(['ffmpeg','-v','error','-n','-threads','2','-i',str(source),'-an','-vf',f"trim=end_frame=4416,select='{expr}',setpts=N/(24*TB)",'-c:v','libx264','-preset','fast','-crf','20','-pix_fmt','yuv420p','-movflags','+faststart',str(out)],check=True)
probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-count_frames','-show_streams','-of','json',str(out)]))['streams']
assert len(probe)==1 and probe[0]['codec_type']=='video' and int(probe[0]['nb_read_frames'])==pos and probe[0]['r_frame_rate']=='24/1'
receipt={'kind':'observational excerpt, not full course or new geometry','source':{'videoSha256':sha(source),'manifestSha256':sha(manifest),'stepsSha256':sha(spec),'planSha256':sha(plan),'sourceRange':[1,184]},'encodedFrames':pos,'seconds':pos/24,'sampledStates':len(rows),'omittedStates':184-len(rows),'completeSourceStatesRetainedInOriginal':True,'videoSha256':sha(out),'videoBytes':out.stat().st_size,'rows':rows}
(root/'summary-timeline.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
print({k:v for k,v in receipt.items() if k!='rows'})
