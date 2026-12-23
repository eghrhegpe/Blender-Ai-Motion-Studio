"""Fixed-scale native witness panel; rows front/side, four routes."""
from PIL import Image,ImageDraw,ImageFont
from pathlib import Path
import argparse
p=argparse.ArgumentParser();p.add_argument('--input',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
routes=[('original','Original 497.52 mm'),('unchanged_cloth','+5%, clothes fixed'),('same_field','+5%, same field'),('anchor_offset','+5%, anchor offset')]
im=Image.new('RGB',(1600,850),'#1c2531');d=ImageDraw.Draw(im)
font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',20)
for i,(name,label) in enumerate(routes):
    d.text((i*400+10,9),label,fill='#fff',font=font)
    for y,view in [(40,'front'),(440,'side')]:
        im.paste(Image.open(a.input/(name+'-'+view+'.png')).convert('RGB'),(i*400,y))
im.save(a.output,quality=92)
