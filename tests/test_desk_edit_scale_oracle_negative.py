"""Actual desk export mutation controls for the independent edit-S oracle."""
from __future__ import annotations
import argparse,copy,json
from pathlib import Path
if __package__:
    from .audit_desk_edit_scale import audit, EDIT_S
else:
    from audit_desk_edit_scale import audit, EDIT_S
def run(course,mesh,top):
    good=audit(course,mesh,top);cases=[]
    def negative(label,mutate):
        C,M,T=copy.deepcopy((course,mesh,top));mutate(C,M,T)
        try:audit(C,M,T)
        except AssertionError as exc:cases.append({'case':label,'rejected':True,'reason':str(exc)})
        else:raise AssertionError('negative escaped: '+label)
    for r in good['steps']:
        i=r['step'];k='XYZ'.index(r['axis']);f=r['factor']
        def wrong_pivot(C,M,T,i=i,k=k,f=f):
            # Wrong pivot P=+0.10 m produces constant translation (1-f)*P.
            # Preserve topology and face-corner endpoint agreement deliberately.
            delta=(1-f)*.1;pool,snaps=M;obj=snaps[i][-1];key=obj[0]+'-wrong-pivot';pool[key]=copy.deepcopy(pool[obj[0]]);obj[0]=key
            for p in pool[key]:p[k]+=delta
            for p in T[i-1]['v']:p[k]+=delta
        negative(f'step {i} coherent wrong-pivot translation',wrong_pivot)
        def wrong_selection(C,M,T,i=i):
            for q in (T[i-2],T[i-1]):q['sel'][0].pop()
        negative(f'step {i} partial selection contradicts moved vertices',wrong_selection)
        if r['unchangedBystanders']:
            n=r['unchangedBystanders'][0]
            def wrong_bystander(C,M,T,i=i,n=n):
                obj=next(o for o in M[1][i] if o[4]==n);obj[1][0]+=.001
            negative(f'step {i} spectator translation',wrong_bystander)
    def wrong_alias(C,M,T):
        pool,snaps=M;obj=next(o for o in snaps[39] if o[4]=='左后桌腿');key=obj[0]+'-detach';pool[key]=copy.deepcopy(pool[obj[0]]);obj[0]=key
    negative('step39 split existing linked leg with identical geometry',wrong_alias)
    return {'negativeControls':len(cases),'rejected':len(cases),'cases':cases}
def main():
    p=argparse.ArgumentParser();p.add_argument('course',type=Path);p.add_argument('export',type=Path);a=p.parse_args()
    print(json.dumps(run(json.loads(a.course.read_bytes()),json.loads((a.export/'mesh.json').read_bytes()),json.loads((a.export/'topology.json').read_bytes())),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
