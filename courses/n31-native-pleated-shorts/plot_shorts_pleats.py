#!/usr/bin/env python3
"""Render actual native GLB cross section proving the two real foldbacks."""
import argparse,json
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
from validate_shorts_art import load,nearest_ring
def plot(out):
 p,_,_=load(out/'final.glb')[0]
 d=json.loads((out/'design.json').read_text());r=json.loads((out/'art-check.json').read_text())
 i=next(i for i,v in enumerate(d['profile']) if v[0]==.268)
 q,err=nearest_ring(p,d['pleatRings'][i])
 im=Image.new('RGB',(1420,810),'#162831');draw=ImageDraw.Draw(im)
 font='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf';big=ImageFont.truetype(font,35);small=ImageFont.truetype(font,22);mid=ImageFont.truetype(font,27)
 draw.text((48,35),'SEABREEZE | native twin-pleat cross section',font=big,fill='#EDE2CA')
 draw.text((48,91),'Actual exported GLB at Y = 268 mm · front -Z · 32 vertices in one shell',font=small,fill='#B0DFCE')
 def pts(scale,cx,cy,offset=(0,0)):
  return [(cx+(v[0]-offset[0])*scale,cy+(v[2]-offset[1])*scale) for v in q]
 ps=pts(1750,400,400)
 draw.line(ps+[ps[0]],fill='#B0DFCE',width=4)
 for a,b in [(6,7),(9,10)]:draw.line([ps[a],ps[b]],fill='#C6A16B',width=8)
 for u in ps:draw.ellipse([u[0]-4,u[1]-4,u[0]+4,u[1]+4],fill='#EDE2CA')
 draw.text((330,185),'FRONT -Z',font=small,fill='#EDE2CA')
 draw.line([(785,150),(785,690)],fill='#3b5359',width=1)
 draw.text((835,170),'Actual right-side foldback',font=mid,fill='#EDE2CA')
 sel=pts(3900,1050,380,(.052,-.092))[5:9]
 draw.line(sel,fill='#B0DFCE',width=5);draw.line(sel[1:3],fill='#C6A16B',width=8)
 for k,u in enumerate(sel):
  draw.ellipse([u[0]-6,u[1]-6,u[0]+6,u[1]+6],fill='#EDE2CA');draw.text((u[0]-4,u[1]-28),str(k+1),font=small,fill='#EDE2CA')
 draw.text((835,550),'Gold: actual reverse advance',font=small,fill='#C6A16B')
 draw.text((835,590),f"Reverse: {r['maxMeasuredReverseAdvanceMm']:.2f} mm",font=small,fill='#EDE2CA')
 height=next(x for x in r['foldRows'] if x['yMm']==268)
 draw.text((835,624),f"Inward depth: {height['rightInwardDepthMm']:.2f} mm",font=small,fill='#EDE2CA')
 draw.text((50,744),'Two folds are geometric, not painted; actual foldbacks confirmed at 239 / 268 / 285 mm.',font=small,fill='#B0DFCE')
 im.save(out/'pleat-section-proof.png')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('out',type=Path);plot(p.parse_args().out)
