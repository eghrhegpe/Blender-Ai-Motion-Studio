"""Pack X3 outputs into docs/media/evidence/body-gt/e6/x3/ (webp + merged report JSON + side-by-side contact sheets).

Run: python3 workbench/body-gt/x3_pack_evidence.py
"""
import json, shutil
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "workbench/body-gt/out/e6/x3"
EV = ROOT / "docs/media/evidence/body-gt/e6/x3"
X2 = ROOT / "docs/media/evidence/body-gt/e6/x2"


def webp(src: Path, dst: Path, w=480):
    im = Image.open(src).convert("RGB")
    if im.width != w:
        im = im.resize((w, int(im.height * w / im.width)), Image.LANCZOS)
    im.save(dst, "WEBP", quality=82)


def sheet(paths, dst: Path, w=420):
    ims = []
    for p in paths:
        im = Image.open(p).convert("RGB")
        ims.append(im.resize((w, int(im.height * w / im.width)), Image.LANCZOS))
    H = max(i.height for i in ims); W = sum(i.width for i in ims)
    out = Image.new("RGB", (W, H), (255, 255, 255)); x = 0
    for i in ims:
        out.paste(i, (x, 0)); x += i.width
    out.save(dst, "WEBP", quality=82)


def main():
    EV.mkdir(parents=True, exist_ok=True)
    ab = json.loads((OUT / "x3_ab_report.json").read_text(encoding="utf-8"))
    c = json.loads((OUT / "C/c_asset_stats.json").read_text(encoding="utf-8"))
    merged = {
        "meta": {"experiment": "X3 boot modeling lanes A/B/C", "body": "E6 right foot (sockR rest outer wall cloud)", "pose": "D4 right hip 30 / knee 40 / ankle 20",
                 "x2_frozen": "docs/media/evidence/body-gt/e6/x2 (commit 2329bcd)", "scale_note": "lane C asset is a VRoid (small-proportion) shoe; 167.4 mm length vs E6 foot 258.4 mm — not worn on E6"},
        "ab": ab, "c": c,
    }
    (EV / "x3_boot_lanes_report.json").write_text(json.dumps(merged, ensure_ascii=False, indent=1), encoding="utf-8")
    for fn in ("A_boot_34.png", "A_boot_side.png", "A_boot_front.png", "A_boot_wire.png", "A_boot_section.png", "A_boot_section_with_sock.png",
               "A_boot_worn_posed.png", "A_boot_worn_pose_side.png",
               "B_boot_34.png", "B_boot_side.png", "B_boot_front.png", "B_boot_wire.png", "B_boot_section.png", "B_boot_section_with_sock.png",
               "B_boot_worn_posed.png", "B_boot_worn_pose_side.png"):
        webp(OUT / fn, EV / ("x3_" + fn.replace(".png", ".webp")))
    for fn in ("c_shoe_34.png", "c_shoe_side.png", "c_shoe_front.png", "c_shoe_wire.png", "c_shoe_section.png", "c_shoe_34_textured.png"):
        webp(OUT / "C" / fn, EV / ("x3_" + fn.replace(".png", ".webp")))
    # contact sheets: X2 frozen control vs A (Blender-op extrusion) vs B (corrected parametric) vs C (CC0 artist asset)
    x2 = X2 / "x2_boot_34.webp"
    sheet([x2, OUT / "A_boot_34.png", OUT / "B_boot_34.png", OUT / "C/c_shoe_34.png"], EV / "x3_sheet_34_x2_A_B_C.webp")
    sheet([OUT / "A_boot_34.png", OUT / "B_boot_34.png", OUT / "C/c_shoe_34_textured.png"], EV / "x3_sheet_34_A_B_Ctex.webp")
    sheet([OUT / "A_boot_side.png", OUT / "B_boot_side.png", OUT / "C/c_shoe_side.png"], EV / "x3_sheet_side_A_B_C.webp")
    sheet([OUT / "A_boot_wire.png", OUT / "B_boot_wire.png", OUT / "C/c_shoe_wire.png"], EV / "x3_sheet_wire_A_B_C.webp")
    sheet([OUT / "A_boot_section_with_sock.png", OUT / "B_boot_section_with_sock.png", OUT / "C/c_shoe_section.png"], EV / "x3_sheet_section_A_B_C.webp")
    sheet([OUT / "A_boot_worn_posed.png", OUT / "A_boot_worn_pose_side.png", OUT / "B_boot_worn_posed.png", OUT / "B_boot_worn_pose_side.png"], EV / "x3_sheet_posed_A_B.webp")
    print("[pack] evidence files:", len(list(EV.glob('*'))))


if __name__ == "__main__":
    main()