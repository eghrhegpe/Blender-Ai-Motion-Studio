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

# An observed primitive template is a pacing hint, not an equivalent edit
# command/UV claim. Members never cross a historical add receipt.
def _mesh_template(doc,binary,step,*,allow_ring=False):
    """Read ordered native positions + actual triangle indices; do not trust counts alone."""
    import struct
    from arachne_glb_bounds import _binary_payload,_position_rows
    params=step['params'];size=params.get('size');shape=params.get('shape');bevel=params.get('bevel') or 0
    if (shape not in ('cube','cylinder','sphere','cone',*(['ring'] if allow_ring else []))
            or (shape!='ring' and params.get('radius') is not None)
            or not isinstance(size,list) or len(size)!=3
            or not all(type(v) in (int,float) and math.isfinite(v) and v>0 for v in size)
            or not math.isfinite(bevel) or bevel<0
            or (bevel and (shape!='cube' or 2*bevel>=min(size)))):
        return None
    node=doc['nodes'][step['node']]
    scale=node.get('scale',[1,1,1])
    if len(scale)!=3 or any(v<=0 or not math.isfinite(v) for v in scale):return None
    geo=step.get('teaching',{}).get('geometry',{})
    primitives=doc['meshes'][node['mesh']]['primitives']
    if len(primitives)!=1:return None
    p=primitives[0];attrs=p['attributes']
    if (p.get('mode',4)!=4 or 'indices' not in p or 'POSITION' not in attrs
            or sorted(attrs)!=geo.get('attributes')):
        return None
    payload=_binary_payload(doc,binary)
    rows=_position_rows(doc,payload,attrs['POSITION'])
    a=doc['accessors'][p['indices']];v=doc['bufferViews'][a['bufferView']]
    # Only the native tightly packed, integer indexed triangles need recognition.
    width={5121:1,5123:2,5125:4}.get(a.get('componentType'))
    count=a.get('count');offset=v.get('byteOffset',0)+a.get('byteOffset',0)
    if (width is None or a.get('type')!='SCALAR' or a.get('sparse') or a.get('normalized')
            or 'byteStride' in v or v.get('buffer')!=0 or type(count) is not int
            or count<=0 or count%3 or offset%width or offset<0
            or a.get('byteOffset',0)+count*width>v['byteLength'] or offset+count*width>len(payload)
            or count//3!=geo.get('triangles') or len(rows)!=geo.get('vertexCount')):
        return None
    indices=tuple(x[0] for x in struct.iter_unpack({1:'<B',2:'<H',4:'<I'}[width],payload[offset:offset+count*width]))
    if max(indices)>=len(rows):return None
    # Bind also native logical face/vertex grouping, not just triangle counts.
    topo=compact([indices,p.get('extras',{}).get('arachneFaceGroups'),
                 doc['accessors'][attrs['POSITION']].get('extras',{}).get('arachneVertexGroups')])
    topology=hashlib.sha256(topo.encode()).hexdigest()
    points=[[x*scale[k] for k,x in enumerate(row)] for row in rows]
    if any(abs(fn(row[k] for row in points)-sign*size[k]/2)>max(1e-7,size[k]*2e-6)
           for k in range(3) for fn,sign in ((min,-1),(max,1))):return None
    if shape=='ring':
        # Verify all four actual inner/outer top/bottom bands. Retain ordered
        # angular positions and topology, not only a radius or a part name.
        inner=params.get('radius');outer=size[0]/2;tol=max(1e-7,max(size)*2e-6)
        if (type(inner) not in (int,float) or not math.isfinite(inner)
                or abs(size[0]-size[2])>tol or inner<=tol or outer-inner<=2*tol
                or bevel or size[1]<=2*tol):
            return None
        template=[];bands=set()
        for x,y,z in points:
            rad=math.hypot(x,z)
            rband=min((inner,outer),key=lambda r:abs(rad-r))
            if abs(rad-rband)>tol or abs(abs(y)-size[1]/2)>tol:return None
            band=(rband==outer,y>0)
            bands.add(band)
            template.append((band,(x/rad,2*y/size[1],z/rad)))
        if len(bands)!=4:return None
        return 'annular-radial-positions',topology,template,[2e-6]*3
    if bevel:
        # A native non-clamped rounded cube's corner offsets depend on its
        # physical bevel, not its aspect ratio. Preserve actual signed offsets,
        # and exclude unsupported rounded profiles rather than force a fit.
        tol=[max(3e-6,2e-7*d/bevel) for d in size]
        displacements=[[((size[k]/2)-abs(x))/bevel for k,x in enumerate(row)] for row in points]
        if any(not -tol[k]<=v<=1+tol[k] for row in displacements for k,v in enumerate(row)):return None
        template=[(tuple(x>0 for x in row),tuple(d)) for row,d in zip(points,displacements)]
        return 'fixed-bevel-corner-offsets',topology,template,tol
    template=[(None,tuple(2*x/size[k] for k,x in enumerate(row))) for row in points]
    return 'dimension-normalized-positions',topology,template,[2e-6]*3

def _same_template(a,b):
    if a[:2]!=b[:2] or len(a[2])!=len(b[2]):return False
    tol=[x+y for x,y in zip(a[3],b[3])]
    return all(sa==sb and all(abs(x-y)<=t for x,y,t in zip(pa,pb,tol))
               for (sa,pa),(sb,pb) in zip(a[2],b[2]))

def primitive_templates(spec,doc,binary,start,end,*,exclude=(),allow_ring=False):
    """Same-receipt parameterized construction families, even when interleaved.
    Only match actual indexed geometry to one anchor template (not transitive
    chaining), so one altered member cannot erase a distinct construction.
    """
    candidates=collections.defaultdict(list)
    steps=spec['steps']
    for i in range(start,end+1):
        if i in exclude:continue
        st=steps[i-1];p=st['params'];prov=st.get('provenance',{})
        if not all(type(prov.get(k)) is int for k in ('batch','historicalRevision','row')):continue
        if len(p.get('rotation',[]))!=3 or not all(math.isfinite(x) for x in p['rotation']):continue
        # Geometry scope is verified by native source/GLB binding in the caller.
        fields={k:v for k,v in p.items() if k not in ('name','material','size','position','rotation')
                and not (allow_ring and k=='radius' and p.get('shape')=='ring')}
        tpl=_mesh_template(doc,binary,st,allow_ring=allow_ring)
        if tpl is None:continue
        key=compact([st['chapter'],prov['batch'],prov['historicalRevision'],fields,tpl[:2]])
        for cluster in candidates[key]:
            if _same_template(tpl,cluster[0]):
                cluster[1].append(i)
                break
        else:candidates[key].append((tpl,[i]))
    result=[]
    for clusters in candidates.values():
        for tpl,ids in clusters:
            # Parameter variation needs >=5 evidence-backed members; exact
            # size already verified against the source vertices needs >=3.
            def dimensions(i):
                p=steps[i-1]['params']
                return compact([p['size'],p['radius']]) if tpl[0]=='annular-radial-positions' else compact(p['size'])
            if len(ids)<(3 if len({dimensions(i) for i in ids})==1 else 5):continue
            reps={ids[0],ids[-1]};seen=set()
            for i in ids:
                p=steps[i-1]['params'];dims=p['size']
                # Protect the first material and first dimensional-axis ordering
                # even when the broad construction family shares the template.
                for value in (('material',compact(p.get('material'))),
                              ('axisOrder',tuple(sorted(range(3),key=lambda k:(dims[k],k))))):
                    if value not in seen:seen.add(value);reps.add(i)
            for name in ('size','rotation'):
                for axis in range(3):
                    for fn in (min,max):reps.add(fn(ids,key=lambda i:steps[i-1]['params'][name][axis]))
            if tpl[0]=='annular-radial-positions':
                for fn in (min,max):
                    reps.add(fn(ids,key=lambda i:steps[i-1]['params']['radius']))
                    reps.add(fn(ids,key=lambda i:steps[i-1]['params']['size'][0]/2-steps[i-1]['params']['radius']))
            if len(reps)==len(ids):continue
            result.append({'steps':ids,'protectedSteps':sorted(reps),'geometryMode':tpl[0],
                           'topologySha256':tpl[1],'batch':steps[ids[0]-1]['provenance']['batch']})
    return sorted(result,key=lambda g:g['steps'][0])

if __name__=='__main__':
    for f in sys.argv[1:]:
        p=Path(f);spec=json.loads(p.read_text());result=derive(spec)
        print(json.dumps(result,ensure_ascii=False))
