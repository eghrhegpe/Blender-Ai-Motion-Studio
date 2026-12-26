from author import *
from native_studio import sha
from collections import Counter, defaultdict
import zipfile
run=Path(sys.argv[1]) if len(sys.argv)>1 else HERE/'run'
data=(run/'final.glb').read_bytes();d,_=unpack(data)
assert len(d['nodes'])==1
pos,tri,_,node=mesh_info(data,0)
assert all(k not in node for k in ('matrix','translation','rotation','scale'))
F=frames(); expect=[point(f,k) for f in F for k in range(16)]
pairs=[]
for p in pos:
    err,j=min((math.dist(p,q)*1000,j) for j,q in enumerate(expect))
    pairs.append((j,err))
assert {j for j,e in pairs}==set(range(112))
unique={j:pos[i] for i,(j,e) in enumerate(pairs)}
mx=max(e for j,e in pairs);assert mx<.0001
tri=[[pairs[v][0] for v in t] for t in tri]
direct=Counter(); undirect=Counter(); adj=defaultdict(set)
vol=0; min_area=100
for a,b,c in tri:
    for u,v in [(a,b),(b,c),(c,a)]:
        direct[u,v]+=1;undirect[tuple(sorted((u,v)))]+=1;adj[u].add(v);adj[v].add(u)
    p,q,r=[unique[j] for j in [a,b,c]]
    area=.5*math.sqrt(dot(cross(sub(q,p),sub(r,p)),cross(sub(q,p),sub(r,p))))*1e6
    assert area>1e-6; min_area=min(min_area,area)
    vol+=dot(p,cross(q,r))*1e9/6
assert vol>0
assert {v for v in undirect.values()}=={2}
assert all(direct[u,v]==direct[v,u]==1 for (u,v) in undirect)
seen={0};pending=[0]
while pending:
    for v in adj[pending.pop()]-seen: seen.add(v);pending.append(v)
assert len(seen)==112
endcaps=[sum(all(v//16==i for v in t) for t in tri) for i in [0,6]]
assert endcaps==[14,14]
planes=[max(abs(dot(sub(mul(1000,unique[16*i+k]),f['center']),f['tangent'])) for k in range(16)) for i,f in enumerate(F)]
centers=[math.dist(f['center'],[sum(unique[i*16+k][h] for k in range(16))*1000/16 for h in range(3)]) for i,f in enumerate(F)]
with zipfile.ZipFile(run/'final.arcd') as z:
    assert z.testzip() is None
    assert data==z.read('registration/model.glb' if 'registration/model.glb' in z.namelist() else 'model.glb')
dump(run/'validation.json',dict(nodes=1,components=1,vertices=112,renderRows=len(pos),edges=len(undirect),triangles=len(tri),closedCaps=endcaps,euler=112-len(undirect)+len(tri),windingErrors=0,minimumTriangleAreaMm2=min_area,signedVolumeMm3=vol,maximumSampleErrorMm=mx,maximumStationPlaneErrorMm=max(planes),maximumCenterErrorMm=max(centers),materials=d['materials'],sha256=sha(data)))
