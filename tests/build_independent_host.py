"""Make a source-bound verification manifest from actual raw files and an independently produced compiler timeline."""
import argparse,json,hashlib
from pathlib import Path
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    p=argparse.ArgumentParser();p.add_argument('--raw',type=Path,required=True);p.add_argument('--export',type=Path,required=True);p.add_argument('--compiler',type=Path,required=True);p.add_argument('--repo',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    m=json.loads((a.raw/'manifest.json').read_bytes());ti={q['frame']:q for q in json.loads((a.compiler/'compiler-timeline.json').read_bytes())['samples']}
    files={'courseBytes':a.export/'shelf.json','compiledBytes':a.compiler/'compiled_steps.json','meshBytes':a.export/'output/shelf/mesh.json','topologyBytes':a.export/'output/shelf/topology.json','rendererBytes':a.repo/'engine/film.py','sceneBytes':a.repo/'engine/scene.py','lessonIrBytes':a.repo/'engine/lesson_ir.py'}
    expected={'software':'Blender',**{k.replace('Bytes','Sha256'):sha(v) for k,v in files.items()}};frames=[]
    for r in m['frames']:
     n=r['frame'];f=json.loads((a.raw/r['evidence']).read_bytes());q=ti[n]
     assert q['stepIndex']==f['step']['index'] and q['snapshotIndex']==f['snapshotIndex'] and abs(q['phase']-f['actualPhase'])<1e-8, (n,q,f['actualPhase'])
     for k in ('frame','local','fps','cueIndex','cueText','sceneTime'):assert q[k]==f['timing'][k],(n,k,q[k],f['timing'][k])
     frames.append({'frame':n,'expected':{'stepIndex':q['stepIndex'],'timing':q,'factsSha256':r['evidenceSha256'],'rawSha256':r['rawSha256'],'compiledStepSha256':sha(a.raw/('frame-%06d.compiled-step.json'%n))}})
    a.out.write_text(json.dumps({'files':{k:str(v.resolve()) for k,v in files.items()},'expected':expected,'frames':frames},indent=2))
    print(len(frames),'independently timed capture entries')

if __name__=='__main__':main()
