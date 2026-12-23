"""R10 evidence: R-line knee grid (angle x view) and an R-line vs Anny comparison."""
import json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent; R10 = HERE / "out" / "r10"; E8 = HERE / "out" / "e8"


def font(sz):
    try:
        return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", sz)
    except Exception:
        return ImageFont.load_default()


def grid(items, cols, tw, th, out, title_h=26, bg=(20, 23, 28)):
    rows = (len(items) + cols - 1) // cols
    cv = Image.new("RGB", (cols * tw, rows * th), bg); d = ImageDraw.Draw(cv); f = font(15)
    for i, (path, label) in enumerate(items):
        r, c = divmod(i, cols)
        im = Image.open(path).convert("RGB")
        im.thumbnail((tw - 8, th - title_h - 6), Image.Resampling.LANCZOS)
        cv.paste(im, (c * tw + (tw - im.width) // 2, r * th + title_h))
        d.text((c * tw + 8, r * th + 5), label, fill=(255, 232, 150), font=f)
    cv.save(out, quality=88); print("wrote", out, cv.size)


grid([(R10 / f"r10_knee_{a}_side.png", f"R-line body  side  {a} deg") for a in (0, 30, 60, 90, 120)] +
     [(R10 / f"r10_knee_{a}_inner.png", f"R-line body  3/4    {a} deg") for a in (0, 30, 60, 90, 120)],
     5, 340, 330, R10 / "r10_knee_panel.jpg")

r10 = json.loads((R10 / "r10_knee_report.json").read_text())["poses"]
anny = json.loads((E8 / "e8_target_eval_report.json").read_text())["variants"]["base"]
angs = ["30", "60", "90", "120"]
fig, ax = plt.subplots(1, 3, figsize=(13.5, 4.0), facecolor="#15181d")
for a in ax:
    a.set_facecolor("#1c2027"); a.tick_params(colors="#d9dde5"); a.grid(True, color="#333a45", alpha=.55)
    for s in a.spines.values(): s.set_color("#4a5260")
    a.set_xlabel("knee flexion (deg)", color="#d9dde5")
x = np.arange(len(angs)); w = 0.38
ax[0].bar(x - w / 2, [r10[a]["s1_max"] for a in angs], w, label="R-line (4,648 v)", color="#4dabf7")
ax[0].bar(x + w / 2, [anny[a]["s1_max"] for a in angs], w, label="Anny (13,718 v)", color="#f783ac")
ax[0].set_title("max principal stretch s1_max", color="#f1f3f5")
ax[1].bar(x - w / 2, [r10[a]["s2_p05"] for a in angs], w, label="R-line", color="#4dabf7")
ax[1].bar(x + w / 2, [anny[a]["s2_p05"] for a in angs], w, label="Anny", color="#f783ac")
ax[1].set_title("5th pct in-plane s2_p05 (1.0 = no compression)", color="#f1f3f5")
ax[2].bar(x - w / 2, [r10[a]["knee_band_self_intersections"] for a in angs], w, label="R-line", color="#4dabf7")
ax[2].set_title("knee-band self-intersections (Anny: not measured in E8)", color="#f1f3f5")
for a in ax:
    a.set_xticks(x); a.set_xticklabels([f"{d}\u00b0" for d in angs], color="#d9dde5")
    a.legend(facecolor="#252a33", edgecolor="#4a5260", labelcolor="#e9ecef", fontsize=8)
fig.tight_layout(); fig.savefig(R10 / "r10_vs_anny.png", dpi=130, facecolor=fig.get_facecolor()); plt.close(fig)
print("chart written")
