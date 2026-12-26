"""Independent archive + official native model export proof for actual recorded/replayed UI transform."""
from pathlib import Path
import hashlib,json,zipfile,struct,subprocess,os,sys
import numpy as np
if not os.environ.get('ARACHNE_RESOURCES') or len(sys.argv)!=3:
 raise SystemExit('Usage: ARACHNE_RESOURCES=<verified package resources> python verify-archives.py INPUT_ARCD EXPERIMENT_OUT_DIR')
runtime=Path(os.environ['ARACHNE_RESOURCES']).resolve()
build=json.loads((runtime/'build-info.json').read_text())
if build.get('sourceCommit')!='fefa56c33d593cef0d112ed7af4baac38e156b97' or build.get('version')!='0.4.0' or build.get('sourceDirty') is not False:
 raise SystemExit('This experiment requires the exact verified official Arachne CI runtime')
tool=runtime/'workspace/workbench/console/arachne-paint-tools'
source=Path(sys.argv[1]).resolve();root=Path(sys.argv[2]).resolve()
if not source.is_file() or source.suffix.lower()!='.arcd' or not root.is_dir():
 raise SystemExit('INPUT_ARCD and EXPERIMENT_OUT_DIR must exist')
outputs=['empty-assets','registration-base.glb','archive-geometry-proof.json']
for name in ['moved','restored','replayed']:
 outputs.extend(name+s for s in ['-effective.glb','-native-export.json','-native-export.log'])
if any((root/p).exists() or (root/p).is_symlink() for p in outputs):
 raise SystemExit('Refusing to overwrite an existing verification output')
os.chdir(root)
expected=[1,0,0,0,0,1,0,0,0,0,1,0,0,1.1102230246251566e-18,-.005,1]
def sha(x):return hashlib.sha256(x).hexdigest()
def archive(p):
 with zipfile.ZipFile(p) as z:
  assert z.testzip() is None
  manifest=json.loads(z.read('editable/manifest.json'));report=json.loads(z.read('project-report.json'))
  for n,h in report['fileSha256'].items():assert sha(z.read(n))==h,(p,n)
  glb=z.read('registration/model.glb');return manifest,report,glb
orig,report,base=archive(source)
moved,rm,b1=archive('moved.arcd');restored,rr,b2=archive('restored.arcd');replayed,rp,b3=archive('replayed.arcd')
assert base==b1==b2==b3
assert moved['modeling']==replayed['modeling'] and 'modeling' not in restored and 'modeling' not in orig
assert moved['geometry']['modelFingerprint']==replayed['geometry']['modelFingerprint']
assert moved['modeling']['steps']==[dict(matrix=expected,targets=[dict(id=5)])]
assert moved['modeling']['nativeSteps']==[dict(matrix=expected,targets=[dict(object='重拓扑 5')])]
assert [x['revision'] for x in [orig,moved,restored,replayed]]==[0,1,2,3]
assert sha(source.read_bytes())==json.loads(Path('result.json').read_text())['inputSha256']
assert all(x['isTrusted'] for x in json.loads(Path('trusted-key-events.json').read_text()))
assert json.loads(Path('record-stop.json').read_text())['warnings']==[]
assert json.loads(Path('replay-result.json').read_text())['passed']
assert json.loads(Path('negative-stale-revision.json').read_text())['status']!=0
# Use the same published native model-glb tool/config contract as server paint.mjs:glbModelOptions.
assets=root/'empty-assets';assets.mkdir()
root.joinpath('registration-base.glb').write_bytes(base)
def native_export(name,m,report):
 config={'model':{'file':str(root/'registration-base.glb'),'sha256':sha(base),'uvSha256':report['registration']['uvSha256']},
         'out':str(root/(name+'-effective.glb')),'revision':m['revision'],'modeling':m.get('modeling'),
         'assetFiles':{'assetRoot':str(assets),'assets':m['paint']['assets']},'verifyNativeUV':True}
 cfg=root/(name+'-native-export.json');cfg.write_text(json.dumps(config,indent=2)+'\n')
 r=subprocess.run([str(tool),'model-glb',str(cfg)],capture_output=True,text=True,timeout=90)
 root.joinpath(name+'-native-export.log').write_text(r.stdout+'\n'+r.stderr)
 assert r.returncode==0,(name,r.stderr)
 return (root/(name+'-effective.glb')).read_bytes()
def parse(b):
 l,t=struct.unpack_from('<II',b,12);assert t==0x4e4f534a
 j=json.loads(b[20:20+l]);n,t=struct.unpack_from('<II',b,20+l);assert t==0x004e4942
 return j,b[28+l:28+l+n]
def arrays(file):
 j,b=parse(file)
 def accessor(i):
  q=j['accessors'][i];v=j['bufferViews'][q['bufferView']]
  dt={5126:'<f4',5125:'<u4',5123:'<u2',5121:'u1'}[q['componentType']]
  width={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4}[q['type']]
  size=np.dtype(dt).itemsize*width
  start=v.get('byteOffset',0)+q.get('byteOffset',0);stride=v.get('byteStride',size)
  return np.ndarray(shape=(q['count'],width),dtype=dt,buffer=b,offset=start,strides=(stride,np.dtype(dt).itemsize)).copy()
 out={}
 for i,node in enumerate(j['nodes']):
  if 'mesh' not in node:continue
  assert not node.get('children'), 'unexpected hierarchy in cardcase'
  if 'matrix' in node:M=np.array(node['matrix']).reshape(4,4).T
  else:
   assert node.get('rotation',[0,0,0,1])==[0,0,0,1]
   M=np.eye(4);M[:3,:3]=np.diag(node.get('scale',[1,1,1]));M[:3,3]=node.get('translation',[0,0,0])
  parts=[]
  for p in j['meshes'][node['mesh']]['primitives']:
   pos=accessor(p['attributes']['POSITION']).astype(float);world=(np.c_[pos,np.ones(len(pos))]@M.T)[:,:3]
   parts.append({'world':world,'uv':accessor(p['attributes']['TEXCOORD_0']),'indices':accessor(p['indices'])})
  out[i]=parts
 return out
B=arrays(base)
def verify_geometry(file,expect_moved):
 Q=arrays(file);assert set(Q)==set(B)==set(range(7));rows=[]
 for i in sorted(Q):
  assert len(Q[i])==len(B[i]); max_error=0;points=0
  for p,q in zip(B[i],Q[i]):
   assert p['world'].shape==q['world'].shape
   desired=np.array([0,0,-.005]) if expect_moved and i==5 else np.zeros(3)
   error=np.max(np.linalg.norm(q['world']-p['world']-desired,axis=1));max_error=max(max_error,float(error));points+=len(p['world'])
   assert np.array_equal(p['uv'],q['uv']),(i,'UV changed')
   assert np.array_equal(p['indices'],q['indices']),(i,'topology changed')
   assert error<1e-7,(i,error)
  rows.append(dict(node=i,vertices=points,expectedDeltaMeters=([0,0,-.005] if expect_moved and i==5 else [0,0,0]),maxWorldErrorMeters=max_error,uvExact=True,indexExact=True))
 return rows
proof={'sourceSha256':sha(source.read_bytes()),'registrationSha256':sha(base),'metadata':{'sameMovedReplayModeling':True,'restoredModelingAbsent':True,'movedReplayFingerprint':moved['geometry']['modelFingerprint'],'nativeSteps':moved['modeling']['nativeSteps']},'exports':{}}
for name,m,r,expect in [('moved',moved,rm,True),('restored',restored,rr,False),('replayed',replayed,rp,True)]:
 output=native_export(name,m,r);proof['exports'][name]={'sha256':sha(output),'nodes':verify_geometry(output,expect)}
proof['sameMovedReplayGLBBytes']=Path('moved-effective.glb').read_bytes()==Path('replayed-effective.glb').read_bytes()
mjson,mbin=parse(Path('moved-effective.glb').read_bytes());rjson,rbin=parse(Path('replayed-effective.glb').read_bytes())
assert mbin==rbin
assert mjson['asset']['extras']['arachne']['revision']==1 and rjson['asset']['extras']['arachne']['revision']==3
mjson['asset']['extras']['arachne']['revision']=3
assert mjson==rjson
proof['effectiveGLBGeometryBinaryIdentical']=True
proof['effectiveGLBBinarySha256']=sha(mbin)
proof['effectiveGLBJSONOnlyDifference']={'path':'/asset/extras/arachne/revision','moved':1,'replayed':3}
proof['restoredGeometryMatchesOriginal']=True
Path('archive-geometry-proof.json').write_text(json.dumps(proof,indent=2)+'\n')
print(json.dumps(proof,indent=2))
