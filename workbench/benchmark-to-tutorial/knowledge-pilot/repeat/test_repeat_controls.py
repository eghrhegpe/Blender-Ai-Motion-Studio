"""Show that matching final geometry does not prove intervening iterations."""
import hashlib,json,shutil,subprocess,tempfile
from pathlib import Path
root=Path(__file__).resolve().parent
cases = {
 "continue-break": """export function build(ctx){
 const b=ctx.batch('test');
 for(let i=0;i<7;i++) {
  if(i===1) continue;
  if(i===3) break;
  b.box(i,0,0,1,1,1);
 }
}""",
 "transient-position-edit": """export function build(ctx){
 const b=ctx.batch('test'); b.box(0,0,0,1,1,1); const orig=b.pos[0];
 for(let i=0;i<2;i++) {
  b.pos[0]=i===0 ? orig+10 : orig;
 }
}"""
}
report={}
for name,code in cases.items():
 with tempfile.TemporaryDirectory() as tmp:
  p=Path(tmp); source=p/'submission';shutil.copytree(root/'submission',source)
  rel='src/scene/loop-control.js';f=source/rel;f.write_text(code); m=json.loads((root/'source-manifest.json').read_bytes())
  m['files'][rel]={'sha256':hashlib.sha256(f.read_bytes()).hexdigest()}; mf=p/'m.json';mf.write_text(json.dumps(m))
  def run(module):
    trace=p/(module+'.json')
    proc=subprocess.run(['node','--experimental-vm-modules',str(root/(module+'.mjs')),str(source),rel,'build',str(trace),str(mf)],capture_output=True)
    if not trace.exists():raise RuntimeError(proc.stderr.decode())
    return proc.returncode,json.loads(trace.read_bytes())
  base,x=run('trace');status,y=run('repeat_trace')
  assert base==0 and x['prefix']['ok'] and x['final']==y['final'] and x['events']==y['events']
  if name=='continue-break':
      assert status==0 and [e['values'] for e in y['iterations']]==[[0],[1],[2],[3]] and [e['before']!=e['after'] for e in y['iterations']]==[True,False,True,False]
  else:
      assert status==2 and [f['reason'] for f in y['prefix']['failures']]==['position prefix rewritten']
  report[name]={'originalEventsEqual':True,'finalEqual':True,'observedIterations':len(y['iterations']),'observedGeometryChanges':sum(a['before']!=a['after'] for a in y['iterations']),'repeatFailures':y['prefix']['failures']}
(root/'repeat-controls.json').write_text(json.dumps(report,indent=2))
print('PASS',json.dumps(report))
