# test-suite: course
"""Real Blender assembly controls: desk cavity, gaps, supports and drawer placement."""
import argparse
import copy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
from test_folding_stand import ROOT, blender_command, world_vertices
from test_native_replay import invoke, ok

SOURCE = ROOT / 'courses/desk/desk.json'


def check(path):
    return subprocess.run([sys.executable, str(ROOT / 'engine/check.py'), str(path)],
                          cwd=ROOT, capture_output=True, encoding='utf-8', errors='replace', timeout=120)


def export(blender, path, course):
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(course, ensure_ascii=False), encoding='utf-8')
    ok(invoke(blender, ROOT / 'engine/export.py', path, cwd=ROOT))
    return path.parent / 'output' / path.stem


def assembly(output):
    _, snaps = json.loads((output / 'mesh.json').read_text(encoding='utf-8'))
    wire = json.loads((output / 'wire.json').read_text(encoding='utf-8'))
    world = world_vertices(snaps[-1], wire)
    bounds = {name: (np.asarray(points).min(0), np.asarray(points).max(0)) for name, points in world.items()}
    assert set(bounds) == {'右侧柜体', '下层抽屉', '中层抽屉', '上层抽屉', '左前桌腿', '左后桌腿', '后挡板', '桌面'}
    near = lambda a, b: np.testing.assert_allclose(a, b, rtol=0, atol=.001)
    cabinet, rear, board, top = (bounds[n] for n in ('右侧柜体','左后桌腿','后挡板','桌面'))
    near(board[0][0], rear[1][0]); near(board[1][0], cabinet[0][0])
    # Contact face must have positive Y/Z extent, not merely equal X planes.
    for support in (rear, cabinet):
        extent = np.minimum(support[1], board[1]) - np.maximum(support[0], board[0])
        assert extent[1] > .029 and extent[2] > .299, extent
    for name in ('右侧柜体','左前桌腿','左后桌腿','后挡板'):
        near(bounds[name][1][2], top[0][2])
    drawers = [bounds[n] for n in ('下层抽屉','中层抽屉','上层抽屉')]
    for lower, upper in zip(drawers, drawers[1:]):
        near(upper[0][2] - lower[1][2], .01)
    near(drawers[1][0][1]-drawers[2][0][1], .28)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--blender',default=blender_command())
    args=ap.parse_args(); source=json.loads(SOURCE.read_text(encoding='utf-8'))
    faults=[('rear-leg',2,'D Y 0.6','D Y 0.5','Chapter 3 左后桌腿 center'),
            ('brace-gap',3,'G X -0.175','G X -0.15','Chapter 4 后挡板 center'),
            ('drawer-pull',5,'G Y -0.28','G Y -0.18','Chapter 6 上层抽屉 center'),
            ('thick-bottom',4,'E Z -0.19','E Z -0.15','Chapter 5 下层抽屉 ray'),
            ('shallow-cabinet',1,'E Y 0.65','E Y 0.58','Chapter 2 右侧柜体 ray')]
    with TemporaryDirectory(prefix='desk-layout-') as td:
        root=Path(td); path=root/'control'/SOURCE.name
        out=export(args.blender,path,source); result=check(path)
        assert result.returncode==0,result.stdout+result.stderr
        assembly(out);print('Desk: eight objects, 10 mm drawer gaps, 280 mm pull and support contact OK',flush=True)
        primitive_steps=[s for ch in source['chapters'] for s in ch['steps']]
        assert len(primitive_steps)==57
        for label, ci, old, new, message in faults:
            lesson=copy.deepcopy(source); row=next(s for s in lesson['chapters'][ci]['steps'] if s['cmd']==old);row['cmd']=new
            path=root/label/SOURCE.name;mutant_out=export(args.blender,path,lesson)
            # Independent terminal assembly must reject placement faults itself;
            # cavity-only faults preserve assembly and belong to the ray oracle.
            try:
                assembly(mutant_out)
            except AssertionError:
                assert label in ('rear-leg','brace-gap','drawer-pull'), label
            else:
                assert label in ('thick-bottom','shallow-cabinet'), label
            strict=check(path);assert strict.returncode and message in strict.stdout+strict.stderr,(label,strict.stdout,strict.stderr)
            # Same real exported snapshot; remove both current assertion layers
            # (object expect and F1 relations) to model the historical course.
            for ch in lesson['chapters']:
                ch.pop('expect',None);ch.pop('relations',None)
            path.write_text(json.dumps(lesson,ensure_ascii=False),encoding='utf-8')
            weak=check(path);assert weak.returncode==0,(label,weak.stdout,weak.stderr)
            print(f'{label}: old geometry OK, declared contract rejects',flush=True)


if __name__=='__main__':
    main()
