"""Actual shelf export mutations: tests verify the QA oracle itself rejects them."""
import copy,json,sys
from pathlib import Path
if __package__:
    from .audit_shelf_geometry import audit_data
else:
    from audit_shelf_geometry import audit_data

def run(coursefile,root):
    course=json.load(open(coursefile));mesh=json.load(open(root/'mesh.json'));top=json.load(open(root/'topology.json'))
    good=audit_data(course,mesh,top);out=[]
    def bad(label,fn):
        c,m,t=copy.deepcopy((course,mesh,top));fn(c,m,t)
        try:audit_data(c,m,t)
        except AssertionError as e:out.append((label,str(e)))
        else:raise AssertionError('negative passed '+label)
    for row in good['rows']:
        if not row['bystanders']:continue
        i=row['step'];name=row['bystanders'][0]
        def loc(c,m,t,i=i,name=name):
            r=next(x for x in m[1][i] if x[4]==name);r[1][0]+=.001
        def vertex(c,m,t,i=i,name=name):
            r=next(x for x in m[1][i] if x[4]==name);new='qa-mutated-'+str(i)
            m[0][new]=copy.deepcopy(m[0][r[0]]);r[0]=new;m[0][new][0][0]+=.001
        bad(f'step{i} spectator translation',loc)
        bad(f'step{i} spectator face corner',vertex)
    bad('D source / clone swap',lambda c,m,t:(m[1][8][0].__setitem__(4,'右侧板'),m[1][8][1].__setitem__(4,'左侧板')))
    bad('D shared alias instead of independent',lambda c,m,t:m[1][8][-1].__setitem__(0,m[1][8][0][0]))
    bad('D wrong new center',lambda c,m,t:m[1][8][-1][1].__setitem__(0,m[1][8][-1][1][0]+.01))
    def boundary(c,m,t):
        r=t[16];sel=r['sel'][1];sel[0]=next(e for e in range(len(r['e'])) if e not in sel)
    bad('BOUNDARY four edges, one wrong',boundary)
    bad('CLEAR wrong mode',lambda c,m,t:t[18].__setitem__('mode','FACE'))
    bad('CLEAR wrong selected vertex',lambda c,m,t:t[18]['sel'][0].append(0))
    bad('APPLY wrong world geometry',lambda c,m,t:m[1][5][-1][3].__setitem__(0,1.1))
    return {'negativeControls':len(out),'rejected':len(out),'details':out}
if __name__=='__main__':print(json.dumps(run(Path(sys.argv[1]),Path(sys.argv[2])),ensure_ascii=False,indent=2))
