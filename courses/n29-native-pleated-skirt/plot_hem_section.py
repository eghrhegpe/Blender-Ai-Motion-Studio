#!/usr/bin/env python3
"""Visualize actual native GLB hem coordinates after matching their topology."""
import argparse,json
from pathlib import Path
import numpy as np
from PIL import Image,ImageFont,ImageDraw
from validate_skirt import load,polygon_ring
def plot(out):
 p,f,_=load(out/'final.glb')[0]
 d=json.loads((out/'design.json').read_text())
 q=polygon_ring(p,0,d['rings'][0]);im=Image.new('RGB',(1300,850),'#162831');draw=ImageDraw.Draw(im)
 font='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf';big=ImageFont.truetype(font,36);small=ImageFont.truetype(font,22);mid=ImageFont.truetype(font,27)
 draw.text((50,35),'SEABREEZE  |  Native knife-pleat section',font=big,fill='#EDE2CA')
 draw.text((50,95),'Actual exported GLB at hem plane y = 0 m · 64 vertices / 16 foldbacks',font=small,fill='#B0DFCE')
 ps=[(430+v[0]*1270,430+v[2]*1270) for v in q]
 draw.line(ps+[ps[0]],fill='#B0DFCE',width=4)
 for i in range(16):
  a,b,c,d=ps[4*i:4*i+4];draw.line([b,c],fill='#C6A16B',width=6)
  for u in [a,b,c,d]:draw.ellipse([u[0]-3,u[1]-3,u[0]+3,u[1]+3],fill='#EDE2CA')
 draw.line([(810,170),(810,720)],fill='#3b5359',width=1)
 draw.text((855,180),'One true knife pleat',font=mid,fill='#EDE2CA')
 cell=q[0:5];center=cell.mean(axis=0);a=np.array([[v[0]-center[0],-(v[2]-center[2])] for v in cell]);a=a[:,[1,0]];a[:,1]*=-1
 a*=3000;coords=[(1050+x,385+y) for x,y in a]
 draw.line(coords,fill='#B0DFCE',width=5);draw.line(coords[1:3],fill='#C6A16B',width=8)
 for k,v in enumerate(coords):
  draw.ellipse([v[0]-5,v[1]-5,v[0]+5,v[1]+5],fill='#EDE2CA');draw.text((v[0]-5,v[1]-30),str(k+1),font=small,fill='#EDE2CA')
 draw.text((855,535),'Gold: reverse advance',font=small,fill='#C6A16B')
 draw.text((855,570),'Mint: forward advance',font=small,fill='#B0DFCE')
 draw.text((50,760),'Native mesh geometry · not an illustration of a guessed fold shape',font=small,fill='#EDE2CA')
 im.save(out/'hem-section-proof.png')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('out',type=Path);plot(p.parse_args().out)
