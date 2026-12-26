"""Build one standalone teaching reader from verified local-browser frames."""
import argparse,base64,hashlib,html,json
from pathlib import Path

P=argparse.ArgumentParser(description=__doc__)
P.add_argument("--out",type=Path,required=True);P.add_argument('inputs',nargs='+',help="repeat_plan.json:capture-dir")
a=P.parse_args()
def digest(b):return hashlib.sha256(b).hexdigest()
def image(c,im):
 p=(c/im['file']).resolve();assert p.is_relative_to(c.resolve());b=p.read_bytes()
 assert digest(b)==im['sha256'] and len(b)==im['bytes']
 return {**im,"data":'data:image/jpeg;base64,'+base64.b64encode(b).decode()}
chapters=[]
for input in a.inputs:
 p,c=map(Path,input.split(':',1));plan=json.loads(p.read_bytes());v=json.loads((c/'visual.json').read_bytes())
 assert v['planSHA256']==digest(p.read_bytes()) and v['browserTraceExact'] and not v['blockedRequests']
 assert v['source']==plan['source']
 for r,q in zip(v['records'],plan['plans'],strict=True):
    assert r['loop']==q['loop'] and r['site']==q['site'] and r['events']==len(q['indices'])
    assert set(row['id'] for row in r['rows']).issubset(q['indices'])
    assert r['assembly']['triangles']==sum(row['triangles'] for row in r['rows'])
    assert r['reps'][0]['id']==r['rows'][0]['id']
    for x in r['reps']:
        row=next(z for z in r['rows'] if z['id']==x['id']);assert x['triangles']==row['triangles']
    chapters.append({**r,'source':v['source'],'excerpt':q['excerpt'],'reps':[image(c,x) for x in r['reps']],
       'assembly':image(c,r['assembly']),'context':image(c,v['context'])})
source_root="https://github.com/Wendystar0628/AI-All-Round-Bench/blob/{rev}/archives/aesthetics/Claude/Opus5.6/秋庭观星画室/submission/"
payload=json.dumps(chapters,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c')
template=Path(__file__).with_name('repeat_lesson.html.in').read_text(encoding='utf-8')
lic=html.escape(Path(__file__).with_name('LICENSE.upstream').read_text(encoding='utf-8'))
a.out.write_text(template.replace('LICENSE_UPSTREAM',lic).replace('/* LESSON */',payload).replace('/* ROOT */',json.dumps(source_root,ensure_ascii=False)),encoding='utf-8')
print('PASS',len(chapters),'chapters',a.out.stat().st_size,'bytes')
