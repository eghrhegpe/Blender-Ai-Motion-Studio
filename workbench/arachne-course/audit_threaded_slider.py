#!/usr/bin/env python3
"""Independent static nonadjacent triangle, material and cross-section audit."""
import collections, hashlib, json, math, struct, sys
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
import numpy as np
from verify_threaded_slider import glb,cap_loops,check_slab,verify
from argparse import ArgumentParser
P=ArgumentParser(description=__doc__);P.add_argument('root',type=Path);P.add_argument('--reference',type=Path,required=True);args=P.parse_args()
root=args.root.resolve();before=root/'checkpoints/014.glb';after=root/'final.glb'
clearance=verify(after,args.reference,0,[1],.0002);minimum=min(clearance['minSupportingLineClearance_mm'])
raw,nodes,_=glb(after);_,prior,_=glb(before);tri=nodes[1];buckle=nodes[0]

# Independent SAT with coplanar in-plane edge axes. AABB rejects all pairs
# whose separation on world axes exceeds tolerance. Shared-vertex pairs are
# deliberately excluded: expected adjacent contacts are not self-overlap claims.
tol=1e-8
mn=tri.min(axis=1);mx=tri.max(axis=1)
_,ids=np.unique(np.round(tri.reshape(-1,3)/1e-6).astype(np.int64),axis=0,return_inverse=True);ids=ids.reshape(-1,3)
ed=np.roll(tri,-1,axis=1)-tri
norm=np.cross(ed[:,0],ed[:,1])
hits=[];candidate=0;adj=0;nonadj=0;max_gap_lower=-math.inf;min_gap=math.inf
def sat(a,b,ea,eb,na,nb):
    axes=np.vstack([na,nb,np.cross(ea[:,None,:],eb[None,:,:]).reshape(-1,3),np.cross(na,ea),np.cross(nb,eb)])
    lengths=np.linalg.norm(axes,axis=1); axes=axes[lengths>1e-18]/lengths[lengths>1e-18,None]
    p=a@axes.T;q=b@axes.T
    sep=np.maximum(p.min(axis=0)-q.max(axis=0),q.min(axis=0)-p.max(axis=0))
    return float(np.max(sep))
for i in range(len(tri)):
    js=np.flatnonzero(np.all(mn[i]<=mx[i+1:]+tol,axis=1)&np.all(mn[i+1:]<=mx[i]+tol,axis=1))+i+1
    candidate+=len(js)
    for j in js:
        if np.intersect1d(ids[i],ids[j]).size:adj+=1;continue
        nonadj+=1;gap=sat(tri[i],tri[j],ed[i],ed[j],norm[i],norm[j]);min_gap=min(min_gap,gap)
        if gap<=tol:hits.append([i,int(j),gap])
print('AABB',candidate,'adj',adj,'nonadj',nonadj,'hits',len(hits),'min SAT gap',min_gap)
require=lambda ok,msg: None if ok else (_ for _ in ()).throw(ValueError(msg))
require(not hits,'nonadjacent triangle contact candidates found')
# Actual per-corner channels including UV and normal. Cyclic winding preserved.
def full_channels(path):
    raw=path.read_bytes();n=struct.unpack_from('<I',raw,12)[0];d=json.loads(raw[20:20+n]);data=raw[28+n:]
    def get(i):
        a=d['accessors'][i];v=d['bufferViews'][a['bufferView']];off=v.get('byteOffset',0)+a.get('byteOffset',0);t=np.dtype({5126:'<f4',5123:'<u2',5125:'<u4',5121:'u1'}[a['componentType']]);sz={'VEC2':2,'VEC3':3,'SCALAR':1}[a['type']]
        return np.ndarray((a['count'],sz),dtype=t,buffer=data,offset=off,strides=(v.get('byteStride',sz*t.itemsize),t.itemsize)).copy()
    out={};mats={}
    for node,nd in enumerate(d['nodes']):
        if 'mesh' not in nd:continue
        counts=collections.Counter();matlist=[]
        for p in d['meshes'][nd['mesh']]['primitives']:
            attrs=p['attributes'];ids=get(p['indices']).astype(int).reshape(-1,3);full=np.column_stack([get(attrs[k]) for k in ['POSITION','TEXCOORD_0','NORMAL']])
            for t in full[ids]:
                q=tuple(map(tuple,t.tolist()));counts[min(q,q[1:]+q[:1],q[2:]+q[:2])]+=1
            matlist.append(dict(material=d['materials'][p['material']],triangles=len(ids)))
        out[node]=counts;mats[node]=matlist
    return d['nodes'],out,mats
na,ca,ma=full_channels(before);nb,cb,mb=full_channels(after)
require(ca==cb and na==nb,'material altered oriented geometry, UV or normals')
# Negative control through the center bar: shift belt by 7.6mm in Z,
# preserve every triangle and ask exactly the same slab test (no mutation).
y0=buckle[:,:,1].min();y1=buckle[:,:,1].max();holes=sorted(cap_loops(buckle,y1)[1:],key=lambda q:q[:,1].mean())
negative={}
for key,shift in [('z_to_bar',[0,0,.0076]),('x_into_side',[.008,0,0])]:
    try:check_slab(tri+np.array(shift),holes,y0,y1,.0002)
    except ValueError as e:negative[key]={'status':'rejected','translationXYZ_mm':[x*1000 for x in shift],'reason':str(e)}
    else:raise ValueError('unsafe moved strap accepted')
# Actual world X plane cross-section; reconstruct closed ordered YZ loops.
def section(tris,x):
    segs=[]
    for t in tris:
        d=t[:,0]-x
        if not (d.min()<0<d.max()):continue
        points=[]
        for p,q in zip(t,np.roll(t,-1,axis=0)):
            if (p[0]-x)*(q[0]-x)<0:
                u=(x-p[0])/(q[0]-p[0]);points.append(tuple(np.round((p+(q-p)*u)[[2,1]]*1e6).astype(int)))
        require(len(points)==2,'section triangle has ambiguous contacts')
        if points[0]!=points[1]:segs.append(tuple(sorted(points)))
    adj=collections.defaultdict(set)
    for a,b in set(segs):adj[a].add(b);adj[b].add(a)
    require(all(len(x)==2 for x in adj.values()),'cross-section not closed cycles')
    todo=set(adj);out=[]
    while todo:
        start=min(todo);order=[start];cur=start;prev=None
        while True:
            nxt=min(adj[cur]-({prev} if prev is not None else set()))
            if nxt==start:break
            require(nxt not in order and nxt in todo,'cross-section repeats')
            order.append(nxt);prev,cur=cur,nxt
        todo.difference_update(order);out.append(np.array(order,dtype=float)/1000)
    return out
XP=.000123
bs=section(buckle,XP);ss=section(tri,XP);require(len(bs)==3 and len(ss)==1,'unexpected center cut topology')
# Side diagram rendered solely from closed polygon sections, with two scales.
im=Image.new('RGB',(1500,650),'#0F1C23');draw=ImageDraw.Draw(im)
fontpath='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
def font(size):return ImageFont.truetype(fontpath,size)
def text(x,y,s,size=21,fill='#D9E9EB'):draw.text((x,y),s,font=font(size),fill=fill)
text(45,22,'TWO-SLOT STRAP  /  ACTUAL MESH SECTION',30,'#E8DFC7')
text(45,65,'Plane X = +0.123 mm  |  Y vertical, Z length  |  no geometry reconstruction',18,'#A6C5C6')
def panel(top,height,z0,z1,scale,title):
    cx=80; oy=top+height-70
    def point(z,y):return (cx+(z-z0)*scale,oy-y*scale)
    text(45,top,title,21,'#A5DFD4'); 
    # Clip segment lines via PIL itself by rendering to panel crop.
    layer=Image.new('RGB',(1380,height-35),'#15262E');ld=ImageDraw.Draw(layer)
    def local(q):return ((q[0]-z0)*scale+20,height-105-q[1]*scale)
    for y in (0,4):
        a=local((z0,y));b=local((z1,y));ld.line([a,b],fill='#4A6266',width=1)
    for poly in bs:ld.polygon([local(q) for q in poly],fill='#B88D51',outline='#F6D9A7',width=2)
    for poly in ss:ld.polygon([local(q) for q in poly],fill='#49777C',outline='#A9E4E1',width=2)
    im.paste(layer.crop((0,0,1380,height-35)),(60,top+33))
panel(100,220,-45,70,11.6,'01  Full routed strap')
panel(345,260,-25,25,16.0,'02  Enlarged buckle region')
text(920,500,f'{minimum:.3f} mm min slot clearance',19,'#E8DFC7')
draw.rectangle((65,614,96,635),fill='#B88D51');text(105,610,'Buckle solid section',17)
draw.rectangle((365,614,396,635),fill='#49777C');text(405,610,'Strap solid section',17)
text(920,610,'Static clearance, not a load test',17,'#A6C5C6')
im.save(root/'actual-side-section.png')
proof=dict(status='passed',scope='Static actual non-shared-vertex triangle separation and exact material invariance. Shared-vertex neighbor self-overlap and mechanical load not claimed.',finalGLBSha256=hashlib.sha256(raw).hexdigest(),beforeMaterialSHA256=hashlib.sha256(before.read_bytes()).hexdigest(),beltTriangles=len(tri),tolerance_m=tol,aabbCandidatePairs=candidate,sharedVertexPairsExcluded=adj,nonadjacentAABBTested=nonadj,nonadjacentSATContactCandidates=hits,minCandidateSeparatingAxisGap_mm=(min_gap*1000 if math.isfinite(min_gap) else None),positionUVNormalOrientedMultisetsExactlyEqualAllNodes=True,allNodeTransformsUnchanged=True,materialBefore=ma,materialAfter=mb,negativeControls=negative,section=dict(x_mm=XP*1000,method='Triangle-plane intersection; polygon cycles reconstructed from actual cross-section edges at 1um rounding',buckleLoops=[p.tolist() for p in bs],strapLoops=[p.tolist() for p in ss],pngSha256=hashlib.sha256((root/'actual-side-section.png').read_bytes()).hexdigest()))
(root/'strap-extra-proof.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2)+'\n')
print('material exact; negative',negative,'cross section loops',list(map(len,bs)),list(map(len,ss)))
