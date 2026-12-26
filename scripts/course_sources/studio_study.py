"""Infer skylight placement on the atelier's sloped roof from verified source."""
import math
import re
from pathlib import Path


def build(root: Path):
    file = "src/scene/studio.js"
    source = (root / file).read_text(encoding="utf-8").splitlines()
    lines = []

    def locate(pattern):
        hits = [(i, m) for i, s in enumerate(source, 1)
                if (m := re.fullmatch(pattern, s.strip()))]
        if len(hits) != 1:
            raise ValueError(f"画室屋面公式不匹配或不唯一，无法推导 {file}")
        i, match = hits[0]
        lines.append(i)
        return match.groups()

    num = r"(-?\d+(?:\.\d+)?)"
    ry, rz, slope = map(float, locate(
        rf"export const S = \{{ .*?, ry: {num}, rz: {num}, sl: {num}, .* \}};"))
    sky_y, sky_z = map(float, locate(
        rf"export const SKY = \[-?[\d.]+, {num}, {num}\];"))
    locate(re.escape("const roofY = (z) => S.ry - S.sl * Math.abs(z - S.rz);"))
    locate(re.escape("const ANG = Math.atan(S.sl);"))
    locate(re.escape("const hx = X1 - SKY[0], hz = Math.abs(SKY[2] - S.rz) / Math.cos(ANG), HR = ")
           + num + ";")
    locate(re.escape("rf.save().T(X1, S.ry, S.rz).RY(Math.PI).RX(ANG);"))
    locate(re.escape("rf.save().T(hx, 0, hz);") + r" .*")
    if lines != sorted(lines):
        raise ValueError("屋面变换顺序变化，无法推导")
    run = rz - sky_z
    if not all(map(math.isfinite, [ry, rz, slope, sky_y, sky_z])) or run <= 0 or slope <= 0:
        raise ValueError("仅处理向负 Z 方向下降的后坡")

    def placement(pitch):
        angle = math.atan(pitch)
        return {"slope": pitch, "angle_deg": round(math.degrees(angle), 5),
                "hz": round(run / math.cos(angle), 5), "y": round(ry - pitch * run, 5)}

    base = placement(slope)
    changed = placement(round(slope * 1.25, 8))
    return {
        "title": "画室天窗 · 把平面距离换成坡面距离",
        "file": file, "lines": lines,
        "parameter": f"屋脊 Z 为 {rz:g}，天窗 Z 为 {sky_z:g}，水平间距 {run:g}。"
                     f"坡度 sl = {slope:g}，对应倾角 {base['angle_deg']:.2f}°。",
        "reason": f"屋面绕局部 X 轴旋转，沿坡距离 hz 投影到水平方向会缩短。"
                  f"用水平间距除以倾角的余弦，得到 hz ≈ {base['hz']:.4f}。"
                  f"窗框局部高度为零，中心随屋面落在 Y ≈ {base['y']:.4f}，"
                  f"这里没有直接读取 SKY[1] 的 {sky_y:g}。",
        "exercise": "固定屋脊和天窗的平面位置，把坡度提高 25%。沿坡距离和窗框中心高度分别变成多少？",
        "answer": f"新坡度为 {changed['slope']:g}。沿坡距离增至 {changed['hz']:.4f}，"
                  f"中心高度按屋脊高度减去坡度乘水平间距，降至 {changed['y']:.4f}。"
                  "数值采用场景单位，只推导定位点，未检查瓦片与窗框的交叠。",
        "measurements": {"horizontal_run": round(run, 8), "base": base, "variant": changed},
    }
