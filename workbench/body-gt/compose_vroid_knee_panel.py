"""Compose four actual Cycles witnesses without altering their content."""
import argparse
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

def main():
    p=argparse.ArgumentParser();p.add_argument("--renders",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    views=(("source-rest","Original | rest"),("protected-rest","Shin +5% | rest"),
           ("source-action","Original | Action f13"),("protected-action","Shin +5% | Action f13"))
    ims=[Image.open(a.renders/(name+".png")).convert("RGB") for name,_ in views]
    w,h=ims[0].size
    assert all(im.size==(w,h) for im in ims)
    panel=Image.new("RGB",(w*2,(h+40)*2),"#181d28")
    d=ImageDraw.Draw(panel)
    try:font=ImageFont.truetype("DejaVuSans.ttf",20)
    except OSError:font=ImageFont.load_default()
    for i,(im,(_,label)) in enumerate(zip(ims,views)):
        x=(i%2)*w;y=(i//2)*(h+40)
        panel.paste(im,(x,y+40));d.text((x+12,y+10),label,fill="white",font=font)
    panel.save(a.out,quality=91)
if __name__=="__main__":main()
