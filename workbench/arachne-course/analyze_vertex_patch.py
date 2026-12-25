"""分析 Arachne 的 vertexPatch 位移有没有可翻译的规则。

判断标准只有一个：这些位移能不能用「选一批顶点 + 沿法向移动」表达。
如果能，它就能翻成课程按键；如果不能，就只能逐顶点重放，那门课就没有
按键可讲，得换做法。

输入是两个相邻检查点的 GLB（操作前、操作后）。

  python3 workbench/arachne-course/analyze_vertex_patch.py --before 001.glb --after 002.glb
"""
import argparse
import collections
import json
import math
import struct


def positions(path):
    raw = open(path, 'rb').read()
    off, doc, binc = 12, None, b''
    while off < len(raw):
        clen, ctype = struct.unpack('<II', raw[off:off + 8])
        chunk = raw[off + 8:off + 8 + clen]
        if ctype == 0x4E4F534A:
            doc = json.loads(chunk)
        elif ctype == 0x004E4942:
            binc = chunk
        off += 8 + clen
    out = []
    for mesh in doc['meshes']:
        for prim in mesh['primitives']:
            acc = doc['accessors'][prim['attributes']['POSITION']]
            bv = doc['bufferViews'][acc['bufferView']]
            start = bv.get('byteOffset', 0) + acc.get('byteOffset', 0)
            stride = bv.get('byteStride') or 12
            out += [struct.unpack_from('<fff', binc, start + k * stride)
                    for k in range(acc['count'])]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--before', required=True)
    ap.add_argument('--after', required=True)
    a = ap.parse_args()
    A, B = positions(a.before), positions(a.after)
    if len(A) != len(B):
        raise SystemExit('顶点数不同，无法配对：%d vs %d' % (len(A), len(B)))

    layers = collections.defaultdict(dict)
    moved = 0
    for i in range(len(A)):
        o, n = A[i], B[i]
        if math.dist(o, n) < 1e-4:
            continue
        moved += 1
        y = round(o[1], 4)
        ang = round(math.atan2(-o[2], o[0]) % (2 * math.pi), 4)
        layers[y][ang] = math.hypot(n[0], n[2]) - math.hypot(o[0], o[2])

    print('顶点 %d，移动 %d' % (len(A), moved))
    print('环 %d' % len(layers))
    widths = sorted({len(v) for v in layers.values()})
    print('每环唯一角度数 %s' % widths)

    for y in sorted(layers):
        v = layers[y]
        angs = sorted(v)
        drs = [v[t] for t in angs]
        # 相邻移动点之间的角度间隔，看是不是均匀的四点一组
        gaps = [round((angs[i + 1] - angs[i]) * 64 / (2 * math.pi), 2)
                for i in range(len(angs) - 1)]
        hist = collections.Counter(gaps)
        pos = sum(1 for d in drs if d > 0)
        print('y=%.3f  点数 %2d  向外 %2d 向内 %2d  dr[%.4f..%.4f]  间隔(单位=1/64圈) %s'
              % (y, len(v), pos, len(drs) - pos, min(drs), max(drs),
                 dict(sorted(hist.items()))))

    print()
    print('判读：如果每环点数不足 64，说明只有一部分角点在动，'
          '这类位移不能用一个符号交替表达，需要「部分选择 + 非对称位移表」。')


if __name__ == '__main__':
    main()