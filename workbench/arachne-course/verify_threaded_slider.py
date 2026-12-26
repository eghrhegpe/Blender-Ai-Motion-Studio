#!/usr/bin/env python3
"""Independent actual GLB buckle/strap geometric clearance proof.

For an exact Y-extruded buckle, intersect every belt triangle with the closed
buckle slab, then use convex hole half-planes. Unlike point sampling, this
proves the entire clipped linear triangle lies in a through-slot. This is
restricted to the exact reference buckle, not general mesh collision.
"""
import argparse, collections, hashlib, json, math, struct
from pathlib import Path
import numpy as np
EPS=1e-9  # meters; arithmetic tolerance
WELD=1e-6

def require(ok, why):
    if not ok: raise ValueError(why)

def glb(path):
    raw=Path(path).read_bytes(); size, kind=struct.unpack_from('<II',raw,12)
    require(raw[:4]==b'glTF' and struct.unpack_from('<I',raw,8)[0]==len(raw) and kind==0x4e4f534a,'bad GLB')
    d=json.loads(raw[20:20+size]); length,binkind=struct.unpack_from('<II',raw,20+size)
    require(binkind==0x004e4942,'bad GLB BIN'); data=raw[28+size:28+size+length]
    def read(i):
        a=d['accessors'][i];v=d['bufferViews'][a['bufferView']]
        require(v.get('buffer',0)==0 and 'sparse' not in a,'unsupported accessor')
        n={'SCALAR':1,'VEC2':2,'VEC3':3}[a['type']]; dt=np.dtype({5126:'<f4',5125:'<u4',5123:'<u2',5121:'u1'}[a['componentType']]);off=v.get('byteOffset',0)+a.get('byteOffset',0)
        return np.ndarray((a['count'],n),dtype=dt,buffer=data,offset=off,strides=(v.get('byteStride',n*dt.itemsize),dt.itemsize)).copy()
    def local(nd):
        if 'matrix' in nd:
            require(not any(k in nd for k in ('translation','rotation','scale')),'mixed node transforms')
            return np.array(nd['matrix'],float).reshape(4,4,order='F')
        x,y,z,w=nd.get('rotation',[0,0,0,1])
        R=np.array([[1-2*y*y-2*z*z,2*x*y-2*z*w,2*x*z+2*y*w],[2*x*y+2*z*w,1-2*x*x-2*z*z,2*y*z-2*x*w],[2*x*z-2*y*w,2*y*z+2*x*w,1-2*x*x-2*y*y]])
        m=np.eye(4);m[:3,:3]=R@np.diag(nd.get('scale',[1,1,1]));m[:3,3]=nd.get('translation',[0,0,0]);return m
    world={}
    def walk(i,m):
        require(i not in world,'reused/cyclic scene node');nd=d['nodes'][i];M=m@local(nd);world[i]=M
        for child in nd.get('children',[]):walk(child,M)
    for i in d['scenes'][d.get('scene',0)]['nodes']:walk(i,np.eye(4))
    nodes={}
    for i,M in world.items():
        nd=d['nodes'][i]
        if 'mesh' not in nd:continue
        require(np.isfinite(M).all() and np.linalg.det(M[:3,:3])>0,'nonpositive transform')
        tris=[]
        for p in d['meshes'][nd['mesh']]['primitives']:
            require(p.get('mode',4)==4 and 'indices' in p,'nonindexed/nontriangle mesh')
            v=read(p['attributes']['POSITION']).astype(float);f=read(p['indices']).reshape(-1,3).astype(int)
            vw=(M[:3,:3]@v.T).T+M[:3,3];tris.extend(vw[f])
        nodes[i]=np.array(tris)
    return raw,nodes,d

def oriented_multiset(tri):
    v=np.round(tri/WELD).astype(np.int64)
    def canonical(f):
        q=tuple(map(tuple,f));return min(q,q[1:]+q[:1],q[2:]+q[:2])
    return collections.Counter(map(canonical,v))

def connected(adj):
    todo=set(adj); count=0
    while todo:
        count+=1;stack=[todo.pop()]
        while stack:
            for q in adj[stack.pop()]&todo:todo.remove(q);stack.append(q)
    return count

def topology(tri):
    p,idx=np.unique(np.round(tri.reshape(-1,3)/WELD).astype(np.int64),axis=0,return_inverse=True); f=idx.reshape(-1,3)
    ed=collections.defaultdict(list);adj=collections.defaultdict(set)
    for row in f:
        for a,b in zip(row,np.roll(row,-1)):ed[tuple(sorted([a,b]))].append((a,b));adj[a].add(b);adj[b].add(a)
    area=np.linalg.norm(np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]),axis=1)/2
    return dict(vertices=len(p),edges=len(ed),triangles=len(f),euler=len(p)-len(ed)+len(f),components=connected(adj),boundary=sum(len(x)==1 for x in ed.values()),nonManifold=sum(len(x)>2 for x in ed.values()),sameDirection=sum(len(x)==2 and x[0]==x[1] for x in ed.values()),degenerate=int(np.sum(area<1e-12)),minArea_mm2=float(area.min()*1e6))

def cap_loops(tri,level):
    face=tri[np.all(np.isclose(tri[:,:,1],level,atol=EPS,rtol=0),axis=1)]
    pos,idx=np.unique(np.round(face[:,:,[0,2]].reshape(-1,2)/WELD).astype(np.int64),axis=0,return_inverse=True); f=idx.reshape(-1,3)
    cnt=collections.Counter(tuple(sorted((x,y))) for row in f for x,y in zip(row,np.roll(row,-1)))
    adj=collections.defaultdict(set)
    for (x,y),n in cnt.items():
        if n==1:adj[x].add(y);adj[y].add(x)
    require(all(len(x)==2 for x in adj.values()),'non-cycle cap loops')
    polys=[];todo=set(adj)
    while todo:
        start=min(todo); prev=None;cur=start;order=[start]
        while True:
            nxt=min(adj[cur]-({prev} if prev is not None else set()))
            if nxt==start:break
            require(nxt in todo and nxt not in order,'invalid cap cycle')
            order.append(nxt);prev,cur=cur,nxt
        todo.difference_update(order);q=pos[order].astype(float)*WELD
        r=np.roll(q,-1,axis=0); area=np.sum(q[:,0]*r[:,1]-q[:,1]*r[:,0])/2
        if area<0:q=q[::-1]
        polys.append((abs(area),q))
    return [q for _,q in sorted(polys,key=lambda p:-p[0])]

def convex(poly):
    a=np.roll(poly,-1,axis=0)-poly;b=np.roll(a,-1,axis=0)
    return np.all(a[:,0]*b[:,1]-a[:,1]*b[:,0]>=-EPS**2)

def clearance(poly,points):
    edges=np.roll(poly,-1,axis=0)-poly;delta=points[:,None,:]-poly[None,:,:]
    signed=(edges[None,:,0]*delta[:,:,1]-edges[None,:,1]*delta[:,:,0])/np.linalg.norm(edges,axis=1)[None,:]
    return float(np.min(signed))

def clip_y(points,level,keep_above):
    if not len(points):return points
    result=[]
    for p,q in zip(points,np.roll(points,-1,axis=0)):
        dp=(p[1]-level)*(1 if keep_above else -1);dq=(q[1]-level)*(1 if keep_above else -1)
        ip=dp>=-EPS;iq=dq>=-EPS
        if ip:result.append(p)
        if ip!=iq:
            f=(level-p[1])/(q[1]-p[1]);f=min(1,max(0,f));r=p+f*(q-p);r[1]=level;result.append(r)
    return np.array(result).reshape(-1,3)

def clip_slab(tri,y0,y1):
    return clip_y(clip_y(tri,y0,True),y1,False)

def check_slab(tris,holes,y0,y1,min_margin):
    counts=[0]*len(holes);minima=[math.inf]*len(holes);cross={}
    for i,t in enumerate(tris):
        p=clip_slab(t,y0,y1)
        if not len(p):continue
        clear=[clearance(h,p[:,[0,2]]) for h in holes];slot=int(np.argmax(clear));m=clear[slot]
        require(m>min_margin,f'belt triangle {i} intersects buckle slab outside a safe slot; best clearance {m*1000:.5f} mm')
        counts[slot]+=1;minima[slot]=min(minima[slot],m)
        for y in (y0,y1):
            if t[:,1].min()<y-EPS and t[:,1].max()>y+EPS:
                section=clip_slab(t,y,y)
                if len(section):
                    cross.setdefault((slot,y),[]).extend(section[:,[0,2]].tolist())
    require(all(counts),'both slots must contain actual belt surface')
    sections=[]
    for j in range(len(holes)):
        for level in (y0,y1):
            p=np.array(cross.get((j,level),[]))
            require(len(p)>=4,f'slot {j} does not pierce both buckle planes at y={level}')
            sections.append(dict(slot=j,y_mm=level*1000,minXZ_mm=(p.min(axis=0)*1000).tolist(),maxXZ_mm=(p.max(axis=0)*1000).tolist(),sectionWidthXZ_mm=(np.ptp(p,axis=0)*1000).tolist(),supportingLineMargin_mm=clearance(holes[j],p)*1000))
    return dict(clippedTriangleCountPerSlot=counts,minSupportingLineClearance_mm=[m*1000 for m in minima],throughSections=sections)

def verify(path,reference,buckle_node,belt_nodes,min_margin):
    ref_raw,ref_nodes,_=glb(reference);raw,nodes,doc=glb(path)
    buckle=nodes[buckle_node];require(len(ref_nodes)==1,'reference buckle not single mesh')
    require(oriented_multiset(buckle)==oriented_multiset(next(iter(ref_nodes.values()))),'buckle changed geometry/orientation relative to audited V5')
    y0=float(buckle[:,:,1].min());y1=float(buckle[:,:,1].max())
    lower=cap_loops(buckle,y0);upper=cap_loops(buckle,y1)
    require(len(lower)==len(upper)==3,'expected two through-slots')
    require(sorted(sorted(map(tuple,p)) for p in lower)==sorted(sorted(map(tuple,p)) for p in upper),'through boundaries no longer constant in Y')
    holes=sorted(upper[1:],key=lambda p:float(p[:,1].mean()));require(all(convex(p) for p in holes),'nonconvex slots require different proof')
    # Slab proof only valid for an extrusion with horizontal caps and vertical sides.
    a=np.cross(buckle[:,1]-buckle[:,0],buckle[:,2]-buckle[:,0]); horizontal=np.all(np.isclose(buckle[:,:,1],y0,atol=EPS,rtol=0),axis=1)|np.all(np.isclose(buckle[:,:,1],y1,atol=EPS,rtol=0),axis=1)
    require(np.all(np.abs(a[~horizontal,1])<EPS**2),'buckle nonvertical wall')
    belt=np.concatenate([nodes[i] for i in belt_nodes],axis=0);topo=topology(belt);require(topo['components']==1 and not any(topo[k] for k in ['boundary','nonManifold','sameDirection','degenerate']),'belt not a connected consistently-wound closed surface')
    result=check_slab(belt,holes,y0,y1,min_margin)
    return dict(status='passed',scope='Exact reference buckle modulo 1um world weld, convex-slot continuous clipped-triangle clearance; static geometry, not physical drape, load, or general self-intersection proof',glbSha256=hashlib.sha256(raw).hexdigest(),referenceGlbSha256=hashlib.sha256(ref_raw).hexdigest(),buckleNode=buckle_node,beltNodes=belt_nodes,axis='X width, Y thickness/up, Z strap length',buckleSlabY_mm=[y0*1000,y1*1000],beltTopology=topo,minRequiredMargin_mm=min_margin*1000,beltExtentXYZ_mm=(np.ptp(belt.reshape(-1,3),axis=0)*1000).tolist(),**result)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('glb',type=Path);p.add_argument('--reference',type=Path,required=True);p.add_argument('--buckle-node',type=int,default=0);p.add_argument('--belt-node',type=int,action='append',required=True);p.add_argument('--min-margin-mm',type=float,default=.2);p.add_argument('--out',type=Path)
    a=p.parse_args();r=verify(a.glb,a.reference,a.buckle_node,a.belt_node,a.min_margin_mm/1000)
    s=json.dumps(r,ensure_ascii=False,indent=2)+'\n'
    if a.out:a.out.write_text(s)
    print(s)
