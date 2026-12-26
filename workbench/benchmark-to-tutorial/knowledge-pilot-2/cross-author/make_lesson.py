"""Generate standalone teaching reader from actual render frames and instancing buffers."""
import json,hashlib,base64,os,io
from pathlib import Path
import numpy as np
from PIL import Image
from urllib.parse import quote
R=Path(__file__).resolve().parent; C=R/os.environ.get('JUNGLE_CAPTURE','capture')
def read(n):return json.loads((C/n).read_text())
a,b=(read(x+'.json') for x in ('original','stripped'))
source_commit=a['sourceCommit']; assert b['sourceCommit']==source_commit
x,y=(read(t+'-instances.json') for t in ('original','stripped'))
assert x==y,'actual typed buffer/geometry/transform differs'
p=json.loads((R/'capture/stripped-provenance.json').read_text())
assert a['bakeCap']==b['bakeCap'] and a['moduleStudy']==b['moduleStudy']
for r in (a,b): assert not r['errors'] and not r['blockedRequests'] and not r['audioActivationAttempts']
assert a['resolvedFiles'].keys()==b['resolvedFiles'].keys()
loaded_changed=[f for f in a['resolvedFiles'] if a['resolvedFiles'][f]!=b['resolvedFiles'][f]]
assert len(loaded_changed)>=4
for key in loaded_changed:
 n=key.removeprefix('http://localhost/')
 rec=next(r for r in p['rows'] if r['file']==n)
 assert a['resolvedFiles'][key]==rec['sha256'] and b['resolvedFiles'][key]==rec['strippedSha256']
def pix(z):
 f=(C/z['file']).resolve();assert f.is_relative_to(C)
 raw=f.read_bytes(); assert hashlib.sha256(raw).hexdigest()==z['sha256Png']
 return np.asarray(Image.open(io.BytesIO(raw)).convert('RGB'),dtype='i2')
def compare(x,y):
 ll,rr=pix(x),pix(y); assert ll.shape==rr.shape
 diff=np.abs(ll-rr); mask=diff.max(axis=2)>0
 return dict(width=ll.shape[1],height=ll.shape[0],changedPixels=int(mask.sum()),totalPixels=int(mask.size),meanChannelDifference=float(diff.mean()),maxChannelDifference=int(diff.max()))
assert len(a['frames'])==len(b['frames'])>=2
comp=[]
for u,v in zip(a['frames'],b['frames']):
 assert u['stop']==v['stop']
 assert u['base']['view']==v['base']['view']
 for key in ['base','wind','restored','coarse','coarseRestored']:
  if key in u:
   z=compare(u[key],v[key]);assert z['changedPixels']==0,(u['stop'],key,z)
   comp.append(dict(stop=u['stop'],sample=key,**z))
k=a['frames'][0];wind=compare(k['base'],k['wind']);rest=compare(k['base'],k['restored'])
assert wind['changedPixels']>0 and not rest['changedPixels'] and k['base']['view']==k['wind']['view']
for key in ('calls','triangles'): assert k['base']['info'][key]==k['wind']['info'][key]
assert k['wind']['wind']-k['base']['wind']==2
coarse=None
if 'coarse' in k:
 coarse={**compare(k['base'],k['coarse']),'submittedTriangles':[k['base']['info']['triangles'],k['coarse']['info']['triangles']]}
 assert coarse['changedPixels']>0 and coarse['submittedTriangles'][1]<coarse['submittedTriangles'][0]
 assert not compare(k['base'],k['coarseRestored'])['changedPixels']
recs=x['instances'];geos=x['geometries']; pairs=x['paired']; cells=x['cells']; assert len(pairs)>1
assert all(p['matrixEqual'] and p['colorEqual'] for p in pairs)
for r in recs:
 assert r['instanceMatrix']['count']>=r['count'] and r['instanceMatrix']['itemSize']==16
 if r['instanceColor']: assert r['instanceColor']['count']>=r['count'] and r['instanceColor']['itemSize']==3
 assert all(np.isfinite(s['position']).all() and np.isfinite(s['scale']).all() and np.isfinite(s['color'] or []).all() for s in r['example'])
rank=lambda q:(q['instances']*(q['hiTriangles']-q['loTriangles']),q['instances'],-q['cell'])
rep=max((q for q in pairs if 0<q['loTriangles']<q['hiTriangles']),key=rank)
hi=recs[rep['hi']]; lo=recs[rep['lo']]
assert hi['count']==lo['count']==rep['instances']
stats={
 'commit':source_commit,'moduleStudy':a['moduleStudy'],'bakeCap':a['bakeCap'],'comments':p['comments'],'jsFiles':p['files'],'changedLoadedModules':len(loaded_changed),
 'renderer':k['base']['opts']['renderer'],'browser':a['browser'],'tier':k['base']['opts']['tier'],
 'instancesRecordMatches':True,'instanceMeshNodes':len(recs),'baseGeometries':len(geos),'tileRecords':len(cells),'pairedTileRegions':len(pairs),'gpuLodForcedCoarse':coarse,
 'nonUniqueInstanceSlots':sum(r['count'] for r in recs),'gpuWindOnly':wind,'gpuWindRestored':rest,'pixelPairs':comp,
 'representativeCell':rep,'representativeExample':hi['example'],'drawCalls':k['base']['info']['calls'],'submittedTriangles':k['base']['info']['triangles'],
 'freshRunsSeconds':{r['mode']:r['seconds'] for r in (a,b)},'audioActivationAttempts':0,
 'windInstanceStateExact':bool(k['wind'].get('instanceStateExact')), 'moduleScope':'Original Vegetation._bake/_buildSpecies/_add/update and original GPU wind; 18 observer-placed plant transforms on a neutral stand. Not the authored landscape/camera.',
 'scope':['Matrix and color counts include distinct draw records across multiple LOD and leaves/wood, not unique plants.', 'Renderer counts main scene-pass submitted triangles, not visible pixel counts or GPU timings.', 'Only original vegetation construction and shader tested; terrain, water, atmosphere and authored placement are not in scope for the module study.', 'GLSL inside JS template strings deliberately not stripped. Not generic parser or cross-GPU equality.']
}
(C/'proof.json').write_text(json.dumps(stats,ensure_ascii=False,indent=2)+'\n')
def data(z):
 # Real source frame, no synthesized geometry. Compress only the portable teaching view; exact PNGs separately.
 im=Image.open(C/z['file']).convert('RGB');f=io.BytesIO(); im.save(f,'WEBP',quality=91,method=6)
 return 'data:image/webp;base64,'+base64.b64encode(f.getvalue()).decode()
src='https://github.com/StarKnightt/jungle-trail/blob/'+source_commit
def slink(file,comment):
 lines=(R/'original'/file).read_text().splitlines()
 start=next(i for i,s in enumerate(lines,1) if comment in s)
 return src+'/'+file+f'#L{start}'
def pack(z):return {'url':data(z),'actual':z['file']}
tone={'stats':stats,'forest':pack(k['base']),'wind':pack(k['wind']),'coarse':pack(k['coarse']) if 'coarse' in k else None,'restored':pack(k['restored']),'end':pack(a['frames'][-1]['base']),
      'vegSource':slink('src/world/vegetation.js','const mk = (parent, g, mat, depth)'),
      'windSource':slink('src/world/vegetation.js','float gust = 0.5 + 0.5 * sin(uTime'),
      'phase':[k['base']['wind'],k['wind']['wind']],
      'license':(R/'original/LICENSE').read_text()}
html=(R/'template.html').read_text().replace('/* PAYLOAD */',json.dumps(tone,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c'))
(R/'jungle-trail-lesson.html').write_text(html)
print(json.dumps(stats,ensure_ascii=False,indent=2))
