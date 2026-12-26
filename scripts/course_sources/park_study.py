"""Read the reviewed wheel definition without evaluating the submission."""
from math import gcd, tau
from pathlib import Path
import re


def build(root: Path):
    file = "gen/models.mjs"
    source = (root / file).read_text(encoding="utf-8").splitlines()
    math_source = (root / "gen/lib/math.mjs").read_text(encoding="utf-8")
    wheels = [(i, s) for i, s in enumerate(source, 1) if s.startswith("def('wheel',")]
    if len(wheels) != 1 or "export const TAU = Math.PI * 2;" not in math_source:
        raise ValueError("水轮定义或整圈角度已改变")
    line, wheel = wheels[0]
    spokes = re.search(
        r"q = Math\.hypot\(x, y\), a = Math\.atan2\(y, x\), u = "
        r"\(\(\(a / TAU \* (\d+)\) % 1\) \+ 1\) % 1; .*?"
        r"q < 1\.4 && q > 0\.25 && Math\.min\(u, 1 - u\) \* q \* TAU / (\d+) "
        r"< (\d+\.\d+) \? M\.gSky", wheel)
    blades = re.search(
        r"for \(let i = 0; i < (\d+); i\+\+\) \{ const a = i / (\d+) \* TAU, "
        r".*?for \(let r = 1\.2; r < 2\.0; r \+= 0\.06\).*?"
        r"m\.set\(Math\.floor\(Math\.cos\(a\) \* r / S\), Math\.floor\(Math\.sin\(a\) \* r / S\)", wheel)
    if not spokes or not blades or len(set(spokes.groups()[:2] + blades.groups())) != 1:
        raise ValueError("水轮辐条与叶片的角度分区不匹配")
    count = int(spokes[1])
    width = float(spokes[3])
    variant = 12
    if count != 8 or not 0 < width < tau * 1.3 / (2 * variant):
        raise ValueError("水轮练习需要原版八等分和互不覆盖的辐条")
    aligned = gcd(count, variant)
    return {
        "title": "水轮 · 增加叶片时怎样对齐辐条？",
        "file": file,
        "lines": [line],
        "parameter": f"辐条和叶片都把一圈分成 {count} 份，每份 {360/count:g}°。"
                     f"辐条判定使用的弧长半宽为 {width:g} m。",
        "reason": "u 表示格心在一个扇区内的位置。取它到两端的较小距离，乘半径和扇区角，"
                  "就得到沿圆弧到最近辐条中心线的距离。叶片用同一角度间隔向外铺设。",
        "exercise": f"只把叶片循环上限和 i 的除数改成 {variant}。有几片仍与辐条中心线重合？"
                    "怎样让所有叶片重新对齐，同时保留辐条的弧长半宽？",
        "answer": f"两组角度从零开始，共有最大公约数 {aligned} 个重合方向，每隔 {360/aligned:g}° 一个。"
                  f"再把 u 里的乘数和弧长公式里的除数都改成 {variant}，"
                  f"每隔 {360/variant:g}° 就能对齐。这里比较取整前的方向，实际体素接触仍需另查。",
        "measurements": {"spokes": count, "arc_half_width_m": width, "variant_blades": variant,
                         "aligned_before_repair": aligned, "aligned_after_repair": variant},
    }
