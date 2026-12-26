"""Offline author-camera reference. Optional local original (no network dependency).
Reads original camera modules; does not import, change, model or render any mesh.
Build: python make_guide.py ORIGINAL_SUBMISSION --out guide.html [--capture all 20 image.jpg]
"""
import argparse, base64, hashlib, html, json, re
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('--out',type=Path,default=Path('guide.html'));p.add_argument('--receipt',type=Path,action='append',default=[]);a=p.parse_args()
PIN='c083134787cb132a1cf887357833838cd430ae6f';prefix=a.source/'src/camera'
def read(n,sha):
    b=(prefix/n).read_bytes(); assert hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==sha, n; return b.decode()
v=read('views.js','9000b4e70b410a4a93f3072021c27dbfe2a65749')
t=read('tour.js','98a57c593fdf688bed0e028309fb5496ca22d1da')
views=[]; shots=[]; elapsed=0
for num,line in enumerate(v.splitlines(),1):
    m=re.search(r"id: '([^']+)', name: '([^']+)', pos: (\[[^\]]+\]), look: (\[[^\]]+\]), fov: ([\d.]+)",line)
    if m: views.append(dict(id=m[1],name=m[2],pos=json.loads(m[3]),look=json.loads(m[4]),fov=float(m[5]),line=num))
ls=t.splitlines()
for i,line in enumerate(ls):
    m=re.search(r"\{ id: '([^']+)', d: ([\d.]+)",line)
    if m:
        d=float(m[2]);shots.append(dict(id=m[1],start=elapsed,end=elapsed+d,summary=re.sub(r'^\s*//\s*\d+\s*','',ls[i-1]),line=i+1));elapsed+=d
assert len(views)==18 and len(shots)==14 and elapsed==100
caps={}
for path in a.receipt:
    r=json.loads(path.read_text())
    assert not r['consoleErrors'] and not r['blocked']
    for n,text in [('views',v),('tour',t)]:
        assert r['resources']['src/camera/'+n+'.js']['sha256']==hashlib.sha256(text.encode()).hexdigest()
    for e in r['frames']:
        if e['authorAPI']!='__dev.shot':continue
        model=views[e['viewIndex']]; actual=e['computed']['v']
        assert all(actual[k]==model[k] for k in ['id','name','pos','look','fov'])
        assert e['computed']['position']==model['pos']
        fp=(path.parent/e['file']).resolve();assert fp.is_relative_to(path.parent.resolve())
        data=fp.read_bytes(); sha=hashlib.sha256(data).hexdigest()
        assert sha==e['sha256'] and data[:3]==b'\xff\xd8\xff'
        caps[model['id']]={'image':'data:image/jpeg;base64,'+base64.b64encode(data).decode(),'sha':sha,'t':float(e['t']),'size':r['size'],'samples':e['samples'],'lite':r['params']['lite'],'renderer':r['runtime']['renderer'],'revision':r['runtime']['revision']}
src='https://github.com/Wendystar0628/AI-All-Round-Bench/blob/'+PIN+'/archives/aesthetics/Claude/Opus5.6/秋庭观星画室/submission/src/camera/'
template=(Path(__file__).parent/'guide.tmpl').read_text()
data=dict(views=views,shots=shots,caps=caps,source=src)
a.out.write_text(template.replace('@@DATA@@',json.dumps(data,ensure_ascii=False).replace('<','\\u003c')))
