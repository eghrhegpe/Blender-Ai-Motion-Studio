from PIL import Image, ImageDraw, ImageFont

base = "workbench/mug-v2/mutants"
names = [
    ("control", "对照：八段 22.5° 圆弧（geometry OK）", (150, 235, 180)),
    ("square", "方折杯把：单次 90° 转角 → 弧段 33.93° > 28°", (255, 150, 120)),
    ("root", "根部塌陷：根部环缩到 55% → 根部 69.50° > 34°", (255, 150, 120)),
]
views = ["threequarter", "side_ortho"]
font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 26)
small = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 20)

ims = {}
for n, _, _ in names:
    for v in views:
        ims[(n, v)] = Image.open(f"{base}/{n}/shots/{v}.png").convert("RGB")
w, h = ims[(names[0][0], views[0])].size
pad, lbl = 14, 46
W = len(names) * w + (len(names) + 1) * pad
H = len(views) * (h + lbl) + pad
out = Image.new("RGB", (W, H), (18, 22, 28))
d = ImageDraw.Draw(out)
for r, v in enumerate(views):
    for c, (n, label, color) in enumerate(names):
        x = pad + c * (w + pad)
        y = pad + r * (h + lbl)
        out.paste(ims[(n, v)], (x, y))
        d.text((x + 8, y + 7), label if r == 0 else v, fill=color if r == 0 else (150, 160, 172), font=font if r == 0 else small)
out.save(f"{base}/compare-mutants.png")
print("saved", out.size)
