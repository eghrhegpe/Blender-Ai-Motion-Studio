"""Compose E7 evidence panels + animation from out/e7 artifacts (corrected flexion)."""
import json, os, subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
OUT = HERE / "out" / "e7"
EV = HERE.parents[1] / "docs" / "media" / "evidence" / "body-gt"

def font(sz, bold=False):
    names = ["DejaVuSans-Bold.ttf", "DejaVuSans.ttf"] if bold else ["DejaVuSans.ttf"]
    for nm in names:
        for root in ("/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/dejavu"):
            p = os.path.join(root, nm)
            if os.path.exists(p):
                try: return ImageFont.truetype(p, sz)
                except Exception: pass
    return ImageFont.load_default()

def pose_direction_panel():
    rep = json.load(open(OUT / "e7_pose_audit_report.json"))
    W, H, pad, top, foot = 720, 900, 16, 72, 92
    cv = Image.new("RGB", (2 * W + 3 * pad, top + 2 * H + 3 * pad + foot), (16, 18, 22)); d = ImageDraw.Draw(cv)
    d.text((pad, 18), "E7 pose audit | side view from +X: image left = anterior (front), right = posterior (back)", font=font(23, True), fill=(235, 238, 242))
    order = [("native_ext90", "Anny native local-bone X=-90  |  hyperextension (WRONG)", "#ff5a5a"),
             ("native_flex90", "Anny native local-bone X=+90  |  anatomical flexion (OK)", "#35d07f"),
             ("blender_ext90", "Blender FK world X=-90  |  old E7 sign (WRONG)", "#ff5a5a"),
             ("blender_flex90", "Blender FK world X=+90  |  corrected flexion (OK)", "#35d07f")]
    for i, (key, label, col) in enumerate(order):
        r, c = divmod(i, 2); x = pad + c * (W + pad); y = top + r * (H + pad)
        cv.paste(Image.open(OUT / f"e7_audit_{key}.png").convert("RGB"), (x, y))
        d.rectangle([x, y, x + W, y + 44], fill=(24, 27, 33))
        d.text((x + 8, y + 11), label, font=font(19, True), fill=col)
        d.rectangle([x, y, x + W - 1, y + H - 1], outline=(60, 66, 76), width=2)
    y0 = top + 2 * H + 2 * pad + 8
    leg = [("HIP", "#1a59ff"), ("KNEE", "#ff1414"), ("ANKLE", "#19e633"), ("TOE", "#ffd90d"), ("PATELLA (anterior surface)", "#ff1acc"), ("POPLITEAL (posterior surface)", "#19e6ff")]
    x = pad
    for txt, col in leg:
        d.ellipse([x, y0 + 5, x + 16, y0 + 21], fill=col)
        d.text((x + 22, y0 + 3), txt, font=font(17), fill=(225, 228, 232))
        x += 22 + int(d.textlength(txt, font=font(17))) + 18
        if x > cv.width - 250: x = pad; y0 += 28
    cv.save(EV / "e7_pose_direction_panel.webp", quality=86, method=4)

def knee_panel():
    rep = json.load(open(OUT / "e7_knee_report.json"))["variants"]
    rows = [("orig_lbs", "Original Anny LBS"), ("e6_lbs", "E6 LBS"), ("e6_dqs", "E6 DQS (Preserve Volume)"),
            ("e6_cs", "E6 Corrective Smooth 15it"), ("e6_helper", "E6 helper bone a=0.8")]
    angs = [0, 60, 90, 120]; W, H = 380, 300; lab = 46
    cv = Image.new("RGB", (W * len(angs) + 190, H * len(rows) + 74), (18, 20, 24)); d = ImageDraw.Draw(cv)
    d.text((12, 14), "E7 corrected anatomical flexion (world Rx +deg; ankle moves posterior) | 0 / 60 / 90 / 120 deg", font=font(24, True), fill=(235, 238, 242))
    for c, a in enumerate(angs):
        d.text((190 + c * W + 10, 48), f"{a} deg", font=font(19, True), fill=(240, 210, 120))
    for r, (key, label) in enumerate(rows):
        y = 74 + r * H
        d.rectangle([0, y, 190, y + H], fill=(24, 27, 33))
        d.text((10, y + 18), label, font=font(17, True), fill=(230, 233, 238))
        m90 = rep[key]["90"]; m120 = rep[key]["120"]
        for j, line in enumerate([f"90: s2min {m90['s2_min']:.3f}", f"    p05 {m90['s2_p05']:.3f}  s1max {m90['s1_max']:.2f}",
                                   f"120: s2min {m120['s2_min']:.3f}", f"    p05 {m120['s2_p05']:.3f}  s1max {m120['s1_max']:.2f}"]):
            d.text((10, y + 76 + j * 26), line, font=font(14), fill=(190, 198, 210))
        for c, a in enumerate(angs):
            im = Image.open(OUT / f"e7_{key}_{a}.png").convert("RGB").resize((W, H))
            cv.paste(im, (190 + c * W, y))
            d.rectangle([190 + c * W, y, 190 + (c + 1) * W - 1, y + H - 1], outline=(52, 58, 68), width=1)
    cv.save(EV / "e7_knee_panel.webp", quality=84, method=4)

def hero_panel():
    rep = json.load(open(OUT / "e7_hero_report.json"))["poses"]
    cols = [(90, "side"), (120, "side"), (90, "inner"), (120, "inner")]
    W, H = 380, 300; lab = 190
    cv = Image.new("RGB", (W * len(cols) + lab, H * 2 + 78), (18, 20, 24)); d = ImageDraw.Draw(cv)
    d.text((12, 14), "E7 hero after flexion-direction fix: PSD body + SurfaceDeform sock (6.0mm static sock)", font=font(23, True), fill=(235, 238, 242))
    for c, (a, view) in enumerate(cols):
        d.text((lab + c * W + 10, 50), f"{view} {a} deg", font=font(18, True), fill=(240, 210, 120))
    for r, (sock, label) in enumerate([(False, "Bare PSD body"), (True, "Sock SurfaceDeform")]):
        y = 78 + r * H; d.rectangle([0, y, lab, y + H], fill=(24, 27, 33)); d.text((10, y + 20), label, font=font(16, True), fill=(230, 233, 238))
        for c, (a, view) in enumerate(cols):
            fn = f"e7_hero_{'sock' if sock else 'body'}_{view}_{a}.png"
            cv.paste(Image.open(OUT / fn).convert("RGB").resize((W, H)), (lab + c * W, y))
            d.rectangle([lab + c * W, y, lab + (c + 1) * W - 1, y + H - 1], outline=(52, 58, 68), width=1)
            if sock:
                p = rep[str(a)]
                d.text((lab + c * W + 8, y + H - 30), f"clr {p['min_clearance_mm']:.1f}mm  cross {p['triangle_intersections_sock_body']}  self {p['sock_self_intersections']}", font=font(13), fill=(250, 190, 100))
    cv.save(EV / "e7_hero_panel.webp", quality=84, method=4)

def flexion_anim():
    frames = [Image.open(OUT / f"e7_anim_{i:02d}.png").convert("RGB") for i in range(25)]
    frames[0].save(EV / "e7_flexion.webp", save_all=True, append_images=frames[1:], duration=83, loop=0, quality=75, method=4)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "12", "-i", str(OUT / "e7_anim_%02d.png"),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", str(OUT / "e7_flexion.mp4")], check=True)

if __name__ == "__main__":
    EV.mkdir(parents=True, exist_ok=True)
    pose_direction_panel(); knee_panel(); hero_panel(); flexion_anim()
    print("panels + animation written to", EV)
