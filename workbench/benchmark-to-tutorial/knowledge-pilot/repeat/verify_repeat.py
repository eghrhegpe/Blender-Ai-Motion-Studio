"""Exact base parity and actual source-cut independent first-part oracle."""
import argparse,hashlib,json,shutil,subprocess,tempfile
from pathlib import Path
P=argparse.ArgumentParser(description=__doc__)
P.add_argument("--root",type=Path,default=Path("submission"))
P.add_argument("--out",type=Path,default=Path('independent-proof.json'))
a=P.parse_args();root=a.root.resolve()
def run(src,fn,out,manifest):
 command=['node','--experimental-vm-modules','verify_driver.mjs',str(src),fn[0],fn[1],str(out),str(manifest)]
 subprocess.run(command,check=True)
 return json.loads(out.read_bytes())
files={}
Path("verify_driver.mjs").write_text(Path("trace.mjs").read_text().replace("const transformed=instrument(read(entry),entry);","const transformed={source:read(entry),sites:[]};"))
for tag in ('globe','studio'):
 t=json.loads(Path(tag+'.json').read_bytes());q=json.loads(Path(tag+'-plan.json').read_bytes())
 base=json.loads(Path(tag+'-base.json').read_bytes())
 assert t['source']['dependencies']==base['source']['dependencies']
 for k in ['events','final','flushed','prefix','warnings','animationCallbacks']:assert t[k]==base[k],k
 within=[]
 for plan in q['plans']:
   it=t['iterations'][plan['indices'][0]]
   assert it['before']!=it['after']
   site=plan['site'];path=t['source']['file'];src=(root/path).read_text();pos=site['end']-1
   assert src[pos]=='}','truncated test requires block'
   # This is independent of loop callbacks: return directly after original first
   # iteration, then original unmodified baseline observer flushes actual source
   # arrays. Only extra verification record is the cut source hash.
   cut=src[:pos]+';return;'+src[pos:]
   ref=t["checkpoints"][it['after']]
   with tempfile.TemporaryDirectory() as tmp:
    temp=Path(tmp); dest=temp/'submission';shutil.copytree(root,dest)
    f=dest/path;f.write_text(cut);m=json.loads(Path('source-manifest.json').read_bytes())
    m['files'][path]={'sha256':hashlib.sha256(f.read_bytes()).hexdigest(),'bytes':f.stat().st_size,'origin':'verification only: return at end of first observed iteration'}
    mf=temp/'test-manifest.json';mf.write_text(json.dumps(m))
    result=run(dest,(path,t['source']['export']),temp/'cut-trace.json',mf)
    assert result['final']==ref,site
    within.append(dict(sourceLine=site["line"],sourceColumn=site["column"],state=it["after"],
      triangleCount=result["final"]["renderTriangles"],sha256=m['files'][path]['sha256'],
      testedProperties=['all batches and direct objects','six typed batch attribute arrays and triangle indices','world matrices, visibility, counts']))
 files[tag]=dict(baselineEvents=len(t['events']),verifiedCheckpointCount=len(t['checkpoints']),recordedLoopEntries=len(t['iterations']),originalFinalStateExact=True,independentActualFirstIterationStates=within)
a.out.write_text(json.dumps(files,ensure_ascii=False,indent=2))
print('PASS',a.out)
