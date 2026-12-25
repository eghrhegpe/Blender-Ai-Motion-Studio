#!/usr/bin/env python3
"""Visualize actual native-exported cross sections; no synthetic mesh."""
import argparse,json
from pathlib import Path
import numpy as np
from PIL import Image,ImageDraw,ImageFont
from validate_neckerchief import load,section
def plot(out):
 m=load(out/'final.glb');r=json.loads((out/'geometry-check.json').read_text())
 im=Image.new('RGB',(1360,720),'#162831');draw=ImageDraw.Draw(im)
 font='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf';big=ImageFont.truetype(font,34);mid=ImageFont.truetype(font,25);small=ImageFont.truetype(font,20)
 draw.text((48,34),'SEABREEZE | actual neckerchief mesh sections',font=big,fill='#EDE2CA')
 draw.text((48,85),'Two heights cut through the native GLB · Y-up metres · front = -Z',font=small,fill='#B0DFCE')
 colors=['#76A8C8','#EDE2CA','#B0DFCE','#C6A16B']
 for k,y in enumerate((.088,.100)):
  cx=350+k*660;cy=358
  draw.text((cx-164,142),f'Y = {y*1000:.0f} mm',font=mid,fill='#EDE2CA')
  draw.line([(cx-280,cy),(cx+280,cy)],fill='#334750',width=1)
  draw.line([(cx,cy-190),(cx,cy+190)],fill='#334750',width=1)
  for i in range(4):
   p=section(*m[i][:2],y)
   if not len(p):continue
   # section() appends the two crossings of each triangle in face order.
   assert len(p)%2==0
   points=[(cx+q[0]*5700,cy+(q[2]+.122)*5700) for q in p]
   for a,b in zip(points[::2],points[1::2]):draw.line([a,b],fill=colors[i],width=4)
  draw.text((cx+100,cy-190),'FRONT -Z',font=small,fill='#A6B9C3')
 for i,label in enumerate(['Neck ribbon','Long tail','Front tail','Binding sleeve']):
  x=60+i*330;draw.line([(x,580),(x+34,580)],fill=colors[i],width=5);draw.text((x+46,566),label,font=small,fill='#EDE2CA')
 draw.text((48,638),f"Actual overlapping tail sections: {r['tailProjectionOverlap']['overlappingSections']} · min depth gap: {r['tailProjectionOverlap']['minConservativeZGapMm']:.2f} mm",font=small,fill='#B0DFCE')
 im.save(out/'section-proof.png')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('out',type=Path);plot(p.parse_args().out)
