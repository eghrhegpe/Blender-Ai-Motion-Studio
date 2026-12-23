"""Plot real native evaluated action residuals from V06 motion.json."""
import argparse,json
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont

def main():
    p=argparse.ArgumentParser();p.add_argument("--report",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    r=json.loads(a.report.read_text());rows=r["frames"]
    im=Image.new("RGB",(1000,540),"#17202b");d=ImageDraw.Draw(im)
    try:ft=ImageFont.truetype("DejaVuSans.ttf",24);fs=ImageFont.truetype("DejaVuSans.ttf",17)
    except OSError:ft=fs=ImageFont.load_default()
    d.text((36,20),"Actual Blender outsole trajectory error (V03 source)",font=ft,fill="white")
    d.text((36,55),"48 FK pressure frames | same 40 exterior cap vertex IDs per boot",font=fs,fill="#a8bfd2")
    x0,y0,w,h=70,104,890,340
    def px(f,v):return x0+(f-1)*w/47, y0+h-v*h/10
    for n in range(0,11,2):
        x,y=px(1,n);d.line((x,y,x+w,y),fill="#415266");d.text((20,y-8),f"{n} mm",font=fs,fill="#bfd0df")
    for f in (1,8,16,24,32,40,48):
        x,y=px(f,0);d.text((x-10,y+6),str(f),font=fs,fill="#bfd0df")
    for side,style,col in (("L","direct","#ef9258"),("R","direct","#eec56a"),("L","retarget","#64cff0"),("R","retarget","#7cf9ae")):
        pts=[px(row["frame"],row["sides"][side][style]["sole_mm"]) for row in rows]
        d.line(pts,fill=col,width=3)
    d.text((40,480),f"Direct FK: {max(v['direct']['sole_mm'] for row in rows for v in row['sides'].values()):.2f} mm max   |   Retargeted: {r['max_retarget_sole_mm']:.3f} mm max   |   Reopen: {r['reopen_max_sole_mm']:.3f} mm",font=ft,fill="white")
    d.text((75,510),"Orange/yellow: unchanged Action   |   Cyan/green: new native Action   (not a ground-contact test)",font=fs,fill="#b6c5d1")
    im.save(a.out,quality=95)
if __name__=="__main__": main()
