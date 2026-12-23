"""E9 evidence: hero panel, flexion animation, and a chart showing that sock
clearance/ease/thickness move low-angle results but not the deep-flexion fold."""
import glob, json, subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import numpy as np
HERE = Path(__file__).resolve().parent; E9 = HERE / "out" / "e9"; E8 = HERE / "out" / "e8"
def font(sz):
    try: return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", sz)
    except Exception: return ImageFont.load_default()
def grid(items, cols, tw, th, out, title_h=28, bg=(22, 25, 30)):
    rows = (len(items) + cols - 1) // cols; cv = Image.new("RGB", (cols * tw, rows * th), bg); d = ImageDraw.Draw(cv); f = font(16)
    for i, (path, label) in enumerate(items):
        r, c = divmod(i, cols); im = Image.open(path).convert("RGB").resize((tw, th - title_h), Image.Resampling.LANCZOS)
        cv.paste(im, (c * tw, r * th + title_h)); d.text((c * tw + 8, r * th + 5), label, fill=(255, 235, 150), font=f)
    cv.save(out, quality=86); print("wrote", out, cv.size)
grid([(E9 / "e8_hero_body_side_60.png", "T2 body side 60"), (E9 / "e8_hero_body_side_120.png", "T2 body side 120"),
      (E9 / "e8_hero_sock_side_0.png", "ease2 sock side 0"), (E9 / "e8_hero_sock_side_30.png", "ease2 sock side 30"),
      (E9 / "e8_hero_sock_side_60.png", "ease2 sock side 60"), (E9 / "e8_hero_sock_side_120.png", "ease2 sock side 120"),
      (E9 / "e8_hero_sock_inner_60.png", "ease2 sock inner 60"), (E9 / "e8_hero_sock_inner_120.png", "ease2 sock inner 120")],
     2, 520, 430, E9 / "e9_hero_panel.jpg")
frames = [Image.open(p).convert("RGB") for p in sorted(glob.glob(str(E9 / "e8_anim_*.png")))]
if frames:
    frames[0].save(E9 / "e9_flexion.webp", save_all=True, append_images=frames[1:], duration=83, loop=0, quality=80)
    tmp = E9 / "_anim"; tmp.mkdir(exist_ok=True)
    for i, fr in enumerate(frames): fr.save(tmp / f"f_{i:02d}.png")
    subprocess.run(["/usr/bin/ffmpeg", "-y", "-loglevel", "error", "-framerate", "12", "-i", str(tmp / "f_%02d.png"),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", str(E9 / "e9_flexion.mp4")], check=False)
    print("anim", len(frames))

slack = json.loads((E9 / "e9_slack_sweep.json").read_text())["amps"]
lbs = json.loads((E8 / "e8_sock_sweep_report.json").read_text())["configs"]
sd = json.loads((E8 / "e8_sock_sd_report.json").read_text())["configs"]
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
angs = [0, 30, 60, 90, 120]
fig, ax = plt.subplots(1, 3, figsize=(15.5, 4.3), facecolor="#15181d")
for a in ax:
    a.set_facecolor("#1c2027"); a.tick_params(colors="#d9dde5"); a.grid(True, color="#333a45", alpha=.55)
    for s in a.spines.values(): s.set_color("#4a5260")
    a.set_xlabel("knee flexion (deg)", color="#d9dde5"); a.set_xticks(angs)
cmap = plt.get_cmap("viridis")
for i, amp in enumerate(sorted(slack, key=float)):
    e = slack[amp]; c = cmap(i / 4.0)
    ax[0].plot(angs, [e[str(x)]["min_clearance_mm"] for x in angs], marker="o", color=c, label=f"ease {amp}mm")
    ax[1].plot(angs, [e[str(x)]["sock_self_intersections"] for x in angs], marker="o", color=c, label=f"ease {amp}mm")
ax[0].axhline(0, color="#adb5bd", lw=.8, ls=":")
ax[0].set_title("Min clearance vs body (mm)", color="#f1f3f5")
ax[1].set_title("Sock self-intersections", color="#f1f3f5")
# panel 3: invariance of deep-flexion fold across remedies
labels, v90, v120 = [], [], []
for tag in ("gap0.5_wall2", "gap2_wall2", "gap6_wall2", "gap2_wall0.5", "gap2_wall4"):
    labels.append(tag.replace("_", "\n")); v90.append(lbs[tag]["poses"]["90"]["sock_self_intersections"]); v120.append(lbs[tag]["poses"]["120"]["sock_self_intersections"])
for amp in ("0", "2", "4"):
    labels.append(f"ease{amp}mm"); v90.append(slack[amp]["90"]["sock_self_intersections"]); v120.append(slack[amp]["120"]["sock_self_intersections"])
for tag in ("gap2_wall1", "gap2_wall2"):
    labels.append("SD\n" + tag.split("_")[0]); v90.append(sd[tag]["poses"]["90"]["sock_self_intersections"]); v120.append(sd[tag]["poses"]["120"]["sock_self_intersections"])
x = np.arange(len(labels)); w = 0.4
ax[2].bar(x - w / 2, v90, w, label="90 deg", color="#f783ac")
ax[2].bar(x + w / 2, v120, w, label="120 deg", color="#4dabf7")
ax[2].set_xticks(x); ax[2].set_xticklabels(labels, color="#d9dde5", fontsize=7, rotation=45, ha="right")
ax[2].set_title("Deep-flexion fold count across remedies", color="#f1f3f5"); ax[2].tick_params(axis="y", colors="#d9dde5")
for a in ax: a.legend(facecolor="#252a33", edgecolor="#4a5260", labelcolor="#e9ecef", fontsize=8)
fig.tight_layout(); fig.savefig(E9 / "e9_remedy_matrix.png", dpi=128, facecolor=fig.get_facecolor()); plt.close(fig); print("chart written")
