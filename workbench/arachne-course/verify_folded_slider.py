#!/usr/bin/env python3
"""Independent actual three-mesh audit, including inter-strip SAT and gap bounds."""
import argparse,collections,hashlib,json,math
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from verify_threaded_slider import glb,oriented_multiset,cap_loops,check_slab,topology,convex,require
TOL=1e-8
GAP_TEST=0.001 # pairs farther than 1mm by AABB have at least that much clearance

def geom(tri):
    mn=tri.min(axis=1);mx=tri.max(axis=1);e=np.roll(tri,-1,axis=1)-tri;n=np.cross(e[:,0],e[:,1])
    return mn,mx,e,n

def candidate_pairs(A,B,threshold=0,self_test=False):
    amin,amax=A[0:2];bmin,bmax=B[0:2]
    for i in range(len(amin)):
        diff=np.maximum(np.maximum(amin[i]-bmax,bmin-amax[i]),0)
        js=np.flatnonzero(np.linalg.norm(diff,axis=1)<=threshold+TOL)
        if self_test:js=js[js>i]
        if len(js):yield i,js

def sat_batch(a,b,ea,eb,na,nb):
    axes=np.concatenate([np.broadcast_to(na,(len(b),1,3)),nb[:,None,:],np.cross(ea[None,:,None,:],eb[:,None,:,:]).reshape(len(b),9,3),
                         np.broadcast_to(np.cross(na,ea),(len(b),3,3)),np.cross(nb[:,None,:],eb)],axis=1)
    lengths=np.linalg.norm(axes,axis=2);valid=lengths>1e-18
    axes=axes/np.maximum(lengths,1e-18)[:,:,None]
    pp=np.einsum('ij,bkj->bik',a,axes);qq=np.einsum('bij,bkj->bik',b,axes)
    sep=np.maximum(pp.min(axis=1)-qq.max(axis=1),qq.min(axis=1)-pp.max(axis=1))
    return np.max(np.where(valid,sep,-np.inf),axis=1)

def paircheck(a,b,self_test=False):
    A=geom(a);B=A if self_test else geom(b);shared=0;count=0;tested=0;hits=[];minimum=math.inf
    if self_test:
        _,ids=np.unique(np.round(a.reshape(-1,3)/1e-6).astype(np.int64),axis=0,return_inverse=True);ids=ids.reshape(-1,3)
    for i,js in candidate_pairs(A,B,0 if self_test else GAP_TEST,self_test=self_test):
        count+=len(js)
        if self_test:
            same=np.any(ids[i][None,:,None]==ids[js][:,None,:],axis=(1,2));shared+=int(same.sum());js=js[~same]
        if not len(js):continue
        tested+=len(js);gap=sat_batch(a[i],b[js],A[2][i],B[2][js],A[3][i],B[3][js]);minimum=min(minimum,float(gap.min()))
        hits.extend([[i,int(j),float(g)] for j,g in zip(js,gap) if g<=TOL])
    return dict(aabbCandidates=count,sharedVertexExcluded=shared,satPairs=tested,contactCandidates=hits,
                nearCandidateMinimumAxisGap_mm=minimum*1000 if math.isfinite(minimum) else None,
                globalConservativeClearanceLowerBound_mm=None if self_test else min(GAP_TEST,minimum)*1000,
                aabbThreshold_mm=0 if self_test else GAP_TEST*1000,
                tolerance_mm=TOL*1000)

def section(tris,x):
    segs=[]
    for t in tris:
        d=t[:,0]-x
        if not (d.min()<0<d.max()):continue
        points=[]
        for p,q in zip(t,np.roll(t,-1,axis=0)):
            if (p[0]-x)*(q[0]-x)<0:
                u=(x-p[0])/(q[0]-p[0]);points.append(tuple(np.round((p+(q-p)*u)[[2,1]]*1e6).astype(int)))
        require(len(points)==2,'ambiguous triangle section')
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

def plot_section(out,sections,x,zlim,gap):
    im=Image.new('RGB',(1500,720),'#0F1C23');draw=ImageDraw.Draw(im)
    fontpath='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
    def text(x,y,s,size=20,fill='#D9E9EB'):draw.text((x,y),s,font=ImageFont.truetype(fontpath,size),fill=fill)
    text(45,20,'FIXED ANCHOR + RUNNING STRAP  /  ACTUAL MESH SECTION',29,'#E8DFC7')
    text(45,65,f'Plane X = {x*1000:+.3f} mm  |  Y vertical, Z length  |  direct triangle intersections',18,'#A6C5C6')
    colors=[('#B88D51','#F6D9A7'),('#49777C','#A9E4E1'),('#98694E','#F4AF89')]
    allp=np.concatenate([p for ls in sections for p in ls]);maxy=allp[:,1].max()+1;miny=allp[:,1].min()-1
    def panel(top,h,z0,z1,title):
        text(45,top,title,21,'#A5DFD4');w=1380;height=h-34
        layer=Image.new('RGB',(w,height),'#15262E');ld=ImageDraw.Draw(layer)
        scale=min((w-40)/(z1-z0),(height-10)/(maxy-miny))
        def loc(q):return (20+(q[0]-z0)*scale,5+(maxy-q[1])*scale)
        for y in (0,4):ld.line([loc((z0,y)),loc((z1,y))],fill='#4A6266',width=1)
        for ls,(fill,outline) in zip(sections,colors):
            for q in ls:ld.polygon([loc(p) for p in q],fill=fill,outline=outline,width=2)
        im.paste(layer,(60,top+33))
    panel(96,270,*zlim,'01  Actual complete section')
    panel(378,265,-24,24,'02  Enlarged buckle region')
    for x0,(fill,_),label in zip([65,425,785],colors,['Buckle solid section','Running strap section','Fixed anchor section']):
        draw.rectangle((x0,655,x0+31,677),fill=fill);text(x0+39,651,label,17)
    text(65,686,f'Conservative cross-strap clearance lower bound: {gap:.3f} mm  |  Static, not load/lock proof',18,'#A6C5C6')
    im.save(out)

def run(final,buckle_ref,strap_ref,buckle_i,run_i,anchor_i,out):
    raw,nodes,_=glb(final);buckle,running,anchor=(nodes[i] for i in (buckle_i,run_i,anchor_i))
    refraw,refnodes,_=glb(buckle_ref)
    require(hashlib.sha256(refraw).hexdigest()=='e3987bde6b0c50e17d895ff699c55ecd6d16f61e39668a70efd8d045a72d7622' and len(refnodes)==1 and oriented_multiset(buckle)==oriented_multiset(next(iter(refnodes.values()))),'buckle differs from validated source')
    y0=float(buckle[:,:,1].min());y1=float(buckle[:,:,1].max());upper=cap_loops(buckle,y1);holes=sorted(upper[1:],key=lambda h:h[:,1].mean())
    require(len(holes)==2 and all(convex(h) for h in holes),'unexpected hole shape')
    slab={};checks={};topo={}
    for name,mesh in [('running',running),('fixedAnchor',anchor)]:
        top=topology(mesh);topo[name]=top
        require(top['components']==1 and not any(top[k] for k in ['boundary','nonManifold','sameDirection','degenerate']),f'{name} topology failed')
        slab[name]=check_slab(mesh,holes,y0,y1,.0002)
        result=paircheck(mesh,mesh,self_test=True);checks[name+'Self']=result
        require(not result['contactCandidates'],f'{name} nonadjacent self-contact')
    checks['anchorVsRunning']=paircheck(anchor,running)
    require(not checks['anchorVsRunning']['contactCandidates'],'fixed anchor intersects running strap')
    checks['anchorVsBuckle']=paircheck(anchor,buckle)
    checks['runningVsBuckle']=paircheck(running,buckle)
    require(not checks['anchorVsBuckle']['contactCandidates'] and not checks['runningVsBuckle']['contactCandidates'],'belt/buckle contact')
    # Also report the available reference's exact-running-geometry equality, but
    # do not force it: alternate actual adjustment positions may alter tails.
    _,refstrap,_=glb(strap_ref)
    same_running=oriented_multiset(running)==oriented_multiset(refstrap[1])
    XP=.000123
    sections=[section(m,XP) for m in (buckle,running,anchor)];require([len(q) for q in sections]==[3,1,1],'unexpected section loops')
    b=np.concatenate([p for q in sections for p in q]);zlim=(float(b[:,0].min()-2),float(b[:,0].max()+2))
    negative={}
    for label,shift,other in [('anchor_into_running',[0,.0022,0],running),('anchor_into_bar',[0,0,.002],buckle)]:
        test=paircheck(anchor+np.array(shift),other);hits=test['contactCandidates']
        require(len(hits)>0,'negative collision control falsely accepted: '+label)
        negative[label]={'translationXYZ_mm':[v*1000 for v in shift],'contactCandidateCount':len(hits),'examples':hits[:8]}
    section_path=out.parent/'fold-side-section.png'
    plot_section(section_path,sections,XP,zlim,checks['anchorVsRunning']['globalConservativeClearanceLowerBound_mm'])
    proof=dict(status='passed',scope='Actual static continuous triangle/slab and inter-mesh SAT separation. Self tests exclude shared vertex pairs. No physical locking, stitching or load/cloth simulation.',finalGlbSha256=hashlib.sha256(raw).hexdigest(),buckleMatchesReference=True,buckleReferenceSHA256=hashlib.sha256(refraw).hexdigest(),runningMatchesReference=same_running,topology=topo,slab=slab,sat=checks,negativeControls=negative,
               section=dict(x_mm=XP*1000,cycles=[list(map(len,q)) for q in sections],actualSectionPolygonsYZviaZX_mm=[[p.tolist() for p in q] for q in sections],imageSha256=hashlib.sha256(section_path.read_bytes()).hexdigest()))
    out.write_text(json.dumps(proof,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:v for k,v in proof.items() if k!='section'},ensure_ascii=False,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('final',type=Path);p.add_argument('--buckle-ref',type=Path,required=True);p.add_argument('--strap-ref',type=Path,required=True);p.add_argument('--buckle-node',type=int,default=0);p.add_argument('--running-node',type=int,default=1);p.add_argument('--anchor-node',type=int,default=2);p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();run(a.final,a.buckle_ref,a.strap_ref,a.buckle_node,a.running_node,a.anchor_node,a.out)
