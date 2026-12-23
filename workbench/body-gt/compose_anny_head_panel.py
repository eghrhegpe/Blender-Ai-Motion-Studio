"""Contact sheet from actual native renders; no generated view substitution."""
import argparse
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont

def main():
    p=argparse.ArgumentParser();p.add_argument("--renders",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    keys=("reference_v","baseline","D_limbs","E_head_waist")
    labels=("VRoid V03","M4 C","M5 D","M5 E")
    canvas=Image.new("RGB",(4*360,2*360+96),"#101924");d=ImageDraw.Draw(canvas)
    try:font=ImageFont.truetype("DejaVuSans.ttf",22);small=ImageFont.truetype("DejaVuSans.ttf",16)
    except OSError:font=small=ImageFont.load_default()
    d.text((720,15),"Actual Blender Cycles | Head and neck at fixed metre scale",font=font,fill="white",anchor="ma")
    for i,(key,title) in enumerate(zip(keys,labels,strict=True)):
        d.text((i*360+180,47),title,font=small,fill="#c9dce5",anchor="ma")
        for row,view in enumerate(("front","side")):
            with Image.open(a.renders/f"{key}-{view}.png") as im:canvas.paste(im.convert("RGB"),(i*360,70+360*row))
    d.text((720,812),"Neutral clay • no hair • front and side • reference and native head joint definitions may differ",font=small,fill="#c9dce5",anchor="ms")
    canvas.save(a.out,quality=87)
if __name__=="__main__":main()
