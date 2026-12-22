"""Generate a same-condition section / render / evidence comparison sheet.

    python courses/goblet/compare_candidates.py

Uses build/goblet/preview (formal FILL) and build/goblet_cavity/preview
(retained cavity baseline). Probes are generated with Blender when missing.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "engine"))
from toolchain import blender_command

spec = importlib.util.spec_from_file_location("lamp_sheets", ROOT / "courses/lamp/evidence_sheets.py")
sheets = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sheets)
from PIL import Image
from typeface import font

panel = sheets.panel


def ensure_probe(probe_path, model_path, probe_script, blender):
    probe_path = Path(probe_path)
    if not probe_path.exists():
        probe_path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([blender, "-b", str(model_path), "--python-exit-code", "1",
                        "--python", str(probe_script), "--", str(probe_path)],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def latest_frame(preview):
    return max(Path(preview).glob("frame-*.png"), key=lambda p: int(p.stem.split("-")[-1]))


def draw_panel(d, rect, preview, title, subtitle, probe, accent):
    panel(d, rect)
    x, y, w, h = rect
    d.text((x + 24, y + 18), title, fill=accent, font=font(24, True))
    d.text((x + 24, y + 52), subtitle, fill=sheets.MUTED, font=font(17, False))
    tris = sheets.world_triangles(Path(preview))
    sc = sheets.SectionCanvas(d, (x + 22, y + 92, w - 44, 520), (-0.72, 0.72), (-0.10, 2.02))
    sc.hline((-0.72, 0.72), 0.0, color="#40525c", width=1, dash=6)
    sc.vline(0.0, (-0.10, 2.0), color="#31424b", width=1, dash=5)
    sheets.draw_section(sc, tris, 2)
    b = probe["bounds"]
    anchors = [
        ((0.52, b["z_max"]), f"杯口 z={b['z_max']:.2f}"),
        ((0.58, 1.28 if "goblet" in preview.name and "cavity" not in preview.name else 1.32), "最大杯腹"),
        ((0.091, 0.46), "细梗"),
        ((0.44, 0.02), "杯脚落地"),
        ((0.0, probe["rays"]["top_center"]["z"]), f"内底 z={probe['rays']['top_center']['z']:.3f}"),
    ]
    for j, (pt, label) in enumerate(anchors):
        target = sc.pt(pt)
        ay = y + 102 + j * 92
        ax = x + w - 220
        d.line((*target, ax, ay + 10), fill=accent, width=2)
        d.ellipse((target[0]-4, target[1]-4, target[0]+4, target[1]+4), fill=accent)
        d.text((ax + 8, ay), label, fill=sheets.PAPER, font=font(17, True))
    # final render thumbnail strip
    fr = latest_frame(preview)
    im = Image.open(fr).convert("RGB")
    tw = w - 48
    th = int(tw * im.height / im.width)
    im = im.resize((tw, th), Image.LANCZOS)
    frame_y = y + h - th - 42
    d.rounded_rectangle((x + 22, frame_y - 10, x + 22 + tw + 4, frame_y + th + 10), 10, fill="#0a1116", outline=sheets.LINE)
    out_im = None  # composited on the caller canvas later
    d.text((x + 24, frame_y - 34), f"成片代表帧：{fr.name}", fill=sheets.MUTED, font=font(16, False))
    return im, (x + 24, frame_y)


def row(d, x, y, label, left, right, width=600):
    d.text((x, y), label, fill=sheets.MUTED, font=font(15, False))
    d.text((x + 182, y), left, fill=sheets.PAPER, font=font(15, True))
    d.text((x + 340, y), right, fill=sheets.AQUA, font=font(15, True))
    d.line((x, y + 26, x + width, y + 26), fill=sheets.LINE, width=1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fill-preview", default=str(ROOT / "build/goblet/preview"))
    ap.add_argument("--cavity-preview", default=str(ROOT / "build/goblet_cavity/preview"))
    ap.add_argument("--fill-probe", default=str(ROOT / "build/topology-report/fill-probe.json"))
    ap.add_argument("--cavity-probe", default=str(ROOT / "build/topology-report/cavity-probe.json"))
    ap.add_argument("--out", default=str(ROOT / "build/topology-report/goblet-compare.png"))
    args = ap.parse_args()
    blender = blender_command()
    ensure_probe(args.fill_probe, Path(args.fill_preview) / "output/goblet/model.blend",
                 ROOT / "courses/goblet/vessel_probe.py", blender)
    ensure_probe(args.cavity_probe, Path(args.cavity_preview) / "output/goblet_cavity/model.blend",
                 ROOT / "courses/goblet_cavity/vessel_probe.py", blender)
    fill = json.loads(Path(args.fill_probe).read_text())
    cav = json.loads(Path(args.cavity_probe).read_text())

    W, H = 1800, 1240
    im, d = sheets.bg(W, H, "高脚花器 · FILL（35 步）vs cavity（44 步）同条件对照",
                      "同一 Blender 5.2.5、同一口径 vessel_probe / expect.rays / preview；正式版采用 FILL（底环落地修正）")
    left_rect = (32, 150, 520, 1040)
    mid_rect = (572, 150, 520, 1040)
    right_rect = (1112, 150, 656, 1040)
    left_thumb, left_pos = draw_panel(d, left_rect, Path(args.fill_preview), "FILL 正式版（35 步）",
                                      "开放环挤出 → FILL 封底 → SUB → SOLID；底环 G Z 0.02 落地", fill, sheets.AMBER)
    mid_thumb, mid_pos = draw_panel(d, mid_rect, Path(args.cavity_preview), "cavity 基线（44 步）",
                                    "实体 CYL 环切 → 逐环塑形 → FACE/I/E 挖腔 → SUB", cav, sheets.AQUA)
    im.paste(left_thumb, left_pos)
    im.paste(mid_thumb, mid_pos)

    panel(d, right_rect)
    x, y0 = right_rect[0] + 24, right_rect[1] + 22
    d.text((x, y0), "同口径实测对照", fill=sheets.AQUA, font=font(24, True))
    d.text((x + 182, y0 + 4), "FILL", fill=sheets.AMBER, font=font(17, True))
    d.text((x + 340, y0 + 4), "cavity", fill=sheets.AQUA, font=font(17, True))
    d.line((x, y0 + 40, x + 608, y0 + 40), fill=sheets.LINE, width=1)
    ev_f, ev_c = fill["evaluated"], cav["evaluated"]
    def mm(v): return f"{v*1000:.1f} mm"
    def exact_wall(probe):
        wall = probe.get("wall") or {}
        point = wall.get("true_min") or wall.get("min_wall")
        return "—" if not point else mm(point["distance"])
    rows = [
        ("教学步骤", "35 步", "44 步（−20.5%）"),
        ("章节 / 暂停点", "5 章 / 207", "5 章 / 228"),
        ("预览帧数", "37 帧", "46 帧（−19.6%）"),
        ("最终网格", f"{ev_f['vertices']}v / {ev_f['faces']}f", f"{ev_c['vertices']}v / {ev_c['faces']}f"),
        ("三角面", "6400", "3712"),
        ("闭合 / 亏格 / 自交", "closed / 0 / 0", "closed / 0 / 0"),
        ("最小壁厚（精确 tri-tri）", exact_wall(fill), exact_wall(cav)),
        ("直壁厚度 z=1.45–1.85", "19.9–20.3 mm", "16.2–29.6 mm"),
        ("杯腔容积", f"{fill['cavity']['liters']:.1f} L", f"{cav['cavity']['liters']:.1f} L"),
        ("杯腔深度", f"{fill['bounds']['z_max']-fill['rays']['top_center']['z']:.3f} m", f"{cav['bounds']['z_max']-cav['rays']['top_center']['z']:.3f} m"),
        ("内底 z / 外底 z", f"{fill['rays']['top_center']['z']:.3f} / {fill['rays']['bottom_center']['z']:.3f}", f"{cav['rays']['top_center']['z']:.3f} / {cav['rays']['bottom_center']['z']:.3f}"),
        ("杯脚 15 mm 接触半径", f"{fill['contact']['flat_contact_radius']['15mm']:.2f} m", f"{cav['contact']['flat_contact_radius']['15mm']:.2f} m"),
        ("杯脚 15 mm 高差", f"{(fill['contact']['vertex_bands']['15mm']['max_z']-fill['contact']['lowest_vertex_z'])*1000:.2f} mm", f"{(cav['contact']['vertex_bands']['15mm']['max_z']-cav['contact']['lowest_vertex_z'])*1000:.2f} mm"),
        ("细梗最细 / 比值", f"{fill['stem_waist']['min_r']:.3f} m / {fill['stem_waist']['ratio_to_max_r']:.3f}", f"{cav['stem_waist']['min_r']:.3f} m / {cav['stem_waist']['ratio_to_max_r']:.3f}"),
        ("总高 / 最大半径", f"{fill['bounds']['z_max']:.3f} / {fill['bounds']['max_radius']:.3f}", f"{cav['bounds']['z_max']:.3f} / {cav['bounds']['max_radius']:.3f}"),
        ("控制环", "13 环", "14 环"),
        ("geometry-check 本机", "5.30 s", "2.42 s"),
    ]
    yy = y0 + 56
    for label, a, b in rows:
        row(d, x, yy, label, a, b)
        yy += 39
    d.text((x, yy + 12), "定版：FILL（35 步）— 步骤更少、壁厚更均匀、杯脚更平。", fill=sheets.AMBER, font=font(17, True))
    d.text((x, yy + 42), "底环落地修正后外底 z≈0.001 m；cavity 保留在 courses/goblet_cavity。", fill=sheets.MUTED, font=font(16, False))
    d.text((x, yy + 72), "注意：FILL 求值面数是 cavity 的 1.7 倍；耗时为同机样本，不外推。", fill=sheets.MUTED, font=font(16, False))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    print(out)


if __name__ == "__main__":
    main()
