"""Read-only projection from an archived native animation. No author script."""
import json,struct,math,pathlib,hashlib,zipfile,subprocess,sys,collections,numpy as np
from fractions import Fraction
if len(sys.argv)!=5:raise SystemExit('Usage: prove-and-project.py ARCD REFERENCE_MP4 BAMS_ROOT RECOVERED_OUTPUT_DIRECTORY')
p=pathlib.Path(sys.argv[4]).resolve()
source=pathlib.Path(sys.argv[1]);oldmovie=pathlib.Path(sys.argv[2]);bams=pathlib.Path(sys.argv[3]);sys.path.insert(0,str(bams/'scripts'))
from arachne_timing_projection import projection
def sha(b):return hashlib.sha256(b).hexdigest()
def load(name):return json.loads((p/name).read_text())
def save(name,o):(p/name).write_text(json.dumps(o,indent=2,ensure_ascii=False)+'\n')
def read_glb(b):
 def require(ok,message):
  if not ok:raise ValueError(message)
 require(len(b)>=28 and b[:4]==b'glTF' and struct.unpack_from('<II',b,4)==(2,len(b)),'unsupported GLB header')
 n,typ=struct.unpack_from('<II',b,12)
 require(typ==0x4e4f534a and n%4==0 and 20+n+8<=len(b),'invalid GLB JSON chunk')
 blen,btyp=struct.unpack_from('<II',b,20+n)
 require(btyp==0x004e4942 and blen%4==0 and 28+n+blen==len(b),'invalid GLB BIN chunk')
 d=json.loads(b[20:20+n]);bin=b[28+n:]
 require(len(d.get('buffers',[]))==1 and 0<=d['buffers'][0]['byteLength']<=len(bin),'unsupported GLB buffers')
 logical=d['buffers'][0]['byteLength']
 def read(i):
  a=d['accessors'][i];v=d['bufferViews'][a['bufferView']]
  require(not a.get('sparse') and not a.get('normalized') and v.get('buffer',0)==0,'unsupported sparse/normalized/nonlocal accessor')
  c=a['componentType'];kind=a['type']
  require((c==5126 and kind=='VEC3') or (c in (5123,5125) and kind=='SCALAR'),'unsupported fixture accessor type')
  dt=np.dtype({5126:'<f4',5125:'<u4',5123:'<u2'}[c]);k={'VEC3':3,'SCALAR':1}[kind];width=dt.itemsize*k
  require(v.get('byteStride',width)==width,'interleaved accessors unsupported by fixture verifier')
  vo=v.get('byteOffset',0);ao=a.get('byteOffset',0);count=a['count'];off=vo+ao
  require(type(count)==int and count>0 and vo>=0 and ao>=0 and off%dt.itemsize==0 and vo+v['byteLength']<=logical and ao+count*width<=v['byteLength'],'accessor exceeds verified BIN bounds')
  x=np.frombuffer(bin,dtype=dt,count=count*k,offset=off).reshape(-1,k)
  require(np.isfinite(x).all(),'nonfinite accessor')
  return x.astype(float if c==5126 else int)
 meshes=[]
 for node in d['nodes']:
  assert not node.get('children'),'fixture assumes registered root-level rigid objects'
  mesh=d['meshes'][node['mesh']];assert len(mesh['primitives'])==1;pr=mesh['primitives'][0]
  local=read(pr['attributes']['POSITION']);ids=read(pr['indices']).ravel();require(pr.get('mode',4)==4 and len(ids)%3==0 and ids.max()<len(local),'not valid indexed triangles');faces=ids.reshape(-1,3)
  mat=d['materials'][pr['material']]['name'];matrix=np.array(node.get('matrix',np.eye(4).flatten(order='F'))).reshape(4,4,order='F')
  meshes.append(dict(local=local,faces=faces,mat=mat,matrix=matrix,name=node['name']))
 return d,meshes
def w(m,matrix=None):
 a=m['matrix'] if matrix is None else matrix
 return (m['local']@a[:3,:3].T+a[:3,3])*1000
def pairhit(A,B,tol=1e-6):
 amin=A.min(1);amax=A.max(1);bmin=B.min(1);bmax=B.max(1)
 if (amin.min(0)>bmax.max(0)+tol).any() or (bmin.min(0)>amax.max(0)+tol).any():return 0,0
 aa,bb=np.where(((amin[:,None]<=bmax[None]+tol)&(amax[:,None]>=bmin[None]-tol)).all(2))
 if not len(aa):return 0,0
 a=A[aa];b=B[bb];ae=np.roll(a,-1,axis=1)-a;be=np.roll(b,-1,axis=1)-b
 an=np.cross(ae[:,0],ae[:,1]);bn=np.cross(be[:,0],be[:,1])
 axes=[an,bn]+[np.cross(ae[:,i],be[:,j]) for i in range(3) for j in range(3)]+[np.cross(an,ae[:,i]) for i in range(3)]+[np.cross(bn,be[:,i]) for i in range(3)]
 possible=np.ones(len(a),bool)
 for axis in axes:
  norm=np.linalg.norm(axis,axis=1);valid=norm>1e-10;axis=np.divide(axis,norm[:,None],out=np.zeros_like(axis),where=valid[:,None])
  ap=np.einsum('ijk,ik->ij',a,axis);bp=np.einsum('ijk,ik->ij',b,axis)
  sep=(ap.max(1)<bp.min(1)-tol)|(bp.max(1)<ap.min(1)-tol);possible&=~(valid&sep)
 return len(aa),int(possible.sum())
with zipfile.ZipFile(source) as z:
 assert z.testzip() is None;raw=z.read('registration/model.glb');manifest=json.loads(z.read('editable/manifest.json'))
 assert raw==(p/'archive-registration.glb').read_bytes()
with zipfile.ZipFile(p/'recovered-motion.arcd') as z:
 assert z.testzip() is None;assert z.read('registration/model.glb')==raw;reopened=json.loads(z.read('editable/manifest.json'))
native=load('archive-animation-complete.json');sampled=load('archive-animation-sampled.json');ins=load('archive-animation-inspect.json');receipt=load('recovery-receipt.json')
assert native==manifest['paint']['animation']==reopened['paint']['animation']
assert receipt['sourceArchiveSHA256']==sha(source.read_bytes()) and receipt['sourceArchiveUnchanged']
assert ins['animation']['keys']==sum(len(t['keys']) for t in native['tracks'])
assert ins['animation']['counts']==dict(collections.Counter(t['kind'] for t in native['tracks']))
expected_frames=list(range(native['start'],native['end']+1));fps=native['fps']
assert fps==24 and len(expected_frames)==96 and [q['frame'] for q in sampled['frames']]==expected_frames
for probe in receipt['inspectProbes']:
 t=native['tracks'][probe['track']];row=load(f"inspect-track-{probe['track']}-frame-{probe['frame']}.json")['animation']['rows'][0]
 assert row['target']==t['target'] and row['key']==next(k for k in t['keys'] if k['frame']==probe['frame'])
# All native object keys are present on every sampled frame; verify value-by-value
# (camera may have endpoints only, readback interpolation drawn later).
for track in native['tracks']:
 ks={k['frame']:k['values'] for k in track['keys']}
 for f in sampled['frames']:
  row=[v for v in f['pose'] if v['kind']==track['kind'] and v['target']==track['target']]
  assert len(row)==1
  if f['frame'] in ks:assert np.max(np.abs(np.array(row[0]['values'])-np.array(ks[f['frame']])))<1e-9
# Determine label groups from registered world-axis pivots and actual renderer samples.
d,meshes=read_glb(raw);history=load('archive-mesh-history.json')
assert len(history)==len(d['asset']['extras']['arachneHardSurface']['steps'])
stored_origins=[q for q in history if q['type']=='setOrigin' and q.get('mode')=='cursor']
M=load('archive-official-matrix-samples.json');assert M['frameNumbers']==expected_frames
names={m['name']:i for i,m in enumerate(meshes)}
moving={q['id']:q for q in M['objects']};assert set(moving)=={names[t['target']] for t in native['tracks'] if t['kind']=='object'}
groups={}
matrix_errors=[];angle_data={}
for i,q in moving.items():
 rest=meshes[i]['matrix'];pivot=rest[:3,3];assert np.max(np.abs(rest[:3,:3]-np.eye(3)))<1e-10
 assert np.max(np.abs(rest-np.array(q['restWorldMatrix']).reshape(4,4,order='F')))<1e-10
 group=tuple(round(float(x),9) for x in pivot);groups.setdefault(group,[]).append(i)
 a=[]
 for f,flat in zip(sampled['frames'],q['samples']):
  m=np.array(flat).reshape(4,4,order='F');delta=m@np.linalg.inv(rest);R=delta[:3,:3]
  assert np.max(np.abs(R.T@R-np.eye(3)))<1e-10 and abs(np.linalg.det(R)-1)<1e-10 and np.max(np.abs(R@np.array([0,1,0])-np.array([0,1,0])))<1e-10
  err=float(np.max(np.abs(m[:3,3]-pivot)));assert err<1e-10
  assert np.max(np.abs(delta[:3,3]-(pivot-R@pivot)))<1e-10
  deg=math.degrees(math.atan2(R[0,2],R[0,0]));a.append(deg);matrix_errors.append(err)
  row=next(x for x in f['pose'] if x['kind']=='object' and x['target']==q['target'])
  assert abs(row['values'][5]-deg)<1e-8 and np.max(np.abs(np.array(row['values'][:5])))<1e-10 and row['values'][6:]==[1,1,1]
 angle_data[i]=np.array(a)
assert len(groups)==2 and all(len(v)==2 for v in groups.values())
group_rows=[];named={}
for pivot,ids in sorted(groups.items()):
 side='左' if pivot[0]<0 else '右'
 assert side not in named
 matching=[op for op in stored_origins if set(op['nodes'])==set(ids)]
 assert len(matching)==1
 cursor=matching[0]['offset'];assert np.max(np.abs(np.array(pivot)-[cursor[0],cursor[2],-cursor[1]]))<1e-10
 a=angle_data[ids[0]];assert np.max(np.abs(a-angle_data[ids[1]]))<1e-8
 spans=[float(np.ptp(w(meshes[id]),axis=0).max()) for id in ids]
 assert max(spans)>min(spans)*10,'cannot distinguish grouped long temple from hinge'
 group_rows.append(dict(side=side,nodes=ids,sourceNames=[meshes[id]['name'] for id in ids],pivotGLTF_m=list(pivot),hingeAxisGLTF=[0,1,0],kinematicAxisZup=[0,0,1],groupPartSpanMm=spans,angleDegrees=[float(x) for x in a]))
 named[side]=np.abs(a)
# Confirm both object components in each rigid group rotate about same pivot;
# independently test 96 recovered matrices against all other static/rigid parts.
static=set(range(len(meshes)))-set(moving);T=[w(m)[m['faces']] for m in meshes]
dynamic_by_side=[set(g['nodes']) for g in group_rows];total_candidates=0
for k,frame in enumerate(expected_frames):
 Q={i:w(meshes[i],np.array(moving[i]['samples'][k]).reshape(4,4,order='F'))[meshes[i]['faces']] for i in moving}
 for i in moving:
  for j in static:
   n,h=pairhit(Q[i],T[j]);total_candidates+=n;assert not h,(frame,i,j,h)
 for i in dynamic_by_side[0]:
  for j in dynamic_by_side[1]:
   n,h=pairhit(Q[i],Q[j]);total_candidates+=n;assert not h,(frame,i,j,h)
# Infer activity from actual measured angular changes; no authored labels/DSL.
activity=[]
for k in range(len(expected_frames)):
 delta={side:(0 if k==0 else float(a[k]-a[k-1])) for side,a in named.items()}
 active=[(side,'折叠' if v>0 else '展开') for side,v in delta.items() if abs(v)>1e-7]
 assert len(active)<=1,'unverified simultaneous motion not labeled'
 activity.append(active[0] if active else ('','停留'))
segments=[]
cursor=0
while cursor<len(activity):
 end=cursor+1
 while end<len(activity) and activity[end]==activity[cursor]:end+=1
 side,action=activity[cursor]
 if side:
  a=named[side];start=float(a[max(0,cursor-1)]);finish=float(a[end-1]);title=f'{side}镜腿组件{action}'
  detail=f'{start:.0f}° → {finish:.0f}°'
  evidence=f'已恢复原生关键帧与真实世界矩阵；绕合页轴，{detail}'
 else:
  current={s:float(a[cursor]) for s,a in named.items()}
  if max(current.values())<1e-7:title='展开状态停留'
  else:title='折叠状态停留'
  detail=' / '.join(f'{s} {q:.0f}°' for s,q in current.items());evidence=f'已恢复原生关键帧；{detail}'
 segments.append(dict(step=len(segments)+1,startFrame=cursor,endFrame=end,title=title,cue=evidence,detail=detail,sourceFrameStart=expected_frames[cursor],sourceFrameEnd=expected_frames[end-1]))
 cursor=end
# Existing BAMS timing projection is reused as-is, only the read-only label
# records accompany it. Complete=False consciously avoids claiming formal
# production/full-build scope for this animation cue projection.
timing=projection([(s['step'],s['endFrame']-s['startFrame']) for s in segments],1,len(segments),len(segments),len(expected_frames),False)
assert [(t['step'],t['startFrame'],t['endFrame']) for t in timing['steps']]==[(s['step'],s['startFrame'],s['endFrame']) for s in segments]
text_tracks={}
# Standard WebVTT, generated from the existing half-open frame timing only.
def stamp(frame):
 ms=round(Fraction(frame*1000,fps));h,m=divmod(ms,3600000);m,s=divmod(m,60000);s,ms=divmod(s,1000)
 return f'{h:02}:{m:02}:{s:02}.{ms:03}'
for kind in ['chapters','captions']:
 txt='WEBVTT\n\n'
 for s in segments:
  text=s['title'] if kind=='chapters' else s['title']+' · '+s['detail']+'\n原生动画 · 非键鼠实测'
  settings=' line:4% position:4% align:start size:60%' if kind=='captions' else ''
  txt+=str(s['step'])+'\n'+stamp(s['startFrame'])+' --> '+stamp(s['endFrame'])+settings+'\n'+text+'\n\n'
 text_tracks[kind]=txt
# Camera is recovered from archive, no author perspective guesses.
cam=[next(v['values'] for v in f['pose'] if v['kind']=='camera') for f in sampled['frames']];assert all(x==cam[0] for x in cam)
# Decode reference vs restored render, not just bytes/duration.
newmovie=p/'Sea-Breeze-eyewear-archive-native-motion.mp4'
def probe(video):
 return json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','stream=codec_name,width,height,r_frame_rate,nb_frames,duration','-of','json',str(video)]))['streams'][0]
a,b=probe(oldmovie),probe(newmovie);assert a==b and int(b['nb_frames'])==96
width,height=b['width'],b['height'];size=width*height*3
def rawmovie(v):return subprocess.Popen(['ffmpeg','-v','error','-i',str(v),'-f','rawvideo','-pix_fmt','rgb24','-'],stdout=subprocess.PIPE)
old,new=rawmovie(oldmovie),rawmovie(newmovie);mae=[];exact=0;maxpixel=0
for i in expected_frames:
 x=old.stdout.read(size);y=new.stdout.read(size);assert len(x)==len(y)==size
 exact+=x==y;diff=np.abs(np.frombuffer(x,np.uint8).astype(np.int16)-np.frombuffer(y,np.uint8).astype(np.int16));mae.append(float(diff.mean()));maxpixel=max(maxpixel,int(diff.max()))
assert not old.stdout.read(1) and not new.stdout.read(1);assert old.wait()==new.wait()==0
assert max(mae)<6,mae
result=dict(sourceArchiveSha256=sha(source.read_bytes()),registrationSha256=sha(raw),sourceArchiveOnly=True,animationReadbackExact=True,archiveRegistrationExact=True,nativeInspectProbes=len(receipt['inspectProbes']),frames=len(expected_frames),tracks=len(native['tracks']),keyframes=sum(len(t['keys']) for t in native['tracks']),meshHistorySteps=len(history),actualCamera=cam[0],pivotGroups=group_rows,axisPivotFixedWorldErrorM=max(matrix_errors),collisionSampleCount=len(expected_frames),collisionAABBCandidates=total_candidates,crossAssemblySurfaceIntersections=0,movie=dict(originalSHA=sha(oldmovie.read_bytes()),rerenderSHA=sha(newmovie.read_bytes()),byteExact=oldmovie.read_bytes()==newmovie.read_bytes(),identicalDecodedFrames=exact,allFrameMAEMax=max(mae),allFrameMAEMean=float(np.mean(mae)),maxPixelDelta=maxpixel,perFrameMAE=mae),segments=segments,timingProjectionSource='BAMS scripts/arachne_timing_projection.py projection',scope='archive-only native animation evidence; standard WebVTT presentation labels, not GUI keys or formal released construction course')
save('timing-projection.json',timing)
for kind,txt in text_tracks.items():(p/(kind+'.vtt')).write_text(txt)
save('archive-recovery-proof.json',result)
print('recovered',len(expected_frames),'frames',len(native['tracks']),'tracks',len(segments),'automatically inferred stages','decoded exact',exact,'MAE max',max(mae),'collision candidates',total_candidates)
for s in segments:print(s['sourceFrameStart'],s['sourceFrameEnd'],s['title'],s['detail'])
