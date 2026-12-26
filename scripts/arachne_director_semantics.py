"""Derive repeatable teaching facts from original numeric native records.
No object-name parsing, historical keys, model generation, or GUI claims.
"""
import json, hashlib, math, collections, sys
from pathlib import Path

def canon(v):
    if isinstance(v,float):return round(v,8)
    if isinstance(v,list):return [canon(x) for x in v]
    if isinstance(v,dict):return {k:canon(x) for k,x in v.items()}
    return v

def compact(v):return json.dumps(canon(v),sort_keys=True,ensure_ascii=False)

def families(steps):
    """Consecutive axial cube families: same two dimensions, operation fields
    and mesh evidence. Dimensions must be real; rotations are fixed and zero.
    Layout recognition can cross a *visual* batch boundary, not claim one command.
    """
    groups=collections.defaultdict(list)
    for i,s in enumerate(steps):
        p=s['params'];g=s.get('teaching',{}).get('geometry',{})
        if p.get('shape')!='cube' or not all(k in g for k in ('vertexCount','triangles','attributes')):continue
        size=p.get('size');pos=p.get('position')
        if not isinstance(size,list) or len(size)!=3 or not isinstance(pos,list) or len(pos)!=3:continue
        if not all(math.isfinite(v) for v in size+pos) or min(size)<=0 or any(p.get('rotation',[0,0,0])):continue
        other={k:v for k,v in p.items() if k not in ('name','size','position','material')}
        for axis in range(3):
            fixed=[(j,size[j]) for j in range(3) if j!=axis]
            # Same cross section and topology; no material or name equivalence.
            key=compact([s['chapter'],axis,fixed,other,{k:g[k] for k in ('vertexCount','triangles','attributes')}])
            groups[key].append(i)
    runs=[]
    for key,idxs in groups.items():
        run=[]
        for i in idxs:
            if run and i!=run[-1]+1:
                if len(run)>=5:runs.append((key,run))
                run=[]
            run.append(i)
        if len(run)>=5:runs.append((key,run))
    # Unique longest group selected for each overlapping span; ties are ambiguous.
    selected=[];claimed=set()
    for key,run in sorted(runs,key=lambda x:-len(x[1])):
        if claimed.intersection(run):continue
        chapter,axis,fixed,_,_=json.loads(key)
        if any(other==run and otherkey!=key for otherkey,other in runs):
            # Identical sizes may fit more than one axis. Not a unique variable-length family.
            continue
        sizes=[steps[i]['params']['size'][axis] for i in run]
        if max(sizes)-min(sizes)<1e-6:continue
        rows=collections.defaultdict(list)
        otheraxes=[j for j in range(3) if j!=axis]
        best=None
        for row_axis in otheraxes:
            flat=next(j for j in otheraxes if j!=row_axis)
            if max(steps[i]['params']['position'][flat] for i in run)-min(steps[i]['params']['position'][flat] for i in run)>1e-6:continue
            byrow=collections.defaultdict(list)
            for i in run:byrow[round(steps[i]['params']['position'][row_axis],8)].append(i)
            if len(byrow)<3 or min(map(len,byrow.values()))<2:continue
            ordered=sorted(byrow.items())
            horizontal_gaps=[b[0]-a[0]-steps[a[1][0]]['params']['size'][row_axis] for a,b in zip(ordered,ordered[1:])]
            along_gaps=[]
            for _,ids in ordered:
                ids.sort(key=lambda i:steps[i]['params']['position'][axis])
                for a,b in zip(ids,ids[1:]):
                    p,q=steps[a]['params'],steps[b]['params']
                    along_gaps.append(q['position'][axis]-q['size'][axis]/2-p['position'][axis]-p['size'][axis]/2)
            if not along_gaps or min(horizontal_gaps+along_gaps)<-1e-6 or max(horizontal_gaps+along_gaps)-min(horizontal_gaps+along_gaps)>2e-6:continue
            first_sizes=[steps[ids[0]]['params']['size'][axis] for _,ids in ordered]
            period=next((k for k in range(1,len(first_sizes)//2+1)
                         if all(abs(t-first_sizes[j%k])<1e-6 for j,t in enumerate(first_sizes))),None)
            first_ids=[ids[0]+1 for _,ids in ordered]
            def interval(i):
                p=steps[i]["params"]
                return p["position"][axis]-p["size"][axis]/2,p["position"][axis]+p["size"][axis]/2
            starts=[interval(ids[0])[0] for _,ids in ordered];ends=[interval(ids[-1])[1] for _,ids in ordered]
            joints=[interval(ids[0])[1] for _,ids in ordered]
            stagger=max(starts)-min(starts)<2e-6 and max(ends)-min(ends)<2e-6 and all(abs(b-a)>2e-6 for a,b in zip(joints,joints[1:]))
            # Spatial order is not chronology. Keep the first occurrence of each
            # initial length, include the first actual operation, and ensure two reps.
            ordered_first=sorted(zip(first_ids,first_sizes))
            seen_lengths=set();reps={run[0]+1}
            for step,length in ordered_first:
                v=round(length,8)
                if v not in seen_lengths and len(reps)<3:
                    seen_lengths.add(v);reps.add(step)
            if len(reps)<2:
                reps.add(next(st for st,_ in ordered_first if st not in reps))
            best={'rowAxis':'XYZ'[row_axis],'alongAxis':'XYZ'[axis],'rows':len(ordered),'gapM':round(sum(horizontal_gaps+along_gaps)/len(horizontal_gaps+along_gaps),8),
                  'rowCounts':[len(ids) for _,ids in ordered],'firstLengthsM':[round(v,8) for v in first_sizes],
                  'firstSteps':first_ids,'period':period,'repSteps':sorted(reps),'staggerFirstJointVerified':stagger,
                  'materialVariants':len({compact(steps[i]["params"].get("material")) for i in run}),
                  'batchIds':sorted({steps[i]['provenance']['batch'] for i in run})}
            break
        if best:
            selected.append({'start':run[0]+1,'end':run[-1]+1,'chapter':chapter,'count':len(run),'crossSectionM':fixed,'layout':best})
            claimed.update(run)
    return sorted(selected,key=lambda x:x['start'])

def exact_grids(steps):
    # Same geometry parameters and topology, allow distinct materials as explicit palette.
    # Reject non-rectangular occupancy; split spatial discontinuities but not operations.
    groups=collections.defaultdict(list)
    for i,s in enumerate(steps):
        p=s["params"];g=s.get("teaching",{}).get("geometry",{})
        if p.get("shape")!="cube" or any(p.get("rotation",[0,0,0])) or not all(k in g for k in ("vertexCount","triangles","attributes")):continue
        size=p.get("size");loc=p.get("position")
        if not isinstance(size,list) or len(size)!=3 or not isinstance(loc,list) or len(loc)!=3 or min(size)<=0:continue
        if not all(math.isfinite(x) for x in size+loc):continue
        fields={k:v for k,v in p.items() if k not in ("name","position","material")}
        groups[compact([s["chapter"],fields,{k:g[k] for k in ("vertexCount","triangles","attributes")}])].append(i)
    found=[]
    for idxs in groups.values():
        if len(idxs)<9:continue
        # Geometry source remains chronological; report only complete contiguous candidate runs.
        runs=[];r=[]
        for i in idxs:
            if r and i!=r[-1]+1:runs.append(r);r=[]
            r.append(i)
        if r:runs.append(r)
        for r in runs:
            if len(r)<9:continue
            size=steps[r[0]]["params"]["size"]
            pos=[[round(v,8) for v in steps[i]["params"]["position"]] for i in r]
            axes=[j for j in range(3) if len({p[j] for p in pos})>1]
            if len(axes)!=2:continue
            a,b=axes;av=sorted({p[a] for p in pos});bv=sorted({p[b] for p in pos})
            if len(av)<3 or len(bv)<3:continue
            da=[v-u for u,v in zip(av,av[1:])];db=[v-u for u,v in zip(bv,bv[1:])]
            ga=min(da)-size[a];gb=min(db)-size[b]
            if min(ga,gb)<-1e-6 or abs(ga-gb)>2e-6:continue
            # Large separation is a new spatial island, not a claimed separate historical operation.
            def islands(values,delta):
                out=[[values[0]]]
                for u,v in zip(values,values[1:]):
                    if abs(v-u-delta)>2e-6:out.append([])
                    out[-1].append(v)
                return out
            for aa in islands(av,min(da)):
                for bb in islands(bv,min(db)):
                    if min(len(aa),len(bb))<3:continue
                    members=[(i,p) for i,p in zip(r,pos) if p[a] in aa and p[b] in bb]
                    coords={(p[a],p[b]) for _,p in members}
                    if len(members)!=len(aa)*len(bb) or len(coords)!=len(members):continue
                    found.append({"steps":[i+1 for i,_ in members],"axes":"XYZ"[a]+"XYZ"[b],"rows":len(aa),"columns":len(bb),"gapM":round((ga+gb)/2,8),
                                  "dimensionsM":size,"materialVariants":len({compact(steps[i]["params"].get("material")) for i,_ in members}),"batchIds":sorted({steps[i]["provenance"]["batch"] for i,_ in members})})
    return found

def derive(spec):
    ans=families(spec['steps'])
    return {'scene':spec['scene'],'sourceSteps':len(spec['steps']),'groups':ans,'exactGrids':exact_grids(spec['steps']),'guiClaim':False,'source':'native params + mesh attributes + positions; layout inference only'}

if __name__=='__main__':
    for f in sys.argv[1:]:
        p=Path(f);spec=json.loads(p.read_text());result=derive(spec)
        print(json.dumps(result,ensure_ascii=False))
