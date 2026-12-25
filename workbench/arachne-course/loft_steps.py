"""把 Arachne 的一条 loft 操作翻成课程按键序列。

Arachne 的 `loft` 是「一次提交、整块重算」，在 engine/film.py 里落在
NO_MORPH 那一档，只能给静帧。同一条指令用 `CYL` + 逐环 `E` + `S` 表达，
每一步都是同一批顶点从旧位置到新位置，就能进 film 的插值分支。

这层只做参数翻译，不碰 bpy：输入是 arachne 的 operation dict，输出是按键
序列和每一环的目标尺寸，方便用纯 Python 断言，也方便别的执行器复点。

Arachne 一侧的单位是毫米、Y 轴朝上；课程在 Blender 里跑，单位米、Z 朝上。
所以 y 直接映射到 z，x 不变，z(深度) 取负映射到 y，与 glTF 的 (x,-z,y) 一致。
"""
from __future__ import annotations


def loft_to_steps(op: dict, *, tol: float = 1e-9) -> dict:
    """op 必须是 {'type': 'loft', 'sections': [[x, z, y, rx, rz], ...], 'segments': n}。

    sections 的每一行是 [x, z, y, rx, rz]，单位毫米，y 朝上。
    返回 {'steps': [...], 'rings': [...], 'segments': n, 'notes': [...]}。
    """
    if op.get('type') != 'loft':
        raise ValueError('only loft operations are translated here, got %r' % (op.get('type'),))
    seg = int(op['segments'])
    if seg < 3:
        raise ValueError('segments must be at least 3, got %d' % seg)
    raw = op['sections']
    if len(raw) < 2:
        raise ValueError('loft needs at least two sections, got %d' % len(raw))

    rings = []
    for r in raw:
        _x, _z, y, rx, rz = r
        rings.append({'y': y / 1000.0, 'rx': rx / 1000.0, 'rz': rz / 1000.0})
    notes = []
    if any(abs(r['rx'] - r['rz']) > tol for r in rings):
        notes.append('非圆截面：用 S Y 把圆环压成椭圆')

    steps = [{'cmd': 'CYL %d' % seg, 'note': '顶环，半径取第一段的 rx'}]
    first = rings[0]
    # CYL 建出来是半径 1 的圆环；先缩到第一段的 rx，再按 rz/rx 压成椭圆
    steps.append({'cmd': 'S %.6f' % first['rx'], 'note': '缩到顶环半径'})
    ratio = first['rz'] / first['rx']
    if abs(ratio - 1.0) > tol:
        steps.append({'cmd': 'S Y %.6f' % ratio, 'note': '压成椭圆'})

    for i in range(1, len(rings)):
        prev, cur = rings[i - 1], rings[i]
        dy = cur['y'] - prev['y']
        steps.append({'cmd': 'E Z %.6f' % dy, 'note': '挤出第 %d 环' % (i + 1)})
        k = cur['rx'] / prev['rx']
        steps.append({'cmd': 'S %.6f' % k, 'note': '第 %d 环半径比' % (i + 1)})
        r0 = prev['rz'] / prev['rx']
        r1 = cur['rz'] / cur['rx']
        if abs(r1 - r0) > tol:
            steps.append({'cmd': 'S Y %.6f' % (r1 / r0), 'note': '第 %d 环椭圆比变化' % (i + 1)})

    return {'steps': steps, 'rings': rings, 'segments': seg, 'notes': notes}


def expected_vert_count(result: dict) -> int:
    """按步骤推算出最终顶点数，用来和执行器的实测对账。"""
    return result['segments'] * len(result['rings'])