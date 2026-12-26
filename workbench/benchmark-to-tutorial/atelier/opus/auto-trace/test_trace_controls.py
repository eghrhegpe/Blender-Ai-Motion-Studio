"""Run isolated synthetic wrong-history controls with the same native APIs."""
from pathlib import Path
import argparse,json,hashlib,subprocess,shutil
P=argparse.ArgumentParser(description=__doc__);P.add_argument('--source',type=Path,required=True);P.add_argument('--out',type=Path,required=True);a=P.parse_args()
source=a.source.resolve();out=a.out.resolve();assert not out.exists()
here=Path(__file__).resolve().parent;root=out/'submission';root.mkdir(parents=True)
m=json.loads((source.parent/'source-manifest.json').read_bytes())
for name,proof in m['files'].items():
    s=source/name;t=root/name;assert hashlib.sha256(s.read_bytes()).hexdigest()==proof['sha256'];t.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(s,t)
p='src/scene/control.js';dest=root/p;dest.write_bytes((here/'control.js').read_bytes())
b=dest.read_bytes();m['sourceCommit']='synthetic controls (not benchmark source)';m['files'][p]={'sha256':hashlib.sha256(b).hexdigest(),'bytes':len(b)}
manifest=out/'manifest.json';manifest.write_text(json.dumps(m))
cases={'append':None,'rewritePosition':'position prefix rewritten','rewriteIndex':'index prefix rewritten','changedColor':'color prefix rewritten','deleteObject':'mesh deleted','transformObject':'mesh matrixWorld changed'}
summary={}
for name,reason in cases.items():
    f=out/(name+'.json')
    proc=subprocess.run(['node','--experimental-vm-modules',str(here/'trace.mjs'),str(root),p,name,str(f),str(manifest)],capture_output=True,text=True,timeout=60)
    d=json.loads(f.read_bytes())
    assert proc.returncode==(0 if reason is None else 2),proc.stderr
    assert d['prefix']['ok']==(reason is None)
    if reason:assert any(reason in x['reason'] for x in d['prefix']['failures']),d['prefix']
    summary[name]={'returncode':proc.returncode,'prefixOk':d['prefix']['ok'],'failures':d['prefix']['failures']}
(out/'summary.json').write_text(json.dumps(summary,indent=2));print('PASS',len(summary),'actual positive/negative controls')
