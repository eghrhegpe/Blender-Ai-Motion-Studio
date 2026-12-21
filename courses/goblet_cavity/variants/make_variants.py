"""Generate two proportion-transfer experiments from the goblet control-ring skeleton.

Same 44 steps / same command vocabulary as courses/goblet_cavity/goblet_cavity.json:
CYL -> S -> S Z -> G Z -> APPLY -> TAB -> CUT 5 -> 5 ring scales/moves ->
2 extra CUT/LOOP pairs -> FACE -> I -> 5x(E Z + S) -> EXIT -> SUB 1 -> SMOOTH.
Only ring heights, radii, inset and cavity depths are parameterised.
"""
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
ANGLE = math.radians(-67.5)


def f(x, digits=3):
    return f"{round(x, digits):g}"


def near(r, z, bbox_r, H):
    x = r * math.cos(ANGLE)
    y = r * math.sin(ANGLE)
    return [round(x / bbox_r, 6), round(y / bbox_r, 6), round((z - H / 2) / (H / 2), 6)]


MANIFEST = {}


def build(name, title, subtitle, R0, H, outer, waist_r, belly_r, belly_z,
          inset, depths, inner_scales, volume_liters):
    r1, z1, r2, z2, r3, z3, r4, z4, r5, z5 = outer
    steps = []
    add = lambda cmd, title, **kw: steps.append({"cmd": cmd, "title": title, **kw})
    add("CYL", "添加圆柱")
    add(f"S {f(R0)}", f"整体缩到半径 {f(R0)} m")
    add(f"S Z {f((H / 2) / R0)}", f"沿 Z 拉高到 {f(H, 2)} m")
    add(f"G Z {f(H / 2)}", "圆柱落地")
    add("APPLY", "应用缩放")
    add("TAB", "进入编辑模式")
    add("CUT 5", "沿竖边环切 5 圈（6 等分）")

    bbox = R0
    for idx, (r, z, label, dz_frac) in enumerate((
            (r1, z1, "杯脚边沿", 1), (r2, z2, "杯脚肩部", 2)), 1):
        add("LOOP", f"选中第 {idx} 圈（{label}）", near=near(R0, H * dz_frac / 6, bbox, H))
        add(f"S {f(r / R0)}", f"{label}缩到 r≈{f(r)}")
        add(f"G Z {f(z - H * dz_frac / 6)}", f"下移到 z≈{f(z)}")
        bbox = max(bbox, r)

    bbox = max(bbox, R0)
    stem = [(r3, z3, "第 3 圈（梗底）", 3), (r4, z4, "第 4 圈（梗顶）", 4)]
    for idx, (r, z, label, frac) in enumerate(stem, 3):
        add("LOOP", f"选中{label}", near=near(R0, H * frac / 6, bbox, H))
        add(f"S {f(r / R0)}", f"收到 r≈{f(r)}")
        add(f"G Z {f(z - H * frac / 6)}", f"下移到 z≈{f(z)}")
        bbox = max(bbox, r)
    z_mid, r_mid = (z3 + z4) / 2, (r3 + r4) / 2
    add("CUT", "梗部中间环切", near=near(r_mid, z_mid, bbox, H))
    add("LOOP", "选中新切的梗中环", near=near(r_mid, z_mid, bbox, H))
    add(f"S {f(waist_r / r_mid)}", f"梗中收腰到 r≈{f(waist_r)}")

    add("LOOP", "选中第 5 圈（杯身下腹）", near=near(R0, H * 5 / 6, bbox, H))
    add(f"S {f(r5 / R0)}", f"放到 r≈{f(r5)}")
    add(f"G Z {f(z5 - H * 5 / 6)}", f"{'上' if z5 > H * 5 / 6 else '下'}移到 z≈{f(z5)}")
    z_bowl_mid, r_bowl_mid = (z5 + H) / 2, (r5 + R0) / 2
    add("CUT", "杯腹中间环切", near=near(r_bowl_mid, z_bowl_mid, bbox, H))
    add("LOOP", "选中新切的杯腹环", near=near(r_bowl_mid, z_bowl_mid, bbox, H))
    add(f"S {f(belly_r / r_bowl_mid)}", f"鼓出杯腹到 r≈{f(belly_r)}")
    add(f"G Z {f(belly_z - z_bowl_mid)}", f"{'上' if belly_z > z_bowl_mid else '下'}移到 z≈{f(belly_z)}")

    add("FACE", "选中顶面")
    add(f"I {f(inset)}", f"内插 {f(inset)} m 口沿壁厚")
    z = H
    for i, (d, s) in enumerate(zip(depths, inner_scales), 1):
        z -= d
        add(f"E Z -{f(d)}", f"杯腔第 {i} 段：向下挤出到 z={f(z)}")
        add(f"S {f(s)}", f"杯腔第 {i} 段：缩放内壁")
    add("EXIT", "回到物体模式")
    add("SUB 1", "一级细分曲面")
    add("SMOOTH", "平滑着色")

    chapters = []
    cuts = [0, 13, 22, 29, 41, 44]
    names = ["起形与杯脚", "收出细梗", "放腹与杯口", "挖出杯腔", "曲面收尾"]
    for i in range(5):
        chapters.append({"title": names[i], "steps": steps[cuts[i]:cuts[i + 1]]})
    lesson = {
        "title": title, "subtitle": subtitle,
        "closing": "同一骨架，三种器型",
        "summary": "改环线高度与半径即可迁移器型",
        "color": [0.22, 0.51, 0.58], "material": "glaze",
        "view": [18, 16], "hero": [-8, 18, 16],
        "chapters": chapters,
    }
    (HERE / f"{name}.json").write_text(json.dumps(lesson, ensure_ascii=False, indent=1), encoding="utf-8")
    z_mid = (z3 + z4) / 2
    MANIFEST[name] = {
        "R0": R0, "H": H, "inset": inset,
        "rings": [[0.0, R0], [z1, r1], [z2, r2], [z3, r3], [z_mid, waist_r],
                  [z4, r4], [z5, r5], [belly_z, belly_r], [H, R0]],
        "volume_liters": volume_liters,
    }
    print(name, sum(len(c["steps"]) for c in chapters), "steps")


def main():
    build(
        "goblet_cup", "高脚杯（变体实验）", "细梗、窄口、深杯",
        R0=0.40, H=1.90,
        outer=(0.55, 0.05, 0.43, 0.14, 0.085, 0.50, 0.095, 1.02, 0.29, 1.25),
        waist_r=0.065, belly_r=0.48, belly_z=1.40,
        inset=0.03, depths=(0.17, 0.24, 0.23, 0.068, 0.026),
        inner_scales=(1.039, 1.071, 0.66, 0.70, 0.55),
        volume_liters=(200, 350),
    )
    build(
        "goblet_compote", "高脚果盘（变体实验）", "短梗、宽口、浅腹",
        R0=0.56, H=1.15,
        outer=(0.64, 0.04, 0.46, 0.09, 0.11, 0.17, 0.13, 0.34, 0.52, 0.52),
        waist_r=0.105, belly_r=0.78, belly_z=0.66,
        inset=0.03, depths=(0.10, 0.12, 0.10, 0.07, 0.04),
        inner_scales=(1.039, 1.071, 1.12, 0.85, 0.70),
        volume_liters=(350, 500),
    )
    (HERE / "variants_manifest.json").write_text(
        json.dumps(MANIFEST, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()