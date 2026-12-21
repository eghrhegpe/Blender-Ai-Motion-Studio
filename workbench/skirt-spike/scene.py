from pathlib import Path
import sys, json, math
src = Path(sys.argv[-1] if '--' in sys.argv else sys.argv[1]).resolve()
L = json.loads(src.read_text(encoding='utf-8-sig')); R = L['chapters']
out = src.parent / 'output' / src.stem; out.mkdir(exist_ok=True, parents=True)
S = []; starts = []; offsets = []
special = {
    'CIR': ('Shift+A 网格 圆环 + F9 32 0.16 无填充', '圆环 32 顶点、半径 0.16 m、填充类型 无'),
    'TOP': ('小键盘. 小键盘7', '聚焦圆环并切到顶视图，之后一直在顶视图操作'),
    'TAB': ('Tab', '进入编辑模式，32 个顶点全部选中'),
    'VERT': ('1', '切到顶点选择模式'),
    'CHECKER': ('F3 间隔式弃选', '搜索并执行，隔一个顶点选中一个'),
    'SIN': ('S 0.85 Enter', '选中 16 点绕中点缩到 85%，圆形变成 16 齿的星形'),
    'ALL': ('A', '重新全选 32 个顶点'),
    'EXT': ('E Z -0.4 Enter', '沿 Z 轴向下挤出 0.4 m，新一圈保持选中'),
    'SOUT': ('S 1.65 Enter', '把下摆一圈绕中点放大 1.65 倍'),
    'FRONT': ('小键盘1', '切到正视图检查 A 字轮廓'),
}
VIEW = {'TOP': 'TOP', 'FRONT': 'FRONT'}
def duration(op): return {'CIR': 4.0, 'CHECKER': 4.0, 'EXT': 4.0}.get(op, 3.0)
for r, ch in enumerate(R):
    offsets.append(len(S))
    for row in ch['steps']:
        cmd, title, *rest = row
        op, *args = cmd.split()
        if op in special:
            keys, note = special[op]
        else:
            keys, note = cmd, title
        starts.append(1.1 + sum(duration(x['op']) for x in S) + .8 * r)
        S.append(dict(keys=' → '.join(keys.split()), title=title, op=op, args=args, note=note,
                      name=rest[0] if rest else '', chapter=r))
end = starts[-1] + 2
def ease(t):
    t = max(0, min(1, t)); return t * t * (3 - 2 * t)