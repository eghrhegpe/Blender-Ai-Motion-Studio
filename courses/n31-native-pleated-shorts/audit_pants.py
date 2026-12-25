#!/usr/bin/env python3
"""Independently inspect the exported GLB body topology and triangle contacts.
No use of author-design rings/intent/face or boundary selections. Local node
coordinates (topology and contact invariant under rigid transform).
"""
import argparse,json,hashlib,struct,itertools,math
from collections import defaultdict,Counter
from pathlib import Path
import numpy as np

def unpack(path):
    b=path.read_bytes(); n=struct.unpack_from('<I',b,12)[0]
    assert b[:4]==b'glTF'
    return json.loads(b[20:20+n]),b[28+n:]
def rows(d,b,a):
    ac=d['accessors'][a]; bv=d['bufferViews'][ac['bufferView']]
    fmt={5126:'f',5125:'I',5123:'H',5121:'B'}[ac['componentType']]; size={'SCALAR':1,'VEC3':3}[ac['type']]
    off=bv.get('byteOffset',0)+ac.get('byteOffset',0); step=bv.get('byteStride',struct.calcsize('<'+fmt*size))
    return np.array([struct.unpack_from('<'+fmt*size,b,off+i*step) for i in range(ac['count'])])
def load(path,node,mode):
    d,b=unpack(path);n=d['nodes'][node];mesh=d['meshes'][n['mesh']];p=[];f=[];ids={};material=[]
    for k,pr in enumerate(mesh['primitives']):
        a=pr['attributes']['POSITION']; points=rows(d,b,a); inds=rows(d,b,pr['indices']).reshape(-1,3)
        groups=d['accessors'][a].get('extras',{}).get('arachneVertexGroups')
        assert groups is not None or mode=='position','native logical group IDs unavailable'
        mapped=[]
        for i,v in enumerate(points):
            # Native IDs share their accessor across material fragments (as in
            # mesh-material.mjs); separate accessor IDs are separate scopes.
            # The positional audit independently joins exact geometric seams.
            key=(a,groups[i]) if mode=='native' else tuple(round(float(x),6) for x in v)
            if key not in ids: ids[key]=len(p);p.append(v)
            assert np.linalg.norm(p[ids[key]]-v)<1.8e-6
            mapped.append(ids[key])
        f.extend([[mapped[i] for i in tri] for tri in inds])
        material.extend([pr.get('material')]*len(inds))
    return np.array(p),np.array(f),material
def components(graph):
    out=[];seen=set()
    for i in graph:
        if i in seen:continue
        q=[i];seen.add(i);part=[]
        while q:
            v=q.pop();part.append(v)
            for w in graph[v]:
                if w not in seen:seen.add(w);q.append(w)
        out.append(part)
    return out
def topo(p,f):
    edges=defaultdict(list);graphs=defaultdict(set);vertex_faces=defaultdict(list)
    for i,tri in enumerate(f.tolist()):
        for a,b in zip(tri,tri[1:]+tri[:1]):
            edges[tuple(sorted((a,b)))].append((i,a,b))
            graphs[a].add(b);graphs[b].add(a)
        for a in tri:vertex_faces[a].append([b for b in tri if b!=a])
    boundaries=defaultdict(set)
    for (a,b),refs in edges.items():
        if len(refs)==1:boundaries[a].add(b);boundaries[b].add(a)
    b_comps=components(boundaries)
    bad_vertex_links=[]
    for a,wedges in vertex_faces.items():
        link=defaultdict(set)
        for wedge in wedges:
            if len(wedge)!=2:continue
            b,c=wedge;link[b].add(c);link[c].add(b)
        expected_endpoints=2 if a in boundaries else 0
        if len(components(link))!=1 or sum(len(adj)==1 for adj in link.values())!=expected_endpoints or any(len(adj)>2 for adj in link.values()):bad_vertex_links.append(a)
    n_cross=np.cross(p[f[:,1]]-p[f[:,0]],p[f[:,2]]-p[f[:,0]])
    unique=Counter(tuple(sorted(t)) for t in f.tolist())
    return {'vertices':len(vertex_faces),'edges':len(edges),'triangles':len(f),'chi':len(vertex_faces)-len(edges)+len(f),
            'components':[len(x) for x in components(graphs)],'boundaryLoops':[{'count':len(v),'center':np.mean(p[v],axis=0).tolist(),'bounds':[p[v].min(axis=0).tolist(),p[v].max(axis=0).tolist()]} for v in sorted(b_comps,key=len)],
            'boundaryNonCycleVertices':sum(len(adj)!=2 for adj in boundaries.values()),
            'nonManifoldEdges':sum(len(v)>2 for v in edges.values()),'sameDirectionSharedEdges':sum(len(v)==2 and (v[0][1:]==v[1][1:]) for v in edges.values()),
            'zeroAreaTriangles':int(sum(np.linalg.norm(n_cross,axis=1)<2e-12)),'duplicateTriangles':sum(v-1 for v in unique.values()),'nonManifoldVertexLinks':len(bad_vertex_links)}
def area(poly):
    if len(poly)<3:return 0.
    return sum(float(a[0]*b[1]-a[1]*b[0]) for a,b in zip(poly,np.roll(poly,-1,axis=0)))/2
def cross2(a,b):return a[0]*b[1]-a[1]*b[0]
def clip(poly,clipper):
    if area(clipper)<0:clipper=clipper[::-1]
    for a,b in zip(clipper,np.roll(clipper,-1,axis=0)):
        if not len(poly):return []
        result=[]
        for x,y in zip(poly,np.roll(poly,-1,axis=0)):
            s=cross2(b-a,x-a);t=cross2(b-a,y-a)
            if s>=-1e-13:result.append(x)
            if (s>=-1e-13)!=(t>=-1e-13):
                if abs(s-t)>1e-25:result.append(x+(y-x)*s/(s-t))
        poly=np.array(result)
    return poly
def segtri(a,b,q):
    e1=q[1]-q[0];e2=q[2]-q[0];d=b-a;cross=np.cross(d,e2);den=np.dot(e1,cross)
    if abs(den)<1e-14:return None
    v=a-q[0];u=np.dot(v,cross)/den
    if u< -1e-8 or u>1+1e-8:return None
    cr=np.cross(v,e1);z=np.dot(d,cr)/den
    if z< -1e-8 or u+z>1+1e-8:return None
    t=np.dot(e2,cr)/den
    if -1e-7<=t<=1+1e-7:return a+t*d
    return None
def contacts(p,f):
    A=p[f];lo=A.min(axis=1);hi=A.max(axis=1);cross=np.cross(A[:,1]-A[:,0],A[:,2]-A[:,0]);norm=np.linalg.norm(cross,axis=1)
    normals=cross/np.maximum(norm[:,None],1e-30)
    coplanar=[];noncoplanar=[];candidates=0
    for i in range(len(f)):
        pairs=np.flatnonzero(np.all((lo[i]<=hi[i+1:]+1e-8)&(hi[i]>=lo[i+1:]-1e-8),axis=1))+i+1
        for j in pairs:
            candidates+=1
            a,b=A[i],A[j];n,m=normals[i],normals[j]
            if abs(np.dot(n,m))>1-1e-8 and np.max(np.abs((b-a[0])@n))<1e-7:
                axis=np.argmax(np.abs(n));poly=clip(np.delete(a,axis,axis=1),np.delete(b,axis,axis=1));overlap=abs(area(poly))
                if overlap>1e-12:coplanar.append({'triangles':[i,int(j)],'projectedAreaM2':overlap})
                continue
            shared=set(f[i])&set(f[j])
            if len(shared)>=2:continue
            hits=[]
            for u,v in zip(a,np.roll(a,-1,axis=0)):
                t=segtri(u,v,b)
                if t is not None:hits.append(t)
            for u,v in zip(b,np.roll(b,-1,axis=0)):
                t=segtri(u,v,a)
                if t is not None:hits.append(t)
            hits=[h for h in hits if not any(np.linalg.norm(h-p[s])<1e-7 for s in shared)]
            if hits:noncoplanar.append({'triangles':[i,int(j)],'points':[h.tolist() for h in hits]})
    return {'candidateTrianglePairs':candidates,'positiveAreaCoplanarPairs':len(coplanar),'coplanarExamples':coplanar[:20],
            'nonCoplanarPairsBeyondSharedVertices':len(noncoplanar),'nonCoplanarExamples':noncoplanar[:20],
            'tolerances':{'planeMetres':1e-7,'projectedOverlapSquareMetres':1e-12,'sharedVertexMetres':1e-7},
            'scope':'AABB broadphase, projected positive-area clipping for near-coplanar triangles, segment/triangle intersections on noncoplanar pairs excluding shared-edge mates; numerical static check, not cloth simulation'}
def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('glb',type=Path);a.add_argument('--node',type=int,default=0);a.add_argument('--out',type=Path);a.add_argument('--topology-only',action='store_true');args=a.parse_args()
    result={'glbSha256':hashlib.sha256(args.glb.read_bytes()).hexdigest(),'node':args.node}
    for mode in ('native','position'):
        p,f,mat=load(args.glb,args.node,mode);result[mode]=topo(p,f)
    if not args.topology_only:result['contacts']=contacts(p,f)
    s=json.dumps(result,ensure_ascii=False,indent=2)+'\n'
    if args.out:args.out.write_text(s)
    print(s,end='')
if __name__=='__main__':main()
