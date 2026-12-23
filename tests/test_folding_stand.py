# test-suite: course
"""Check three discrete folding-stand poses from actual Blender exports.

Faults change course commands, not exported mesh arrays. This oracle measures
hinge motion and fixed-part invariance, not collisions between poses.
"""
import argparse
import copy
import json
import math
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
COURSE = ROOT / 'courses/folding-stand/folding-stand.json'
sys.path.insert(0, str(ROOT / 'engine'))
from toolchain import BLENDER_ENV, blender_command

HINGE = (0., -.23, .06)
TOL = 1e-5


def rotate(v, axis, angle):
    """Right-handed rotation; XYZ Euler applies X, then Y, then Z."""
    sin, cos = math.sin(angle), math.cos(angle)
    v = list(v)
    i, j = (axis + 1) % 3, (axis + 2) % 3
    v[i], v[j] = cos * v[i] - sin * v[j], sin * v[i] + cos * v[j]
    return v


def world_vertices(snapshot, wire):
    world = {}
    for key, loc, euler, scale, name in snapshot:
        points = []
        for vertex in wire[key][0]:
            v = [a * b for a, b in zip(vertex, scale, strict=True)]
            for axis, angle in enumerate(euler):
                v = rotate(v, axis, angle)
            p = tuple(a + b for a, b in zip(v, loc, strict=True))
            assert all(math.isfinite(c) for c in p), name
            points.append(p)
        world[name] = points
    return world


def different(expected, actual):
    return len(expected) != len(actual) or any(
        not math.isfinite(math.dist(a, b)) or math.dist(a, b) > TOL
        for a, b in zip(expected, actual, strict=True))


def pose_failures(poses):
    closed, half, opened = poses
    failures = set()
    for pos, name in zip(poses, ('closed', 'half-open', 'open'), strict=True):
        assert set(pos) == {'Base', 'Hinge', 'Panel', '轴座'} and all(pos.values()), name
    for name, center, size in (
        ('Base', (0., 0., .018), (.36, .54, .036)),
        ('Panel', (0., -.032, .06), (.30, .38, .020)),
        ('Hinge', HINGE, (.34, .016, .016)),
        ('轴座', (0., -.23, .044), (.12, .016, .016)),
    ):
        for coords, c, s in zip(zip(*closed[name]), center, size, strict=True):
            lo, hi = min(coords), max(coords)
            if abs((hi + lo) / 2 - c) > TOL or abs(hi - lo - s) > TOL:
                failures.add((f'{name} closed placement', 0))
    for degrees, pos in ((45, half), (90, opened)):
        for name in ('Base', 'Hinge', '轴座'):
            if different(closed[name], pos[name]):
                failures.add((f'{name} drift', degrees))
        expected = []
        for point in closed['Panel']:
            local = [a - b for a, b in zip(point, HINGE, strict=True)]
            expected.append(tuple(a + b for a, b in zip(
                rotate(local, 0, math.radians(degrees)), HINGE, strict=True)))
        if different(expected, pos['Panel']):
            failures.add(('Panel motion', degrees))
    return failures


def setup(course, fault):
    steps = [(chapter['steps'], i) for chapter in course['chapters']
             for i in range(len(chapter['steps']))]
    turns = [k for k, (chapter, i) in enumerate(steps)
             if chapter[i]['cmd'] == 'R X 45']
    assert len(turns) == 2, 'expected two +45-degree pose checkpoints'
    first, second = turns
    if fault == 'axis':
        chapter, i = steps[first]
        chapter[i]['cmd'] = 'R Z 45'
    elif fault == 'pivot':
        pivots = [k for k, (chapter, i) in enumerate(steps[:first])
                  if chapter[i]['cmd'] == 'PIVOT CURSOR']
        assert pivots, 'cursor pivot step missing'
        chapter, i = steps[pivots[-1]]
        chapter[i]['cmd'] = 'PIVOT MEDIAN'
    elif fault == 'drift':
        chapter, i = steps[second]
        additions = ['PICK Base', 'G X 0.02', 'PICK Panel']
        chapter[i:i] = [dict(cmd=cmd, title=cmd) for cmd in additions]
        second += len(additions)
    # Snapshot 0 precedes every step; after command k comes snapshot k+1.
    return first, first + 1, second + 1


def export(blender, root, source, fault):
    course = copy.deepcopy(source)
    indexes = setup(course, fault)
    folder = root / fault
    folder.mkdir()
    path = folder / COURSE.name
    path.write_text(json.dumps(course, ensure_ascii=False), encoding='utf-8')
    done = subprocess.run([blender, '-b', '--factory-startup', '-t', '2',
                           '--python-exit-code', '1', '--python',
                           str(ROOT / 'engine/export.py'), '--', str(path)],
                          cwd=ROOT, capture_output=True, encoding='utf-8',
                          errors='replace', timeout=120)
    if done.returncode:
        raise RuntimeError(f'Blender export failed for {fault}:\n{done.stdout}\n{done.stderr}')
    output = folder / 'output' / path.stem
    _, snaps = json.loads((output / 'mesh.json').read_text(encoding='utf-8'))
    wire = json.loads((output / 'wire.json').read_text(encoding='utf-8'))
    return path, [world_vertices(snaps[index], wire) for index in indexes]


def check_film(path):
    # Importing film selects the supplied course from argv; run in a child.
    # Independent X-rotation formula validates both raster and web-track arrays.
    code = r"""
import sys
import numpy as np
sys.path.insert(0, 'engine')
import film
pivot = np.array(film.L['cursor'])
for i, st in enumerate(film.S):
    if st['op'] != 'R' or st['args'] != ['X', '45']:
        continue
    start, duration = film.starts[i], film.duration('R')
    previous = film.positions(start + duration * .47 / 2)[2][-1]
    for q in (.47, .70, 1.045, 1.40, 1.62):
        t = start + duration * q / 2
        _, _, u = film._state(t)
        angle = np.deg2rad(45 * u)
        x, y, z = (previous - pivot).T
        expected = np.column_stack((x, y*np.cos(angle)-z*np.sin(angle),
                                    y*np.sin(angle)+z*np.cos(angle))) + pivot
        corners = film.positions(t)[2][-1]
        surface = film.data(t)[2]
        np.testing.assert_allclose(corners, expected, atol=1e-6, rtol=0)
        np.testing.assert_allclose(surface[-1][:,:3], expected, atol=1e-6, rtol=0)
        np.testing.assert_array_equal(film.guide_center(i, surface), pivot)
print('Film + web position path: 10 frame samples and cursor guide OK')
"""
    result = subprocess.run([sys.executable, '-c', code, '--', str(path)],
                            cwd=ROOT, capture_output=True, text=True, timeout=120)
    if result.returncode:
        raise AssertionError(result.stdout + result.stderr)
    print(result.stdout.strip(), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', default=blender_command(),
                        help=f'defaults to {BLENDER_ENV} or the standard install')
    args = parser.parse_args()
    source = json.loads(COURSE.read_text(encoding='utf-8'))
    with TemporaryDirectory(prefix='folding-stand-') as directory:
        for fault, expected in (
            ('positive', set()),
            ('axis', {('Panel motion', 45), ('Panel motion', 90)}),
            ('pivot', {('Panel motion', 45), ('Panel motion', 90)}),
            ('drift', {('Base drift', 90)}),
        ):
            path, poses = export(args.blender, Path(directory), source, fault)
            actual = pose_failures(poses)
            if actual != expected:
                raise AssertionError(f'{fault}: expected {sorted(expected)}, got {sorted(actual)}')
            print(f'{fault}: {sorted(actual) or "all three poses match"}', flush=True)
            checked = subprocess.run([sys.executable, str(ROOT / 'engine/check.py'), str(path)],
                                     cwd=ROOT, capture_output=True, encoding='utf-8',
                                     errors='replace', timeout=120)
            if fault == 'positive':
                assert checked.returncode == 0 and 'geometry OK' in checked.stdout, checked.stdout + checked.stderr
                check_film(path)
            else:
                # Require an actual chapter-geometry rejection, never an unrelated failure.
                assert checked.returncode != 0 and 'Chapter ' in checked.stderr, checked.stdout + checked.stderr
                print('  Existing chapter check rejected:', checked.stderr.strip().splitlines()[-1], flush=True)
    print('Folding stand: verified 3 poses and 3 command-level negative controls')


if __name__ == '__main__':
    main()
