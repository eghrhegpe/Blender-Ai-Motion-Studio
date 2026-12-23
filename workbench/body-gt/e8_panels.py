"""Compose E8 evidence panels, animated flexion preview, and sock variable chart."""
import glob, json, subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import numpy as np
HERE = Path(__file__).resolve().parent; OUT = HERE / "out" / "e8"
def font(sz):
    try: return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", sz)
    except Exception: return ImageFont.load_default()
def grid(items, cols, tw, th, out, title_h=28, bg=(22, 25, 30)):
    rows = (len(items) + cols - 1) // cols; cv = Image.new("RGB", (cols * tw, rows * th), bg); d = ImageDraw.Draw(cv); f = font(16)
    for i, (path, label) in enumerate(items):
        r, c = divmod(i, cols); im = Image.open(path).convert("RGB").resize((tw, th - title_h), Image.Resampling.LANCZOS)
        cv.paste(im, (c * tw, r * th + title_h)); d.text((c * tw + 8, r * th + 5), label, fill=(255, 235, 150), font=f)
    cv.save(out, quality=86); print("wrote", out, cv.size)

grid([(OUT / "e8_mpfb_rest.png", "MPFB 2.0.18 rest"), (OUT / "e8_mpfb_old_-90.png", "MPFB -90 deg (hyperextension)"),
      (OUT / "e8_mpfb_flex_+90.png", "MPFB +90 deg flexion (LBS)"), (OUT / "e8_mpfb_flex_+120.png", "MPFB +120 deg flexion (LBS)"),
      (OUT / "e8_mpfb_cs_flex_+90.png", "MPFB native CorrectiveSmooth +90"), (OUT / "e8_mpfb_cs_flex_+120.png", "MPFB native CorrectiveSmooth +120")],
     3, 520, 420, OUT / "e8_mpfb_panel.jpg")
grid([(OUT / "e8_target_base_120.png", "Base E6 LBS 120"), (OUT / "e8_target_T1_120.png", "T1 masked CS f.6 i6"),
      (OUT / "e8_target_T2_120.png", "T2 masked CS f.9 i10 (chosen)"), (OUT / "e8_target_T3_120.png", "T3 masked CS f.4 i4 scale3")],
     2, 520, 430, OUT / "e8_target_panel.jpg")
grid([(OUT / "e8_hero_body_side_90.png", "T2 body side 90"), (OUT / "e8_hero_body_side_120.png", "T2 body side 120"),
      (OUT / "e8_hero_body_inner_90.png", "T2 body inner 90"), (OUT / "e8_hero_body_inner_120.png", "T2 body inner 120"),
      (OUT / "e8_hero_sock_side_90.png", "gap2/wall2 SD sock side 90"), (OUT / "e8_hero_sock_side_120.png", "gap2/wall2 SD sock side 120"),
      (OUT / "e8_hero_sock_inner_90.png", "gap2/wall2 SD sock inner 90"), (OUT / "e8_hero_sock_inner_120.png", "gap2/wall2 SD sock inner 120")],
     2, 520, 430, OUT / "e8_hero_panel.jpg")

frames = [Image.open(p).convert("RGB") for p in sorted(glob.glob(str(OUT / "e8_anim_*.png")))]
if frames:
    # animated webp (25 frames, 2 frames = 1/12 s => duration 83ms)
    frames[0].save(OUT / "e8_flexion.webp", save_all=True, append_images=frames[1:], duration=83, loop=0, quality=80)
    tmp = OUT / "_anim_mp4"; tmp.mkdir(exist_ok=True)
    for i, fr in enumerate(frames): fr.save(tmp / f"f_{i:02d}.png")
    subprocess.run(["/usr/bin/ffmpeg", "-y", "-loglevel", "error", "-framerate", "12", "-i", str(tmp / "f_%02d.png"), "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", str(OUT / "e8_flexion.mp4")], check=False)
    print("anim", len(frames), "frames")

# chart: LBS gap sweep + SD gap2_wall2
rep = json.loads((OUT / "e8_sock_sweep_report.json").read_text())["configs"]
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
angs = [0, 30, 60, 90, 120]
fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.4), facecolor="#15181d")
for ax in axes:
    ax.set_facecolor("#1c2027"); ax.tick_params(colors="#d9dde5"); ax.grid(True, color="#333a45", alpha=.6)
    for s in ax.spines.values(): s.set_color("#4a5260")
    ax.set_xlabel("knee flexion (deg)", color="#d9dde5"); ax.set_xticks(angs)
for g, col in [(0.5, "#ff6b6b"), (1.0, "#ffa94d"), (2.0, "#ffd43b"), (4.0, "#69db7c"), (6.0, "#4dabf7")]:
    tag = f"gap{g:g}_wall2"
    if tag not in rep: continue
    ys = [rep[tag]["poses"][str(a)]["min_clearance_mm"] for a in angs]; ss = [rep[tag]["poses"][str(a)]["sock_self_intersections"] for a in angs]
    axes[0].plot(angs, ys, marker="o", color=col, label=f"LBS gap {g:g}mm")
    axes[1].plot(angs, ss, marker="o", color=col, label=f"LBS gap {g:g}mm")
sd = json.loads((OUT / "e8_sock_sd_cfg_gap2_wall2.json").read_text())["poses"]
axes[0].plot(angs, [sd[str(a)]["min_clearance_mm"] for a in angs], "k--", marker="s", color="white", label="SD gap 2mm")
axes[1].plot(angs, [sd[str(a)]["sock_self_intersections"] for a in angs], "k--", marker="s", color="white", label="SD gap 2mm")
axes[0].axhline(0, color="#adb5bd", lw=.8, ls=":"); axes[0].set_title("Min sock-body clearance (mm)", color="#f1f3f5"); axes[1].set_title("Sock self-intersections (triangle pairs)", color="#f1f3f5")
for ax in axes: ax.legend(facecolor="#252a33", edgecolor="#4a5260", labelcolor="#e9ecef", fontsize=8)
fig.tight_layout(); fig.savefig(OUT / "e8_sock_variables.png", dpi=130, facecolor=fig.get_facecolor()); plt.close(fig); print("chart written")
