"""Source-agnostic ranking on measured loop geometry; no labels or source indices as inputs."""
import argparse, hashlib, json, math
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

METHODS={'bb':'盒体','box':'盒体','rock':'岩块','tube':'扫掠','spl':'样条扫掠','lathe':'旋转面','rod':'杆件','plate':'板件','sph':'球面','surf':'曲面','torus':'环体','hoop':'环带','cyl':'柱体','slab':'轮廓挤出','cone':'锥体','one':'组合件','many':'批量对象','dyn':'独立对象','q':'四边形','v':'顶点'}
def digest_bytes(z):return hashlib.sha256(z).hexdigest()
def span(before,after):
    """Conservative renderable evidence: separately contributed visible CPU triangles only."""
    b0={b['id']:b for b in before['batches']}
    o0={o['id'] for o in before['objects']}
    tris,verts=0,0
    for b in after['batches']:
        if b['visible']:
            prev=b0.get(b['id'],{})
            tris+=(b['indices']-prev.get('indices',0))//3
            verts+=b['vertices']-prev.get('vertices',0)
    for o in after['objects']:
        if o['zone']!='scene' or not o['visible'] or o['castOnly'] or o['id'] in o0:continue
        if o['kind'] not in ('indexed','non-indexed'):return None
        r=o['drawRange'];start=r['start'];count=r['count']
        tris+=max(0,min(o['indices']-start,count if count is not None else o['indices']))//3
        verts+=o['vertices']
    return tris,verts
def range_keys(before,after):
    """Per-object/index/vertex boundaries, not aggregate triangle totals."""
    old={b['id']:b for b in before['batches']}
    out=[]
    for b in after['batches']:
        if not b['visible']:continue
        p=old.get(b['id'],{})
        i,v=p.get('indices',0),p.get('vertices',0)
        if b['indices']>i:out.append(('indices',b['id'],i,b['indices']))
        if b['vertices']>v:out.append(('vertices',b['id'],v,b['vertices']))
    seen={o['id'] for o in before['objects']}
    for o in after['objects']:
        if o['zone']=='scene' and o['visible'] and not o['castOnly'] and o['id'] not in seen:
            out.append(('direct',o['id'],0,1))
    return out
def joined_ranges(rows):
    """Monotone disjoint growth only. Overlap isn't a valid nested partition."""
    by_key=defaultdict(list)
    for rank,id,start,end in rows:by_key[rank,id].append((start,end))
    merged=[]
    for (rank,id),seq in sorted(by_key.items()):
        local=[]
        for a,b in sorted(seq):
            if local and a<local[-1][1]:return None
            if local and a==local[-1][1]:local[-1]=(local[-1][0],b)
            else:local.append((a,b))
        merged.extend((rank,id,a,b) for a,b in local)
    return merged
def compressed(ops):
    """Capture executed method order; collapse adjacent duplicated primitive calls."""
    a=[]
    for op in ops:
        if not a or a[-1]!=op:a.append(op)
    return tuple(a)
def describe(methods):
    names=list(dict.fromkeys(METHODS.get(x.split('.')[-1],x.split('.')[-1]) for x in methods))
    return '＋'.join(names[:3])+('等' if len(names)>3 else '') if names else '网格'
def pick(t,limit=3):
    if not t['prefix']['ok']:
        return [], [{'reason':'history_not_prefix_safe','failures':t['prefix']['failures']}]
    loops,its,states=t['loops'],t['iterations'],t['checkpoints']; families=defaultdict(list)
    for a in its:families[a['loop'],tuple(a['sourceStack'])].append(a)
    results=[]
    for (loop,call),records in families.items():
        r=dict(loop=loop,callStack=list(call),indices=[x['id'] for x in records],count=len(records))
        rows=[(x,span(states[x['before']],states[x['after']])) for x in records]
        if any(d is None for _,d in rows):
            results.append(r|dict(reason='unsupported_visible_instance_or_geometry'));continue
        if any(d[0]<0 or d[1]<0 for _,d in rows):
            results.append(r|dict(reason='non_append_delta'));continue
        positive=[(x,d) for x,d in rows if d[0]>0]
        r['visibleIterationIds']=[a['id'] for a,d in positive]
        r['noVisibleIterationIds']=[a['id'] for a,d in rows if d[0]<=0]
        r['positive']=len(positive)
        if len(positive)<2:
            results.append(r|dict(reason='no_visible_geometry' if not positive else 'single_visible_contribution'));continue
        ops=Counter(o for x,d in positive for o in set(x['operations']))
        methods=[x for x,c in sorted(ops.items(),key=lambda y:(-y[1],y[0]))]
        signatures={compressed(x['operations']) for x,d in positive}
        layouts={d for x,d in positive}
        param_slots={}
        for x,d in positive:
            for j,v in enumerate(x['values']):
                if isinstance(v,(int,float,str,bool)) and not isinstance(v,dict):param_slots.setdefault(j,set()).add(v)
        # Never reward a sequential index alone. Varying scalar arguments may be coordinates,
        # not semantic dimensions; their bonus is capped and named explicitly.
        variable=sum(len(v)>1 for v in param_slots.values())
        typ=min(4,len(methods))
        med=median(d[0] for x,d in positive)
        total=sum(d[0] for x,d in positive)
        richness=min(5.0,1.8*math.log10(1+med))+0.65*typ
        diversity=min(2,len(signatures)-1)*.5+min(3,len(layouts)-1)*.48 + min(3,max(0,variable-1))*.28
        count_score=min(1.3,math.log2(len(positive))*.33)
        coverage=len(positive)/len(rows)
        r.update(methods=methods,shapeCountSignatures=len(layouts),operationSignatures=len(signatures),varyingSlots=variable,
                 medianTriangles=med,triangles=total,parts=positive,richness=round(richness,4),
                 score=round(richness+diversity+count_score-0.7*(1-coverage),4),reason='eligible')
        results.append(r)

    # Repeated parent rows and separately repeated children may account for the same
    # exact geometry. Suppress the wrapper only if every emitted child maps to a
    # recorded ancestor and sums cover every ancestral increment. This tests
    # correspondence, not proximity or coincident triangle totals.
    elig=[r for r in results if r['reason']=='eligible']
    ranges=lambda a:range_keys(states[a['before']],states[a['after']])
    for p in elig:
        groups={a['id']:joined_ranges(ranges(a)) for a,d in p['parts']}
        for ch in elig:
            if ch is p or ch['positive']<=p['positive']:continue
            covered=defaultdict(list); unrelated=False
            for a,d in ch['parts']:
                ancestor=a['parent']
                while ancestor is not None and ancestor not in groups:ancestor=its[ancestor]['parent']
                if ancestor is None:
                    unrelated=True;break
                covered[ancestor].extend(ranges(a))
            if not unrelated and {k:joined_ranges(v) for k,v in covered.items()}==groups:
                p.update(reason='redundant_nested_wrapper',representedBy={'loop':ch['loop'],'callStack':ch['callStack']})
                break
    elig=[p for p in elig if p['reason']=='eligible']
    selected=[]; count_used=Counter()
    # Diversity: after showing a method palette, comparable new methods get a chance;
    # geometry that overlaps with an already selected ancestor is never duplicated.
    seen=set()
    ancestor_overlap=lambda a,b: any(contains(x['parent'],b) for x,d in a['parts'])
    def contains(k,b):
        while k is not None:
            if k in b:return True
            k=its[k]['parent']
        return False
    while len(selected)<limit:
        pending=[r for r in elig if r['reason']=='eligible']
        if not pending:break
        p=max(pending,key=lambda r:(r['score']-0.55*count_used[tuple(r['methods'])]+.65*len(set(r['methods'])-seen),r['richness'],-r['loop'],tuple(-i for i in r['callStack'])))
        p['reason']='selected';p['rank']=len(selected)+1
        count_used[tuple(p['methods'])]+=1;seen.update(p['methods'])
        selected.append(p)
        pid={x['id'] for x,d in p['parts']}
        for q in pending:
            if q is p:continue
            qid={x['id'] for x,d in q['parts']}
            if ancestor_overlap(q,pid) or ancestor_overlap(p,qid):q['reason']='overlaps_selected_ancestor_or_child'
    for r in elig:
        if r['reason']=='eligible':r['reason']='below_budget'
    for r in results:r.pop('parts',None)
    return selected,results

def plan(trace,root,limit=3):
    src=trace['source']; source=(root/src['file']).read_bytes();assert digest_bytes(source)==src['sha256']
    selected,receipts=pick(trace,limit)
    plans=[]
    s=source.decode();lines=s.splitlines()
    for p in selected:
        site=trace['loops'][p['loop']]
        method=describe(p['methods'])
        title=f'{method}的重复构造 · {p["positive"]} 次产生可见几何'
        tip=f'保留每次实际迭代。先看第一件可见几何，再对照外包尺寸及摆放。此组有 {p["operationSignatures"]} 种执行方法序列、{p["shapeCountSignatures"]} 种三角面/顶点计数组合；两者不等同于形状分类。'
        # Acorn locations are utf16. Full original source lines avoid mixing Unicode offset conventions.
        plans.append(dict(loop=p['loop'],title=title,site=site,indices=p['indices'],excerpt='\n'.join(lines[site['line']-1:site['endLine']]),autoTip=tip,sourceStack=p['callStack']))
    return dict(source=src,plans=plans,selection={'countAllIterations':len(trace['iterations']),'families':receipts,'budget':limit,'selected':len(selected)})

if __name__=='__main__':
    P=argparse.ArgumentParser(description=__doc__)
    P.add_argument('trace',type=Path);P.add_argument('root',type=Path);P.add_argument('out',type=Path);P.add_argument('--budget',type=int,default=3)
    a=P.parse_args()
    if not 1<=a.budget<=12:P.error('budget must be 1..12')
    p=plan(json.loads(a.trace.read_bytes()),a.root,a.budget)
    a.out.write_text(json.dumps(p,indent=2,ensure_ascii=False)+'\n')
    print([(x['site']['function'],x['site']['line'],x['title']) for x in p['plans']])
