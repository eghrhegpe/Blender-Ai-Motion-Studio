import json,sys,math, collections
from pathlib import Path
sys.path.insert(0,'/tmp/sweep-common')
from native_studio import unpack,rows
from build import S,add,mul,sub,cross,dot,unit,transport
p=Path(sys.argv[1]);d,b=unpack((p/'final.glb').read_bytes())
node,=[n for n in d['nodes'] if 'mesh' in n]
assert not (set(node)&{'translation','scale','rotation','matrix'}),node
pr,=d['meshes'][node['mesh']]['primitives']
P=[mul(x,1000) for x in rows(d,b,pr['attributes']['POSITION'])]
N=rows(d,b,pr['attributes']['NORMAL']); idx=[v[0] for v in rows(d,b,pr['indices'])]
Q=list(dict.fromkeys(P)); loc={p:i for i,p in enumerate(Q)}
T=[tuple(loc[P[x]] for x in idx[i:i+3]) for i in range(0,len(idx),3)]
E=collections.Counter((a,b) for q in T for a,b in zip(q,q[1:]+q[:1]))
G=collections.defaultdict(set)
for a,b in E:G[a].add(b)
seen={0};todo=[0]
while todo:
    a=todo.pop();w=G[a]-seen;seen.update(w);todo.extend(w)
L=collections.defaultdict(list)
for pi,q in enumerate(Q):
    k=min(range(7),key=lambda i:dot(sub(q,S[i]),sub(q,S[i])));L[k].append(q)
r=[]
for i in range(7):
    ti=unit(sub(S[min(i+1,6)],S[max(i-1,0)]))
    ui=(1,0,0) if i==0 else transport(ui,tprev,ti)
    vi=cross(ti,ui);tprev=ti
    a=1.25*(12-i);b=.8*(12-i)
    pts=L[i];assert len(pts)==16
    eps=lambda p,q:math.dist(p,q)
    r.append(dict(center_error_mm=eps(S[i],tuple(sum(v[j] for v in pts)/16 for j in range(3))),plane_error_mm=max(abs(dot(ti,sub(v,S[i]))) for v in pts),sample_error_mm=max(min(eps(v,add(S[i],add(mul(ui,a*math.cos(k*math.tau/16)),mul(vi,b*math.sin(k*math.tau/16))))) for k in range(16)) for v in pts)))
vol=sum(dot(Q[a],cross(Q[b],Q[c])) for a,b,c in T)/6
min_area=min(math.sqrt(dot(n,n))/2 for a,b,c in T for n in [cross(sub(Q[b],Q[a]),sub(Q[c],Q[a]))])
assert len(Q)==len(seen)==112 and len(T)==220 and len(E)==660 and all(v==1 and E[b,a]==1 for (a,b),v in E.items()) and min_area>0 and vol>0
stdN=collections.defaultdict(set)
for x,v in zip(P,N):stdN[x].add(v)
out=dict(logical_vertices=len(Q),render_vertices=len(P),welded_triangles=len(T),closed_oriented_manifold_edges=len(E)//2,connected=True,min_area_mm2=min_area,signed_volume_mm3=vol,normals_per_position_hist=dict(collections.Counter(map(len,stdN.values()))),stations=r,material=d['materials'][pr['material']])
print(json.dumps(out,indent=2))
