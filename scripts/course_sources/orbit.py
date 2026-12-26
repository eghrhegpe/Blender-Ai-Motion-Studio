"""Derive ring-plane checks from the reviewed Opus starglobe source, without running JS."""
import ast
import math
import re


def build(root):
    file = 'src/scene/starglobe.js'
    source = (root / file).read_text(encoding='utf-8').splitlines()
    lines = []

    def unique(pattern):
        hits = [(i, m) for i, line in enumerate(source, 1)
                if (m := re.fullmatch(pattern, line.strip()))]
        if len(hits) != 1:
            raise ValueError(f'{file} 未找到唯一匹配的观星仪表达式 {pattern}')
        i, match = hits[0]
        lines.append(i)
        return match

    period = int(unique(r'export const PERIOD = ([1-9]\d*); *(?://.*)?')[1])
    defs = ast.literal_eval(unique(r'const defs = (\[\[.*\]\]), rings = \[\];')[1])
    if len(defs) != 4 or not all(isinstance(d, list) and len(d) == 6
                                 and type(d[3]) is int and type(d[4]) in (int, float)
                                 and math.isfinite(d[4]) for d in defs):
        raise ValueError('观星仪需要四组带整数半圈数和轴方位的环参数')
    unique(re.escape('for (const [R, w, th, n, ax, kind] of defs) {') + '.*' +
           re.escape('{ parent: tilt }); rings.push({ m, n, axis: new THREE.Vector3(Math.cos(ax), 0, Math.sin(ax)) }); }'))
    offset = int(unique(r'const off = env\.alignOffset \?\? (\d+), d = alignAt\(t, off\), .*')[1])
    unique(re.escape('rings.forEach(({ m, n, axis }) => m.quaternion.setFromAxisAngle(axis, ((t - off) / PERIOD) * Math.PI * n));'))
    turns = [d[3] for d in defs]

    # In tilt space the axis lies in XZ. The rotated +Y normal has Y component cos(angle).
    def sample(delta):
        dots = [round(math.cos(math.pi * n * delta / period), 8) for n in turns]
        return dict(elapsed_s=delta, time_s=offset + delta, signed_normal_y=dots,
                    aligned=[i for i, dot in enumerate(dots, 1) if abs(dot) == 1])

    quarter, full = sample(period / 4), sample(period)
    indices = '、'.join(map(str, quarter['aligned']))
    at_quarter = f'第 {indices} 环与初始平面重合' if indices else '没有环与初始平面重合'
    return dict(
        title='观星仪的四个环何时回到同一平面？',
        file=file, lines=lines,
        parameter=f'PERIOD = {period} 秒，四个环在这段时间各转 {turns} 个半圈。负号表示反向。',
        reason='四个环共用倾斜的父级，转轴都在初始环面内。每转半圈，环面法线就反向一次。'
               '在父级坐标中，法线的 Y 分量为 cos(π × n × (t − off) / PERIOD)，绝对值为 1 时回到初始平面。',
        exercise=f'假设沿用默认偏移 {offset} 秒。在第 {quarter["time_s"]:g} 秒和第 {full["time_s"]} 秒，'
                 '哪些环回到初始平面？只把 PERIOD 减半，后一时刻的法线会怎样？',
        answer=f'经过 {quarter["elapsed_s"]:g} 秒，{at_quarter}。经过 {period} 秒，四环都重合于初始平面，'
               f'法线 Y 分量依次为 {full["signed_normal_y"]}。周期减半后，同一时刻各环都转了整数圈，'
               '法线全部朝向初始方向。环面重合不能保证刻度、星饰和整个场景复位。',
        measurements=dict(period_s=period, default_offset_s=offset, half_turns=turns,
                          samples=[quarter, full]))
