"""Reproduce the N21 first-chapter proof-only observation sampling plan.
Usage: python derive-layout-sampling.py [--repo path] [--steps path] [--out path]
Use the pinned checkout. Does not alter the source, repository, or release.
"""
import argparse, hashlib,json,collections,sys,subprocess
from pathlib import Path
P=argparse.ArgumentParser(description=__doc__)
base=Path(__file__).resolve().parent
P.add_argument('--repo',type=Path,default=base.parent/'repo')
P.add_argument('--steps',type=Path,default=base/'steps.json')
P.add_argument('--out',type=Path,default=base/'layout-proof-sampling.json')
args=P.parse_args()
MASTER='001b0a705910b27575176a5d774826275b74f190'
assert subprocess.check_output(['git','-C',str(args.repo),'rev-parse','HEAD'],text=True).strip()==MASTER
sys.dont_write_bytecode=True
sys.path.insert(0,str(args.repo/'scripts'))
from arachne_director_semantics import derive, compact
p=args.steps;raw=p.read_bytes();spec=json.loads(raw);S=spec['steps'];d=derive(spec)
G=[]
def common(ids):
 reasons=collections.defaultdict(set)
 reasons[ids[0]].add('first source state in proven layout')
 reasons[ids[-1]].add('complete proven layout')
 seen=set()
 for k,i in enumerate(ids):
  q=S[i-1];m=compact(q['params'].get('material'))
  if m not in seen:seen.add(m);reasons[i].add('first occurrence of material')
  if k==0 or q['provenance']['batch']!=S[ids[k-1]-1]['provenance']['batch']:reasons[i].add('original batch entry')
  if k==len(ids)-1 or q['provenance']['batch']!=S[ids[k+1]-1]['provenance']['batch']:reasons[i].add('original batch completion')
 return reasons
def emit(ids,reasons,proof,kind):
 assert ids==list(range(ids[0],ids[-1]+1))
 reps=sorted(reasons)
 sampled=set(reps)
 for a,b in zip(reps,reps[1:]):
  for i in range(a+8,b,8):sampled.add(i)
 sampled=sorted(sampled)
 omitted=[i for i in ids if i not in sampled]
 assert all(b-a<=8 for a,b in zip(sampled,sampled[1:]))
 entries=[dict(step=i,kind='representative' if i in reasons else 'growth-checkpoint',why=sorted(reasons[i]) if i in reasons else ['original fixed-film state, max eight steps since previous sample']) for i in sampled]
 G.append(dict(kind=kind,sourceStart=ids[0],sourceEnd=ids[-1],count=len(ids),proof=proof,retainedRepresentatives=reps,samplingEntries=entries,omittedInSummaryOnly=omitted))
for g in d['groups']:
 L=g['layout'];ids=list(range(g['start'],g['end']+1));axis='XYZ'.index(L['alongAxis']);rowaxis='XYZ'.index(L['rowAxis']);reasons=common(ids)
 for i in L['repSteps']:reasons[i].add('master layout representative')
 lens=[S[i-1]['params']['size'][axis] for i in ids]
 for k,v in [('minimum measured length',min(lens)),('maximum measured length',max(lens))]:reasons[ids[lens.index(v)]].add(k)
 seen=set()
 for i,v in sorted(zip(L['firstSteps'],L['firstLengthsM'])):
  if v not in seen:seen.add(v);reasons[i].add('first different first-joint length')
 row=lambda i:round(S[i-1]['params']['position'][rowaxis],8)
 for i in ids:
  if row(i)==row(ids[0]):reasons[i].add('first complete arrangement row')
 emit(ids,reasons,g,'variable-length staggered rows')
for g in d['exactGrids']:
 ids=g['steps'];reasons=common(ids);a,b=map('XYZ'.index,g['axes']);pos={i:S[i-1]['params']['position'] for i in ids};x=pos[ids[0]]
 for axis,other in ((a,b),(b,a)):
  candidates=[i for i in ids if i!=ids[0] and abs(pos[i][other]-x[other])<1e-7]
  if candidates:reasons[min(candidates,key=lambda i:(abs(pos[i][axis]-x[axis]),i))].add('first actual nearest grid neighbor on '+'XYZ'[axis])
 emit(ids,reasons,g,'exact occupied rectangular grid')
G.sort(key=lambda x:x['sourceStart'])
covered={i for g in G for i in range(g['sourceStart'],g['sourceEnd']+1)}
unknown=[i for i in range(1,185) if i not in covered]
seq=[dict(step=i,kind='unclassified-preserved',why=['outside certified layout; no sampling']) for i in unknown]+[e for g in G for e in g['samplingEntries']]
seq.sort(key=lambda x:x['step']);assert len(seq)==len({e['step'] for e in seq});assert unknown==[1,179,180,181,182,183,184]
for i,e in enumerate(seq):
 prev=seq[i-1]['step'] if i else 0
 e['sourceStepsCoveredSincePrevious']=list(range(prev+1,e['step']+1))
 assert all(j in covered for j in e['sourceStepsCoveredSincePrevious'][:-1])
out=dict(schema='layout-observation-proof-sampling-v1',sourceStepsSha256=hashlib.sha256(raw).hexdigest(),master=MASTER,sourceRange=[1,184],layoutEvidenceScope='native steps params, registered original mesh attributes/count and world positions; not independent vertex congruence or GUI route',scope='watching summary only; source fixed film and all steps retained; no full release claim',maxGrowthCheckpointInterval=8,groups=G,unclassifiedPreserved=unknown,sampledSequence=seq,sourceStateCount=184,sampledCount=len(seq),omittedCount=184-len(seq))
dst=args.out;dst.write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n');print('SAMPLE COUNTS',collections.Counter(e['kind'] for e in seq));print(dst)
