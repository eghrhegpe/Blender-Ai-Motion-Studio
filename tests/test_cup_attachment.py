# test-suite: course
"""Real evaluated cup assembly: a separate handle must contact at both roots."""
import argparse
import copy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from test_folding_stand import ROOT, blender_command, world_vertices
from test_native_replay import invoke, ok
import geometry_math as gm

SOURCE = ROOT / 'courses/cup/cup.json'
TOL = .001  # metres; contact, not a claim of fused topology or watertightness


def distances(output):
    _, snaps = json.loads((output/'mesh.json').read_text(encoding='utf-8'))
    wire = json.loads((output/'wire.json').read_text(encoding='utf-8'))
    snapshot = snaps[-1]
    points = world_vertices(snapshot, wire)
    assert set(points)=={'杯身','杯把'}
    keys = {name:key for key,*_,name in snapshot}
    def triangles(name):
        return [tuple(points[name][i] for i in face[:3]) for face in wire[keys[name]][2]]
    body, handle = triangles('杯身'),triangles('杯把')
    z = [p[2] for p in points['杯把']];center=(min(z)+max(z))/2
    # Separate the two attachment bands. Count actual closest triangle pairs,
    # not AABB overlap or a single global nearest point.
    lower = [t for t in handle if max(p[2] for p in t) < center-.03]
    upper = [t for t in handle if min(p[2] for p in t) > center+.03]
    assert lower and upper
    return tuple(gm.closest_triangle_pair(body, band)['distance'] for band in (lower,upper))


def export_check(blender, root, label, course):
    folder=root/label;folder.mkdir();path=folder/SOURCE.name
    path.write_text(json.dumps(course,ensure_ascii=False),encoding='utf-8')
    ok(invoke(blender,ROOT/'engine/export.py',path,cwd=ROOT))
    check=subprocess.run([sys.executable,str(ROOT/'engine/check.py'),str(path)],cwd=ROOT,
                         capture_output=True,encoding='utf-8',errors='replace',timeout=120)
    assert check.returncode==0,(label,check.stdout,check.stderr)
    return distances(folder/'output'/path.stem)


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--blender',default=blender_command())
    args=ap.parse_args();source=json.loads(SOURCE.read_text(encoding='utf-8'))
    with TemporaryDirectory(prefix='cup-root-') as td:
        root=Path(td);control=export_check(args.blender,root,'control',source)
        assert all(d<=TOL for d in control),control
        print(f'Cup control: lower/upper root distances {control}',flush=True)
        for name,old,new in [('detached','G X -0.82','G X -0.45'),('one-root','G Z 1','G Z 2.1')]:
            lesson=copy.deepcopy(source)
            step=next(s for s in lesson['chapters'][-1]['steps'] if s['cmd']==old);step['cmd']=new
            got=export_check(args.blender,root,name,lesson)
            if name=='detached':assert min(got)>.1,got
            else:assert min(got)<=TOL and max(got)>TOL,got
            print(f'{name}: old geometry OK; root distances {got}, contact gate rejects',flush=True)


if __name__=='__main__':
    main()
