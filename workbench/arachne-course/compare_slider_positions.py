#!/usr/bin/env python3
"""Direct node/order geometry comparison and matched-scale true section diagram."""
import hashlib,json
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
import numpy as np
from verify_folded_slider import glb,section,require
from argparse import ArgumentParser
P=ArgumentParser(description=__doc__);P.add_argument('first',type=Path);P.add_argument('second',type=Path);args=P.parse_args()
r1=args.first.resolve();r2=args.second.resolve()
p=r1/'final.glb';q=r2/'final.glb'
ra,a,_=glb(p);rb,b,_=glb(q)
require(set(a)==set(b)=={0,1,2},'unexpected nodes')
require(np.array_equal(a[0],b[0]) and np.array_equal(a[2],b[2]),'buckle/anchor changed')
x,y=a[1],b[1];require(x.shape==y.shape,'strap triangles differ')
center=np.abs(x[:,:,2])<=.02
require(np.array_equal(x[center],y[center]),'central positions changed')
require(np.array_equal(x[:,:,:2],y[:,:,:2]),'width or height changed')
require(np.array_equal(x[np.all(center,axis=1)],y[np.all(center,axis=1)]),'central triangles changed')
z1=[float(x[:,:,2].min()*1000),float(x[:,:,2].max()*1000)];z2=[float(y[:,:,2].min()*1000),float(y[:,:,2].max()*1000)]
delta=[z2[i]-z1[i] for i in range(2)]
require(np.allclose(delta,[10,10],atol=.001) and abs(np.ptp(z1)-np.ptp(z2))<.001,'tails not complementary')
refs=[]
for root in [r1,r2]:
    f=root/'fold-geometry-proof.json';v=json.loads(f.read_text());require(v['status']=='passed' and v['finalGlbSha256']==hashlib.sha256((root/'final.glb').read_bytes()).hexdigest(),'position clearance was not proven')
    refs.append(dict(sha256=hashlib.sha256(f.read_bytes()).hexdigest(),anchorVsRunningBound_mm=v['sat']['anchorVsRunning']['globalConservativeClearanceLowerBound_mm'],anchorVsBuckleBound_mm=v['sat']['anchorVsBuckle']['globalConservativeClearanceLowerBound_mm'],runningVsBuckleBound_mm=v['sat']['runningVsBuckle']['globalConservativeClearanceLowerBound_mm']))
XP=.000123;sections=[[section(m[i],XP) for i in [0,1,2]] for m in [a,b]]
require(all([len(q) for q in ls]==[3,1,1] for ls in sections),'unexpected cross-section counts')
def slice_metrics(p):
    q=np.roll(p,-1,axis=0)
    return {'perimeterMm':float(np.linalg.norm(q-p,axis=1).sum()),'areaMm2':abs(float(np.sum(p[:,0]*q[:,1]-q[:,0]*p[:,1])))/2}
cut=[slice_metrics(s[1][0]) for s in sections]
require(abs(cut[0]['perimeterMm']-cut[1]['perimeterMm'])<.001 and abs(cut[0]['areaMm2']-cut[1]['areaMm2'])<.001,'actual section length or area changed')
im=Image.new('RGB',(1600,720),'#0F1C23');d=ImageDraw.Draw(im);fp='/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'
def text(x,y,s,size=21,fill='#D9E9EB'):d.text((x,y),s,font=ImageFont.truetype(fp,size,index=2),fill=fill)
text(45,24,'双槽扣 · 10 mm 调节余量 / 两个实际静态位置',32,'#E8DFC7')
text(45,67,'同尺度真实网格侧剖 X=+0.123 mm · 扣体与折返带完全不变',19,'#A6C5C6')
cols=[('#B88D51','#F6D9A7'),('#49777C','#A9E4E1'),('#98694E','#F4AF89')]
zlo=-69;zhi=82;scale=9.7; yhi=10; x0=65
def panel(top,polys,ends,label):
    text(45,top,label,22,'#A5DFD4')
    H=235;layer=Image.new('RGB',(1480,H),'#15262E');ld=ImageDraw.Draw(layer)
    def pt(q):return (5+(q[0]-zlo)*scale,30+(yhi-q[1])*scale)
    for zz in [-20,20]:ld.line([pt((zz,-10)),pt((zz,10))],fill='#61767A',width=1)
    for y in (0,4):ld.line([pt((zlo,y)),pt((zhi,y))],fill='#364C51',width=1)
    for ls,(fill,outline) in zip(polys,cols):
        for q in ls:ld.polygon([pt(v) for v in q],fill=fill,outline=outline,width=2)
    for end in ends:
        xx,yy=pt((end,-3.5));ld.line([(xx,yy),(xx,224)],fill='#DDEAE7',width=2);ld.text((max(2,min(1405,xx-40)),206),f'{end:+.0f} mm',font=ImageFont.truetype(fp,18,index=2),fill='#E8DFC7')
    im.paste(layer,(x0,top+33))
panel(104,sections[0],z1,'01  位置 A · 运行带轴向跨度 110 mm')
panel(382,sections[1],z2,'02  位置 B · 左侧尾段缩短 10 mm，右侧尾段延长 10 mm')
for x0,(fill,_),label in zip([65,410,780],cols,['不变的扣体','运行带','不变的折返带（未缝合）']):
    d.rectangle((x0,658,x0+31,680),fill=fill);text(x0+39,654,label,17)
text(65,689,'竖线：Z = ±20 mm，中段顶点完全不变。仅静态几何对照，未验证缝合、锁止或承载。',17,'#A6C5C6')
picture=r2/'two-position-section.png';im.save(picture)
proof=dict(status='passed',scope='Direct actual geometry comparison of two discrete native adjustment positions; not physical sliding, friction or retention.',position1SHA256=hashlib.sha256(ra).hexdigest(),position2SHA256=hashlib.sha256(rb).hexdigest(),buckleTrianglePositionsExactlyEqual=True,fixedAnchorTrianglePositionsExactlyEqual=True,centralThresholdZ_mm=20,centralTriangleCornerCount=int(center.sum()),centralCornerPositionsExactlyEqual=True,centralWholeTriangles=int(np.all(center,axis=1).sum()),centralTrianglesExactlyEqual=True,runningXYExactlyEqual=True,runningCornerChanges=int(np.any(x!=y,axis=2).sum()),runningTriangleCount=len(x),position1ZExtents_mm=z1,position2ZExtents_mm=z2,leftExposedEndChange_mm=-delta[0],rightExposedEndChange_mm=delta[1],position1ZSpan_mm=float(np.ptp(z1)),position2ZSpan_mm=float(np.ptp(z2)),positionClearanceProofs=refs,runningSectionMetrics=cut,sideSectionSha256=hashlib.sha256(picture.read_bytes()).hexdigest())
(r2/'two-position-proof.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(proof,ensure_ascii=False,indent=2))
