# test-suite: course
"""Real Blender export + independent world-space rotation and sparse web track oracle."""
import argparse
import bisect
import hashlib
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from test_folding_stand import ROOT, world_vertices, blender_command

COURSE = ROOT / 'courses/dual-axis-lamp/dual-axis-lamp.json'


def rotate_world(points, pivot, axis, degrees):
    # Independent Rodrigues formula, not film Euler conversion.
    xyz = np.asarray(points) - pivot
    a = np.eye(3)['XYZ'.index(axis)]
    t = math.radians(degrees)
    return pivot + (xyz * math.cos(t) + np.cross(a, xyz) * math.sin(t)
                    + (xyz @ a)[:, None] * a * (1 - math.cos(t)))


def check(path, artifact=None):
    sys.argv[:] = [sys.argv[0], '--', str(path)]
    sys.path.insert(0, str(ROOT / 'engine'))
    import film
    import overlay
    from lesson_ir import sample
    from web_track import compile_track

    out = path.parent / 'output' / path.stem
    wire = json.loads((out / 'wire.json').read_text(encoding='utf-8'))
    pivot = np.array([0., 0., .33])
    snapshots = [world_vertices(snap, wire) for snap in film.snaps]
    before = np.asarray(snapshots[23]['LampHead'])
    front = before[:, 1] > .11
    assert sum(front) == 4 and len(front) == 8, 'need exactly four edit vertices'
    wrong_order=rotate_world(rotate_world(before,pivot,'X',-30),pivot,'Z',35)
    assert np.max(np.linalg.norm(wrong_order-np.asarray(snapshots[25]['LampHead']),axis=1))>.01
    cases = [(23, 'Z', 35, np.ones(8, bool)),
             (24, 'X', -30, np.ones(8, bool)),
             (28, 'X', 20, front)]
    np.testing.assert_array_equal(np.flatnonzero(front), sorted(overlay.topo[28]['sel'][0]))
    assert not film.S[23]['in_edit'] and not film.S[24]['in_edit'] and film.S[28]['in_edit']
    assert film._cursor_pivots[23] is None and film._cursor_pivots[24] is None
    np.testing.assert_array_equal(film._cursor_pivots[28],pivot)
    pieces, frames = {}, []
    for snap, coords in zip(film.snaps[1:], snapshots[1:], strict=True):
        frames.append([[key, name] for key, *_, name in snap])
        for key, *_, name in snap:
            pieces.setdefault(key, [np.asarray(coords[name]).round(7).tolist(), *wire[key][1:]])
    errors = []
    for i, axis, degrees, selected in cases:
        baseline = np.asarray(snapshots[i]['LampHead'])
        def expected(u):
            p = baseline.copy()
            p[selected] = rotate_world(p[selected], pivot, axis, degrees * u)
            return p
        np.testing.assert_allclose(snapshots[i + 1]['LampHead'], expected(1), atol=1e-6, rtol=0,
                                   err_msg=f'Blender endpoint step {i+1}')
        for name in ('DeskBase', 'Stem'):
            np.testing.assert_allclose(snapshots[i + 1][name], snapshots[23][name], atol=1e-6, rtol=0)
        key, *_, name = film.snaps[i + 1][-1]
        assert name == 'LampHead'
        ids = np.asarray(wire[key][2])[:, :3].reshape(-1)
        peak = 0.
        for q in (.2, .47, .70, 1.045, 1.40, 1.62):
            t = film.starts[i] + q * film.duration('R') / 2
            _, _, u = film._state(t)
            positions = film.positions(t)[2][-1]
            surface = film.data(t)[2]
            target = expected(u)[ids]
            err = max(float(np.max(np.linalg.norm(positions-target,axis=1))),
                      float(np.max(np.linalg.norm(surface[-1][:,:3]-target,axis=1))))
            np.testing.assert_allclose(film.guide_center(i, surface), pivot, atol=1e-6, rtol=0)
            if i == 28:
                info=overlay.editstate(i,q)
                err=max(err,float(np.max(np.linalg.norm(info[1]-expected(u),axis=1))))
            peak=max(peak,err)
        print(f'Film step {i+1}: peak position/overlay error {peak:.9f} m',flush=True)
        if peak > 1e-6:errors.append(f'step {i+1}: {peak}')
    assert not errors, errors

    if artifact is None:
        ir = json.loads(json.dumps(compile_track(pieces, frames)))
    else:
        receipt=json.loads(artifact.with_name('replay.json').read_text(encoding='utf-8'))
        assert receipt['inputs_sha256'][path.name]==hashlib.sha256(path.read_bytes()).hexdigest()
        ir=json.loads(artifact.read_text(encoding='utf-8'))
    track = ir['track']
    times = [entry[0] for entry in track]
    sample_count=0
    for i, axis, degrees, selected in cases:
        n = 0
        for frame in range(ir['steps'][i]['start'], ir['steps'][i]['start'] + ir['steps'][i]['length']):
            m = sample(frame)
            if m is None or m.step != i:
                continue
            _, _, u = film._state(m.scene_time)
            if not .05 < u < .95:
                continue
            at = bisect.bisect_right(times, frame) - 1
            assert at >= 0
            _, got_step, snap, vertices, selection = track[at]
            assert got_step == i
            key = frames[snap-1][-1][0]
            expected = np.asarray(snapshots[i]['LampHead']).copy()
            expected[selected] = rotate_world(expected[selected], pivot, axis, degrees * u)
            np.testing.assert_allclose(vertices if vertices is not None else pieces[key][0],
                                       expected, atol=1e-6, rtol=0,
                                       err_msg=f'web track step {i+1} frame {frame}')
            if i == 28:
                np.testing.assert_array_equal(sorted(selection[0]), np.flatnonzero(front))
            n += 1
        assert n > 0, f'No web mid-motion frames for step {i+1}'
        sample_count+=n
    print(f'Blender endpoints, 18 Film samples and {sample_count} serialized web-track mid-motion frames OK')


def export(blender,path):
    result=subprocess.run([blender,'-b','--factory-startup','-t','2','--python-exit-code','1',
                           '--python',str(ROOT/'engine/export.py'),'--',str(path)],
                          cwd=ROOT,capture_output=True,text=True,timeout=120)
    assert result.returncode == 0, result.stdout+result.stderr


def check_modifier_guard(path):
    sys.argv[:]=[sys.argv[0],'--',str(path)]
    sys.path.insert(0,str(ROOT/'engine'))
    import overlay
    import film
    i=next(j for j,step in enumerate(film.S)
           if step['op']=='R' and step['in_edit'])
    stacks=json.loads((film.out/'stacks.json').read_text(encoding='utf-8'))
    assert stacks[i+1][-1][1]==['BEVEL']
    assert overlay.edit_rotation_plan(i) is None
    assert film._edit_rotation_surface(i,film.snaps[i+1][-1][0]) is None
    print('Real modifier-bearing edit: both paths retain legacy fallback')


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--blender',default=blender_command())
    cli.add_argument('--film',type=Path,help='use a course with actual existing export')
    cli.add_argument('--film-guard',type=Path,help=argparse.SUPPRESS)
    cli.add_argument('--artifact',type=Path,help='verify actual built lesson.ir.json instead of regenerated track (with --film)')
    args=cli.parse_args()
    if args.film_guard:
        check_modifier_guard(args.film_guard.resolve())
        return
    if args.film:
        check(args.film.resolve(),args.artifact.resolve() if args.artifact else None)
        return
    if args.artifact:cli.error('--artifact requires --film')
    with TemporaryDirectory(prefix='dual-axis-lamp-') as td:
        path=Path(td)/COURSE.name
        shutil.copyfile(COURSE,path)
        export(args.blender,path)
        result=subprocess.run([sys.executable,str(ROOT/'engine/check.py'),str(path)],cwd=ROOT,
                              capture_output=True,text=True,timeout=120)
        assert result.returncode==0,result.stdout+result.stderr
        check(path)
        mutant=Path(td)/'modifier'/COURSE.name
        mutant.parent.mkdir()
        lesson=json.loads(COURSE.read_text(encoding='utf-8'))
        lesson['chapters'][2]['steps'].append({'cmd':'ROUND 0.001 2','title':'真实倒角修改器对照'})
        mutant.write_text(json.dumps(lesson,ensure_ascii=False),encoding='utf-8')
        export(args.blender,mutant)
        subprocess.run([sys.executable,__file__,'--film-guard',str(mutant)],check=True,cwd=ROOT,
                       timeout=120)


if __name__ == '__main__':
    main()
