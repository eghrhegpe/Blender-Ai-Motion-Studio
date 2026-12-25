#!/usr/bin/env python3
"""Draw topology proof from actual exported GLB body edges and boundary cycles."""
from pathlib import Path
import argparse,hashlib,json
from collections import defaultdict
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from audit_pants import load,topo,components

def cycle(adj,vertices):
    start=min(vertices);cur=start;last=None;path=[]
    assert all(len(adj[v])==2 for v in vertices)
    while cur not in path:
        path.append(cur)
        nxt=next(v for v in sorted(adj[cur]) if v!=last)
        last,cur=cur,nxt
    assert cur==start and len(path)==len(vertices)
    return path+[start]
def geometry(p,f):
    counts=defaultdict(int)
    for t in f.tolist():
        for a,b in zip(t,t[1:]+t[:1]):counts[tuple(sorted((a,b)))]+=1
    adj=defaultdict(set)
    for (a,b),n in counts.items():
        if n==1:adj[a].add(b);adj[b].add(a)
    loops=[cycle(adj,V) for V in components(adj)];assert len(loops)==3
    by_y=sorted(loops,key=lambda l:np.mean(p[l[:-1],1]),reverse=True)
    waist=by_y[0];legs=sorted(by_y[1:], key=lambda l:np.mean(p[l[:-1],0]))
    return list(counts), [waist,*legs]
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('glb',type=Path);parser.add_argument('--node',type=int,default=0);parser.add_argument('--out',type=Path,required=True);a=parser.parse_args()
    p,f,_=load(a.glb,a.node,'position');result=topo(p,f);ed,loops=geometry(p,f)
    assert result['chi']==-1 and len(result['components'])==1 and result['boundaryNonCycleVertices']==0
    assert all(not result[k] for k in ('nonManifoldEdges','sameDirectionSharedEdges','nonManifoldVertexLinks','zeroAreaTriangles','duplicateTriangles'))
    W,H=1400,880
    im=Image.new('RGB',(W,H),'#13242D');d=ImageDraw.Draw(im)
    fonts='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf';bold='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
    def font(s,b=False):return ImageFont.truetype(bold if b else fonts,s)
    colors=['#F0C77D','#8EE0CE','#ECA5AC'];labels=['Waist opening','Left leg opening','Right leg opening']
    fg='#EDE2CA';muted='#A4BCC4'
    d.text((48,26),'SEABREEZE | topology of one connected garment',font=font(34,True),fill=fg)
    d.text((48,74),'Actual GLB body node — no invented topology / overlays are extracted real boundary edges',font=font(20),fill=muted)
    d.line((48,118,1352,118),fill='#36505D',width=2)
    # Map from GLB body mesh to projected wire and boundary.
    def panel(rect,title,u,v,loops_only=False):
        x0,y0,x1,y1=rect;d.rounded_rectangle(rect,radius=15,fill='#1A3340',outline='#37505E',width=2)
        d.text((x0+20,y0+16),title,font=font(21,True),fill=fg)
        u=np.array(u,dtype=float);u/=np.linalg.norm(u);v=np.array(v,dtype=float);v-=np.dot(v,u)*u;v/=np.linalg.norm(v)
        Q=np.stack([p@u,p@v],axis=1)
        xmin,ymin=Q.min(axis=0);xmax,ymax=Q.max(axis=0)
        scale=min((x1-x0-72)/max(xmax-xmin,1e-9),(y1-y0-100)/max(ymax-ymin,1e-9))
        center=Q.mean(axis=0)
        P=np.array([(x0+x1)/2,(y0+y1+45)/2])+np.array([1,-1])*(Q-(Q.min(axis=0)+Q.max(axis=0))/2)*scale
        if not loops_only:
            for i,j in ed:d.line((tuple(P[i]),tuple(P[j])),fill='#496673',width=1)
        for l,c in zip(loops,colors):
            d.line([tuple(P[i]) for i in l],fill=c,width=5,joint='curve')
            if loops_only:
                for i in l[:-1]:
                    x,y=P[i];d.ellipse((x-2,y-2,x+2,y+2),fill=c)
    panel((48,144,808,692),'01   Oblique wire · waist to crotch',(.85,0,-.52),(.12,1,.15))
    panel((830,144,1352,412),'02   Front view · all three openings',(1,0,0),(0,1,0))
    panel((830,430,1352,692),'03   Top / bottom projection · boundaries',(1,0,0),(0,0,1),True)
    for i,(l,c,label) in enumerate(zip(loops,colors,labels)):
        x=48+i*450;y=722;d.line((x,y+15,x+38,y+15),fill=c,width=6)
        d.text((x+48,y),f'{label}: {len(l)-1} vertices',font=font(22,True),fill=fg)
    d.line((48,775,1352,775),fill='#36505D',width=2)
    d.text((48,795),f"V {result['vertices']}   E {result['edges']}   F {result['triangles']}     χ = −1     connected: 1     boundary cycles: 3",font=font(25,True),fill=fg)
    d.text((48,835),f"GLB SHA-256 {hashlib.sha256(a.glb.read_bytes()).hexdigest()[:24]}…  •  1 μm position weld  •  static body topology",font=font(17),fill=muted)
    im.save(a.out)
if __name__=='__main__':main()
