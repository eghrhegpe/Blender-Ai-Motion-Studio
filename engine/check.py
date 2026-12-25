"""Check every cue against the actual geometry and projected click coordinates."""
import json
try:
    import numpy as np
except ModuleNotFoundError as exc:
    if exc.name == "numpy":
        raise SystemExit("Missing Python runtime dependency: numpy. Install with: "
                         "python -m pip install --group runtime (or python -m pip install numpy)")
    raise
from topology_math import self_intersections as _self_intersections
from topology_math import orientation_conflicts as _orientation_conflicts
from assembly_contract import check_relations
from form_quality import slice_roundness as _slice_roundness
from form_quality import max_dihedral as _max_dihedral
from film import data, duration, starts, snaps, meshes, matrix
from timeline import FPS, S, events, starts12, stops, state, counts
from pointer import position, target
from scene import out, offsets, R

wire=json.loads((out/'wire.json').read_text(encoding='utf8'))
stacks=json.loads((out/'stacks.json').read_text(encoding='utf8'))

def evaluated_objects(snap):
    """World-space evaluated vertices per object name at a snapshot."""
    result={}
    for key,loc,rot,scale,name in snap:
        v=np.array(wire[key][0],float)
        result[name]=v*scale@matrix(rot).T+loc
    return result

def evaluated_meshes(snap):
    """World-space evaluated vertices and triangle indices per object name at a snapshot."""
    result={}
    for key,loc,rot,scale,name in snap:
        v=np.array(wire[key][0],float)*scale@matrix(rot).T+loc
        raw=wire[key][2]
        tris=np.array([[t[0],t[1],t[2]] for t in raw],dtype=int) if raw else np.zeros((0,3),dtype=int)
        result[name]=(v,tris)
    return result

def ray_hits(verts,tris,origin,direction):
    """Sorted unique positive distances where a world-space ray meets the evaluated triangles."""
    if not len(tris):return []
    d=np.array(direction,float);d/=np.linalg.norm(d)
    o=np.array(origin,float)
    a=verts[tris[:,0]];e1=verts[tris[:,1]]-a;e2=verts[tris[:,2]]-a
    p=np.cross(d,e2)
    det=np.einsum('ij,ij->i',e1,p)
    ok=np.abs(det)>1e-12
    inv=np.zeros_like(det);inv[ok]=1.0/det[ok]
    tvec=o-a
    u=np.einsum('ij,ij->i',tvec,p)*inv
    q=np.cross(tvec,e1)
    v=np.einsum('j,ij->i',d,q)*inv
    t=np.einsum('ij,ij->i',e2,q)*inv
    mask=ok&(u>=-1e-9)&(v>=-1e-9)&(u+v<=1+1e-9)&(t>1e-9)
    out=[]
    for x in np.sort(t[mask]):
        if not out or abs(float(x)-out[-1])>1e-5:out.append(float(x))
    return out

def apply_frame(points,frame):
    """Project world-space points into a declared orthonormal frame (origin + three row axes)."""
    origin=np.array(frame['origin'],float)
    axes=np.array(frame['axes'],float)
    return (points-origin)@axes.T

def mirror_error(points,axis,about=0.):
    """Largest distance from a point mirrored about axis=about to the nearest original point."""
    q=points.copy();q[:,axis]=2*about-q[:,axis]
    worst=0.
    for s in range(0,len(q),128):
        d=q[s:s+128,None,:]-points[None,:,:]
        worst=max(worst,float(np.sqrt((d*d).sum(-1)).min(axis=1).max()))
    return worst

def topology_stats(snap,fields=()):
    """Topology contract stats: components, boundary loops, Euler number, non-manifold,
    degenerate triangles and non-adjacent self intersections of evaluated meshes."""
    result={}
    for key,loc,rot,scale,name in snap:
        verts,edges,tris=wire[key]
        points=np.array(verts,float)*scale@matrix(rot).T+loc
        tri=np.asarray(tris,int)[:,:3] if len(tris) else np.zeros((0,3),int)
        if len(tri):
            a=points[tri[:,0]];b=points[tri[:,1]];c=points[tri[:,2]]
            areas=np.linalg.norm(np.cross(b-a,c-a),axis=1)/2
            degenerate=int(np.count_nonzero(areas<=1e-12))
        else:
            degenerate=0
        parent={}
        def find(x):
            parent.setdefault(x,x)
            while parent[x]!=x:
                parent[x]=parent[parent[x]];x=parent[x]
            return x
        def union(a,b):
            a=find(a);b=find(b)
            if a!=b:parent[b]=a
        incidence={}
        for tri_row in tris:
            a,b,c=tri_row[:3]
            for x in (a,b,c):find(x)
            union(a,b);union(b,c)
            for e in ((a,b),(b,c),(c,a)):
                e=(e[0],e[1]) if e[0]<e[1] else (e[1],e[0])
                incidence[e]=incidence.get(e,0)+1
        used=set(parent)
        components=len({find(x) for x in used}) if used else 0
        boundary=[e for e,count in incidence.items() if count==1]
        nonmanifold=sum(1 for count in incidence.values() if count>2)
        bparent={}
        def bfind(x):
            bparent.setdefault(x,x)
            while bparent[x]!=x:
                bparent[x]=bparent[bparent[x]];x=bparent[x]
            return x
        def bunion(a,b):
            a=bfind(a);b=bfind(b)
            if a!=b:bparent[b]=a
        degree={}
        for a,b in boundary:
            bfind(a);bfind(b);bunion(a,b)
            degree[a]=degree.get(a,0)+1;degree[b]=degree.get(b,0)+1
        if any(d!=2 for d in degree.values()):
            raise ValueError(f'{name} boundary is not a set of closed loops')
        boundaries=len({bfind(x) for x in bparent})
        euler=len(used)-len(incidence)+len(tris)
        stats=dict(components=components,boundaries=boundaries,
                   nonmanifold_edges=nonmanifold,euler=euler,
                   degenerate_faces=degenerate,
                   orientation_conflicts=_orientation_conflicts(tri))
        if 'self_intersections' in fields:
            stats['self_intersections']=_self_intersections(points,tri)
        result[name]=stats
    return result

def check_chapter(c,index):
    """Assert chapter-level geometry outcomes on the evaluated snapshot after its last step."""
    exp=R[c].get('expect')
    relations=R[c].get('relations')
    if not exp and not relations:return
    if relations:
        check_relations(c+1,relations,evaluated_meshes(snaps[index+1]))
    if not exp:return
    objects=evaluated_objects(snaps[index+1])
    fields={key for spec in exp.values() for key in spec.get('topology',{})}
    topologies=topology_stats(snaps[index+1],fields) if fields else {}
    for name,spec in exp.items():
        if name not in objects:raise ValueError(f'Chapter {c+1} expect: missing object {name}')
        fr=spec.get('frame')
        w=apply_frame(objects[name],fr) if fr else objects[name]
        lo=w.min(0);hi=w.max(0);size=hi-lo;center=(lo+hi)/2
        tol=spec.get('tol',0.01)
        if 'size' in spec and np.any(np.abs(size-np.array(spec['size'],float))>tol):
            raise ValueError(f'Chapter {c+1} {name} size {np.round(size,4).tolist()} != expected {spec["size"]} (tol {tol})')
        if 'center' in spec and np.any(np.abs(center-np.array(spec['center'],float))>tol):
            raise ValueError(f'Chapter {c+1} {name} center {np.round(center,4).tolist()} != expected {spec["center"]} (tol {tol})')
        if 'symmetric' in spec:
            about=spec.get('about',[0,0,0])
            for ax in spec['symmetric']:
                i='XYZ'.index(ax);err=mirror_error(w,i,about[i])
                if err>0.005:
                    raise ValueError(f'Chapter {c+1} {name} not symmetric about {ax}={about[i]:g}: max mirror error {err:.4f} m')
        if 'waist' in spec:
            q=spec['waist'];a='XYZ'.index(q['across']);b='XYZ'.index(q['along'])
            at=float(q['at']) if 'at' in q else float(center[a])
            band=np.abs(w[:,a]-at)<=0.01*size[a]
            if not band.any():raise ValueError(f'Chapter {c+1} {name} waist: no vertices in central slice')
            ratio=float((w[band,b].max()-w[band,b].min())/size[b]);tolq=q.get('tol',0.02)
            if abs(ratio-q['ratio'])>tolq:
                raise ValueError(f'Chapter {c+1} {name} waist ratio {ratio:.4f} != expected {q["ratio"]} (tol {tolq})')
        if 'topology' in spec:
            for key,want in spec['topology'].items():
                got=topologies[name][key]
                if got!=want:
                    raise ValueError(f'Chapter {c+1} {name} topology.{key} {got} != expected {want}')
        if 'form' in spec:
            v,t=evaluated_meshes(snaps[index+1])[name]
            if fr:v=apply_frame(v,fr)
            for j,item in enumerate(spec['form'].get('roundness',[])):
                label=item.get('name') or f'#{j+1}'
                got=_slice_roundness(v,t,item['axis'],item['at'])
                if got['roundness']>item['max']:
                    raise ValueError(f'Chapter {c+1} {name} form.roundness {label} {got["roundness"]:.5f} > {item["max"]} (axis {item["axis"]}={item["at"]:g}, radius {got["radius"]:.4f}, points {got["points"]})')
            for j,item in enumerate(spec['form'].get('smooth',[])):
                label=item.get('name') or f'#{j+1}'
                got,count=_max_dihedral(v,t,item['box'])
                if got>item['max_dihedral']:
                    raise ValueError(f'Chapter {c+1} {name} form.smooth {label} max dihedral {got:.2f}° > {item["max_dihedral"]}° (edges {count}, box {item["box"]})')
        if 'notch' in spec:
            q=spec['notch'];a='XYZ'.index(q['across']);b='XYZ'.index(q['along']);tolq=q.get('tol',0.02)
            depths=[]
            if 'center' in q:
                # One-sided ribbon: read the notch at an explicit bottom centre instead of mirror halves.
                split=float(q['center'])
                low=float(w[:,b].min());high=float(w[:,b].max())
                slab=w[w[:,b]<=low+0.2*(high-low)]
                span=float(slab[:,a].max()-slab[:,a].min()) if len(slab) else 0.0
                if span<=0:raise ValueError(f'Chapter {c+1} {name} notch: empty bottom slab')
                middle=slab[np.abs(slab[:,a]-split)<=0.03*span]
                if not len(middle):raise ValueError(f'Chapter {c+1} {name} notch: no vertices near center {split:g}')
                depths.append(float(middle[:,b].min()-low))
            else:
                for mask in (w[:,a]<center[a],w[:,a]>=center[a]):
                    half=w[mask]
                    if not len(half):raise ValueError(f'Chapter {c+1} {name} notch: half is empty')
                    low=half[:,b].min();high=half[:,b].max()
                    slab=half[half[:,b]<=low+0.2*(high-low)]
                    alo,ahi=slab[:,a].min(),slab[:,a].max();mid=(alo+ahi)/2
                    if ahi-alo<=0:raise ValueError(f'Chapter {c+1} {name} notch: empty bottom slab')
                    middle=slab[np.abs(slab[:,a]-mid)<=0.1*(ahi-alo)]
                    depths.append(float(middle[:,b].min()-low))
            if any(abs(d-q['depth'])>tolq for d in depths):
                raise ValueError(f'Chapter {c+1} {name} notch depth {[round(d,4) for d in depths]} != expected {q["depth"]} (tol {tolq})')

        if 'modifiers' in spec:
            stack=next((mods for obj,mods in stacks[index+1] if obj==name),None)
            if stack!=spec['modifiers']:
                raise ValueError(f'Chapter {c+1} {name} modifiers {stack} != expected {spec["modifiers"]}')
        if 'rays' in spec:
            v,t=evaluated_meshes(snaps[index+1])[name]
            if fr:v=apply_frame(v,fr)
            for j,ray in enumerate(spec['rays']):
                label=ray.get('name') or f'#{j+1}'
                tol=ray.get('tol',tol)
                hits=ray_hits(v,t,ray['from'],ray['dir'])
                expected=sorted(float(x) for x in ray['hits'])
                if len(hits)!=len(expected) or any(abs(a-b)>tol for a,b in zip(hits,expected)):
                    raise ValueError(f'Chapter {c+1} {name} ray {label} hits {[round(x,4) for x in hits]} != expected {expected} (tol {tol})')

def check_visibility(index,frame):
    """The hovered edge must not be hidden behind another triangle."""
    from film import camera
    from pointer import viewtime
    from overlay import topo
    _,q=state(index,frame)
    rows=data(starts[index]+q*duration(S[index]['op'])/2)[2]
    basis=np.array(camera(viewtime(index,frame,q)))
    point=topo[index]['target']
    allrows=np.vstack(rows)
    tris=allrows[:,:3].reshape(-1,3,3)
    tri_tag=allrows[:,6].reshape(-1,3)[:,0]
    # 同一物体只容差 5 厘米（实体化薄壳包住控制笼、细分求值面略缩）；别的物体仍按 0.1 毫米判遮挡
    owner=tri_tag[np.linalg.norm(allrows[:,:3]-point,axis=1).argmin()//3]
    tri=((tris-point)@basis.T)
    x,y,z=tri.transpose(2,0,1)
    areas=x*np.roll(y,-1,axis=1)-y*np.roll(x,-1,axis=1)
    det=areas.sum(axis=1)
    inside=(abs(det)>1e-9)&((areas.min(axis=1)>=-1e-8)|(areas.max(axis=1)<=1e-8))
    depth=(np.roll(areas[inside],-1,axis=1)*z[inside]).sum(axis=1)/det[inside]
    tol=0.005 if S[index]['op'] in ('RING','FLOOP','FADD') else 1e-4
    limit=np.where(tri_tag[inside]==owner,0.05,tol)
    if np.any(depth>limit):
        bad=np.nonzero(depth>limit)[0]
        raise ValueError(f'Hidden target in step {index+1}: change near or view (target={np.round(point,3).tolist()}, blockers={[(int(tri_tag[inside][k]),round(float(depth[k]),3)) for k in bad[:4]]}, owner={int(owner)})')

def check_selection_span(index, before, after, ratios):
    """Check an independently declared world-axis span ratio of the same edited selection."""
    message = f"step {index+1}: selection world span ratio"
    if (not isinstance(ratios, dict) or not ratios or
            any(axis not in ("X", "Y", "Z") or type(ratio) not in (int, float)
                or not np.isfinite(ratio) or ratio <= 0 for axis, ratio in ratios.items())):
        raise ValueError(f"{message}: expected positive ratios by world axis")
    selected = sorted(before["sel"][0]) if before else []
    if (not after or not selected or selected != sorted(after["sel"][0]) or
            len(before["v"]) != len(after["v"]) or before["f"] != after["f"]):
        raise ValueError(f"{message}: expected the same nonempty edit selection and topology")
    old = np.ptp(np.asarray(before["v"])[selected], axis=0)
    new = np.ptp(np.asarray(after["v"])[selected], axis=0)
    for axis, expected in ratios.items():
        j = "XYZ".index(axis)
        if not np.isfinite(old[j]) or old[j] <= 1e-6:
            raise ValueError(f"{message}: {axis} has no measurable initial span")
        actual = new[j] / old[j]
        if not np.isclose(actual, expected, rtol=1e-4, atol=1e-6):
            raise ValueError(f"{message}: {axis} expected {expected:g}, measured {actual:g}")


cursor = 0
for i, row in enumerate(events):
    op = S[i]['op']
    if "selection_world_span_ratio" in S[i]["expect"]:
        if op != "S" or not S[i]["in_edit"] or i == 0:
            raise ValueError(f"step {i+1}: selection world span ratio requires an edit-mode scale")
        from overlay import topo
        check_selection_span(i, topo[i-1], topo[i], S[i]["expect"]["selection_world_span_ratio"])
    if op in ('CUT','EDGE','LOOP','RING','VERT','FACE','FLOOP','FADD'):
        check_visibility(i,row[0].frame if op=='CUT' else row[-1].frame)
    for cue in row:
        f = round(stops[cursor]*FPS)-starts12[i]
        cursor += 1
        shown, q = state(i,f)
        assert shown == cue and f >= cue.frame+cue.travel, (i,f,cue)
        if '左键' in cue.text or cue.text.startswith('单击'):
            np.testing.assert_allclose(position(starts12[i]+cue.frame),target(i,cue.frame))
    if op=='CHECKER':
        from overlay import topo
        n=int(S[i]['args'][0]) if S[i].get('args') else 2
        prev_n=len(topo[i-1]['sel'][0]); cur_n=len(topo[i]['sel'][0])
        assert prev_n%n==0 and cur_n==prev_n//n>0, (i,n,prev_n,cur_n)
        assert not topo[i]['sel'][1] and not topo[i]['sel'][2]
    if op=='SPLIT':
        from overlay import topo
        assert len(snaps[i+1])==len(snaps[i])+1 and len(topo[i]['f'])<len(topo[i-1]['f'])
    if op in ('CUT','BOUNDARY','LOOP','VERT','EDGE','RING','FLOOP','FADD','DUPE','SEP','TS','PG','PGF','CREASE','BEVEL','SUBDIVIDE','I','E','FILL','DELETE_FACE','BRIDGE') or (op in ('S','PS') and S[i]['in_edit']):
        from overlay import topo,editstate
        rec=topo[i]
        if op in ('RING','FLOOP','FADD'):
            expected=S[i].get('expect') or {}
            if op=='RING':
                assert rec['mode']=='EDGE' and len(rec['sel'][1])>0
                if 'edges' in expected:assert len(rec['sel'][1])==expected['edges']
            else:
                assert rec['mode']=='FACE' and len(rec['sel'][2])>0
                if 'faces' in expected:assert len(rec['sel'][2])==expected['faces']
                if op=='FADD':assert len(rec['sel'][2])>len(topo[i-1]['sel'][2])
        if op=='DUPE':
            assert len(rec['e'])>len(topo[i-1]['e']) and len(rec['v'])>len(topo[i-1]['v'])
            assert len(snaps[i+1])==len(snaps[i])
        if op=='SEP':
            assert len(snaps[i+1])==len(snaps[i])+1 and len(rec['f'])==len(topo[i-1]['f'])
        if op in ('TS','PG','PGF'):
            assert 'origins' in rec and not np.allclose(np.array(rec['v']),np.array(rec['origins']),atol=1e-7),'Edit had no effect: '+op
        if op=='CREASE':
            assert float(S[i]['args'][0])>0
            pk=snaps[i][-1][0];nk=snaps[i+1][-1][0]
            assert len(meshes[pk])==len(meshes[nk])
            assert not np.allclose(meshes[pk][:,:3],meshes[nk][:,:3],atol=1e-7),'Crease did not change evaluated surface'
        if op=='CUT':
            assert len(rec['v'])-len(topo[i-1]['v'])>=len(rec['sel'][1])>0
            expected=S[i]['expect']
            ring=np.array(rec['v'])[rec['sel'][0]]
            if 'edges' in expected and len(rec['sel'][1])!=expected['edges']:
                raise ValueError(f"Step {i+1} CUT expected {expected['edges']} new edges, got {len(rec['sel'][1])}")
            if 'radius' in expected:
                np.testing.assert_allclose(np.linalg.norm(ring[:,:2],axis=1),expected['radius'],atol=1e-5)
            if 'height' in expected:
                np.testing.assert_allclose(ring[:,2],expected['height'],atol=1e-5)
        if op=='LOOP':
            expected=S[i]['expect']
            if 'edges' in expected and len(rec['sel'][1])!=expected['edges']:
                raise ValueError(f"Step {i+1} LOOP expected a ring of {expected['edges']} edges, got {len(rec['sel'][1])}")
        if op=='VERT':
            expected=S[i]['expect']
            if 'verts' in expected and len(rec['sel'][0])!=expected['verts']:
                raise ValueError(f"Step {i+1} VERT expected {expected['verts']} selected vertices, got {len(rec['sel'][0])}")
        if op=='EDGE':
            expected=S[i]['expect']
            if 'edges' in expected and len(rec['sel'][1])!=expected['edges']:
                raise ValueError(f"Step {i+1} EDGE expected {expected['edges']} selected edges, got {len(rec['sel'][1])}")
        if op=='FILL':
            assert len(rec['f'])==len(topo[i-1]['f'])+1
            assert len(rec['v'])==len(topo[i-1]['v']) and len(rec['e'])==len(topo[i-1]['e'])
        if op=='DELETE_FACE':
            assert len(rec['f'])<len(topo[i-1]['f'])
            assert len(rec['v'])==len(topo[i-1]['v']) and len(rec['e'])<=len(topo[i-1]['e'])
            assert rec['mode']=='EDGE' and len(rec['sel'][1])>0
        if op=='BRIDGE':
            count=len(rec['sel'][2])
            assert count>0 and rec['mode']=='FACE'
            assert len(rec['f'])==len(topo[i-1]['f'])+count
            assert len(rec['e'])==len(topo[i-1]['e'])+count
            assert len(rec['v'])==len(topo[i-1]['v'])
        if op=='BOUNDARY':
            assert len(rec['sel'][1])==len(topo[i-1]['f'][topo[i-1]['sel'][2][0]])
        if op=='SUBDIVIDE':
            assert len(rec['v'])>len(topo[i-1]['v']) and len(rec['e'])>len(topo[i-1]['e'])
        if op=='BEVEL':
            key='v' if S[i]['args'][-1]=='VERT' else 'f'
            assert len(rec[key])>len(topo[i-1][key])
        if 'origins' in rec:
            points=np.array(rec['v'])[rec['triangles']]
            rows_now=data(starts[i]+duration(op)*.95)[2][-1][:,:3]
            # 带修改器（如 SUB 细分）的网格：覆盖层是控制笼，渲染行是求值网格，行数不同就跳过逐点比对
            if len(points)==len(rows_now):np.testing.assert_allclose(points,rows_now,atol=1e-5)
    # Compare the last numerical pause (before Enter) to the Blender snapshot.
    f = (row[-1].frame if row[-1].text=='Enter' else counts[i])-6
    _,q = state(i,f)
    actual = data(starts[i]+q*duration(op)/2)[2]
    assert len(actual)==len(snaps[i+1])
    for obj,(key,loc,rot,scale,name) in zip(actual,snaps[i+1]):
        expected = (meshes[key][:,:3]*scale) @ matrix(rot).T + loc
        np.testing.assert_allclose(obj[:,:3],expected,atol=1e-6,err_msg=str(i))
    end=(offsets[S[i]['chapter']+1] if S[i]['chapter']+1<len(offsets) else len(S))-1
    if i==end:check_chapter(S[i]['chapter'],i)
assert cursor==len(stops) and stops==sorted(set(stops))
print(len(events),'steps;',cursor,'pause points; geometry OK')
